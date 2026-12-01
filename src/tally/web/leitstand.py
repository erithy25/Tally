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
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

from tally.dispatch.dispatcher import PlanKonflikt
from tally.dispatch.logbook import EntryKind, LogEntry
from tally.experiments.phase2 import fingerprint
from tally.mission import Mission, build_mission
from tally.planner.modell import Kassette, ModellFehler, Request, request_key
from tally.planner.plan import Weltwissen
from tally.planner.planer import Planer, PlanErgebnis
from tally.scenario import FLEETS
from tally.sim.human import Antwort, MenschFehler, Verhalten
from tally.sim.robot import FailureKind, RobotSpec

if TYPE_CHECKING:
    from tally.mqtt.bruecke import Bruecke
    from tally.mqtt.client import MqttClient

# A foreign robot must report its state at least every 30 s (VDA 5050). Tally's own robots do so every 5 s,
# and the dispatcher treats 12 s of silence as a breakdown; for foreign robots that would be a false alarm.
FREMD_STATE_TIMEOUT_S = 45.0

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
        umlagern: bool = True,
        fremde: Sequence[RobotSpec] = (),
        vorrang_umgelagert: bool = True,
    ) -> None:
        """``menschen`` says who answers the tasks given to people: ``"bildschirm"`` (the buttons on the
        screen; only the body is simulated) or ``"selbst"`` (the simulated people answer by themselves).
        With ``bremse`` a session running faster than real time falls back to real time whenever a task is
        offered to a person who answers on the screen.

        ``fremde`` switches to leading robots that are not simulated here (phase 10): they talk over a real
        MQTT broker (call :meth:`verbinde`). There are then no simulated robots and no people, and time
        runs at real speed only."""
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
        self.fremde = tuple(fremde)
        self.bruecke: Bruecke | None = None
        if self.fremde:  # no simulated robots, no people: nobody here could see a foreign robot coming
            aufgaben_fuer_menschen = False
        self.aufgaben_fuer_menschen = aufgaben_fuer_menschen
        self.umlagern = umlagern and aufgaben_fuer_menschen
        self.mission: Mission = build_mission(
            seed,
            with_failure=False,
            goal=None,
            fleet=() if self.fremde else FLEETS[flotte],
            fremde=self.fremde,
            people=() if self.fremde else None,
            state_timeout_s=FREMD_STATE_TIMEOUT_S if self.fremde else 12.0,
            human_tasks=aufgaben_fuer_menschen,
            relocation=self.umlagern,
            prefer_relocated=vorrang_umgelagert,
            verhalten=verhalten,
        )
        self.vorrang_umgelagert = vorrang_umgelagert
        self.lock = threading.RLock()
        self.tempo = 1.0
        self.pausiert = False
        self.bremse = bremse
        self.hinweis = ""  # a short note for the screen (why the tempo changed)
        # Loading the language model at start (phase 8). "bereit" unless somebody starts loading.
        self._laden: dict[str, Any] = {"status": "bereit", "meldung": "", "erwartet_s": 0.0}
        self._laden_seit: float | None = None
        self._laden_uhr: Callable[[], float] = time.monotonic
        self._lade_thread: threading.Thread | None = None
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
        if self._lade_thread is not None:
            self._lade_thread.join(timeout=1.0)
        for thread in self._planer_threads:
            thread.join(timeout=5.0)

    def verbinde(self, client: MqttClient) -> Bruecke:
        """Couple the foreign robots of this session to a (connected) MQTT client."""
        from tally.mqtt.bruecke import Bruecke

        if not self.fremde:
            raise EingabeFehler("Diese Sitzung führt keine fremden Roboter.")
        self.bruecke = Bruecke(self.mission.scene.bus, client, self.fremde, self.lock)
        self.bruecke.start()  # takes the lock itself where it needs it
        return self.bruecke

    def setze_tempo(self, faktor: float | None = None, pausiert: bool | None = None) -> None:
        if self.fremde and ((faktor is not None and faktor != 1.0) or pausiert):
            raise EingabeFehler(
                "Mit einem fremden Roboter läuft Tally nur in echter Zeit (Tempo 1, ohne Pause)."
            )
        with self.lock:
            if faktor is not None:
                if not 0.1 <= faktor <= 100.0:
                    raise EingabeFehler("Das Tempo muss zwischen 0,1 und 100 liegen.")
                self.tempo = float(faktor)
                self.hinweis = ""
            if pausiert is not None:
                self.pausiert = bool(pausiert)

    # ------------------------------------------------------------------ loading the language model
    def lade_modell_einmal(
        self,
        lader: Callable[[], object],
        *,
        erwartet_s: float = 90.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> bool:
        """One attempt to load the language model (``lader`` returns when it is in memory, or raises
        :class:`ModellFehler`). While it runs the screen shows a loading bar; goals are not accepted.
        ``True`` if the model is ready afterwards."""
        with self.lock:
            if self._laden["status"] != "laedt":
                self._laden_seit = clock()
            self._laden_uhr = clock
            self._laden = {
                "status": "laedt",
                "meldung": self._laden["meldung"] if self._laden["status"] == "fehler" else "",
                "erwartet_s": float(erwartet_s),
            }
        try:
            lader()
        except ModellFehler as exc:
            with self.lock:
                self._laden = {
                    "status": "fehler",
                    "meldung": _lade_hilfe(
                        exc, self.planer.modell if self.planer is not None else "qwen3:8b"
                    ),
                    "erwartet_s": float(erwartet_s),
                }
            return False
        with self.lock:
            dauer = clock() - self._laden_seit if self._laden_seit is not None else 0.0
            self._laden = {
                "status": "bereit",
                "meldung": "",
                "erwartet_s": float(erwartet_s),
                "dauer_s": dauer,
            }
            self._laden_seit = None
        return True

    def lade_modell(
        self, lader: Callable[[], object], *, erwartet_s: float = 90.0, pause_s: float = 5.0
    ) -> None:
        """Load the language model in the background, trying again every ``pause_s`` until it works (Ollama
        may be started later, the model may be pulled later)."""
        if self._lade_thread is not None:
            return
        with self.lock:
            self._laden_seit = time.monotonic()
            self._laden = {"status": "laedt", "meldung": "", "erwartet_s": float(erwartet_s)}

        def loop() -> None:
            while not self._stop.is_set():
                if self.lade_modell_einmal(lader, erwartet_s=erwartet_s):
                    return
                self._stop.wait(pause_s)

        self._lade_thread = threading.Thread(target=loop, name="tally-modell-laden", daemon=True)
        self._lade_thread.start()

    def modell_laden(self) -> dict[str, Any]:
        """What the screen shows about loading: state, seconds so far, and the estimated share done.

        Ollama reports no progress while it loads a model, so the share is an estimate from the time passed
        (never more than 95 % before the model is really there)."""
        with self.lock:
            stand = dict(self._laden)
            seit = self._laden_uhr() - self._laden_seit if self._laden_seit is not None else 0.0
        erwartet = float(stand.get("erwartet_s") or 0.0)
        stand["seit_s"] = round(max(0.0, seit), 1)
        if stand["status"] == "bereit":
            stand["anteil"] = 1.0
        else:
            stand["anteil"] = round(min(0.95, seit / erwartet), 3) if erwartet > 0 else 0.0
        return stand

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
        with self.lock:
            laden = self._laden["status"]
        if laden == "laedt":
            raise EingabeFehler("Das Sprachmodell wird noch geladen. Bitte einen Moment warten.")
        if laden == "fehler":
            raise EingabeFehler(str(self._laden["meldung"]))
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
            snapshot["modellLaden"] = self.modell_laden()
            snapshot["fremde"] = [spec.serial_number for spec in self.fremde]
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
                "umlagern": self.umlagern,
                "vorrang_umgelagert": self.vorrang_umgelagert,
                "fremde": [spec.serial_number for spec in self.fremde],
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
    if sitzung.get("fremde"):
        raise EingabeFehler(
            "Eine Sitzung mit einem fremden Roboter lief in echter Zeit und lässt sich nicht nachspielen."
        )
    leitstand = Leitstand(
        int(sitzung["seed"]),
        flotte=str(sitzung.get("flotte", "standard")),
        menschen=str(sitzung.get("menschen", "bildschirm")),
        aufgaben_fuer_menschen=version != 1 and bool(sitzung.get("aufgaben_fuer_menschen", True)),
        # recordings made before phase 9 have no such entry: then crates in a blocked bay were only reported
        umlagern=bool(sitzung.get("umlagern", False)),
        # recordings made before phase 9b have no such entry: then relocated crates had no priority
        vorrang_umgelagert=bool(sitzung.get("vorrang_umgelagert", False)),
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


def _lade_hilfe(exc: ModellFehler, modell: str) -> str:
    """Why the language model is not there, and what to do about it, in one sentence for the screen."""
    text = str(exc)
    if "nicht erreichbar" in text:
        return (
            "Das Sprachmodell ist nicht erreichbar: Ollama läuft nicht. Bitte Ollama starten; "
            "Tally versucht es alle paar Sekunden erneut."
        )
    if "not found" in text or "nicht gefunden" in text:
        return (
            f"Das Sprachmodell {modell} ist auf diesem Rechner noch nicht vorhanden. Bitte einmal mit "
            f"Internet „ollama pull {modell}“ ausführen; Tally versucht es alle paar Sekunden erneut."
        )
    return (
        f"Das Sprachmodell konnte nicht geladen werden ({text}). Tally versucht es alle paar Sekunden erneut."
    )


def kassetten_planer(modell: str, kassette: Kassette) -> Planer:
    """A planner that only replays recorded answers (for demonstrations and tests without a model)."""
    from tally.planner.modell import Wiedergabe

    return Planer(Wiedergabe(kassette), modell)
