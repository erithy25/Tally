"""Phase 6 measurement: seconds per goal for the language model on a graphics card.

    python -m tally.experiments.phase6                    # 20 passes over the 30 test goals, qwen3:8b
    python -m tally.experiments.phase6 --durchlaeufe 1 --ausgabe probe.json    # a quick trial, decides nothing

Set-up and criteria: docs/phasen/phase-6-vorab.md. Every question goes to the live model with the settings of
phase 3 (temperature 0, seed 42); recorded answers answer nothing and are not overwritten. Before the first
pass the model is unloaded and loaded afresh by one question that is reported as the cold start. The run only
counts as a measurement on the graphics card if Ollama holds the whole model in video memory. A model that is
not computed on this machine (an Ollama cloud model) is refused, and so is a run in which the server returns
thinking text although every request switches thinking off, as in phase 3.

The result is written as UTF-8 JSON to ``--ausgabe`` (default ``docs/phasen/daten/phase6-gpu-<modell>.json``)
rather than to standard output, so that redirecting in a Windows shell cannot change the encoding.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from tally.experiments.phase3 import kassette_fuer, lade_ziele, standard_welt
from tally.planner.modell import Backend, Kassette, ModellFehler, OllamaBackend, Request
from tally.planner.plan import Weltwissen, gleicher_plan
from tally.planner.planer import HAUPTMODELL, SEED, Planer

SCHWELLE_S = 5.0  # H6.1 and H6.2: median and 95th percentile below this
DURCHLAEUFE = 20  # the pre-registered number of passes
SATZ = "test"  # the 30 held-out goals of phase 3
CPU_MEDIAN_S = 18.2  # phase 3, qwen3:8b on 4 CPU cores (docs/phasen/daten/phase3-test-qwen3-8b.json)


class Server(Backend, Protocol):
    """What the measurement needs from the model server besides answers."""

    def version(self) -> str: ...

    def geladen(self) -> list[dict[str, Any]]: ...

    def zeige(self, modell: str) -> dict[str, Any]: ...

    def entlade(self, modell: str) -> None: ...


class Stoppuhr:
    """Passes every question on and keeps what the server reported about it (token counts, durations)."""

    def __init__(self, inner: Backend) -> None:
        self.inner = inner
        self.anfragen: list[dict[str, Any]] = []

    def chat(self, request: Request) -> str:
        antwort = self.inner.chat(request)
        stats = getattr(self.inner, "last_stats", {})
        self.anfragen.append(dict(stats) if isinstance(stats, dict) else {})
        return antwort


def perzentil(werte: Sequence[float], prozent: int) -> float:
    """Nearest-rank percentile: the smallest value with at least ``prozent`` % of all values at or below it."""
    if not werte:
        raise ValueError("perzentil needs at least one value")
    if not 0 < prozent <= 100:
        raise ValueError("prozent must be in 1..100")
    geordnet = sorted(werte)
    rang = -(-prozent * len(geordnet) // 100)  # ceiling, in whole numbers
    return geordnet[rang - 1]


def gpu_anteil(geladen: Sequence[dict[str, Any]], modell: str) -> float | None:
    """Share of ``modell`` that the server holds in video memory (1.0 = all of it), None if it is not loaded."""
    for eintrag in geladen:
        if modell not in (eintrag.get("name"), eintrag.get("model")):
            continue
        size, vram = eintrag.get("size"), eintrag.get("size_vram")
        if isinstance(size, int) and size > 0 and isinstance(vram, int):
            return vram / size
    return None


def fremde_herkunft(modell: str, auskunft: dict[str, Any]) -> list[str]:
    """Signs that ``modell`` is not computed on this machine (an Ollama cloud model), empty if there are none."""
    zeichen = [
        f"{key}={value}" for key, value in sorted(auskunft.items()) if key.startswith("remote") and value
    ]
    if modell.endswith(("-cloud", ":cloud")):
        zeichen.append(f"Name {modell!r} bezeichnet ein Cloud-Modell")
    return zeichen


def grafikkarte() -> list[str] | None:
    """Name, memory and driver of the graphics cards as ``nvidia-smi`` reports them, None without it."""
    try:
        done = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.used,driver_version",
                "--format=csv,noheader",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return [line.strip() for line in done.stdout.splitlines() if line.strip()]


def messe_durchlauf(
    planer: Planer,
    uhr: Stoppuhr,
    ziele: Sequence[dict[str, Any]],
    welt: Weltwissen,
    durchlauf: int,
    kassette: Kassette | None,
    *,
    zeit: Callable[[], float] = time.perf_counter,
) -> list[dict[str, Any]]:
    """Ask every goal once. One row per goal: seconds from sentence to checked plan, and what came out."""
    rows: list[dict[str, Any]] = []
    for ziel in ziele:
        erste_anfrage = len(uhr.anfragen)
        started = zeit()
        ergebnis = planer.plane(ziel["text"], welt)
        sekunden = zeit() - started
        anfragen = uhr.anfragen[erste_anfrage:]
        tokens = sum(int(anfrage.get("eval_count", 0)) for anfrage in anfragen)
        rechenzeit_ns = sum(int(anfrage.get("eval_duration", 0)) for anfrage in anfragen)
        denktext = sum(int(anfrage.get("denktext_zeichen", 0)) for anfrage in anfragen)
        gespeichert = (
            kassette.get(ergebnis.versuche[0].request) if kassette is not None and ergebnis.versuche else None
        )
        rows.append(
            {
                "durchlauf": durchlauf,
                "nr": ziel["nr"],
                "sekunden": round(sekunden, 3),
                "richtig": ergebnis.verstanden == ziel["verstanden"]
                and (not ergebnis.verstanden or gleicher_plan(ergebnis.schritte, ziel["schritte"])),
                "verstanden": ergebnis.verstanden,
                "versuche": len(ergebnis.versuche),
                "ausgabe_tokens": tokens,
                "tokens_pro_s": round(tokens / (rechenzeit_ns / 1e9), 1) if rechenzeit_ns > 0 else None,
                "denktext_zeichen": denktext,
                "wie_kassette": None if gespeichert is None else gespeichert == ergebnis.versuche[0].antwort,
                "antwort": "\n".join(versuch.antwort for versuch in ergebnis.versuche),
            }
        )
    return rows


def fasse_zusammen(
    rows: Sequence[dict[str, Any]], *, ziele: int, durchlaeufe: int, gueltig: bool
) -> dict[str, Any]:
    """The numbers of the report. H6.1 and H6.2 are only decided by the complete, valid, pre-registered run."""
    if not rows:
        raise ValueError("no measurements")
    sekunden = [float(row["sekunden"]) for row in rows]
    median = statistics.median(sekunden)
    p95 = perzentil(sekunden, 95)
    vollstaendig = durchlaeufe == DURCHLAEUFE and len(rows) == durchlaeufe * ziele
    entscheidet = gueltig and vollstaendig

    def urteil(wert: float) -> str:
        if not entscheidet:
            return "nicht entschieden"
        return "bestätigt" if wert < SCHWELLE_S else "widerlegt"

    je_durchlauf = []
    for durchlauf in sorted({int(row["durchlauf"]) for row in rows}):
        eigene = [row for row in rows if row["durchlauf"] == durchlauf]
        je_durchlauf.append(
            {
                "durchlauf": durchlauf,
                "sekunden_median": round(statistics.median(float(row["sekunden"]) for row in eigene), 3),
                "sekunden_max": max(float(row["sekunden"]) for row in eigene),
                "richtig": sum(1 for row in eigene if row["richtig"]),
            }
        )
    antworten: dict[int, Counter[str]] = {}
    for row in rows:
        antworten.setdefault(int(row["nr"]), Counter())[str(row["antwort"])] += 1
    erster = [row for row in rows if row["durchlauf"] == je_durchlauf[0]["durchlauf"]]
    je_ziel = {
        nr: statistics.median(float(row["sekunden"]) for row in rows if row["nr"] == nr) for nr in antworten
    }
    tempo = [float(row["tokens_pro_s"]) for row in rows if row["tokens_pro_s"] is not None]
    return {
        "messungen": len(rows),
        "ziele": ziele,
        "durchlaeufe": durchlaeufe,
        "gueltig_als_gpu_messung": gueltig,
        "vollstaendig_wie_festgelegt": vollstaendig,
        "schwelle_s": SCHWELLE_S,
        "sekunden_median": round(median, 3),
        "sekunden_p95": round(p95, 3),
        "sekunden_mittel": round(statistics.fmean(sekunden), 3),
        "sekunden_min": min(sekunden),
        "sekunden_max": max(sekunden),
        "unter_schwelle": sum(1 for wert in sekunden if wert < SCHWELLE_S),
        "h6_1_median_unter_schwelle": urteil(median),
        "h6_2_p95_unter_schwelle": urteil(p95),
        "faktor_gegen_cpu_median": round(CPU_MEDIAN_S / median, 1) if median > 0 else None,
        "tokens_pro_s_median": round(statistics.median(tempo), 1) if tempo else None,
        "zweiter_versuch_noetig": sum(1 for row in rows if row["versuche"] > 1),
        "richtig_je_durchlauf": [eintrag["richtig"] for eintrag in je_durchlauf],
        "falsch": sorted({int(row["nr"]) for row in rows if not row["richtig"]}),
        "ziele_mit_immer_gleicher_antwort": sum(1 for zaehler in antworten.values() if len(zaehler) == 1),
        "ziele_mit_abweichender_antwort": sorted(nr for nr, zaehler in antworten.items() if len(zaehler) > 1),
        "wie_kassette_in_durchlauf_1": sum(1 for row in erster if row["wie_kassette"]),
        "anfragen_wie_phase_3_in_durchlauf_1": sum(1 for row in erster if row["wie_kassette"] is not None),
        "antworten_mit_denktext": sum(1 for row in rows if row.get("denktext_zeichen", 0) > 0),
        "ausgabe_tokens_median": statistics.median(int(row["ausgabe_tokens"]) for row in rows),
        "ausgabe_tokens_max": max(int(row["ausgabe_tokens"]) for row in rows),
        "langsamste_ziele": [
            {"nr": nr, "sekunden_median": round(wert, 3)}
            for nr, wert in sorted(je_ziel.items(), key=lambda item: (-item[1], item[0]))[:5]
        ],
        "je_durchlauf": je_durchlauf,
    }


def messe(
    server: Server,
    modell: str,
    ziele: Sequence[dict[str, Any]],
    welt: Weltwissen,
    *,
    durchlaeufe: int = DURCHLAEUFE,
    kassette: Kassette | None = None,
    auch_ohne_gpu: bool = False,
    zeit: Callable[[], float] = time.perf_counter,
    melde: Callable[[str], None] = lambda text: None,
) -> dict[str, Any]:
    """The whole measurement: cold start, check of the video memory, ``durchlaeufe`` passes, summary.

    Raises :class:`ModellFehler` if the server cannot be asked at all or (without ``auch_ohne_gpu``) does not
    hold the whole model in video memory. A failure in the middle of the passes ends the run early; what was
    measured until then is returned with ``abgebrochen`` set and decides nothing.
    """
    if durchlaeufe < 1:
        raise ValueError("durchlaeufe must be >= 1")
    if not ziele:
        raise ValueError("no goals to measure")
    umgebung: dict[str, Any] = {
        "datum": datetime.now(UTC).isoformat(timespec="seconds"),
        "betriebssystem": platform.platform(),
        "prozessor": platform.processor() or platform.machine(),
        "python": platform.python_version(),
        "ollama": server.version(),
        "modell": modell,
        "seed": SEED,
        "grafikkarte_vorher": grafikkarte(),
    }
    uhr = Stoppuhr(server)
    planer = Planer(uhr, modell)

    auskunft = server.zeige(modell)
    fremd = fremde_herkunft(modell, auskunft)
    if fremd:
        raise ModellFehler(
            f"{modell} wird nicht auf diesem Rechner gerechnet ({'; '.join(fremd)}). "
            "Gemessen wird nur ein lokales Modell."
        )
    details = auskunft.get("details")
    umgebung["herkunft"] = {
        "lokal": True,
        "details": details if isinstance(details, dict) else None,
        "faehigkeiten": auskunft.get("capabilities"),
    }
    anfrage = planer.request(ziele[0]["text"], welt)
    umgebung["denkmodus"] = {"think_in_der_anfrage": anfrage.get("think"), "optionen": anfrage.get("options")}

    server.entlade(modell)
    started = zeit()
    planer.plane(ziele[0]["text"], welt)
    kaltstart = zeit() - started
    kalt = uhr.anfragen[0] if uhr.anfragen else {}
    geladen = [
        eintrag for eintrag in server.geladen() if modell in (eintrag.get("name"), eintrag.get("model"))
    ]
    anteil = gpu_anteil(geladen, modell)
    umgebung["geladenes_modell"] = [
        {key: eintrag.get(key) for key in ("name", "digest", "size", "size_vram", "details")}
        for eintrag in geladen
    ]
    umgebung["grafikkarte_geladen"] = grafikkarte()
    denktext_kalt = int(kalt.get("denktext_zeichen", 0))
    umgebung["denkmodus"]["denktext_im_kaltstart_zeichen"] = denktext_kalt
    melde(
        f"Kaltstart {kaltstart:.1f} s, Anteil im Grafikspeicher: "
        f"{'unbekannt' if anteil is None else f'{anteil:.0%}'}, "
        f"Denktext: {'keiner' if denktext_kalt == 0 else f'{denktext_kalt} Zeichen'}"
    )
    if denktext_kalt > 0:
        raise ModellFehler(
            f"{modell} hat trotz think=false Denktext geliefert ({denktext_kalt} Zeichen). Der Denk-Modus ist "
            "damit nicht wie in Phase 3 aus; die Messung wäre nicht vergleichbar."
        )
    if (anteil is None or anteil < 1.0) and not auch_ohne_gpu:
        raise ModellFehler(
            f"{modell} liegt nicht vollständig im Grafikspeicher "
            f"({'nicht geladen' if anteil is None else f'{anteil:.0%}'}). Das wäre keine Messung mit GPU. "
            "Andere Programme schließen, die Grafikspeicher belegen, oder mit --auch-ohne-gpu erzwingen "
            "(dann ungültig für H6.1 und H6.2)."
        )

    rows: list[dict[str, Any]] = []
    abgebrochen: str | None = None
    for durchlauf in range(1, durchlaeufe + 1):
        try:
            eigene = messe_durchlauf(planer, uhr, ziele, welt, durchlauf, kassette, zeit=zeit)
        except ModellFehler as exc:
            abgebrochen = f"in Durchlauf {durchlauf}: {exc}"
            melde(f"Abgebrochen {abgebrochen}")
            break
        rows.extend(eigene)
        melde(
            f"Durchlauf {durchlauf:>2}/{durchlaeufe}: Median "
            f"{statistics.median(float(row['sekunden']) for row in eigene):.2f} s, "
            f"längstens {max(float(row['sekunden']) for row in eigene):.2f} s, "
            f"{sum(1 for row in eigene if row['richtig'])}/{len(eigene)} richtig"
        )

    anteil_danach: float | None = None
    try:
        anteil_danach = gpu_anteil(server.geladen(), modell)
    except ModellFehler as exc:
        abgebrochen = abgebrochen or f"nach dem letzten Durchlauf: {exc}"
    ohne_denktext = all(int(row["denktext_zeichen"]) == 0 for row in rows)
    gueltig = (
        anteil is not None
        and anteil >= 1.0
        and anteil_danach is not None
        and anteil_danach >= 1.0
        and ohne_denktext
    )
    umgebung["gpu_anteil_nach_laden"] = anteil
    umgebung["gpu_anteil_am_ende"] = anteil_danach
    umgebung["grafikkarte_am_ende"] = grafikkarte()

    ergebnis: dict[str, Any] = {
        "umgebung": umgebung,
        "kaltstart": {
            "sekunden": round(kaltstart, 3),
            "davon_laden_s": round(int(kalt.get("load_duration", 0)) / 1e9, 3),
        },
        "abgebrochen": abgebrochen,
        "summary": None,
        "rows": rows,
    }
    if rows:
        ergebnis["summary"] = fasse_zusammen(
            rows, ziele=len(ziele), durchlaeufe=durchlaeufe, gueltig=gueltig and abgebrochen is None
        )
    return ergebnis


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--modell", default=HAUPTMODELL)
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--durchlaeufe", type=int, default=DURCHLAEUFE)
    parser.add_argument("--ausgabe", type=Path, default=None, help="where the JSON result is written")
    parser.add_argument(
        "--auch-ohne-gpu",
        action="store_true",
        help="measure even if the model is not fully in video memory (the result then decides nothing)",
    )
    args = parser.parse_args(argv)
    if args.durchlaeufe < 1:
        parser.error("--durchlaeufe must be at least 1")
    ausgabe: Path = (
        args.ausgabe or Path("docs/phasen/daten") / f"phase6-gpu-{args.modell.replace(':', '-')}.json"
    )

    def melde(text: str) -> None:
        print(text, file=sys.stderr, flush=True)

    try:
        ergebnis = messe(
            OllamaBackend(args.host),
            args.modell,
            lade_ziele(SATZ),
            standard_welt(),
            durchlaeufe=args.durchlaeufe,
            kassette=kassette_fuer(args.modell),
            auch_ohne_gpu=args.auch_ohne_gpu,
            melde=melde,
        )
    except ModellFehler as exc:
        melde(f"Fehler: {exc}")
        melde(f"Läuft Ollama, und ist das Modell geladen worden (ollama pull {args.modell})?")
        return 1
    ausgabe.parent.mkdir(parents=True, exist_ok=True)
    ausgabe.write_text(
        json.dumps(ergebnis, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    summary = ergebnis["summary"]
    if summary is not None:
        melde(
            f"{summary['messungen']} Messungen: Median {summary['sekunden_median']} s, "
            f"95. Perzentil {summary['sekunden_p95']} s, längstens {summary['sekunden_max']} s. "
            f"H6.1 {summary['h6_1_median_unter_schwelle']}, H6.2 {summary['h6_2_p95_unter_schwelle']}."
        )
    melde(f"Rohdaten: {ausgabe}")
    return 0 if ergebnis["abgebrochen"] is None and summary is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())
