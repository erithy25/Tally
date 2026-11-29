"""The planner: one sentence in, one checked plan (or a clear "not understood") out.

The model is asked with fixed settings (temperature 0, fixed seed, thinking off, output forced into the
answer schema). An answer that fails the checks gets one second try with the error as a hint. Whatever the
model says, only :func:`tally.planner.plan.pruefe` decides what is accepted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from tally.planner.modell import Backend, Request
from tally.planner.plan import (
    ANTWORT_SCHEMA,
    PlanFehler,
    RohAntwort,
    Schritt,
    Weltwissen,
    lies_antwort,
    pruefe,
)

HAUPTMODELL = "qwen3:8b"
JETSON_MODELL = "qwen3:4b"
SEED = 42
PROMPT_VERSION = 1

_ANWEISUNG = """\
Du übersetzt Ziele für einen Einsatzleiter von Transportrobotern in Schritte. Du antwortest nur mit JSON.

Es gibt genau drei Aktionen:
- "raeumen": alle Kisten aus der Zone "von" in die Zone "nach" bringen. Nennt das Ziel keinen Zielort, ist "nach" das Lager.
- "bringen": genau eine Kiste "kiste" in die Zone "nach" bringen. Für mehrere Kisten gibt es je Kiste einen eigenen Schritt.
- "pruefen": nachsehen, was in der Zone "zone" liegt.

Regeln:
- Felder, die nicht zur Aktion gehören, bleiben leer ("").
- Verwende nur Zonen und Kisten aus der Liste unten und schreibe sie genau so. "Kiste 7" meint K7, "Halle zwei" meint Halle 2.
- Setze "verstanden" auf false, lasse "schritte" leer und schreibe in "rueckfrage" kurz, was fehlt, wenn
  das Ziel einen Ort oder eine Kiste nennt, die nicht in der Liste steht, oder
  unklar ist, welcher Ort oder welche Kiste gemeint ist, oder
  das Ziel etwas anderes verlangt als diese drei Aktionen.
- "frist": Nennt das Ziel eine Frist, schreibe sie wörtlich hinein, sonst "".
- "riskant" ist nur true, wenn der Schritt Menschen gefährden oder etwas zerstören könnte. Dann steht in "risiko_grund" kurz warum. Sonst false und "".

{welt}

