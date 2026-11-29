"""Phase 3 measurement: how well a local language model translates German goals into plans.

    python -m tally.experiments.phase3 --satz entwicklung            # tune the prompt on these 10 only
    python -m tally.experiments.phase3 --satz test --zweimal         # the 30 held-out goals, asked twice
    python -m tally.experiments.phase3 --satz test --modell qwen3:4b
    python -m tally.experiments.phase3 --satz test --wiedergabe      # from recorded answers, no model needed

Every answer is recorded in a cassette next to the planner (``src/tally/planner/cassettes``), so tests and the
virtual-time mode can replay it. ``--zweimal`` asks every goal a second time without the cassette and checks
that the answer is character-identical (determinism of the model with temperature 0 and a fixed seed).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Sequence
from importlib import resources
from pathlib import Path
from typing import Any

from tally.dispatch.dispatcher import Dispatcher
from tally.mission import build_mission
from tally.planner.modell import Aufnahme, Backend, Kassette, OllamaBackend, Wiedergabe
from tally.planner.plan import Weltwissen, gleicher_plan
from tally.planner.planer import HAUPTMODELL, Planer, as_dict

KASSETTEN = Path(str(resources.files("tally.planner"))) / "cassettes"


def kassette_fuer(modell: str) -> Kassette:
    return Kassette(KASSETTEN / f"{modell.replace(':', '-')}.json")


def lade_ziele(satz: str) -> list[dict[str, Any]]:
    name = {"test": "testziele.json", "entwicklung": "entwicklungsziele.json"}[satz]
    text = resources.files("tally.planner").joinpath("data", name).read_text(encoding="utf-8")
    ziele: list[dict[str, Any]] = json.loads(text)["ziele"]
    return ziele


def standard_welt() -> Weltwissen:
    """The planner's knowledge at the start of the standard scene (eight crates in Halle 2)."""
    dispatcher: Dispatcher = build_mission(0, with_failure=False, goal=None).dispatcher
    return dispatcher.weltwissen()


def bewerte(
    planer: Planer,
    ziele: Sequence[dict[str, Any]],
    welt: Weltwissen,
    ollama: OllamaBackend | None,
    zweimal: bool,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for ziel in ziele:
        started = time.perf_counter()
        ergebnis = planer.plane(ziel["text"], welt)
        seconds = time.perf_counter() - started
        richtig = ergebnis.verstanden == ziel["verstanden"] and (
            not ergebnis.verstanden or gleicher_plan(ergebnis.schritte, ziel["schritte"])
        )
        row = {
            "nr": ziel["nr"],
            "richtig": richtig,
            "erwartet": ziel["schritte"],
            "sekunden": round(seconds, 1),
            **as_dict(ergebnis),
        }
        if zweimal and ollama is not None:
            row["wiederholung_gleich"] = all(
                ollama.chat(versuch.request) == versuch.antwort for versuch in ergebnis.versuche
            )
        rows.append(row)
        print(
            f"{'ok ' if richtig else 'FALSCH'} {ziel['nr']:>2} {ziel['text']!r} -> {row['schritte'] or row['rueckfrage']}",
            file=sys.stderr,
        )
    nicht_ausfuehrbar = [row for row, ziel in zip(rows, ziele, strict=True) if not ziel["verstanden"]]
    summary: dict[str, Any] = {
        "modell": planer.modell,
        "ziele": len(rows),
        "richtig": sum(1 for row in rows if row["richtig"]),
        "falsch": [row["nr"] for row in rows if not row["richtig"]],
        "nicht_ausfuehrbar": len(nicht_ausfuehrbar),
        "nicht_ausfuehrbar_ohne_aufgabe": sum(1 for row in nicht_ausfuehrbar if not row["verstanden"]),
        "erste_antwort_gueltig": sum(1 for row in rows if row["erste_antwort_gueltig"]),
        "zweiter_versuch_noetig": [row["nr"] for row in rows if row["versuche"] > 1],
        "riskant_laut_modell": [row["nr"] for row in rows if any(row["riskant_laut_modell"])],
        "sekunden_median": sorted(row["sekunden"] for row in rows)[len(rows) // 2],
        "sekunden_max": max(row["sekunden"] for row in rows),
    }
    if zweimal and ollama is not None:
        summary["wiederholung_gleich"] = sum(1 for row in rows if row.get("wiederholung_gleich"))
    return {"summary": summary, "rows": rows}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--satz", choices=("test", "entwicklung"), default="test")
    parser.add_argument("--modell", default=HAUPTMODELL)
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--wiedergabe", action="store_true", help="only replay recorded answers")
    parser.add_argument("--zweimal", action="store_true", help="ask the live model twice and compare")
    parser.add_argument("--ohne-kassette", action="store_true", help="ask the live model, record nothing")
    args = parser.parse_args(argv)
    kassette = kassette_fuer(args.modell)
    ollama: OllamaBackend | None = None
    backend: Backend
    if args.wiedergabe:
        backend = Wiedergabe(kassette)
    else:
        ollama = OllamaBackend(args.host)
        print(f"Ollama {ollama.version()}, Modell {args.modell}", file=sys.stderr)
        backend = ollama if args.ohne_kassette else Aufnahme(ollama, kassette)
    result = bewerte(
        Planer(backend, args.modell), lade_ziele(args.satz), standard_welt(), ollama, args.zweimal
    )
    result["summary"]["satz"] = args.satz
    if not args.wiedergabe and not args.ohne_kassette:
        kassette.save()
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
