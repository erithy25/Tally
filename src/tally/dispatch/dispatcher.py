"""The Einsatzleiter: turns goals into tasks, hands them to robots, reacts to breakdowns, explains itself.

The dispatcher plays the role VDA 5050 calls *fleet control*. It sees the world only through messages on the
bus (robot ``state``, ``connection`` and ``visualization``, the people's state) and acts only by sending
``order`` and ``instantActions``. It never touches the simulation.

All rules are fixed and can be recomputed by hand:

* **Allocation.** Among all pairs of a ready task and a free, capable robot, the pair with the shortest
  travel time to the task's first stop wins (ties: older task, then robot id). Orphaned tasks (their robot
  broke down) go first. Repeat until nothing fits.
* **Bays.** A bay is reserved for one robot from the moment it is sent there until it has left, so two
  robots are never sent to the same bay at once.
* **Breakdown.** A robot counts as broken down when the broker reports its connection as broken, when it
  reports a ``FATAL`` error, or when no state arrived for ``state_timeout_s``. Its node (both nodes if it was
  driving) is closed, robots routed across closed nodes are stopped and sent another way, and its task goes
  back to the list unless the load is already on the dead robot.
* **People.** A crate that lies on a broken-down robot is not just reported: the nearest free person gets
  a guided task ("go there, take this, bring it there") and answers with "angenommen", "erledigt" or "geht
  nicht". "Geht nicht" and silence pass the task on to the next free person.
* **Blocked pick-up bay.** A crate standing in a bay a dead robot lies in is carried by a person into the
  neighbouring bay; from there a robot takes it, and such a crate goes first like an orphaned task.
* **Escalation.** Whatever cannot be done by a robot or a person any more is reported (``Meldung``).

Every decision goes through the logbook first; orders and instant actions carry the number of the entry
that explains them.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from simclock import Priority, Simulation
from tally import timebase
from tally.bus import MessageBus, Payload
from tally.dispatch.eingriff import Ursache
from tally.dispatch.erlaubnis import Freigabe, risiko
from tally.dispatch.logbook import EntryKind, Logbook, LogEntry
from tally.dispatch.menschen import UMLAGERN, Angebot, AufgabeStatus, MenschAufgabe
from tally.dispatch.tasks import Task, TaskBoard, TaskKind, TaskStatus
from tally.planner.plan import Schritt, Weltwissen
from tally.sim.robot import INSPECT, TRANSPORT, RobotSpec
from tally.vda5050.messages import (
    Action,
    ActionParameter,
    ActionStatus,
    BlockingType,
    Connection,
    ConnectionState,
    InstantActions,
    NodePosition,
    Order,
    OrderEdge,
    OrderNode,
    State,
    Visualization,
)
from tally.vda5050.topics import (
    Topic,
    all_human_responses,
    all_humans,
    all_robots,
    human_task_topic,
    parse_robot_topic,
    robot_topic,
)
from tally.world.sitemap import MapError, NodeKind, Route, SiteMap, User
from tally.world.world import carried_by

SENDER = "einsatzleiter"
ON_NODE_TOLERANCE_M = 0.05
MAX_REJECTIONS = 3
CAPABILITY_NAMES = {TRANSPORT: "Transport", INSPECT: "Kontrolle"}


class PlanKonflikt(ValueError):
    """A checked plan does not fit the present situation (e.g. a crate is already being moved)."""


@dataclass
class Goal:
    id: str
    text: str
    tasks: tuple[str, ...]
    done: bool = False


@dataclass
class Plan:
    """A route for one robot with the actions to run on the way."""

    nodes: tuple[str, ...]
    edges: tuple[str, ...]
    actions: dict[int, list[Action]]  # index in ``nodes`` -> actions there
    claims: dict[str, int]  # bay -> index in ``nodes``
    first_stop: str
    distance_m: float  # to the first stop
    eta_s: float  # to the first stop
    drop_node: str | None = None


@dataclass
class RobotView:
    """What the dispatcher believes about one robot."""

    spec: RobotSpec
    state: State | None = None
    last_seen: float | None = None
    x: float | None = None
    y: float | None = None
    online: bool = False
    failed: bool = False
    failure_reason: str | None = None
    order_id: str | None = None  # our order the robot is working on
    order_kind: str | None = None  # "task" or "park"
    task_id: str | None = None
    awaiting: bool = False  # order sent, not yet confirmed by a state
    cancelling: bool = False  # cancelOrder sent, not yet confirmed
    route: tuple[str, ...] = ()
    claims: dict[str, int] = field(default_factory=dict)  # bay -> sequence id in the current order
    stuck_reported: bool = False
    order_header_id: int = 0
    instant_header_id: int = 0

    @property
    def serial(self) -> str:
        return self.spec.serial_number

    @property
    def name(self) -> str:
        return self.spec.name


class Dispatcher:
    def __init__(
        self,
        sim: Simulation,
        bus: MessageBus,
        site: SiteMap,
        fleet: Sequence[RobotSpec],
        inventory: Mapping[str, str],
        *,
        state_timeout_s: float = 12.0,
        tick_s: float = 1.0,
        handle_failures: bool = True,
        prefer_orphans: bool = True,
        human_tasks: bool = True,
        relocation: bool = True,
        prefer_relocated: bool = True,
        accept_timeout_s: float = 120.0,
        done_timeout_s: float = 900.0,
    ) -> None:
        self._sim = sim
        self._bus = bus
        self.site = site
        self.logbook = Logbook(sim)
        self.board = TaskBoard(sim)
        self.robots: dict[str, RobotView] = {spec.serial_number: RobotView(spec) for spec in fleet}
        self.humans: dict[str, dict[str, Any]] = {}
        self.inventory: dict[str, str] = dict(inventory)  # believed location of every item
        self.blocked: dict[str, str] = {}  # closed node -> robot that lies there
        self.claims: dict[str, str] = {}  # reserved bay -> robot
        self.goals: dict[str, Goal] = {}
        self.meldungen: list[LogEntry] = []
        self.freigaben: dict[str, Freigabe] = {}
        self.rueckfragen: list[LogEntry] = []
        self.state_timeout_s = state_timeout_s
        self.handle_failures = handle_failures
        self.prefer_orphans = prefer_orphans
        self.human_tasks = human_tasks  # False: a load on a dead robot is only reported (the MVP's behaviour)
        # False: a crate in a pick-up bay a dead robot blocks is only reported (the behaviour up to phase 8)
        self.relocation = relocation and human_tasks
        # False: a crate a person carried out of a blocked bay queues like any other (the rule of phase 9)
        self.prefer_relocated = prefer_relocated
        self.aufgaben_frueher: list[MenschAufgabe] = []  # finished tasks for people that a later one replaced
        self.accept_timeout_s = accept_timeout_s
        self.done_timeout_s = done_timeout_s
        self.aufgaben: dict[str, MenschAufgabe] = {}  # task id -> the guided task for a person
        self._human_header_ids: dict[str, int] = {}
        self._tick_s = tick_s
        self._order_counter = 0
        self._decide_pending = False

    # ------------------------------------------------------------------ wiring
    def start(self) -> None:
        self._bus.subscribe(all_robots(Topic.STATE), self._on_state)
        self._bus.subscribe(all_robots(Topic.CONNECTION), self._on_connection)
        self._bus.subscribe(all_robots(Topic.VISUALIZATION), self._on_visualization)
        self._bus.subscribe(all_humans(), self._on_human)
        self._bus.subscribe(all_human_responses(), self._on_human_response)
        self._sim.at(self._sim.now + self._tick_s, Priority.BRAIN, self._tick)

    def _view(self, topic: str) -> RobotView | None:
        parsed = parse_robot_topic(topic)
        return self.robots.get(parsed[1]) if parsed is not None else None

    def _request_decide(self) -> None:
        if not self._decide_pending:
            self._decide_pending = True
            self._sim.at(self._sim.now, Priority.BRAIN, self._decide)

    def _tick(self) -> None:
        if self.handle_failures:
            for view in self._views():
                if view.failed or view.last_seen is None:
                    continue
                if self._sim.now - view.last_seen > self.state_timeout_s:
                    self._fail(
                        view,
                        f"seit {self.state_timeout_s:.0f} s keine Zustandsmeldung von ihm kam",
                        "timeout",
                    )
        self._check_people_deadlines()
        self._request_decide()
        self._sim.at(self._sim.now + self._tick_s, Priority.BRAIN, self._tick)

    def _views(self) -> list[RobotView]:
        return [self.robots[serial] for serial in sorted(self.robots)]

    # ------------------------------------------------------------------ incoming messages
    def _on_state(self, topic: str, payload: Payload) -> None:
        view = self._view(topic)
        if view is None:
            return
        try:
            state = State.from_wire(payload)
        except ValidationError:
            return
        view.state = state
        view.last_seen = self._sim.now
        view.online = True
        if state.mobile_robot_position is not None:
            view.x, view.y = state.mobile_robot_position.x, state.mobile_robot_position.y
        if view.failed:
            return
        if view.awaiting:
            if state.order_id == view.order_id:
                view.awaiting = False
            else:
                rejection = next(
                    (
                        error
                        for error in state.errors
                        for reference in error.error_references
                        if reference.reference_key == "orderId" and reference.reference_value == view.order_id
                    ),
                    None,
                )
                if rejection is not None:
                    self._order_rejected(view, rejection.error_type)
        if view.order_id is not None and not view.awaiting and state.order_id == view.order_id:
            self._update_inventory(view, state)
            for bay, sequence_id in list(view.claims.items()):
                if state.last_node_sequence_id > sequence_id:
                    self._release(view, bay)
        fatal = state.fatal_error()
        if fatal is not None and self.handle_failures:
            self._fail(
                view,
                f"er einen schweren Fehler meldet ({fatal.error_description or fatal.error_type})",
                "fatal",
            )
        self._request_decide()

    def _on_connection(self, topic: str, payload: Payload) -> None:
        view = self._view(topic)
        if view is None:
            return
        try:
            connection = Connection.from_wire(payload)
        except ValidationError:
            return
        if connection.connection_state == ConnectionState.ONLINE:
            view.online = True
            return
        view.online = False
        if connection.connection_state == ConnectionState.CONNECTION_BROKEN and self.handle_failures:
            self._fail(view, "die Verbindung zu ihm abgebrochen ist", "connection")
            self._request_decide()

    def _on_visualization(self, topic: str, payload: Payload) -> None:
        view = self._view(topic)
        if view is None:
            return
        try:
            message = Visualization.from_wire(payload)
        except ValidationError:
            return
        if message.mobile_robot_position is not None:
            view.x, view.y = message.mobile_robot_position.x, message.mobile_robot_position.y

    def _on_human(self, _topic: str, payload: Payload) -> None:
        human_id = payload.get("humanId")
        if not isinstance(human_id, str):
            return
        self.humans[human_id] = payload
        loads = payload.get("loads")
        if isinstance(loads, list):  # a person on a task reports what they carry
            for item in loads:
                if isinstance(item, str) and item in self.inventory:
                    self.inventory[item] = carried_by(human_id)

    def _update_inventory(self, view: RobotView, state: State) -> None:
        if view.task_id is None:
            return
        task = self.board.get(view.task_id)
        if task.item is None:
            return
        for action in state.action_states:
            if action.action_status != ActionStatus.FINISHED:
                continue
            if action.action_type == "pick":
                self.inventory[task.item] = carried_by(view.serial)
            elif action.action_type == "drop" and task.drop_node is not None:
                self.inventory[task.item] = task.drop_node

    # ------------------------------------------------------------------ goals
    def weltwissen(self) -> Weltwissen:
        """What a planner may refer to: the zones for crates and where each crate is believed to lie."""
        zones = {
            zone: self.site.zone_info.get(zone, "Zone")
            for zone in sorted(self.site.zones)
            if any(self.site.node(node).kind is NodeKind.BAY for node in self.site.zones[zone])
        }
        zone_of = {node: zone for zone, nodes in self.site.zones.items() for node in nodes}
        crates = {
            item: zone_of.get(location, "")
            for item, location in sorted(self.inventory.items(), key=lambda pair: _natural_key(pair[0]))
        }
        return Weltwissen(zones, crates)

    def submit_plan(self, text: str, schritte: Sequence[Schritt], *, quelle: str, frist: str = "") -> Goal:
        """Accept a goal given as a sentence and already translated into checked steps.

        ``raeumen`` becomes one transport per crate plus a final check of the zone, ``bringen`` one
        transport, ``pruefen`` one check that waits for everything before it in the plan. Steps that need
        permission (see :mod:`tally.dispatch.erlaubnis`) create their tasks in the state "wartet auf
        Erlaubnis"; nothing is sent to a robot for them until a person agrees.

        Raises :class:`PlanKonflikt` (and changes nothing) if a ``bringen`` step names a crate that another
        open task already moves, that lies on a robot, or that is already where it should go. ``raeumen``
        simply leaves crates alone that another open task already moves.
        """
        if not schritte:
            raise ValueError("a plan needs at least one step")
        goal_id = f"Z{len(self.goals) + 1}"
        planned: list[tuple[Schritt, list[Task]]] = []
        next_number = len(self.board) + 1
        earlier: list[str] = []
        busy = {
            task.item: task.id
            for task in self.board
            if task.kind is TaskKind.TRANSPORT and task.item is not None and not task.terminal
        }
        zone_of = {node: zone for zone, nodes in self.site.zones.items() for node in nodes}
        left_alone: list[str] = []
        for schritt in schritte:
            tasks: list[Task] = []
            if schritt.aktion == "raeumen":
                assert schritt.von is not None
                assert schritt.nach is not None
                bays = self.site.zone_nodes(schritt.von)
                in_zone = sorted(
                    (item for item, location in self.inventory.items() if location in bays), key=_natural_key
                )
                left_alone.extend(item for item in in_zone if item in busy)
                items = [item for item in in_zone if item not in busy]
                for item in items:
                    tasks.append(self._transport_task(f"T{next_number}", goal_id, item, schritt.nach))
                    next_number += 1
                tasks.append(
                    Task(
                        id=f"T{next_number}",
                        kind=TaskKind.INSPECT,
                        title=f"Kontrolle: ist {schritt.von} leer?",
                        capability=INSPECT,
                        goal=goal_id,
                        zone=schritt.von,
                        depends_on=tuple(task.id for task in tasks),
                    )
                )
                next_number += 1
            elif schritt.aktion == "bringen":
                assert schritt.kiste is not None
                assert schritt.nach is not None
                if schritt.kiste in busy:
                    raise PlanKonflikt(
                        f"{schritt.kiste} bereits von Aufgabe {busy[schritt.kiste]} bewegt wird"
                    )
                where = zone_of.get(self.inventory.get(schritt.kiste, ""))
                if where is None:
                    raise PlanKonflikt(f"{schritt.kiste} gerade auf einem Roboter liegt")
                if where == schritt.nach:
                    raise PlanKonflikt(f"{schritt.kiste} schon in {schritt.nach} liegt")
                busy[schritt.kiste] = f"T{next_number}"
                tasks.append(self._transport_task(f"T{next_number}", goal_id, schritt.kiste, schritt.nach))
                next_number += 1
            else:
                assert schritt.zone is not None
                tasks.append(
                    Task(
                        id=f"T{next_number}",
                        kind=TaskKind.INSPECT,
                        title=f"Kontrolle: was liegt in {schritt.zone}?",
                        capability=INSPECT,
                        goal=goal_id,
                        zone=schritt.zone,
                        depends_on=tuple(earlier),
                    )
                )
                next_number += 1
            earlier.extend(task.id for task in tasks)
            planned.append((schritt, tasks))
        transports = sum(1 for _, tasks in planned for task in tasks if task.kind is TaskKind.TRANSPORT)
        checks = sum(1 for _, tasks in planned for task in tasks if task.kind is TaskKind.INSPECT)
        understood = "; ".join(schritt.text() for schritt, _ in planned)
        parts = []
        if transports:
            parts.append(f"{transports} Transportaufgabe{'n' if transports != 1 else ''}")
        if checks:
            parts.append(f"{checks} Kontrolle{'n' if checks != 1 else ''}")
        summary = ", ".join(parts)
        note = f"; die Frist „{frist}“ ist notiert, wird aber nicht eingeplant" if frist else ""
        if left_alone:
            names = ", ".join(left_alone)
            note += f"; {names} {'wird' if len(left_alone) == 1 else 'werden'} schon von einer anderen Aufgabe bewegt"
        entry = self.logbook.add(
            EntryKind.ZIEL,
            f"Ziel {goal_id} angenommen: „{text.strip()}“, verstanden als: {understood} ({summary}){note}",
            grund=f"{quelle} den Satz so übersetzt hat und die Prüfung alle genannten Orte und Kisten kennt",
            data={
                "goal": goal_id,
                "text": text,
                "quelle": quelle,
                "frist": frist,
                "schritte": [schritt.kurz() for schritt, _ in planned],
            },
        )
        task_ids: list[str] = []
        for schritt, tasks in planned:
            reason = risiko(schritt)
            guarded = [
                task for task in tasks if reason is not None and not _is_follow_up_check(schritt, task)
            ]
            if guarded:
                assert reason is not None
                freigabe_id = f"E{len(self.freigaben) + 1}"
                for task in guarded:
                    task.status = TaskStatus.WARTET
                    task.freigabe = freigabe_id
            for task in tasks:
                self.board.add(task, entry.seq)
                task_ids.append(task.id)
            if guarded:
                assert reason is not None
                names = ", ".join(task.id for task in guarded)
                request = self.logbook.add(
                    EntryKind.ANFRAGE,
                    f"Erlaubnis {freigabe_id} angefragt für: {schritt.text()} ({names}); bis dahin wird dafür nichts gefahren",
                    grund=reason,
                    data={"freigabe": freigabe_id, "tasks": [task.id for task in guarded], "goal": goal_id},
                )
                self.freigaben[freigabe_id] = Freigabe(
                    id=freigabe_id,
                    goal=goal_id,
                    text=schritt.text(),
                    grund=reason,
                    tasks=tuple(task.id for task in guarded),
                    angefragt_t=self._sim.now,
                    history=[request.seq],
                )
        goal = Goal(goal_id, text.strip(), tuple(task_ids))
        self.goals[goal_id] = goal
        self._request_decide()
        return goal

    def _transport_task(self, task_id: str, goal_id: str, item: str, dest_zone: str) -> Task:
        source = self.inventory[item]
        return Task(
            id=task_id,
            kind=TaskKind.TRANSPORT,
            title=f"{item} von {source} nach {dest_zone}",
            capability=TRANSPORT,
            goal=goal_id,
            item=item,
            source=source,
            dest_zone=dest_zone,
        )

    def reject_goal(self, text: str, grund: str, rueckfrage: str) -> LogEntry:
        """A goal that could not be translated into an acceptable plan: nothing happens, the person is asked."""
        entry = self.logbook.add(
            EntryKind.RUECKFRAGE,
            f"Ziel nicht angenommen: „{text.strip()}“; es wird nichts ausgeführt",
            grund=grund,
            data={"text": text, "rueckfrage": rueckfrage},
        )
        self.rueckfragen.append(entry)
        return entry

    def erlaube(self, freigabe_id: str, wer: str) -> Freigabe:
        """A person grants permission: the waiting tasks become open."""
        return self._answer(freigabe_id, wer, granted=True)

    def verweigere(self, freigabe_id: str, wer: str) -> Freigabe:
        """A person refuses: the waiting tasks are dropped for good."""
        return self._answer(freigabe_id, wer, granted=False)

    def _answer(self, freigabe_id: str, wer: str, *, granted: bool) -> Freigabe:
        freigabe = self.freigaben.get(freigabe_id)
        if freigabe is None:
            raise KeyError(f"unbekannte Erlaubnis-Anfrage {freigabe_id!r}")
        if freigabe.status != "offen":
            raise ValueError(f"Erlaubnis {freigabe_id} ist bereits {freigabe.status}")
        names = ", ".join(freigabe.tasks)
        if granted:
            text = f"Erlaubnis {freigabe_id} erteilt von {wer}: {freigabe.text}; {names} ist freigegeben"
        else:
            text = f"Erlaubnis {freigabe_id} verweigert von {wer}: {freigabe.text}; {names} wird nicht ausgeführt"
        entry = self.logbook.add(
            EntryKind.ERLAUBNIS,
            text,
            data={"freigabe": freigabe_id, "tasks": list(freigabe.tasks), "erteilt": granted, "von": wer},
        )
        freigabe.status = "erteilt" if granted else "verweigert"
        freigabe.von = wer
        freigabe.beantwortet_t = self._sim.now
        freigabe.history.append(entry.seq)
        for task_id in freigabe.tasks:
            task = self.board.get(task_id)
            if task.status is TaskStatus.WARTET:
                self.board.change(task, TaskStatus.OFFEN if granted else TaskStatus.ABGELEHNT, entry.seq)
                if not granted:
                    task.note = f"von {wer} nicht erlaubt"
        self._request_decide()
        return freigabe

    def clear_zone(self, zone: str, dest_zone: str, *, inspect: bool = True, text: str | None = None) -> Goal:
        """Goal: bring every item that lies in ``zone`` to ``dest_zone``, then (optionally) check the zone."""
        bays = self.site.zone_nodes(zone)
        self.site.zone_nodes(dest_zone)
        items = sorted(
            (item for item, location in self.inventory.items() if location in bays), key=_natural_key
        )
        goal_id = f"Z{len(self.goals) + 1}"
        title = text or f"{zone} räumen, alles nach {dest_zone}"
        parts = [f"{len(items)} Transportaufgabe{'n' if len(items) != 1 else ''}"]
        if inspect:
            parts.append("1 Kontrolle")
        entry = self.logbook.add(
            EntryKind.ZIEL,
            f"Ziel {goal_id} angenommen: {title} ({', '.join(parts)})",
            grund=f"laut Bestand {len(items)} Kiste{'n' if len(items) != 1 else ''} in {zone} "
            f"{'liegen' if len(items) != 1 else 'liegt'}",
            data={"goal": goal_id, "zone": zone, "destZone": dest_zone, "items": items},
        )
        task_ids: list[str] = []
        for item in items:
            source = self.inventory[item]
            task = Task(
                id=self.board.next_id(),
                kind=TaskKind.TRANSPORT,
                title=f"{item} von {source} nach {dest_zone}",
                capability=TRANSPORT,
                goal=goal_id,
                item=item,
                source=source,
                dest_zone=dest_zone,
            )
            self.board.add(task, entry.seq)
            task_ids.append(task.id)
        if inspect:
            task = Task(
                id=self.board.next_id(),
                kind=TaskKind.INSPECT,
                title=f"Kontrolle: ist {zone} leer?",
                capability=INSPECT,
                goal=goal_id,
                zone=zone,
                depends_on=tuple(task_ids),
            )
            self.board.add(task, entry.seq)
            task_ids.append(task.id)
        goal = Goal(goal_id, title, tuple(task_ids))
        self.goals[goal_id] = goal
        self._request_decide()
        return goal

    # ------------------------------------------------------------------ the decision round
    def _decide(self) -> None:
        self._decide_pending = False
        self._check_completions()
        if self.handle_failures:
            self._reroute()
        self._allocate()
        self._ask_people()
        self._park()
        self._check_goals()

    def _is_free(self, view: RobotView) -> bool:
        return (
            view.state is not None
            and not view.failed
            and not view.awaiting
            and not view.cancelling
            and view.order_id is None
        )

    def _route(self, start: str, goal: str) -> Route | None:
        return self.site.route(start, goal, User.ROBOT, blocked=self.blocked.keys())

    # ---------------------------------------------- completions
    def _check_completions(self) -> None:
        for view in self._views():
            state = view.state
            if view.failed or state is None or view.order_id is None or view.awaiting:
                continue
            if state.order_id != view.order_id or not state.order_finished:
                continue
            reached_end = bool(view.route) and state.last_node_id == view.route[-1]
            all_done = all(a.action_status == ActionStatus.FINISHED for a in state.action_states)
            if view.cancelling and not (reached_end and all_done):
                view.cancelling = False
                self._after_cancel(view)
                continue
            view.cancelling = False
            self._complete(view, state)

    def _complete(self, view: RobotView, state: State) -> None:
        task = self.board.get(view.task_id) if view.task_id is not None else None
        self._clear_order(view)
        if task is None:
            return
        failed = next((a for a in state.action_states if a.action_status == ActionStatus.FAILED), None)
        if failed is not None:
            self._block(
                task,
                f"{view.name} die Aktion '{failed.action_type}' nicht ausführen konnte "
                f"({failed.action_result or 'ohne Angabe'})",
                Ursache.AKTION_FEHLGESCHLAGEN,
            )
            return
        if task.kind is TaskKind.TRANSPORT:
            task.note = f"{task.item} liegt in {task.drop_node}"
            text = f"{task.id} erledigt: {view.name} hat {task.item} in {task.drop_node} abgestellt"
        else:
            result = (
                next((a.action_result for a in state.action_states if a.action_type == "inspect"), None) or ""
            )
            left = [item for item in result.removeprefix("items=").split(",") if item]
            if left:
                task.note = f"nicht leer: {', '.join(left)}"
                text = (
                    f"{task.id} erledigt: {view.name} meldet, {task.zone} ist nicht leer ({', '.join(left)})"
                )
            else:
                task.note = "leer"
                text = f"{task.id} erledigt: {view.name} meldet, {task.zone} ist leer"
        entry = self.logbook.add(EntryKind.ERLEDIGT, text, robot=view.serial, task=task.id)
        self.board.change(task, TaskStatus.ERLEDIGT, entry.seq, robot=view.serial)

    def _clear_order(self, view: RobotView, *, keep_task: bool = False) -> None:
        view.order_id = None
        view.order_kind = None
        view.route = ()
        view.awaiting = False
        if not keep_task:
            view.task_id = None

    def _order_rejected(self, view: RobotView, error_type: str) -> None:
        task = self.board.get(view.task_id) if view.task_id is not None else None
        self._release_all(view)
        self._clear_order(view)
        if task is None:
            self.logbook.add(
                EntryKind.BEOBACHTUNG,
                f"{view.name} hat einen Auftrag abgelehnt ({error_type})",
                robot=view.serial,
            )
            return
        task.rejections += 1
        if task.rejections >= MAX_REJECTIONS:
            self._block(
                task,
                f"Roboter den Auftrag {task.rejections}-mal abgelehnt haben (zuletzt {error_type})",
                Ursache.AUFTRAG_ABGELEHNT,
            )
            return
        entry = self.logbook.add(
            EntryKind.BEOBACHTUNG,
            f"{view.name} hat den Auftrag für {task.id} abgelehnt ({error_type}); {task.id} ist wieder offen",
            robot=view.serial,
            task=task.id,
        )
        self.board.change(task, TaskStatus.OFFEN, entry.seq)

    # ---------------------------------------------- breakdowns
    def _fail(self, view: RobotView, grund: str, detected_by: str) -> None:
        if view.failed:
            return
        view.failed = True
        view.failure_reason = grund
        state = view.state
        node = state.last_node_id if state is not None else view.spec.home
        entry = self.logbook.add(
            EntryKind.AUSFALL,
            f"{view.name} gilt als ausgefallen",
            grund=grund,
            robot=view.serial,
            task=view.task_id,
            data={"node": node, "erkanntDurch": detected_by},
        )
        closed = [node]
        if state is not None and state.node_states:
            x0, y0 = self.site.position(node)
            off_node = (
                view.x is not None
                and view.y is not None
                and math.hypot(view.x - x0, view.y - y0) > ON_NODE_TOLERANCE_M
            )
            if state.driving or off_node:
                closed.append(state.node_states[0].node_id)
        for closed_node in closed:
            if closed_node in self.blocked:
                continue
            self.blocked[closed_node] = view.serial
            where = (
                "dort liegen geblieben ist"
                if closed_node == node
                else f"auf dem Weg von {node} dorthin liegen geblieben ist"
            )
            self.logbook.add(
                EntryKind.SPERRUNG,
                f"Knoten {closed_node} ist für den Verkehr gesperrt",
                grund=f"{view.name} {where}",
                robot=view.serial,
                data={"node": closed_node},
            )
        self._release_all(view)
        task = self.board.get(view.task_id) if view.task_id is not None else None
        self._clear_order(view)
        view.cancelling = False
        if task is None or task.terminal:
            return
        loaded = task.item is not None and self.inventory.get(task.item) == carried_by(view.serial)
        if loaded:
            if self.human_tasks and self._start_recovery(task, view, node, entry):
                return
            self._block(
                task,
                f"{task.item} auf dem ausgefallenen {view.name} bei {node} liegt und geborgen werden muss",
                Ursache.LADUNG_AUF_AUSGEFALLENEM_ROBOTER,
            )
            return
        task.earlier_robots.append(view.serial)
        task.drop_node = None
        self.board.change(task, TaskStatus.OFFEN, entry.seq)

    def _block(self, task: Task, grund: str, ursache: Ursache, *, wer: str = "Mensch") -> None:
        """The task cannot be done any more by whoever had it: report it (``wer`` is who is asked)."""
        entry = self.logbook.add(
            EntryKind.MELDUNG,
            f"{wer} gefragt: {task.id} ({task.title}) kann nicht ausgeführt werden",
            grund=grund,
            task=task.id,
            data={"ursache": ursache.value},
        )
        task.note = grund
        self.board.change(task, TaskStatus.BLOCKIERT, entry.seq)
        self.meldungen.append(entry)

    # ---------------------------------------------- guided tasks for people
    def _start_recovery(self, task: Task, view: RobotView, node: str, entry: LogEntry) -> bool:
        """The crate of ``task`` lies on the dead robot ``view``: turn the task into one for a person.

        ``False`` (nothing changed) if no person is known, the robot's position is unknown, or no bay of
        the destination zone can be reached on foot; the caller then falls back to a plain report.
        """
        if not self.humans or view.x is None or view.y is None:
            return False
        if task.item is None or task.dest_zone is None:
            return False
        try:
            zugang = self.site.nearest(view.x, view.y, NodeKind.WALK)
        except MapError:
            return False
        drops = [
            (route.length, bay)
            for bay in self.site.zone_nodes(task.dest_zone)
            if bay not in self.blocked and (route := self.site.route(zugang, bay, User.HUMAN)) is not None
        ]
        if not drops:
            return False
        ziel = min(drops)[1]
        self.aufgaben[task.id] = MenschAufgabe(
            task=task.id,
            ursache=Ursache.LADUNG_AUF_AUSGEFALLENEM_ROBOTER.value,
            kiste=task.item,
            roboter=view.serial,
            ort=node,
            x=view.x,
            y=view.y,
            zugang=zugang,
            ziel=ziel,
            ziel_zone=task.dest_zone,
            angelegt_t=self._sim.now,
        )
        task.earlier_robots.append(view.serial)
        task.drop_node = ziel
        task.note = (
            f"{task.item} liegt auf dem ausgefallenen {view.name} bei {node}; ein Mensch muss sie holen"
        )
        self.board.change(task, TaskStatus.MENSCH_GEFRAGT, entry.seq)
        return True

    def _human_name(self, human_id: str) -> str:
        name = self.humans.get(human_id, {}).get("name")
        return name if isinstance(name, str) and name else human_id

    def _walk_distance(self, human_id: str, aufgabe: MenschAufgabe) -> float | None:
        """Metres on foot from where ``human_id`` was last reported to the robot of ``aufgabe``: the rest
        of the stretch of footpath the person is on, the footpath to the point nearest the robot, and the
        last bit across. ``None`` if the position is unknown or there is no footpath.

        A walking person first reaches the next point of their way. Which point that is follows from the
        reported destination (people take the shortest footpath); without one, from the stretch the
        reported position lies on.
        """
        payload = self.humans.get(human_id, {})
        node = payload.get("lastNodeId")
        if not isinstance(node, str) or node not in self.site.nodes:
            return None
        start, rest = node, 0.0
        position = payload.get("position")
        if payload.get("moving") is True and isinstance(position, dict):
            try:
                px, py = float(position["x"]), float(position["y"])
            except (KeyError, TypeError, ValueError):
                return None
            following: str | None = None
            target = payload.get("targetNodeId")
            if isinstance(target, str) and target in self.site.nodes:
                way = self.site.route(node, target, User.HUMAN)
                if way is not None and len(way.nodes) > 1:
                    following = way.nodes[1]
            if following is None:
                ax, ay = self.site.position(node)
                ahead = [
                    (
                        math.hypot(px - ax, py - ay)
                        + math.hypot(px - bx, py - by)
                        - math.hypot(bx - ax, by - ay),
                        candidate,
                    )
                    for candidate in self.site.exits(node, User.HUMAN)
                    for bx, by in [self.site.position(candidate)]
                ]
                following = min(ahead)[1] if ahead else None
            if following is not None:
                fx, fy = self.site.position(following)
                start, rest = following, math.hypot(px - fx, py - fy)
        route = self.site.route(start, aufgabe.zugang, User.HUMAN)
        if route is None:
            return None
        zx, zy = self.site.position(aufgabe.zugang)
        return rest + route.length + math.hypot(aufgabe.x - zx, aufgabe.y - zy)

    def _place_words(self, aufgabe: MenschAufgabe) -> str:
        """Where the robot lies, in words a person on site understands."""
        if self.site.node(aufgabe.ort).kind in (NodeKind.BAY, NodeKind.PARK):
            x0, y0 = self.site.position(aufgabe.ort)
            if math.hypot(aufgabe.x - x0, aufgabe.y - y0) <= ON_NODE_TOLERANCE_M:
                return f"zu {aufgabe.ort}"
        return f"zum Fahrweg bei {self.site.nearest(aufgabe.x, aufgabe.y, NodeKind.BAY, NodeKind.PARK)}"

    def _ask_people(self) -> None:
        """Offer every task that looks for a person to the nearest free one; give up if nobody is left."""
        for aufgabe in list(self.aufgaben.values()):
            if aufgabe.status is not AufgabeStatus.SUCHT:
                continue
            task = self.board.get(aufgabe.task)
            asked = {angebot.mensch for angebot in aufgabe.angebote}
            busy = {
                other.mensch
                for other in self.aufgaben.values()
                if other.mensch is not None
                and other.status in (AufgabeStatus.GEFRAGT, AufgabeStatus.ARBEITET)
            }
            free: list[tuple[float, str]] = []
            later = False
            for human_id in sorted(self.humans):
                if human_id in asked:
                    continue
                distance = self._walk_distance(human_id, aufgabe)
                if distance is None:
                    continue
                if human_id in busy:
                    later = True  # works on another task: will be asked when free
                else:
                    free.append((distance, human_id))
            if free:
                free.sort()
                self._offer(aufgabe, task, free)
            elif not later:
                self._give_up(aufgabe, task)

    def _offer(self, aufgabe: MenschAufgabe, task: Task, free: list[tuple[float, str]]) -> None:
        distance, human_id = free[0]
        name = self._human_name(human_id)
        robot = self.robots[aufgabe.roboter].name
        if aufgabe.art == UMLAGERN:
            anleitung = (
                f"{name}: Geh zu {aufgabe.ort}, nimm {aufgabe.kiste} aus dem Stellplatz, "
                f"bring sie nach {aufgabe.ziel} ({aufgabe.ziel_zone})."
            )
            grund = (
                f"der Abholort {aufgabe.ort} durch den ausgefallenen {robot} gesperrt ist, kein Roboter "
                f"{aufgabe.kiste} dort holen kann"
            )
        else:
            anleitung = (
                f"{name}: Geh {self._place_words(aufgabe)}, nimm {aufgabe.kiste} von {robot}, "
                f"bring sie nach {aufgabe.ziel} ({aufgabe.ziel_zone})."
            )
            grund = f"{aufgabe.kiste} auf dem ausgefallenen {robot} liegt, kein Roboter sie ihm abnehmen kann"
        if aufgabe.angebote:
            last = aufgabe.angebote[-1]
            grund += f", {self._human_name(last.mensch)} {_declined_words(last, self.accept_timeout_s)}"
        if len(free) > 1:
            second_distance, second = free[1]
            grund += (
                f" und {name} der nächste freie Mensch ist ({distance:.0f} m Fußweg; "
                f"{self._human_name(second)} wäre {second_distance:.0f} m entfernt)"
            )
        elif aufgabe.angebote:
            grund += f" und {name} der einzige freie Mensch ist, der noch nicht gefragt wurde ({distance:.0f} m Fußweg)"
        else:
            grund += f" und {name} der einzige freie Mensch ist ({distance:.0f} m Fußweg)"
        versuch = len(aufgabe.angebote) + 1
        entry = self.logbook.add(
            EntryKind.MENSCH_AUFGABE,
            f"{task.id} ({task.title}) geht an {name}: „{anleitung}“",
            grund=grund,
            task=task.id,
            data={
                "mensch": human_id,
                "anleitung": anleitung,
                "versuch": versuch,
                "ursache": aufgabe.ursache,
                "roboter": aufgabe.roboter,
                "zugang": aufgabe.zugang,
                "ziel": aufgabe.ziel,
                "chosen": human_id,
                "candidates": [
                    {
                        "mensch": candidate,
                        "node": self.humans[candidate].get("lastNodeId"),
                        "distanceM": round(candidate_distance, 3),
                    }
                    for candidate_distance, candidate in free
                ],
            },
        )
        aufgabe.status = AufgabeStatus.GEFRAGT
        aufgabe.mensch = human_id
        aufgabe.anleitung = anleitung
        aufgabe.angebote.append(Angebot(human_id, self._sim.now, distance, entry.seq))
        task.anleitung = anleitung
        self.board.change(task, TaskStatus.MENSCH_GEFRAGT, entry.seq, mensch=human_id)
        self._tell_human(
            human_id,
            entry,
            {
                "taskId": task.id,
                "art": "angebot",
                # only for relocations: a recovery keeps the message it has had since phase 7
                **({"aufgabenArt": aufgabe.art} if aufgabe.art == UMLAGERN else {}),
                "versuch": versuch,
                "anleitung": anleitung,
                "kiste": aufgabe.kiste,
                "roboter": aufgabe.roboter,
                "roboterName": robot,
                "ort": aufgabe.ort,
                "x": aufgabe.x,
                "y": aufgabe.y,
                "ziel": aufgabe.ziel,
                "zielZone": aufgabe.ziel_zone,
            },
        )

    def _tell_human(self, human_id: str, entry: LogEntry, fields: Mapping[str, Any]) -> None:
        """Send a task message to a person's device; like an order it names the logbook entry behind it."""
        header_id = self._human_header_ids.get(human_id, 0)
        self._human_header_ids[human_id] = header_id + 1
        payload = {
            "headerId": header_id,
            "timestamp": timebase.timestamp(self._sim.now),
            "humanId": human_id,
            **fields,
            "beschreibung": entry.reference,
        }
        self._bus.publish(human_task_topic(human_id), payload, sender=SENDER)

    def _withdraw(self, aufgabe: MenschAufgabe, task: Task, text: str, grund: str) -> LogEntry:
        """Take the task back from the person who was asked or is working on it, and tell them."""
        human_id = aufgabe.mensch
        assert human_id is not None
        entry = self.logbook.add(
            EntryKind.RUECKZUG, text, grund=grund, task=task.id, data={"mensch": human_id}
        )
        self._tell_human(human_id, entry, {"taskId": task.id, "art": "zurueckgezogen"})
        return entry

    def _give_up(self, aufgabe: MenschAufgabe, task: Task) -> None:
        """Nobody is left to ask: report the task to the control room."""
        robot = self.robots[aufgabe.roboter].name
        answers = "; ".join(
            f"{self._human_name(angebot.mensch)}: {angebot.ergebnis}" for angebot in aufgabe.angebote
        )
        aufgabe.status = AufgabeStatus.AUFGEGEBEN
        aufgabe.mensch = None
        if aufgabe.art == UMLAGERN:
            self._block(
                task,
                f"der Abholort {aufgabe.ort} durch den ausgefallenen {robot} gesperrt ist und kein Mensch "
                f"{aufgabe.kiste} umlagert ({answers or 'niemand erreichbar'})",
                Ursache.ABHOLORT_GESPERRT,
                wer="Leitstand",
            )
            return
        self._block(
            task,
            f"{aufgabe.kiste} weiter auf dem ausgefallenen {robot} bei {aufgabe.ort} liegt und kein Mensch "
            f"sie holt ({answers or 'niemand erreichbar'})",
            Ursache.KEIN_MENSCH_UEBERNIMMT,
            wer="Leitstand",
        )

    def _check_people_deadlines(self) -> None:
        now = self._sim.now
        for aufgabe in list(self.aufgaben.values()):
            task = self.board.get(aufgabe.task)
            if aufgabe.status is AufgabeStatus.GEFRAGT:
                offer = aufgabe.angebote[-1]
                if now - offer.t <= self.accept_timeout_s:
                    continue
                name = self._human_name(offer.mensch)
                entry = self._withdraw(
                    aufgabe,
                    task,
                    f"Angebot für {task.id} an {name} zurückgezogen",
                    f"{name} binnen {self.accept_timeout_s:.0f} s nicht geantwortet hat",
                )
                offer.ergebnis, offer.ergebnis_t = "nicht reagiert", now
                self._look_again(aufgabe, task, entry)
            elif aufgabe.status is AufgabeStatus.ARBEITET:
                assert aufgabe.angenommen_t is not None
                assert aufgabe.mensch is not None
                if now - aufgabe.angenommen_t <= self.done_timeout_s:
                    continue
                name = self._human_name(aufgabe.mensch)
                self._withdraw(
                    aufgabe,
                    task,
                    f"{task.id} wird {name} entzogen",
                    f"{name} angenommen, aber binnen {self.done_timeout_s:.0f} s nicht „erledigt“ gemeldet hat",
                )
                robot = self.robots[aufgabe.roboter].name
                aufgabe.status = AufgabeStatus.AUFGEGEBEN
                aufgabe.mensch = None
                if aufgabe.art == UMLAGERN:
                    self._block(
                        task,
                        f"der Abholort {aufgabe.ort} durch den ausgefallenen {robot} gesperrt ist und {name} "
                        f"das Umlagern von {aufgabe.kiste} angenommen, aber nicht abgeschlossen hat; "
                        f"bitte nachsehen",
                        Ursache.ABHOLORT_GESPERRT,
                        wer="Leitstand",
                    )
                    continue
                self._block(
                    task,
                    f"{name} die Bergung von {aufgabe.kiste} (auf {robot} bei {aufgabe.ort}) angenommen, aber "
                    f"nicht abgeschlossen hat; bitte nachsehen",
                    Ursache.BERGUNG_UEBERFAELLIG,
                    wer="Leitstand",
                )

    def _look_again(self, aufgabe: MenschAufgabe, task: Task, entry: LogEntry) -> None:
        """The person asked is out: the task looks for the next one (in the next decision round)."""
        aufgabe.status = AufgabeStatus.SUCHT
        aufgabe.mensch = None
        aufgabe.angenommen_t = None
        self.board.change(task, TaskStatus.MENSCH_GEFRAGT, entry.seq)
        self._request_decide()

    def _on_human_response(self, _topic: str, payload: Payload) -> None:
        human_id, task_id, antwort = payload.get("humanId"), payload.get("taskId"), payload.get("antwort")
        if not isinstance(human_id, str) or not isinstance(task_id, str):
            return
        aufgabe = self.aufgaben.get(task_id)
        if aufgabe is None or aufgabe.mensch != human_id:
            return  # an answer to an offer that was withdrawn or never made
        task = self.board.get(task_id)
        name = self._human_name(human_id)
        now = self._sim.now
        if antwort == "angenommen" and aufgabe.status is AufgabeStatus.GEFRAGT:
            entry = self.logbook.add(
                EntryKind.ANTWORT,
                f"{name} hat {task.id} angenommen",
                task=task.id,
                data={"mensch": human_id, "antwort": "angenommen"},
            )
            offer = aufgabe.angebote[-1]
            offer.ergebnis, offer.ergebnis_t = "angenommen", now
            aufgabe.status = AufgabeStatus.ARBEITET
            aufgabe.angenommen_t = now
            self.board.change(task, TaskStatus.MENSCH_ARBEITET, entry.seq, mensch=human_id)
        elif antwort == "geht_nicht" and aufgabe.status in (AufgabeStatus.GEFRAGT, AufgabeStatus.ARBEITET):
            grund = payload.get("grund")
            grund = grund.strip() if isinstance(grund, str) else ""
            entry = self.logbook.add(
                EntryKind.ANTWORT,
                f"{name} meldet zu {task.id}: geht nicht" + (f" ({grund})" if grund else ""),
                task=task.id,
                data={"mensch": human_id, "antwort": "geht_nicht", "grund": grund},
            )
            offer = aufgabe.angebote[-1]
            offer.ergebnis, offer.ergebnis_t, offer.grund = "geht nicht", now, grund
            self._look_again(aufgabe, task, entry)
        elif antwort == "erledigt" and aufgabe.status is AufgabeStatus.ARBEITET:
            where = payload.get("abgestelltIn")
            if not isinstance(where, str) or where not in self.site.nodes:
                where = aufgabe.ziel
            if aufgabe.art == UMLAGERN:
                self._relocated(aufgabe, task, human_id, where)
                self._request_decide()
                return
            text = f"{task.id} erledigt: {name} hat {aufgabe.kiste} in {where} abgestellt"
            if where != aufgabe.ziel:
                text += f" (genannt war {aufgabe.ziel})"
            entry = self.logbook.add(
                EntryKind.ERLEDIGT, text, task=task.id, data={"mensch": human_id, "abgestelltIn": where}
            )
            self.inventory[aufgabe.kiste] = where
            task.drop_node = where
            task.note = f"{aufgabe.kiste} liegt in {where}"
            aufgabe.status = AufgabeStatus.ERLEDIGT
            aufgabe.erledigt_t = now
            aufgabe.abgestellt_in = where
            self.board.change(task, TaskStatus.ERLEDIGT, entry.seq, mensch=human_id)
        else:
            return
        self._request_decide()

    def _start_relocation(self, task: Task) -> bool:
        """The crate of ``task`` stands in a pick-up bay a dead robot blocks: have a person carry it into the
        nearest usable bay of the same zone, from where a robot can fetch it.

        ``False`` (nothing changed) if no person is known or the zone has no other usable bay; the caller
        then reports the task as before. The task stays open until a person is asked.
        """
        source = task.source
        if not self.humans or task.item is None or source is None or source not in self.blocked:
            return False
        zone = next((name for name, nodes in self.site.zones.items() if source in nodes), None)
        if zone is None:
            return False
        x, y = self.site.position(source)
        try:
            zugang = self.site.nearest(x, y, NodeKind.WALK)
        except MapError:
            return False
        targets = [
            (route.length, bay)
            for bay in self.site.zone_nodes(zone)
            if bay != source
            and bay not in self.blocked
            and self.site.node(bay).kind is NodeKind.BAY
            and self._has_exit(bay)
            and (route := self.site.route(zugang, bay, User.HUMAN)) is not None
        ]
        if not targets:
            return False
        earlier = self.aufgaben.get(task.id)
        if earlier is not None:
            self.aufgaben_frueher.append(earlier)
        self.aufgaben[task.id] = MenschAufgabe(
            task=task.id,
            ursache=Ursache.ABHOLORT_GESPERRT.value,
            kiste=task.item,
            roboter=self.blocked[source],
            ort=source,
            x=x,
            y=y,
            zugang=zugang,
            ziel=min(targets)[1],
            ziel_zone=zone,
            angelegt_t=self._sim.now,
            art=UMLAGERN,
        )
        return True

    def _relocated(self, aufgabe: MenschAufgabe, task: Task, human_id: str, where: str) -> None:
        """A person has carried the crate out of the blocked bay: the task is open for a robot again."""
        name = self._human_name(human_id)
        text = f"{name} hat {aufgabe.kiste} von {aufgabe.ort} nach {where} umgelagert"
        if where != aufgabe.ziel:
            text += f" (genannt war {aufgabe.ziel})"
        entry = self.logbook.add(
            EntryKind.ANTWORT,
            f"{text}; {task.id} ist wieder offen für einen Roboter",
            task=task.id,
            data={"mensch": human_id, "antwort": "erledigt", "abgestelltIn": where, "von": aufgabe.ort},
        )
        self.inventory[aufgabe.kiste] = where
        task.source = where
        task.title = f"{aufgabe.kiste} von {where} nach {task.dest_zone}"
        task.note = f"{name} hat {aufgabe.kiste} von {aufgabe.ort} nach {where} umgelagert"
        task.drop_node = None
        aufgabe.status = AufgabeStatus.ERLEDIGT
        aufgabe.erledigt_t = self._sim.now
        aufgabe.abgestellt_in = where
        self.board.change(task, TaskStatus.OFFEN, entry.seq)

    def _was_relocated(self, task: Task) -> bool:
        """A person has carried this task's crate out of a blocked pick-up bay."""
        aufgabe = self.aufgaben.get(task.id)
        return aufgabe is not None and aufgabe.art == UMLAGERN and aufgabe.status is AufgabeStatus.ERLEDIGT

    def _waits_for_a_person(self, task: Task) -> bool:
        aufgabe = self.aufgaben.get(task.id)
        return aufgabe is not None and aufgabe.offen

    # ---------------------------------------------- rerouting
    def _reroute(self) -> None:
        if not self.blocked:
            return
        for view in self._views():
            state = view.state
            if view.failed or state is None or view.order_id is None or view.awaiting or view.cancelling:
                continue
            if state.order_id != view.order_id:
                continue
            hit = next((n.node_id for n in state.node_states if n.node_id in self.blocked), None)
            if hit is None:
                continue
            dead = self.robots[self.blocked[hit]].name
            entry = self.logbook.add(
                EntryKind.UMLEITUNG,
                f"{view.name} hält am nächsten Knoten an",
                grund=f"sein Weg über {hit} führt und {hit} durch den ausgefallenen {dead} gesperrt ist",
                robot=view.serial,
                task=view.task_id,
                data={"node": hit},
            )
            message = InstantActions(
                header_id=view.instant_header_id,
                timestamp=timebase.timestamp(self._sim.now),
                manufacturer=view.spec.manufacturer,
                serial_number=view.serial,
                actions=[
                    Action(
                        action_type="cancelOrder",
                        action_id=f"{view.order_id}-cancel",
                        action_descriptor=entry.reference,
                        blocking_type=BlockingType.NONE,
                    )
                ],
            )
            view.instant_header_id += 1
            view.cancelling = True
            self._bus.publish(
                robot_topic(view.spec.manufacturer, view.serial, Topic.INSTANT_ACTIONS),
                message.to_wire(),
                sender=SENDER,
            )

    def _after_cancel(self, view: RobotView) -> None:
        """The robot has stopped: continue its task on another way, or give the task up."""
        task = self.board.get(view.task_id) if view.task_id is not None else None
        self._clear_order(view, keep_task=True)
        if task is None or task.terminal:
            self._release_all(view)
            view.task_id = None
            return
        loaded = task.item is not None and self.inventory.get(task.item) == carried_by(view.serial)
        plan = self._plan(task, view, loaded=loaded)
        if plan is not None:
            entry = self.logbook.add(
                EntryKind.UMLEITUNG,
                f"{view.name} setzt {task.id} auf einem anderen Weg fort (nächster Halt {plan.first_stop})",
                grund="der bisherige Weg über einen gesperrten Knoten führte",
                robot=view.serial,
                task=task.id,
            )
            self._send_order(view, plan, entry, "task", task)
            return
        self._release_all(view)
        view.task_id = None
        if loaded:
            self._block(
                task,
                f"{view.name} mit {task.item} keinen freien Weg zu einem Abstellplatz in {task.dest_zone} hat",
                Ursache.KEIN_WEG,
            )
            return
        entry = self.logbook.add(
            EntryKind.UMLEITUNG,
            f"{task.id} geht zurück in die Liste",
            grund=f"{view.name} von {self._node(view)} aus keinen freien Weg mehr dafür hat",
            robot=view.serial,
            task=task.id,
        )
        task.earlier_robots.append(view.serial)
        task.drop_node = None
        self.board.change(task, TaskStatus.OFFEN, entry.seq)

    # ---------------------------------------------- allocation
    def _allocate(self) -> None:
        while True:
            free = [view for view in self._views() if self._is_free(view)]
            ready = self.board.ready()
            if not ready:
                return
            options: list[tuple[int, float, int, str, Task, RobotView, Plan]] = []
            for position, task in enumerate(ready):
                if self._waits_for_a_person(task):
                    continue  # a person is to carry its crate out of a blocked bay first
                problem = self._permanent_problem(task)
                if problem is not None:
                    relocate = problem[0] is Ursache.ABHOLORT_GESPERRT and self.relocation
                    if relocate and self._start_relocation(task):
                        continue
                    self._block(task, problem[1], problem[0])
                    continue
                if task.source is not None and self.claims.get(task.source) is not None:
                    continue  # another robot is on its way to or in that bay
                for view in free:
                    if task.capability not in view.spec.capabilities:
                        continue
                    plan = self._plan(task, view, loaded=False)
                    if plan is not None:
                        first = (self.prefer_orphans and bool(task.earlier_robots)) or (
                            self.prefer_relocated and self._was_relocated(task)
                        )
                        rank = 0 if first else 1
                        options.append((rank, plan.eta_s, position, view.serial, task, view, plan))
            if not options:
                return
            options.sort(key=lambda option: option[:4])
            task, view, plan = options[0][4:]
            rivals = sorted(
                (option for option in options if option[4] is task), key=lambda option: (option[1], option[3])
            )
            self._assign(task, view, plan, [(option[5], option[6]) for option in rivals])

    def _assign(self, task: Task, view: RobotView, plan: Plan, rivals: list[tuple[RobotView, Plan]]) -> None:
        capability = CAPABILITY_NAMES.get(task.capability, task.capability)
        if len(rivals) > 1:
            second_view, second_plan = rivals[1]
            grund = (
                f"er von den freien Robotern am schnellsten am ersten Halt {plan.first_stop} ist "
                f"({plan.distance_m:.0f} m, {plan.eta_s:.0f} s; nächster wäre {second_view.name} "
                f"mit {second_plan.distance_m:.0f} m, {second_plan.eta_s:.0f} s)"
            )
        else:
            grund = (
                f"er als einziger freier Roboter mit der Fähigkeit {capability} die Aufgabe gerade ausführen kann "
                f"({plan.distance_m:.0f} m, {plan.eta_s:.0f} s bis {plan.first_stop})"
            )
        data = {
            "firstStop": plan.first_stop,
            "chosen": view.serial,
            "candidates": [
                {
                    "robot": rival.serial,
                    "node": self._node(rival),
                    "distanceM": round(rival_plan.distance_m, 3),
                    "etaS": round(rival_plan.eta_s, 3),
                }
                for rival, rival_plan in rivals
            ],
        }
        if task.earlier_robots:
            before = self.robots[task.earlier_robots[-1]].name
            kind = EntryKind.NEUVERGABE
            text = f"{task.id} ({task.title}) neu vergeben an {view.name}, vorher {before}"
            if self.prefer_relocated and self._was_relocated(task):
                grund = f"umgelagerte Kisten Vorrang haben und {grund}"
            elif self.prefer_orphans:
                grund = f"verwaiste Aufgaben Vorrang haben und {grund}"
        else:
            kind = EntryKind.ZUTEILUNG
            text = f"{task.id} ({task.title}) geht an {view.name}"
            if self.prefer_relocated and self._was_relocated(task):
                grund = f"umgelagerte Kisten Vorrang haben und {grund}"
        entry = self.logbook.add(kind, text, grund=grund, robot=view.serial, task=task.id, data=data)
        task.drop_node = plan.drop_node
        self.board.change(task, TaskStatus.ZUGETEILT, entry.seq, robot=view.serial)
        self._send_order(view, plan, entry, "task", task)

    def _permanent_problem(self, task: Task) -> tuple[Ursache, str] | None:
        """Why no robot will ever be able to do ``task`` (as things stand): cause key and sentence, or
        ``None``."""
        capable = [v for v in self._views() if not v.failed and task.capability in v.spec.capabilities]
        capability = CAPABILITY_NAMES.get(task.capability, task.capability)
        if not capable:
            return (
                Ursache.KEINE_FAEHIGKEIT,
                f"kein einsatzfähiger Roboter mit der Fähigkeit {capability} mehr da ist",
            )
        if task.kind is TaskKind.TRANSPORT:
            assert task.source is not None
            assert task.dest_zone is not None
            if task.source in self.blocked:
                dead = self.robots[self.blocked[task.source]].name
                return (
                    Ursache.ABHOLORT_GESPERRT,
                    f"der Abholort {task.source} durch den ausgefallenen {dead} gesperrt ist",
                )
            drops = [bay for bay in self.site.zone_nodes(task.dest_zone) if bay not in self.blocked]
            if not any(self._route(task.source, bay) is not None for bay in drops):
                return (
                    Ursache.KEIN_WEG,
                    f"es von {task.source} keinen freien Weg zu einem Abstellplatz in {task.dest_zone} gibt",
                )
            if not any(self._reachable(view, task.source) for view in capable):
                return (
                    Ursache.KEIN_WEG,
                    f"kein einsatzfähiger Roboter den Abholort {task.source} noch erreichen kann",
                )
            return None
        assert task.zone is not None
        bays = [bay for bay in self.site.zone_nodes(task.zone) if bay not in self.blocked]
        if not any(self._reachable(view, bay) for view in capable for bay in bays):
            return (
                Ursache.KEIN_WEG,
                f"kein einsatzfähiger Roboter mit der Fähigkeit {capability} {task.zone} noch erreichen kann",
            )
        return None

    def _reachable(self, view: RobotView, goal: str) -> bool:
        return self._route(self._node(view), goal) is not None

    def _node(self, view: RobotView) -> str:
        return view.state.last_node_id if view.state is not None else view.spec.home

    def _usable(self, bay: str, view: RobotView) -> bool:
        """``view`` may be sent to ``bay``: not closed, not reserved by another robot, and there is a way
        out of it again (otherwise the robot would be trapped there)."""
        if bay in self.blocked or self.claims.get(bay, view.serial) != view.serial:
            return False
        return self._has_exit(bay)

    def _has_exit(self, node_id: str) -> bool:
        return any(exit_node not in self.blocked for exit_node in self.site.exits(node_id, User.ROBOT))

    def _parking(self, view: RobotView) -> tuple[str, Route] | None:
        """Where ``view`` should park: its own spot if it can get in and out; otherwise the nearest spot
        nobody else needs, preferring one it can leave again. ``None`` if there is no way to any."""
        start = self._node(view)
        own = self._route(start, view.spec.home)
        if own is not None and self._has_exit(view.spec.home):
            return view.spec.home, own
        taken = {v.spec.home for v in self._views() if not v.failed and v is not view}
        spare = [
            (not self._has_exit(node.id), route.length, node.id, route)
            for node in self.site.nodes.values()
            if node.kind is NodeKind.PARK
            and node.id not in taken
            and node.id not in self.blocked
            and self.claims.get(node.id, view.serial) == view.serial
            and (route := self._route(start, node.id)) is not None
        ]
        if not spare:
            return None
        _, _, node_id, route = min(spare, key=lambda option: option[:3])  # spots with a way out first
        return node_id, route

    def _plan(self, task: Task, view: RobotView, *, loaded: bool) -> Plan | None:
        """Route and actions for ``view`` to do (or finish) ``task`` from where it stands; ``None`` if it
        cannot be done right now."""
        start = self._node(view)
        if task.kind is TaskKind.INSPECT:
            assert task.zone is not None
            legs = [
                (route, bay)
                for bay in self.site.zone_nodes(task.zone)
                if self._usable(bay, view) and (route := self._route(start, bay)) is not None
            ]
            if not legs:
                return None
            route, bay = min(legs, key=lambda leg: (leg[0].length, leg[1]))
            action = Action(
                action_type="inspect",
                action_id=f"{task.id}-inspect-{self._order_counter + 1}",
                action_parameters=[ActionParameter(key="zone", value=task.zone)],
            )
            last = len(route.nodes) - 1
            return Plan(
                route.nodes,
                route.edges,
                {last: [action]},
                {bay: last},
                bay,
                route.length,
                route.length / view.spec.speed_mps,
            )
        assert task.item is not None
        assert task.source is not None
        assert task.dest_zone is not None
        origin = start if loaded else task.source
        to_source: Route | None = Route((start,), (), 0.0)
        if not loaded:
            if not self._usable(task.source, view):
                return None
            to_source = self._route(start, task.source)
            if to_source is None:
                return None
        assert to_source is not None
        drops = [
            (route, bay)
            for bay in self.site.zone_nodes(task.dest_zone)
            if self._usable(bay, view) and (route := self._route(origin, bay)) is not None
        ]
        if not drops:
            return None
        to_drop, drop = min(drops, key=lambda leg: (leg[0].length, leg[1]))
        nodes = (*to_source.nodes, *to_drop.nodes[1:])
        edges = (*to_source.edges, *to_drop.edges)
        suffix = self._order_counter + 1
        actions: dict[int, list[Action]] = {
            len(nodes) - 1: [
                Action(
                    action_type="drop",
                    action_id=f"{task.id}-drop-{suffix}",
                    action_parameters=self._load_parameters(view, "drop", task.item),
                )
            ]
        }
        claims = {drop: len(nodes) - 1}
        if loaded:
            first_stop, distance = drop, to_drop.length
        else:
            pick_index = len(to_source.nodes) - 1
            actions[pick_index] = [
                Action(
                    action_type="pick",
                    action_id=f"{task.id}-pick-{suffix}",
                    action_parameters=self._load_parameters(view, "pick", task.item),
                )
            ]
            claims[task.source] = pick_index
            first_stop, distance = task.source, to_source.length
        return Plan(nodes, edges, actions, claims, first_stop, distance, distance / view.spec.speed_mps, drop)

    @staticmethod
    def _load_parameters(view: RobotView, action_type: str, item: str) -> list[ActionParameter]:
        """Parameters of a "pick" or "drop": the load, plus whatever this robot's maker asks for."""
        extra = view.spec.action_parameters.get(action_type, {})
        return [
            ActionParameter(key="loadId", value=item),
            *(ActionParameter(key=key, value=value) for key, value in extra.items()),
        ]

    # ---------------------------------------------- parking
    def _park(self) -> None:
        for view in self._views():
            if not self._is_free(view):
                continue
            node = self._node(view)
            home = view.spec.home
            if self.site.node(node).kind is NodeKind.PARK:
                continue
            parking = self._parking(view)
            if parking is None:
                if not view.stuck_reported:
                    view.stuck_reported = True
                    entry = self.logbook.add(
                        EntryKind.MELDUNG,
                        f"Mensch gefragt: {view.name} steht bei {node} fest",
                        grund="es von dort keinen freien Weg zu einem Parkplatz gibt",
                        robot=view.serial,
                        data={"ursache": Ursache.KEIN_PARKPLATZ.value},
                    )
                    self.meldungen.append(entry)
                continue
            target, route = parking
            waiting = sum(1 for task in self.board if task.status is TaskStatus.OFFEN)
            if waiting == 0:
                grund = f"es keine offene Aufgabe mehr gibt und er {node} freigeben soll"
            elif waiting == 1:
                grund = f"die eine offene Aufgabe für ihn gerade nicht ausführbar ist und er {node} freigeben soll"
            else:
                grund = (
                    f"keine der {waiting} offenen Aufgaben für ihn gerade ausführbar ist "
                    f"und er {node} freigeben soll"
                )
            if target == home:
                text = f"{view.name} fährt auf seinen Parkplatz {home}"
                claims: dict[str, int] = {}
            else:
                text = f"{view.name} fährt auf den freien Parkplatz {target} statt auf seinen eigenen {home}"
                grund += f" und {home} wegen einer Sperrung nicht mehr nutzbar ist"
                claims = {target: len(route.nodes) - 1}
            entry = self.logbook.add(EntryKind.PARKEN, text, grund=grund, robot=view.serial)
            plan = Plan(
                route.nodes, route.edges, {}, claims, target, route.length, route.length / view.spec.speed_mps
            )
            self._send_order(view, plan, entry, "park", None)

    # ---------------------------------------------- goals
    def _check_goals(self) -> None:
        for goal in self.goals.values():
            if goal.done:
                continue
            tasks = [self.board.get(task_id) for task_id in goal.tasks]
            if not all(task.terminal for task in tasks):
                continue
            goal.done = True
            done = sum(1 for task in tasks if task.status is TaskStatus.ERLEDIGT)
            refused = sum(1 for task in tasks if task.status is TaskStatus.ABGELEHNT)
            blocked = len(tasks) - done - refused
            text = f"Ziel {goal.id} abgeschlossen: {done} von {len(tasks)} Aufgaben erledigt"
            if blocked:
                text += f", {blocked} blockiert und an einen Menschen gemeldet"
            by_people = sum(
                1 for task in tasks if task.status is TaskStatus.ERLEDIGT and task.mensch is not None
            )
            if by_people:
                text += f"; {by_people} davon hat ein Mensch zu Ende gebracht"
            if refused:
                text += f", {refused} nicht erlaubt"
            self.logbook.add(
                EntryKind.BEOBACHTUNG, text, data={"goal": goal.id, "done": done, "blocked": blocked}
            )

    # ---------------------------------------------- sending
    def _release(self, view: RobotView, bay: str) -> None:
        view.claims.pop(bay, None)
        if self.claims.get(bay) == view.serial:
            del self.claims[bay]

    def _release_all(self, view: RobotView) -> None:
        for bay in list(view.claims):
            self._release(view, bay)

    def _send_order(self, view: RobotView, plan: Plan, entry: LogEntry, kind: str, task: Task | None) -> None:
        self._order_counter += 1
        order_id = f"A{self._order_counter:04d}"
        label = task.id if task is not None else "Parken"
        order = Order(
            header_id=view.order_header_id,
            timestamp=timebase.timestamp(self._sim.now),
            manufacturer=view.spec.manufacturer,
            serial_number=view.serial,
            order_id=order_id,
            order_update_id=0,
            order_description=f"{entry.reference}: {label}",
            nodes=[
                OrderNode(
                    node_id=node_id,
                    sequence_id=2 * index,
                    actions=plan.actions.get(index, []),
                    node_position=self._node_position(node_id) if view.spec.positions_in_orders else None,
                )
                for index, node_id in enumerate(plan.nodes)
            ],
            edges=[
                OrderEdge(
                    edge_id=edge_id,
                    sequence_id=2 * index + 1,
                    start_node_id=plan.nodes[index] if view.spec.edge_endpoints else None,
                    end_node_id=plan.nodes[index + 1] if view.spec.edge_endpoints else None,
                )
                for index, edge_id in enumerate(plan.edges)
            ],
        )
        view.order_header_id += 1
        view.order_id = order_id
        view.order_kind = kind
        view.task_id = task.id if task is not None else None
        view.awaiting = True
        view.route = plan.nodes
        start = plan.nodes[0]
        claims = {bay: 2 * index for bay, index in plan.claims.items()}
        if self.claims.get(start) == view.serial and start not in claims:
            claims[start] = 0  # still standing in the bay of the previous order
        for bay in list(view.claims):
            if bay not in claims:
                self._release(view, bay)
        for bay, sequence_id in claims.items():
            self.claims[bay] = view.serial
            view.claims[bay] = sequence_id
        self._bus.publish(
            robot_topic(view.spec.manufacturer, view.serial, Topic.ORDER), order.to_wire(), sender=SENDER
        )

    def _node_position(self, node_id: str) -> NodePosition:
        """Where a node lies, for robots that do not carry Tally's map."""
        x, y = self.site.position(node_id)
        return NodePosition(x=x, y=y, map_id=self.site.map_id)

    # ------------------------------------------------------------------ views for people
    def idle(self) -> bool:
        """Nothing left to do: every task has ended and every working robot stands still on a parking spot
        (or is stuck and reported)."""
        if not self.board.all_terminal():
            return False
        for view in self._views():
            if view.failed or view.state is None:
                continue
            if not self._is_free(view):
                return False
            if self.site.node(self._node(view)).kind is not NodeKind.PARK and not view.stuck_reported:
                return False
        return True

    def robot_status(self, view: RobotView) -> tuple[str, str]:
        """Short status and a sentence about what the robot is doing, for the map."""
        if view.failed:
            return "ausgefallen", f"ausgefallen bei {self._node(view)}"
        if view.state is None:
            return "unbekannt", "noch keine Meldung"
        waiting = next((i for i in view.state.information if i.info_type == "WAITING_FOR_NODE"), None)
        suffix = f" ({waiting.info_descriptor})" if waiting is not None and waiting.info_descriptor else ""
        if view.order_kind == "task" and view.task_id is not None:
            task = self.board.get(view.task_id)
            return ("wartet" if waiting else "arbeitet"), f"{task.id}: {task.title}{suffix}"
        if view.order_kind == "park":
            return ("wartet" if waiting else "parkt"), f"fährt zum Parkplatz {view.spec.home}{suffix}"
        return "frei", f"frei bei {self._node(view)}"

    def _loads(self, view: RobotView) -> Sequence[str | None]:
        """What ``view`` carries. A broken-down robot no longer reports, so for it the dispatcher's own
        books count (a person may have taken the crate off it since). The same goes for a foreign robot:
        it reports its load under a name of its own making, which says nothing to people here."""
        if view.failed or view.spec.positions_in_orders:
            on_board = carried_by(view.serial)
            return sorted(item for item, location in self.inventory.items() if location == on_board)
        return [load.load_id for load in view.state.loads] if view.state else []

    def snapshot(self) -> dict[str, Any]:
        """Everything a screen needs, as plain data."""
        robots = []
        for view in self._views():
            status, activity = self.robot_status(view)
            robots.append(
                {
                    "id": view.serial,
                    "name": view.name,
                    "manufacturer": view.spec.manufacturer,
                    "capabilities": list(view.spec.capabilities),
                    "x": view.x,
                    "y": view.y,
                    "node": self._node(view),
                    "status": status,
                    "activity": activity,
                    "task": view.task_id,
                    "stateOfCharge": view.state.power_supply.state_of_charge if view.state else None,
                    "loads": self._loads(view),
                }
            )
        humans = [
            {
                "id": human_id,
                "name": payload.get("name"),
                "role": payload.get("role"),
                "x": payload.get("position", {}).get("x"),
                "y": payload.get("position", {}).get("y"),
                "node": payload.get("lastNodeId"),
                "activity": payload.get("activity"),
                "aufgabe": payload.get("task"),
                "loads": payload.get("loads", []),
            }
            for human_id, payload in sorted(self.humans.items())
        ]
        return {
            "t": self._sim.now,
            "zeit": timebase.clock_text(self._sim.now),
            "robots": robots,
            "humans": humans,
            "tasks": self.board.to_dicts(),
            "goals": [
                {"id": g.id, "text": g.text, "tasks": list(g.tasks), "done": g.done}
                for g in self.goals.values()
            ],
            "blocked": dict(sorted(self.blocked.items())),
            "inventory": dict(sorted(self.inventory.items(), key=lambda pair: _natural_key(pair[0]))),
            "meldungen": [entry.to_dict() for entry in self.meldungen],
            "menschAufgaben": [
                {
                    **aufgabe.to_dict(),
                    "menschName": self._human_name(aufgabe.mensch) if aufgabe.mensch else None,
                }
                for aufgabe in [*self.aufgaben_frueher, *self.aufgaben.values()]
            ],
            "freigaben": [freigabe.to_dict() for freigabe in self.freigaben.values()],
            "rueckfragen": [entry.to_dict() for entry in self.rueckfragen],
            "logbook": self.logbook.to_dicts(),
        }


def _natural_key(text: str) -> tuple[str, int]:
    """Sort key that puts K2 before K10."""
    head = text.rstrip("0123456789")
    tail = text[len(head) :]
    return head, int(tail) if tail else -1


def _is_follow_up_check(schritt: Schritt, task: Task) -> bool:
    """The check that ends a ``raeumen`` step moves nothing, so it never needs permission itself."""
    return schritt.aktion == "raeumen" and task.kind is TaskKind.INSPECT


def _declined_words(angebot: Angebot, accept_timeout_s: float) -> str:
    """Why the person asked before is out, as a clause for the reason of the next offer."""
    if angebot.ergebnis == "nicht reagiert":
        return f"binnen {accept_timeout_s:.0f} s nicht geantwortet hat"
    return "„geht nicht“ gemeldet hat" + (f" ({angebot.grund})" if angebot.grund else "")