Beispiele:
Ziel: "Mach Halle 1 leer." -> {{"verstanden": true, "rueckfrage": "", "frist": "", "schritte": [{{"aktion": "raeumen", "von": "Halle 1", "nach": "Lager", "kiste": "", "zone": "", "riskant": false, "risiko_grund": ""}}]}}
Ziel: "Kiste 2 bis 12 Uhr in die Werkstatt." -> {{"verstanden": true, "rueckfrage": "", "frist": "bis 12 Uhr", "schritte": [{{"aktion": "bringen", "von": "", "nach": "Werkstatt", "kiste": "K2", "zone": "", "riskant": false, "risiko_grund": ""}}]}}
Ziel: "Sieh im Lager nach." -> {{"verstanden": true, "rueckfrage": "", "frist": "", "schritte": [{{"aktion": "pruefen", "von": "", "nach": "", "kiste": "", "zone": "Lager", "riskant": false, "risiko_grund": ""}}]}}
Ziel: "Sing ein Lied." -> {{"verstanden": false, "rueckfrage": "Das kann ich nicht. Ich kann Zonen räumen, Kisten bringen und Zonen prüfen.", "frist": "", "schritte": []}}
"""


@dataclass
class Versuch:
    """One question to the model and what came of it."""

    request: Request
    antwort: str
    fehler: str | None  # why the answer was not accepted, or None


@dataclass
class PlanErgebnis:
    text: str
    modell: str
    verstanden: bool
    schritte: list[Schritt] = field(default_factory=list)
    frist: str = ""
    rueckfrage: str = ""
    grund: str = ""  # why the goal was not accepted (for the logbook), empty if it was
    versuche: list[Versuch] = field(default_factory=list)

    @property
    def erste_antwort_gueltig(self) -> bool:
        """The first answer had the required form (whether or not the plan was then accepted)."""
        return bool(self.versuche) and _form_ok(self.versuche[0].antwort)


def _form_ok(antwort: str) -> bool:
    try:
        lies_antwort(antwort)
    except PlanFehler:
        return False
    return True


class Planer:
    def __init__(
        self, backend: Backend, modell: str = HAUPTMODELL, *, seed: int = SEED, versuche: int = 2
    ) -> None:
        if versuche < 1:
            raise ValueError("versuche must be >= 1")
        self.backend = backend
        self.modell = modell
        self.seed = seed
        self.max_versuche = versuche

    def request(self, text: str, welt: Weltwissen, verlauf: list[dict[str, str]] | None = None) -> Request:
        """The exact request for ``text`` (this is also the key of its recorded answer)."""
        messages = [
            {"role": "system", "content": _ANWEISUNG.format(welt=welt.als_text())},
            {"role": "user", "content": f'Ziel: "{text.strip()}"'},
            *(verlauf or []),
        ]
        return {
            "model": self.modell,
            "messages": messages,
            "format": ANTWORT_SCHEMA,
            "think": False,
            "options": {"temperature": 0, "seed": self.seed, "num_ctx": 4096, "num_predict": 512},
        }

    def plane(self, text: str, welt: Weltwissen) -> PlanErgebnis:
        """Translate ``text``. Never raises for a bad answer: the result says what was not accepted."""
        ergebnis = PlanErgebnis(text=text, modell=self.modell, verstanden=False)
        if not text.strip():
            ergebnis.grund = "kein Ziel eingegeben wurde"
            ergebnis.rueckfrage = "Bitte ein Ziel eingeben."
            return ergebnis
        verlauf: list[dict[str, str]] = []
        for _ in range(self.max_versuche):
            request = self.request(text, welt, verlauf)
            antwort = self.backend.chat(request)
            roh: RohAntwort | None = None
            try:
                roh = lies_antwort(antwort)
                if not roh.verstanden:
                    ergebnis.versuche.append(Versuch(request, antwort, None))
                    ergebnis.rueckfrage = roh.rueckfrage.strip() or "Das Ziel war nicht eindeutig."
                    ergebnis.grund = (
                        f"das Sprachmodell es nicht in Schritte übersetzen konnte ({ergebnis.rueckfrage})"
                    )
                    return ergebnis
                schritte = pruefe(roh, welt)
            except PlanFehler as exc:
                ergebnis.versuche.append(Versuch(request, antwort, str(exc)))
                ergebnis.grund = str(exc)
                verlauf = [
                    *verlauf,
                    {"role": "assistant", "content": antwort},
                    {
                        "role": "user",
                        "content": f"Das wurde nicht angenommen, weil {exc}. Antworte noch einmal. "
                        'Wenn das Ziel so nicht geht, setze "verstanden" auf false.',
                    },
                ]
                continue
            ergebnis.versuche.append(Versuch(request, antwort, None))
            ergebnis.verstanden = True
            ergebnis.schritte = schritte
            ergebnis.frist = roh.frist.strip()
            ergebnis.grund = ""
            return ergebnis
        ergebnis.rueckfrage = f"Der Plan wurde nicht angenommen, weil {ergebnis.grund}."
        return ergebnis


def as_dict(ergebnis: PlanErgebnis) -> dict[str, Any]:
    """Plain data of a result (for reports)."""
    return {
        "text": ergebnis.text,
        "modell": ergebnis.modell,
        "verstanden": ergebnis.verstanden,
        "schritte": [schritt.kurz() for schritt in ergebnis.schritte],
        "riskant_laut_modell": [schritt.riskant_laut_modell for schritt in ergebnis.schritte],
        "frist": ergebnis.frist,
        "rueckfrage": ergebnis.rueckfrage,
        "grund": ergebnis.grund,
        "versuche": len(ergebnis.versuche),
        "erste_antwort_gueltig": ergebnis.erste_antwort_gueltig,
    }
