"""Tasks: the units of work the dispatcher hands to robots, and the board that holds them."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from simclock import Simulation


class TaskKind(StrEnum):
    TRANSPORT = "transport"  # carry one item from its bay to a zone
    INSPECT = "inspect"  # look at a zone and report what lies there


class TaskStatus(StrEnum):
    OFFEN = "offen"  # waiting for a robot
    ZUGETEILT = "zugeteilt"  # a robot is working on it
    ERLEDIGT = "erledigt"  # done
    BLOCKIERT = "blockiert"  # cannot be done without a person; reported
    WARTET = "wartet auf Erlaubnis"  # risky: nothing is sent to a robot before a person says yes
    ABGELEHNT = "abgelehnt"  # a person said no
    MENSCH_GEFRAGT = "Mensch gefragt"  # only a person can do it: one is being looked for or has been asked
    MENSCH_ARBEITET = "Mensch arbeitet"  # a person has accepted it


TERMINAL = frozenset({TaskStatus.ERLEDIGT, TaskStatus.BLOCKIERT, TaskStatus.ABGELEHNT})


@dataclass(frozen=True)
class TaskChange:
    """One status change of a task and the logbook entry that explains it."""

    t: float
    status: TaskStatus
    robot: str | None
    log_seq: int
    mensch: str | None = None


@dataclass
class Task:
    id: str
    kind: TaskKind
    title: str
    capability: str
    goal: str | None = None
    item: str | None = None  # transport: what to carry
    source: str | None = None  # transport: bay where the item lies
    dest_zone: str | None = None  # transport: zone to bring it to
    zone: str | None = None  # inspect: zone to look at
    depends_on: tuple[str, ...] = ()
    status: TaskStatus = TaskStatus.OFFEN
    robot: str | None = None
    drop_node: str | None = None
    note: str | None = None  # result, or why it is blocked
    freigabe: str | None = None  # permission request this task waits (or waited) for
    mensch: str | None = None  # the person who has been asked to do it, is doing it or did it
    anleitung: str | None = None  # the guiding sentence given to that person
    earlier_robots: list[str] = field(default_factory=list)
    rejections: int = 0
    history: list[TaskChange] = field(default_factory=list)

    @property
    def terminal(self) -> bool:
        return self.status in TERMINAL

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind.value,
            "title": self.title,
            "goal": self.goal,
            "status": self.status.value,
            "robot": self.robot,
            "item": self.item,
            "source": self.source,
            "destZone": self.dest_zone,
            "dropNode": self.drop_node,
            "zone": self.zone,
            "dependsOn": list(self.depends_on),
            "note": self.note,
            "freigabe": self.freigabe,
            "mensch": self.mensch,
            "anleitung": self.anleitung,
            "earlierRobots": list(self.earlier_robots),
            "history": [
                {
                    "t": c.t,
                    "status": c.status.value,
                    "robot": c.robot,
                    "mensch": c.mensch,
                    "logSeq": c.log_seq,
                }
                for c in self.history
            ],
        }


class TaskBoard:
    """All tasks, in the order they were created."""

    def __init__(self, sim: Simulation) -> None:
        self._sim = sim
        self._tasks: dict[str, Task] = {}

    def add(self, task: Task, log_seq: int) -> Task:
        if task.id in self._tasks:
            raise ValueError(f"task {task.id!r} exists already")
        unknown = [dep for dep in task.depends_on if dep not in self._tasks]
        if unknown:
            raise ValueError(f"task {task.id!r} depends on unknown tasks {unknown}")
        self._tasks[task.id] = task
        task.history.append(TaskChange(self._sim.now, task.status, task.robot, log_seq))
        return task

    def change(
        self,
        task: Task,
        status: TaskStatus,
        log_seq: int,
        *,
        robot: str | None = None,
        mensch: str | None = None,
    ) -> None:
        """Set a new status (and assignee: a robot or a person) and remember which logbook entry explains
        it."""
        task.status = status
        task.robot = robot
        task.mensch = mensch
        task.history.append(TaskChange(self._sim.now, status, robot, log_seq, mensch))

    def __iter__(self) -> Iterator[Task]:
        return iter(self._tasks.values())

    def __len__(self) -> int:
        return len(self._tasks)

    def get(self, task_id: str) -> Task:
        return self._tasks[task_id]

    def next_id(self) -> str:
        return f"T{len(self._tasks) + 1}"

    def ready(self) -> list[Task]:
        """Open tasks whose prerequisites have all ended (done, blocked or refused), in creation order."""
        return [
            task
            for task in self._tasks.values()
            if task.status is TaskStatus.OFFEN and all(self._tasks[dep].terminal for dep in task.depends_on)
        ]

    def all_terminal(self) -> bool:
        return all(task.terminal for task in self._tasks.values())

    def to_dicts(self) -> list[dict[str, Any]]:
        return [task.to_dict() for task in self._tasks.values()]
