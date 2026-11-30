"""A simulated person on site.

People are not part of VDA 5050 and nobody steers them: each one walks between a list of work places, stays
a while and moves on. They matter to the robots in one way: a bay holds one robot *or* one person, so a
robot has to wait while someone works in the bay it wants (and the other way round).

Each person reports position and activity on ``tally/v1/human/<id>/state`` (think of a wearable).

Since phase 7 a person can also be given a **task** by fleet control: fetch a crate from a broken-down robot
and carry it to a bay. The offer arrives on ``tally/v1/human/<id>/task``; the person answers "angenommen",
"erledigt" or "geht nicht" on ``tally/v1/human/<id>/response``. How the answers come about is the person's
:class:`Verhalten`: in measurements the simulated person answers by itself, at the control room the answers
are the buttons on the screen and only the body is simulated.

Who moves the body: the routine (walk, work, walk) owns it until a task is accepted. A person in the middle of
a walk first reaches the next point; then the task has the body until it ends, and the routine carries on from
wherever the person stands. Without a task the routine runs exactly as it did before tasks existed.
"""

from __future__ import annotations

import math
from collections.abc import Generator
from dataclasses import dataclass
from enum import StrEnum
from functools import partial
from typing import Any

from simclock import Command, Priority, Signal, Simulation, WakeAt, stream_rng
from tally import timebase
from tally.bus import MessageBus, Payload
from tally.vda5050.topics import human_response_topic, human_task_topic, human_topic
from tally.world.sitemap import NodeKind, SiteMap, User
from tally.world.world import EntityKind, World

GIVE_UP_AFTER_S = 30.0
REACTION_S = (3.0, 15.0)  # how long a person takes to answer an offer by itself
TAKE_S = 10.0  # lifting a crate off a robot
PUT_DOWN_S = 5.0
REACH_M = 2.0  # a person takes a crate off a robot from at most this far away


class Verhalten(StrEnum):
    """How a simulated person answers the tasks it is offered."""

    SELBST = "selbst"  # accepts after a moment, does the task, reports it done
    BILDSCHIRM = "bildschirm"  # answers nothing by itself: a person presses the buttons on the screen
    ERSTER_LEHNT_AB = (
        "erster_lehnt_ab"  # whoever is asked first says "geht nicht"; whoever is asked next accepts
    )
    ALLE_LEHNEN_AB = "alle_lehnen_ab"  # everybody says "geht nicht"


class Antwort(StrEnum):
    ANGENOMMEN = "angenommen"
    ERLEDIGT = "erledigt"
    GEHT_NICHT = "geht_nicht"


class MenschFehler(ValueError):
    """An answer does not fit what the person is doing; the message is shown on the screen."""


@dataclass(frozen=True)
class HumanSpec:
    id: str
    name: str
    role: str
    start: str  # a footpath node
    places: tuple[str, ...]  # bays this person works in
    speed_mps: float = 1.3
    stay_s: tuple[float, float] = (20.0, 60.0)
    carry_speed_mps: float = 1.0  # walking with a crate


