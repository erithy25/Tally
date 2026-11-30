"""One live session of the control room: the simulation running in real time, plus everything people do.

The session records every input from outside (a goal with the model's answers, a permission, a triggered
breakdown, a person's answer to a task) together with the simulation time at which it took effect.
:func:`spiele_nach` replays such a recording in virtual time: no waiting, no language model, and the same
logbook and event log as the live session, bit for bit.

Thread model: the simulation and the dispatcher are only ever touched while holding :attr:`Leitstand.lock`.
The language model is asked outside the lock (it can take many seconds); its answer is applied under it.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

from tally.dispatch.dispatcher import PlanKonflikt
from tally.dispatch.logbook import EntryKind, LogEntry
from tally.experiments.phase2 import fingerprint
from tally.mission import Mission, build_mission
from tally.planner.modell import Kassette, ModellFehler, Request, request_key
from tally.planner.plan import Weltwissen
from tally.planner.planer import Planer, PlanErgebnis
from tally.scenario import FLEETS
from tally.sim.human import Antwort, MenschFehler, Verhalten
from tally.sim.robot import FailureKind

LOGBUCH_LIMIT = 200
# 1: the MVP (a load on a dead robot was only reported). 2: since phase 7, with guided tasks for people and
# their answers. Recordings of version 1 are replayed with the behaviour of the MVP.
SITZUNG_VERSION = 2


class EingabeFehler(ValueError):
    """Something a person sent cannot be done; the message is shown to them."""


class _Antworten:
    """Back end that answers from the attempts recorded in a session (used when replaying)."""

    def __init__(self, versuche: list[dict[str, Any]]) -> None:
        self._antworten = {request_key(versuch["request"]): str(versuch["antwort"]) for versuch in versuche}

    def chat(self, request: Request) -> str:
        try:
            return self._antworten[request_key(request)]
        except KeyError as exc:
            raise ModellFehler("die Sitzung enthält keine Antwort auf diese Anfrage") from exc


class Leitstand:
    def __init__(
        self,
        seed: int = 0,
        *,
        planer: Planer | None = None,
        flotte: str = "standard",
        menschen: str = "bildschirm",
        aufgaben_fuer_menschen: bool = True,
        bremse: bool = False,
    ) -> None:
        """``menschen`` says who answers the tasks given to people: ``"bildschirm"`` (the buttons on the
        screen; only the body is simulated) or ``"selbst"`` (the simulated people answer by themselves).
        With ``bremse`` a session running faster than real time falls back to real time whenever a task is
        offered to a person who answers on the screen."""
        if flotte not in FLEETS:
            raise EingabeFehler(f"unbekannte Flotte {flotte!r}; bekannt: {', '.join(sorted(FLEETS))}")
        try:
            verhalten = Verhalten(menschen)
        except ValueError as exc:
            raise EingabeFehler(
                f"unbekanntes Verhalten der Menschen {menschen!r}; bekannt: bildschirm, selbst"
            ) from exc
        self.seed = seed
        self.planer = planer
        self.flotte = flotte
        self.menschen = verhalten.value
        self.aufgaben_fuer_menschen = aufgaben_fuer_menschen
        self.mission: Mission = build_mission(
            seed,
            with_failure=False,
            goal=None,
            fleet=FLEETS[flotte],
            human_tasks=aufgaben_fuer_menschen,
            verhalten=verhalten,
        )
        self.lock = threading.RLock()
        self.tempo = 1.0
        self.pausiert = False
        self.bremse = bremse
        self.hinweis = ""  # a short note for the screen (why the tempo changed)
        self._neues_angebot = False
        self.mission.dispatcher.logbook.listen(self._beobachte)
        self.eingaben: list[dict[str, Any]] = []
        self.planung: dict[str, Any] = {"status": "bereit", "text": "", "meldung": ""}
        self._welt_bei_anfrage: dict[int, Weltwissen] = {}
        self._naechste_anfrage = 1
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._planer_threads: list[threading.Thread] = []

    # ------------------------------------------------------------------ time
    @property
    def jetzt(self) -> float:
        return self.mission.scene.sim.now

    def vor(self, bis_s: float) -> None:
        """Advance the simulation to ``bis_s`` (never backwards)."""
        with self.lock:
            if bis_s > self.jetzt:
                self.mission.run(bis_s)

    def _beobachte(self, entry: LogEntry) -> None:
        if self.bremse and entry.kind is EntryKind.MENSCH_AUFGABE:
            self._neues_angebot = self.menschen == Verhalten.BILDSCHIRM.value

    def bremse_bei_angebot(self) -> None:
        """A task was just offered to a person who answers on the screen: fall back to real time, so that
        the 120 s for the answer are 120 real seconds and not six."""
        with self.lock:
            if not self._neues_angebot:
                return
            self._neues_angebot = False
            if self.tempo > 1.0:
                self.tempo = 1.0
                self.hinweis = "Tempo auf 1× gestellt: Eine Aufgabe wartet auf Antwort."

    def starte(self, takt_s: float = 0.05, clock: Callable[[], float] = time.monotonic) -> None:
        """Let the simulation follow real time (times :attr:`tempo`) in a background thread."""
        if self._thread is not None:
            return

        def loop() -> None:
            last = clock()
            while not self._stop.wait(takt_s):
                now = clock()
                with self.lock:
                    if not self.pausiert:
                        self.vor(self.jetzt + (now - last) * self.tempo)
                        self.bremse_bei_angebot()
                last = now

        self._thread = threading.Thread(target=loop, name="tally-simulation", daemon=True)
        self._thread.start()

    def stoppe(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5.0)
        for thread in self._planer_threads:
            thread.join(timeout=5.0)

    def setze_tempo(self, faktor: float | None = None, pausiert: bool | None = None) -> None:
        with self.lock:
            if faktor is not None:
                if not 0.1 <= faktor <= 100.0:
                    raise EingabeFehler("Das Tempo muss zwischen 0,1 und 100 liegen.")
                self.tempo = float(faktor)
                self.hinweis = ""
            if pausiert is not None:
                self.pausiert = bool(pausiert)

    # ------------------------------------------------------------------ goals in plain language
    def ziel_anfragen(self, text: str) -> int:
        """Note that a goal was typed now; returns its request number. The world as it is now is what the
        planner will be told."""
        text = text.strip()
        if not text:
            raise EingabeFehler("Bitte ein Ziel eingeben.")
        if len(text) > 500:
            raise EingabeFehler("Das Ziel ist zu lang (höchstens 500 Zeichen).")
        with self.lock:
            nummer = self._naechste_anfrage
            self._naechste_anfrage += 1
            self._welt_bei_anfrage[nummer] = self.mission.dispatcher.weltwissen()
            self.eingaben.append({"art": "ziel_anfrage", "t": self.jetzt, "anfrage": nummer, "text": text})
            self.planung = {
                "status": "arbeitet",
                "text": text,
                "meldung": "Das Sprachmodell übersetzt das Ziel …",
            }
            return nummer

    def ziel_planen(self, nummer: int, text: str, planer: Planer) -> PlanErgebnis | ModellFehler:
        """Ask the planner (outside the lock). A model that cannot be reached is returned, not raised."""
        welt = self._welt_bei_anfrage[nummer]
        try:
            return planer.plane(text, welt)
        except ModellFehler as exc:
            return exc

    def ziel_anwenden(self, nummer: int, text: str, ergebnis: PlanErgebnis | ModellFehler) -> None:
        """Hand the planner's result to the dispatcher at the current simulation time and record it."""
        with self.lock:
            dispatcher = self.mission.dispatcher
            eingabe: dict[str, Any] = {
                "art": "ziel_antwort",
                "t": self.jetzt,
                "anfrage": nummer,
                "text": text,
            }
            if isinstance(ergebnis, ModellFehler):
                eingabe["modell_fehler"] = str(ergebnis)
                dispatcher.reject_goal(
                    text,
                    f"das Sprachmodell nicht antworten konnte ({ergebnis})",
                    "Bitte später erneut versuchen.",
                )
                self.planung = {"status": "fehler", "text": text, "meldung": str(ergebnis)}
            else:
                eingabe["modell"] = ergebnis.modell
                eingabe["versuche"] = [
                    {"request": v.request, "antwort": v.antwort} for v in ergebnis.versuche
                ]
                konflikt: str | None = None
                if ergebnis.verstanden:
                    try:
                        goal = dispatcher.submit_plan(
                            text,
                            ergebnis.schritte,
                            quelle=f"das Sprachmodell {ergebnis.modell}",
                            frist=ergebnis.frist,
                        )
                        self.planung = {
                            "status": "bereit",
                            "text": text,
                            "meldung": f"Angenommen als Ziel {goal.id}.",
                        }
                    except PlanKonflikt as exc:
                        konflikt = str(exc)
                if not ergebnis.verstanden or konflikt is not None:
                    grund = konflikt or ergebnis.grund
                    rueckfrage = (
                        "Das passt nicht zur aktuellen Lage. Bitte das Ziel anpassen."
                        if konflikt
                        else ergebnis.rueckfrage
                    )
                    dispatcher.reject_goal(text, grund, rueckfrage)
                    self.planung = {"status": "rueckfrage", "text": text, "meldung": rueckfrage}
            self.eingaben.append(eingabe)
            self._welt_bei_anfrage.pop(nummer, None)

    def ziel(self, text: str) -> int:
        """Live: note the goal, ask the model in the background, apply its answer when it arrives."""
        if self.planer is None:
            raise EingabeFehler("Es ist kein Sprachmodell eingerichtet.")
        planer = self.planer
        nummer = self.ziel_anfragen(text)
        text = text.strip()

        def work() -> None:
            self.ziel_anwenden(nummer, text, self.ziel_planen(nummer, text, planer))

        thread = threading.Thread(target=work, name=f"tally-planer-{nummer}", daemon=True)
        self._planer_threads.append(thread)
        thread.start()
        return nummer

    # ------------------------------------------------------------------ other inputs
    def erlaubnis(self, freigabe_id: str, erteilt: bool, wer: str) -> None:
        wer = wer.strip() or "Leitstand"
        with self.lock:
            dispatcher = self.mission.dispatcher
            try:
                if erteilt:
                    dispatcher.erlaube(freigabe_id, wer)
                else:
                    dispatcher.verweigere(freigabe_id, wer)
            except KeyError as exc:
                raise EingabeFehler(f"Die Erlaubnis-Anfrage {freigabe_id} gibt es nicht.") from exc
            except ValueError as exc:
                raise EingabeFehler(str(exc)) from exc
            self.eingaben.append(
                {
                    "art": "erlaubnis",
                    "t": self.jetzt,
                    "freigabe": freigabe_id,
                    "erteilt": bool(erteilt),
                    "wer": wer,
                }
            )

    def ausfall(self, robot: str, art: str = "silent") -> None:
        """Make a robot break down now (for demonstrations; the dispatcher is not told)."""
        with self.lock:
            robots = self.mission.scene.robots
            if robot not in robots:
                raise EingabeFehler(f"Den Roboter {robot} gibt es nicht.")
            try:
                kind = FailureKind(art)
            except ValueError as exc:
                raise EingabeFehler("Die Art des Ausfalls muss 'silent' oder 'fatal' sein.") from exc
            if robots[robot].failed is not None:
                raise EingabeFehler(f"{robot} ist bereits ausgefallen.")
            robots[robot].fail(kind)
            self.eingaben.append(
                {"art": "ausfall", "t": self.jetzt, "robot": robot, "ausfallart": kind.value}
            )

    def mensch_antwort(self, mensch: str, task: str, antwort: str, grund: str = "") -> None:
        """A person's answer to a task, pressed on the screen: "angenommen", "erledigt" or "geht_nicht".

        The answer goes through the simulated person, as if pressed on their own device: "erledigt" is
        refused until the crate really stands in a bay, "geht nicht" once it is in the person's hands.
        """
        with self.lock:
            humans = self.mission.scene.humans
            if mensch not in humans:
                raise EingabeFehler(f"Den Menschen {mensch} gibt es nicht.")
            try:
                gegeben = Antwort(antwort)
                humans[mensch].antworte(task, gegeben, grund.strip())
            except MenschFehler as exc:
                raise EingabeFehler(str(exc)) from exc
            except ValueError as exc:
                raise EingabeFehler(
                    "Die Antwort muss 'angenommen', 'erledigt' oder 'geht_nicht' sein."
                ) from exc
            self.eingaben.append(
                {
                    "art": "mensch_antwort",
                    "t": self.jetzt,
                    "mensch": mensch,
                    "task": task,
                    "antwort": gegeben.value,
                    "grund": grund.strip(),
                }
            )

    # ------------------------------------------------------------------ what the screen shows
    def zustand(self) -> dict[str, Any]:
        with self.lock:
            snapshot = self.mission.dispatcher.snapshot()
            logbook = snapshot["logbook"]
            snapshot["logbookTotal"] = len(logbook)
            snapshot["logbook"] = logbook[-LOGBUCH_LIMIT:]
            snapshot["tempo"] = self.tempo
            snapshot["pausiert"] = self.pausiert
            snapshot["planung"] = dict(self.planung)
            snapshot["modell"] = self.planer.modell if self.planer is not None else None
            snapshot["seed"] = self.seed
            snapshot["menschen"] = self.menschen
            snapshot["hinweis"] = self.hinweis
            return snapshot

    def karte(self) -> dict[str, Any]:
        return self.mission.scene.site.to_dict()

    def fingerabdruck(self) -> str:
        with self.lock:
            return fingerprint(self.mission)

    def sitzung(self) -> dict[str, Any]:
        """Everything needed to replay this session exactly."""
        with self.lock:
            return {
                "version": SITZUNG_VERSION,
                "seed": self.seed,
                "flotte": self.flotte,
                "menschen": self.menschen,
                "aufgaben_fuer_menschen": self.aufgaben_fuer_menschen,
                "ende_t": self.jetzt,
                "eingaben": [dict(eingabe) for eingabe in self.eingaben],
                "fingerabdruck": fingerprint(self.mission),
                "logbuch_eintraege": len(self.mission.dispatcher.logbook),
            }


