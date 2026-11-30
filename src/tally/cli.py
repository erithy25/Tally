"""Command line: ``tally demo`` runs one mission in simulation and prints map, logbook and summary."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from tally import timebase
from tally.dispatch.logbook import EntryKind
from tally.dispatch.tasks import TaskStatus
from tally.mission import Mission, build_mission
from tally.render import render_map
from tally.scenario import DEFAULT_FLEET
from tally.sim.failures import Failure
from tally.sim.robot import FailureKind

_KIND_TEXT = {FailureKind.SILENT: "stumm (sendet nichts mehr)", FailureKind.FATAL: "mit Fehlermeldung"}


def _parse_failure(text: str) -> Failure:
    """``atlas-2@60`` or ``atlas-2@60:fatal``."""
    try:
        robot, rest = text.split("@", 1)
        at, _, kind = rest.partition(":")
        failure = Failure(robot, float(at), FailureKind(kind or "silent"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"erwartet ROBOTER@SEKUNDE[:silent|fatal], bekam {text!r}") from exc
    known = [spec.serial_number for spec in DEFAULT_FLEET]
    if failure.robot not in known:
        raise argparse.ArgumentTypeError(
            f"unbekannter Roboter {failure.robot!r}; bekannt: {', '.join(known)}"
        )
    return failure


def _summary(mission: Mission, end_s: float) -> str:
    dispatcher = mission.dispatcher
    tasks = list(dispatcher.board)
    done = sum(1 for task in tasks if task.status is TaskStatus.ERLEDIGT)
    blocked = [task for task in tasks if task.status is TaskStatus.BLOCKIERT]
    open_ = [task for task in tasks if not task.terminal]
    in_store = len(mission.scene.world.items_in_zone("Lager"))
    lines = [
        "Zusammenfassung",
        f"  Ende nach {end_s:.0f} simulierten Sekunden ({timebase.clock_text(end_s)} Uhr)",
        f"  Aufgaben: {done} erledigt, {len(blocked)} blockiert, {len(open_)} offen (von {len(tasks)})",
        f"  Kisten im Lager (tatsächlich, laut Simulation): {in_store} von {len(mission.scene.items)}",
    ]
    truth = {e["entity"]: e["t"] for e in mission.scene.trace.of_kind("robot_failed")}
    detected: set[str] = set()
    for entry in dispatcher.logbook.of_kind(EntryKind.AUSFALL):
        if entry.robot is None:
            continue
        detected.add(entry.robot)
        if entry.robot in truth:
            happened = truth[entry.robot]
            lines.append(
                f"  Ausfall {dispatcher.robots[entry.robot].name}: passiert bei {happened:.1f} s, "
                f"erkannt bei {entry.t:.1f} s (nach {entry.t - happened:.1f} s)"
            )
    for failure in mission.failures:
        if failure.robot in truth and failure.robot not in detected:
            lines.append(f"  Ausfall {failure.robot} bei {failure.at_s:.1f} s wurde NICHT erkannt")
    lines.append(
        f"  Neuvergaben: {len(dispatcher.logbook.of_kind(EntryKind.NEUVERGABE))}, "
        f"Umleitungen: {len(dispatcher.logbook.of_kind(EntryKind.UMLEITUNG))}, "
        f"Meldungen an den Menschen: {len(dispatcher.meldungen)}"
    )
    for aufgabe in dispatcher.aufgaben.values():
        wer = dispatcher.humans.get(aufgabe.angebote[-1].mensch, {}).get("name") if aufgabe.angebote else None
        line = f"  Aufgabe für einen Menschen: {aufgabe.task}, {aufgabe.status.value}"
        if aufgabe.erledigt_t is not None:
            line += f" durch {wer} nach {aufgabe.erledigt_t - aufgabe.angelegt_t:.0f} s"
        lines.append(line)
        if aufgabe.anleitung:
            lines.append(f"    „{aufgabe.anleitung}“")
    for task in blocked:
        lines.append(f"  blockiert: {task.id} ({task.title}), weil {task.note}")
    return "\n".join(lines)


def demo(args: argparse.Namespace) -> int:
    failures = args.ausfall if args.ausfall else None
    mission = build_mission(args.seed, with_failure=not args.kein_ausfall, failures=failures)
    site = mission.scene.site
    print(f"Tally Demo, Startwert {args.seed}. Ziel: Halle 2 räumen, alles ins Lager. Alles ist Simulation.")
    for failure in mission.failures:
        print(
            f"Geplanter Ausfall (der Einsatzleiter weiß davon nichts): {failure.robot} bei {failure.at_s:.1f} s, "
            f"{_KIND_TEXT[failure.kind]}"
        )
    stops = sorted({20.0, *(failure.at_s + 12.0 for failure in mission.failures)})
    for stop in stops:
        if stop < args.dauer:
            mission.run(stop)
            print()
            print(render_map(site, mission.dispatcher.snapshot()))
    end = mission.run_until_done(args.dauer)
    print()
    print(render_map(site, mission.dispatcher.snapshot()))
    print()
    print("Logbuch")
    print(mission.dispatcher.logbook.text())
    print()
    print(_summary(mission, end))
    print(
        f"  Fingerabdruck des Laufs: {mission.scene.trace.digest()[:16]} (gleicher Startwert ergibt denselben)"
    )
    return 0


def serve_command(args: argparse.Namespace) -> int:
    from tally.experiments.phase3 import kassette_fuer
    from tally.planner.modell import Aufnahme, Backend, ModellFehler, OllamaBackend, Wiedergabe
    from tally.planner.planer import Planer
    from tally.web.leitstand import Leitstand
    from tally.web.server import serve

    backend: Backend
    ollama: OllamaBackend | None = None
    if args.wiedergabe:
        backend = Wiedergabe(kassette_fuer(args.modell))
        quelle = f"gespeicherte Antworten von {args.modell} (kein Sprachmodell nötig)"
    else:
        # keep_alive -1: Ollama keeps the model in memory instead of dropping it after five idle minutes
        ollama = OllamaBackend(args.ollama, keep_alive=-1)
        try:
            version = ollama.version()
        except ModellFehler as exc:
            print(f"Hinweis: {exc}", file=sys.stderr)
            print(
                "Der Leitstand startet trotzdem; Ziele in normaler Sprache gehen erst, wenn Ollama läuft.",
                file=sys.stderr,
            )
            version = "nicht erreichbar"
        backend = Aufnahme(ollama, kassette_fuer(args.modell), reuse=False) if args.aufnehmen else ollama
        quelle = f"{args.modell} über Ollama {version} unter {args.ollama}"
    fremde = []
    mqtt = None
    if args.fremd:
        from tally.fremd import FremdFehler, broker_adresse, fremder_roboter
        from tally.mqtt.client import MqttClient, MqttFehler

        try:
            fremde = [fremder_roboter(args.fremd, start=args.fremd_start, profil=args.fremd_profil)]
            host, port = broker_adresse(args.broker)
            mqtt = MqttClient(host, port, client_id="tally-einsatzleiter")
            mqtt.connect()
        except (FremdFehler, MqttFehler) as exc:
            print(f"Abbruch: {exc}", file=sys.stderr)
            return 2
    leitstand = Leitstand(
        args.seed,
        planer=Planer(backend, args.modell),
        flotte=args.flotte,
        menschen=args.menschen,
        bremse=True,
        fremde=fremde,
    )
    if mqtt is not None:
        leitstand.verbinde(mqtt)
        print(
            f"Fremder Roboter {args.fremd} über den MQTT-Vermittler {args.broker}; Tally läuft in echter Zeit."
        )
    adresse = f"http://{args.host}:{args.port}"
    print(f"Tally Leitstand: {adresse}  (Sprachmodell: {quelle})")
    if fremde:
        print("Beenden mit Strg+C. Eine Sitzung mit einem fremden Roboter lässt sich nicht nachspielen.")
    else:
        print(
            "Beenden mit Strg+C. Die Sitzung lässt sich unter /api/sitzung abrufen und mit 'tally replay' nachspielen."
        )
    if ollama is not None:
        # Load the model now, so the first goal does not wait for it (cold start on the RTX 3060 Ti: 87 s).
        loader = ollama
        leitstand.lade_modell(lambda: loader.lade(args.modell), erwartet_s=args.ladezeit)
    serve(
        leitstand, args.port, args.host, on_ready=(lambda: oeffne_browser(adresse)) if args.oeffnen else None
    )
    return 0


def fremd_command(args: argparse.Namespace) -> int:
    from tally.fremd import FremdFehler, broker_adresse, fremder_roboter, probe

    try:
        spec = fremder_roboter(args.roboter, name=args.name, start=args.start, profil=args.profil)
        host, port = broker_adresse(args.broker)
    except FremdFehler as exc:
        print(f"Abbruch: {exc}", file=sys.stderr)
        return 2
    return probe(
        spec,
        host=host,
        port=port,
        kiste=args.kiste,
        nach=args.nach,
        dauer_s=args.dauer,
        ergebnis=args.ergebnis,
    )


def oeffne_browser(adresse: str) -> bool:
    """Open the control room in the default browser of this machine."""
    import webbrowser

    return webbrowser.open(adresse)


def replay_command(args: argparse.Namespace) -> int:
    import json

    from tally.web.leitstand import EingabeFehler, spiele_nach

    try:
        sitzung = json.loads(args.datei.read_text(encoding="utf-8"))
        leitstand = spiele_nach(sitzung)
    except (OSError, json.JSONDecodeError, EingabeFehler, KeyError) as exc:
        print(f"Die Sitzung konnte nicht nachgespielt werden: {exc}", file=sys.stderr)
        return 2
    print(leitstand.mission.dispatcher.logbook.text())
    print()
    nachgespielt = leitstand.fingerabdruck()
    gleich = nachgespielt == sitzung.get("fingerabdruck")
    print(f"Fingerabdruck der Aufzeichnung: {sitzung.get('fingerabdruck')}")
    print(f"Fingerabdruck nachgespielt:     {nachgespielt}")
    print("Ergebnis: identisch." if gleich else "Ergebnis: WEICHT AB.")
    return 0 if gleich else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tally", description="Tally: Offline-Einsatzleiter, in Simulation.")
    sub = parser.add_subparsers(dest="command", required=True)
    demo_parser = sub.add_parser("demo", help="eine Mission mit Ausfall durchspielen und das Logbuch zeigen")
    demo_parser.add_argument("--seed", type=int, default=5, help="Startwert (gleicher Wert = gleicher Lauf)")
    demo_parser.add_argument(
        "--dauer", type=float, default=3600.0, help="höchstens so viele simulierte Sekunden"
    )
    demo_parser.add_argument("--kein-ausfall", action="store_true", help="ohne Ausfall laufen lassen")
    demo_parser.add_argument(
        "--ausfall", type=_parse_failure, action="append", metavar="ROBOTER@SEKUNDE[:silent|fatal]",
        help="Ausfall selbst festlegen statt auswürfeln, z. B. atlas-2@60 oder mule-1@90:fatal (mehrfach möglich)",
    )  # fmt: skip
    demo_parser.set_defaults(run=demo)
    serve_parser = sub.add_parser("serve", help="den Leitstand im Browser starten (Karte, Aufgaben, Logbuch)")
    serve_parser.add_argument("--port", type=int, default=8765)
    serve_parser.add_argument(
        "--host", default="127.0.0.1", help="nur ändern, wenn andere Rechner zugreifen sollen"
    )
    serve_parser.add_argument("--seed", type=int, default=0, help="Startwert der Simulation")
    serve_parser.add_argument(
        "--modell", default="qwen3:8b", help="Sprachmodell in Ollama (für den Jetson: qwen3:4b)"
    )
    serve_parser.add_argument("--ollama", default="http://127.0.0.1:11434", help="Adresse des lokalen Ollama")
    serve_parser.add_argument(
        "--wiedergabe", action="store_true", help="kein Modell fragen, nur gespeicherte Antworten abspielen"
    )
    serve_parser.add_argument(
        "--aufnehmen", action="store_true", help="Antworten des Modells zusätzlich speichern"
    )
    serve_parser.add_argument(
        "--flotte",
        choices=("standard", "abnahme"),
        default="standard",
        help="standard: 4 Transporter, 1 Kontroll-Roboter; abnahme: 3 Transporter, 2 Kontroll-Roboter",
    )
    serve_parser.add_argument(
        "--oeffnen", action="store_true", help="den Leitstand nach dem Start im Browser öffnen"
    )
    serve_parser.add_argument(
        "--ladezeit",
        type=float,
        default=90.0,
        help="erwartete Ladezeit des Sprachmodells in Sekunden (nur für den Ladebalken; gemessen: 87 s kalt)",
    )
    serve_parser.add_argument(
        "--menschen",
        choices=("bildschirm", "selbst"),
        default="bildschirm",
        help="wer auf Aufgaben für Menschen antwortet: die Knöpfe am Bildschirm, oder die simulierten Menschen selbst",
    )
    serve_parser.add_argument(
        "--fremd",
        metavar="HERSTELLER/SERIENNUMMER",
        help="statt der simulierten Flotte einen fremden Roboter über MQTT führen (VDA 5050 3.0.0)",
    )
    serve_parser.add_argument("--fremd-start", default="P1", help="Knoten, auf dem der fremde Roboter steht")
    serve_parser.add_argument(
        "--fremd-profil", default="vda-5050-lib", help="Angaben, die sein Hersteller verlangt"
    )
    serve_parser.add_argument("--broker", default="127.0.0.1:1883", help="Adresse des MQTT-Vermittlers")
    serve_parser.set_defaults(run=serve_command)
    fremd_parser = sub.add_parser(
        "fremd",
        help="einem fremden Roboter über einen echten MQTT-Vermittler eine Aufgabe geben (VDA 5050 3.0.0)",
    )
    fremd_parser.add_argument("--roboter", required=True, metavar="HERSTELLER/SERIENNUMMER")
    fremd_parser.add_argument("--name", default="", help="Name des Roboters für Logbuch und Karte")
    fremd_parser.add_argument("--start", default="P1", help="Knoten, auf dem der Roboter steht")
    fremd_parser.add_argument(
        "--profil", default="vda-5050-lib", help="Angaben, die sein Hersteller verlangt"
    )
    fremd_parser.add_argument("--broker", default="127.0.0.1:1883", help="Adresse des MQTT-Vermittlers")
    fremd_parser.add_argument("--kiste", default="K1")
    fremd_parser.add_argument("--nach", default="Lager", help="Zielort der Kiste")
    fremd_parser.add_argument("--dauer", type=float, default=180.0, help="höchstens so viele Sekunden warten")
    fremd_parser.add_argument(
        "--ergebnis", type=Path, help="Datei für das Ergebnis mit allen Nachrichten (JSON)"
    )
    fremd_parser.set_defaults(run=fremd_command)
    replay_parser = sub.add_parser("replay", help="eine aufgezeichnete Sitzung ohne Wartezeit nachspielen")
    replay_parser.add_argument("datei", type=Path, help="Datei mit dem Inhalt von /api/sitzung")
    replay_parser.set_defaults(run=replay_command)
    args = parser.parse_args(argv)
    result: int = args.run(args)
    return result


if __name__ == "__main__":
    sys.exit(main())