class SimHuman:
    def __init__(
        self,
        sim: Simulation,
        world: World,
        bus: MessageBus,
        spec: HumanSpec,
        seed: int,
        *,
        report_interval_s: float = 1.0,
        verhalten: Verhalten = Verhalten.SELBST,
    ) -> None:
        if len(spec.places) < 2:
            raise ValueError(f"{spec.id}: a person needs at least two work places")
        self._sim = sim
        self._world = world
        self._bus = bus
        self._site: SiteMap = world.site
        self.spec = spec
        self.id = spec.id
        self._seed = seed
        self._report_interval_s = report_interval_s
        self.verhalten = verhalten
        self._header_id = 0
        self._response_header_id = 0
        self._node = spec.start
        self._moving = False
        self._activity = "bereit"
        self._target: str | None = None
        # tasks from fleet control
        self._angebot: Payload | None = None  # offered, not answered yet
        self._auftrag: Payload | None = None  # accepted, not reported done yet
        self._phase = ""  # "angeboten", "unterwegs", "traegt", "abgestellt"
        self._abgestellt_in: str | None = None
        self._abbruch = False  # the person gave the task up before taking the crate
        self._entzogen = False  # fleet control took the task back
        self._epoche = 0  # counts hand-overs of the body from the routine to a task
        self._auftrag_ende: Signal | None = None  # triggers when the task gives the body back
        self._uebergabe: Signal | None = None  # triggers when the routine has reached a point and lets go

    def start(self) -> None:
        self._world.add_entity(self.id, EntityKind.HUMAN, self.spec.start)
        self._bus.subscribe(human_task_topic(self.id), self._on_task)
        self._publish()
        self._sim.process(self._live())
        self._sim.process(self._report())

    @property
    def beschaeftigt(self) -> bool:
        """The person has an offer to answer or a task to finish."""
        return self._angebot is not None or self._auftrag is not None

    @property
    def phase(self) -> str:
        return self._phase

    # ------------------------------------------------------------------ behaviour without a task
    def _live(self) -> Generator[Command, Any, None]:
        trip = 0
        while True:
            ende = self._auftrag_ende
            if ende is not None:  # a task has the body, or waits for it
                uebergabe, self._uebergabe = self._uebergabe, None
                if uebergabe is not None:
                    uebergabe.trigger()
                yield ende
                continue
            epoche = self._epoche
            rng = stream_rng(self._seed, "human", self.id, trip)
            trip += 1
            choices = [place for place in self.spec.places if place != self._node]
            self._target = rng.choice(choices)
            route = self._site.route(self._node, self._target, User.HUMAN)
            if route is None:
                raise RuntimeError(f"{self.id}: no footpath from {self._node} to {self._target}")
            reached = True
            for node_id in route.nodes[1:]:
                if not self._world.is_free(node_id):
                    self._set(False, f"wartet vor {node_id}")
                    if not (yield from self._wait_for(node_id, epoche)):
                        reached = False
                        break
                edge = self._site.edge_between(self._node, node_id, User.HUMAN)
                self._world.depart(self.id, node_id, edge.length / self.spec.speed_mps)
                self._set(True, f"geht zu {self._target}")
                yield WakeAt(self._sim.now + edge.length / self.spec.speed_mps)
                self._node = self._world.arrive(self.id)
                if self._epoche != epoche:  # a task was accepted on the way: it takes over from here
                    reached = False
                    break
            if not reached:
                continue  # the bay stayed occupied: go somewhere else
            self._set(False, f"arbeitet in {self._node}")
            yield WakeAt(self._sim.now + rng.uniform(*self.spec.stay_s))

    def _wait_for(self, node_id: str, epoche: int) -> Generator[Command, Any, bool]:
        """Wait until ``node_id`` is free; ``False`` if that takes longer than a person is willing to wait
        (or if a task took the body over in the meantime)."""
        deadline = self._sim.now + GIVE_UP_AFTER_S
        while not self._world.is_free(node_id):
            event = Signal(self._sim)

            def fire(_value: Any = None, event: Signal = event) -> None:
                if not event.triggered:
                    event.trigger()

            self._world.freed(node_id).wait(fire)
            self._sim.at(deadline, Priority.TICK, fire)
            yield event
            if self._epoche != epoche:
                return False
            if self._sim.now >= deadline and not self._world.is_free(node_id):
                return False
        return True

    def _set(self, moving: bool, activity: str) -> None:
        self._moving = moving
        self._activity = activity
        self._publish()

    # ------------------------------------------------------------------ tasks: offers and answers
    def _on_task(self, _topic: str, payload: Payload) -> None:
        task_id = payload.get("taskId")
        if not isinstance(task_id, str):
            return
        art = payload.get("art")
        if art == "angebot":
            if self.beschaeftigt:
                self._send(task_id, Antwort.GEHT_NICHT, "hat bereits eine Aufgabe")
                return
            self._angebot = payload
            self._phase = "angeboten"
            self._publish()
            if self.verhalten is Verhalten.BILDSCHIRM:
                return
            versuch = payload.get("versuch")
            versuch = versuch if isinstance(versuch, int) else 1
            ablehnen = self.verhalten is Verhalten.ALLE_LEHNEN_AB or (
                self.verhalten is Verhalten.ERSTER_LEHNT_AB and versuch == 1
            )
            rng = stream_rng(self._seed, "human-task", self.id, task_id, versuch)
            self._sim.at(
                self._sim.now + rng.uniform(*REACTION_S),
                Priority.TICK,
                partial(self._reagiere, task_id, ablehnen),
            )
        elif art == "zurueckgezogen":
            if self._angebot is not None and self._angebot.get("taskId") == task_id:
                self._angebot = None
                self._phase = ""
                self._publish()
            elif self._auftrag is not None and self._auftrag.get("taskId") == task_id:
                if self._phase == "abgestellt":
                    self._vergiss_auftrag()
                else:
                    self._entzogen = True  # the body finishes what it is doing; nothing is reported any more

    def _reagiere(self, task_id: str, ablehnen: bool) -> None:
        if self._angebot is None or self._angebot.get("taskId") != task_id:
            return  # withdrawn in the meantime
        if ablehnen:
            self.antworte(task_id, Antwort.GEHT_NICHT, "kann gerade nicht weg")
        else:
            self.antworte(task_id, Antwort.ANGENOMMEN)

    def antworte(self, task_id: str, antwort: Antwort | str, grund: str = "") -> None:
        """The person's answer to a task: pressed on the screen, or given by the simulated person itself.

        Raises :class:`MenschFehler` if the answer does not fit: nothing was offered, the crate is not put
        down yet ("erledigt"), or it is already in the person's hands ("geht nicht").
        """
        try:
            antwort = Antwort(antwort)
        except ValueError as exc:
            raise MenschFehler("Die Antwort muss 'angenommen', 'erledigt' oder 'geht_nicht' sein.") from exc
        name = self.spec.name
        offered = self._angebot is not None and self._angebot.get("taskId") == task_id
        accepted = self._auftrag is not None and self._auftrag.get("taskId") == task_id
        if antwort is Antwort.ANGENOMMEN:
            if not offered:
                raise MenschFehler(f"{name} hat kein offenes Angebot für {task_id}.")
            self._auftrag, self._angebot = self._angebot, None
            self._phase = "unterwegs"
            self._abgestellt_in = None
            self._abbruch = False
            self._entzogen = False
            self._send(task_id, antwort)
            self._starte_auftrag()
        elif antwort is Antwort.GEHT_NICHT:
            if offered:
                self._angebot = None
                self._phase = ""
                self._send(task_id, antwort, grund)
                self._publish()
            elif accepted:
                assert self._auftrag is not None
                kiste = self._auftrag.get("kiste")
                if self._phase == "traegt":
                    raise MenschFehler(
                        f"{name} trägt {kiste} bereits. Bitte abstellen und „erledigt“ melden."
                    )
                if self._phase == "abgestellt":
                    raise MenschFehler(
                        f"{kiste} steht schon in {self._abgestellt_in}. Bitte „erledigt“ melden."
                    )
                if self._abbruch:
                    raise MenschFehler(f"{name} hat {task_id} bereits abgegeben.")
                self._abbruch = True  # the task process walks the body back to the footpath
                self._send(task_id, antwort, grund)
            else:
                raise MenschFehler(f"{name} hat keine Aufgabe {task_id}.")
        else:
            if not accepted:
                raise MenschFehler(f"{name} hat die Aufgabe {task_id} nicht angenommen.")
            assert self._auftrag is not None
            if self._phase != "abgestellt":
                raise MenschFehler(f"{name} hat {self._auftrag.get('kiste')} noch nicht abgestellt.")
            self._send(task_id, antwort, abgestellt_in=self._abgestellt_in)
            self._vergiss_auftrag()

    def _vergiss_auftrag(self) -> None:
        self._auftrag = None
        self._phase = ""
        self._abgestellt_in = None
        self._abbruch = False
        self._entzogen = False
        self._publish()

    def _send(
        self, task_id: str, antwort: Antwort, grund: str = "", abgestellt_in: str | None = None
    ) -> None:
        payload: Payload = {
            "headerId": self._response_header_id,
            "timestamp": timebase.timestamp(self._sim.now),
            "humanId": self.id,
            "taskId": task_id,
            "antwort": antwort.value,
        }
        if grund:
            payload["grund"] = grund
        if abgestellt_in is not None:
            payload["abgestelltIn"] = abgestellt_in
        self._response_header_id += 1
        self._bus.publish(human_response_topic(self.id), payload, sender=f"human/{self.id}")

    # ------------------------------------------------------------------ tasks: doing them
    def _starte_auftrag(self) -> None:
        assert self._auftrag is not None
        self._epoche += 1
        self._auftrag_ende = Signal(self._sim)
        walking = self._world.entities[self.id].motion is not None
        self._uebergabe = Signal(self._sim) if walking else None
        self._sim.process(self._bergen(self._auftrag, self._uebergabe))

    def _bergen(self, auftrag: Payload, uebergabe: Signal | None) -> Generator[Command, Any, None]:
        """Fetch the crate and put it down in a bay of the destination zone. The crate lies either on a
        broken-down robot (recovery) or in a bay a broken-down robot blocks (relocation)."""
        if uebergabe is not None:
            yield uebergabe  # the routine first finishes the stretch of path it is on
        task_id = str(auftrag["taskId"])
        kiste = str(auftrag["kiste"])
        roboter = str(auftrag["roboter"])
        robot_name = str(auftrag.get("roboterName") or roboter)
        ort = str(auftrag.get("ort") or "")
        umlagern = auftrag.get("aufgabenArt") == "umlagern"
        wohin = ort if umlagern else robot_name  # what the person walks to, in words
        woher = f"aus {ort}" if umlagern else f"von {robot_name}"
        x, y = float(auftrag["x"]), float(auftrag["y"])
        speed = self.spec.speed_mps
        self._target = None
        zugang = self._site.nearest(x, y, NodeKind.WALK)
        if not self._abbruch and not (yield from self._gehe(zugang, f"geht zu {wohin}", speed)):
            self._abbruch = True
            self._send(task_id, Antwort.GEHT_NICHT, f"kein Fußweg zu {wohin}")
        if not self._abbruch:
            yield from self._quer(x, y, f"geht zu {wohin}", speed)
            if not self._abbruch:
                self._set(False, f"nimmt {kiste} {woher}")
                yield WakeAt(self._sim.now + TAKE_S)
                if not self._abbruch:
                    if umlagern:
                        taken = self._world.take_at(kiste, ort, self.id, REACH_M)
                    else:
                        taken = self._world.take_from(kiste, roboter, self.id, REACH_M)
                    if taken:
                        self._phase = "traegt"
                        speed = self.spec.carry_speed_mps
                    else:
                        self._abbruch = True
                        fehlt = (
                            f"{kiste} steht nicht in {ort}"
                            if umlagern
                            else f"{kiste} liegt nicht auf {robot_name}"
                        )
                        self._send(task_id, Antwort.GEHT_NICHT, fehlt)
            zurueck = f"trägt {kiste} zum Fußweg" if self._phase == "traegt" else "geht zurück zum Fußweg"
            yield from self._quer(*self._site.position(zugang), zurueck, speed)
        if self._phase == "traegt":
            self._abgestellt_in = yield from self._stelle_ab(auftrag, kiste, speed)
            self._phase = "abgestellt"
        # the body is free again: the routine carries on from here
        self._set(False, "meldet sich zurück" if self._phase == "abgestellt" else "bereit")
        ende, self._auftrag_ende = self._auftrag_ende, None
        if ende is not None:
            ende.trigger()
        if self._phase != "abgestellt" or self._entzogen:
            self._vergiss_auftrag()
        elif self.verhalten is not Verhalten.BILDSCHIRM:
            self.antworte(task_id, Antwort.ERLEDIGT)

    def _gehe(self, goal: str, activity: str, speed: float) -> Generator[Command, Any, bool]:
        """Walk the footpath to ``goal``; stops at the next point once the task is given up. ``False`` if
        there is no path."""
        route = self._site.route(self._node, goal, User.HUMAN)
        if route is None:
            return False
        for node_id in route.nodes[1:]:
            if self._abbruch:
                break
            edge = self._site.edge_between(self._node, node_id, User.HUMAN)
            self._world.depart(self.id, node_id, edge.length / speed)
            self._set(True, activity)
            yield WakeAt(self._sim.now + edge.length / speed)
            self._node = self._world.arrive(self.id)
        return True

    def _quer(self, x: float, y: float, activity: str, speed: float) -> Generator[Command, Any, None]:
        """Walk in a straight line, off the footpath, to the point ``(x, y)``."""
        x0, y0 = self._world.xy(self.id)
        distance = math.hypot(x - x0, y - y0)
        if distance < 1e-6:
            return
        self._world.leave_path(self.id, x, y, distance / speed)
        self._set(True, activity)
        yield WakeAt(self._sim.now + distance / speed)
        self._world.reach_point(self.id)
        self._set(False, activity)

    def _stelle_ab(self, auftrag: Payload, kiste: str, speed: float) -> Generator[Command, Any, str]:
        """Carry the crate into a bay of the destination zone and put it down; returns the bay.

        The bay named in the task comes first. If it stays occupied for half a minute the person tries the
        other bays of the zone in turn (nearest first), for as long as it takes.
        """
        zone = str(auftrag["zielZone"])
        wunsch = str(auftrag["ziel"])
        attempt = 0
        while True:
            reachable = [
                (route.length, bay, route)
                for bay in self._site.zone_nodes(zone)
                if (route := self._site.route(self._node, bay, User.HUMAN)) is not None
                and len(route.nodes) > 1
            ]
            if not reachable:
                raise RuntimeError(f"{self.id}: no footpath into {zone}")
            reachable.sort(key=lambda option: (option[1] != wunsch, option[0], option[1]))
            _, bay, route = reachable[attempt % len(reachable)]
            attempt += 1
            activity = f"trägt {kiste} nach {bay}"
            if len(route.nodes) > 2:
                yield from self._gehe(route.nodes[-2], activity, speed)
            if not self._world.is_free(bay):
                self._set(False, f"wartet mit {kiste} vor {bay}")
                if not (yield from self._wait_for(bay, self._epoche)):
                    continue
            yield from self._gehe(bay, activity, speed)
            self._set(False, f"stellt {kiste} in {bay} ab")
            yield WakeAt(self._sim.now + PUT_DOWN_S)
            if not self._world.drop(kiste, self.id):
                raise RuntimeError(f"{self.id}: could not put {kiste} down in {bay}")
            yield from self._gehe(route.nodes[-2], f"verlässt {bay}", self.spec.speed_mps)
            return bay

    # ------------------------------------------------------------------ reporting
    def _report(self) -> Generator[Command, Any, None]:
        while True:
            yield WakeAt(self._sim.now + self._report_interval_s)
            self._publish()

    def _publish(self) -> None:
        x, y = self._world.xy(self.id)
        payload: Payload = {
            "headerId": self._header_id,
            "timestamp": timebase.timestamp(self._sim.now),
            "humanId": self.id,
            "name": self.spec.name,
            "role": self.spec.role,
            "position": {"x": round(x, 3), "y": round(y, 3), "mapId": self._site.map_id},
            "lastNodeId": self._node,
            "targetNodeId": self._target,
            "moving": self._moving,
            "activity": self._activity,
        }
        current = self._auftrag or self._angebot
        if current is not None:  # only while there is a task: without tasks the message is the one of the MVP
            payload["task"] = {"taskId": current.get("taskId"), "phase": self._phase}
            payload["loads"] = self._world.carried(self.id)
        self._header_id += 1
        self._bus.publish(human_topic(self.id), payload, sender=f"human/{self.id}")