def spiele_nach(sitzung: dict[str, Any]) -> Leitstand:
    """Replay a recorded session in virtual time and return the control room in its final state."""
    version = sitzung.get("version")
    if version not in (1, SITZUNG_VERSION):
        raise EingabeFehler(f"unbekannte Sitzungs-Version {version!r}")
    leitstand = Leitstand(
        int(sitzung["seed"]),
        flotte=str(sitzung.get("flotte", "standard")),
        menschen=str(sitzung.get("menschen", "bildschirm")),
        aufgaben_fuer_menschen=version != 1 and bool(sitzung.get("aufgaben_fuer_menschen", True)),
    )
    for eingabe in sitzung["eingaben"]:
        leitstand.vor(float(eingabe["t"]))
        art = eingabe["art"]
        if art == "ziel_anfrage":
            nummer = leitstand.ziel_anfragen(eingabe["text"])
            if nummer != eingabe["anfrage"]:
                raise EingabeFehler("die Sitzung zählt ihre Ziel-Anfragen nicht fortlaufend")
        elif art == "ziel_antwort":
            ergebnis: PlanErgebnis | ModellFehler
            if "modell_fehler" in eingabe:
                ergebnis = ModellFehler(eingabe["modell_fehler"])
            else:
                planer = Planer(_Antworten(eingabe["versuche"]), eingabe["modell"])
                ergebnis = leitstand.ziel_planen(eingabe["anfrage"], eingabe["text"], planer)
            leitstand.ziel_anwenden(eingabe["anfrage"], eingabe["text"], ergebnis)
        elif art == "erlaubnis":
            leitstand.erlaubnis(eingabe["freigabe"], eingabe["erteilt"], eingabe["wer"])
        elif art == "ausfall":
            leitstand.ausfall(eingabe["robot"], eingabe["ausfallart"])
        elif art == "mensch_antwort":
            leitstand.mensch_antwort(
                eingabe["mensch"], eingabe["task"], eingabe["antwort"], eingabe.get("grund", "")
            )
        else:
            raise EingabeFehler(f"unbekannte Eingabe {art!r} in der Sitzung")
    leitstand.vor(float(sitzung["ende_t"]))
    return leitstand


def kassetten_planer(modell: str, kassette: Kassette) -> Planer:
    """A planner that only replays recorded answers (for demonstrations and tests without a model)."""
    from tally.planner.modell import Wiedergabe

    return Planer(Wiedergabe(kassette), modell)
