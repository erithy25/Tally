"""Talking to the language model, and never talking to it when a recorded answer will do.

Three back ends answer a chat request:

* :class:`OllamaBackend` asks a local Ollama server (``/api/chat``).
* :class:`Kassette` holds recorded answers, keyed by the exact request. :class:`Wiedergabe` answers from a
  cassette only and raises :class:`KassetteFehlt` for anything not recorded; it never opens a connection.
  This is what tests and the virtual-time mode use.
* :class:`Aufnahme` asks another back end and records every answer.

A request is a plain dict (model, messages, schema, options), so the same request always has the same key.
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Protocol

Request = dict[str, Any]


class ModellFehler(RuntimeError):
    """The model could not be reached or answered with an error."""


class KassetteFehlt(ModellFehler):
    """Replay was asked for a request that was never recorded."""


class Backend(Protocol):
    def chat(self, request: Request) -> str:
        """The model's answer text for ``request``."""
        ...


def request_key(request: Request) -> str:
    """Fingerprint of a request: equal requests (model, messages, schema, options) give equal keys."""
    canonical = json.dumps(request, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class OllamaBackend:
    """A local Ollama server. Only the standard library is used."""

    def __init__(self, host: str = "http://127.0.0.1:11434", timeout_s: float = 600.0) -> None:
        self.host = host.rstrip("/")
        self.timeout_s = timeout_s
        self.last_stats: dict[str, Any] = {}

    def chat(self, request: Request) -> str:
        body = json.dumps({**request, "stream": False}).encode("utf-8")
        http_request = urllib.request.Request(
            f"{self.host}/api/chat", data=body, headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(http_request, timeout=self.timeout_s) as response:
                reply = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ModellFehler(f"Ollama unter {self.host} ist nicht erreichbar: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise ModellFehler("Ollama hat keine gültige Antwort geliefert") from exc
        if "error" in reply:
            raise ModellFehler(f"Ollama meldet: {reply['error']}")
        self.last_stats = {
            key: reply[key] for key in ("total_duration", "eval_count", "prompt_eval_count") if key in reply
        }
        content = reply.get("message", {}).get("content")
        if not isinstance(content, str):
            raise ModellFehler("Ollama hat keinen Antworttext geliefert")
        return content

    def version(self) -> str:
        try:
            with urllib.request.urlopen(f"{self.host}/api/version", timeout=5.0) as response:
                return str(json.loads(response.read().decode("utf-8")).get("version", "?"))
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise ModellFehler(f"Ollama unter {self.host} ist nicht erreichbar: {exc}") from exc


class Kassette:
    """Recorded answers in one JSON file: ``{key: {"request": ..., "antwort": ...}}``."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._entries: dict[str, dict[str, Any]] = {}
        if path.is_file():
            self._entries = json.loads(path.read_text(encoding="utf-8"))

    def __len__(self) -> int:
        return len(self._entries)

    def get(self, request: Request) -> str | None:
        entry = self._entries.get(request_key(request))
        return None if entry is None else str(entry["antwort"])

    def put(self, request: Request, antwort: str) -> None:
        self._entries[request_key(request)] = {"request": request, "antwort": antwort}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        ordered = dict(sorted(self._entries.items()))
        self.path.write_text(json.dumps(ordered, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


class Wiedergabe:
    """Answers from a cassette only. Deterministic, offline, and loud when something is missing."""

    def __init__(self, kassette: Kassette) -> None:
        self.kassette = kassette

    def chat(self, request: Request) -> str:
        antwort = self.kassette.get(request)
        if antwort is None:
            text = str(request.get("messages", [{}])[-1].get("content", ""))[:80]
            raise KassetteFehlt(
                f"keine gespeicherte Antwort in {self.kassette.path.name} für Modell {request.get('model')!r} "
                f"und Eingabe {text!r}"
            )
        return antwort


class Aufnahme:
    """Asks ``inner`` and records every answer (answers already on the cassette are reused)."""

    def __init__(self, inner: Backend, kassette: Kassette, *, reuse: bool = True) -> None:
        self.inner = inner
        self.kassette = kassette
        self.reuse = reuse

    def chat(self, request: Request) -> str:
        if self.reuse and (recorded := self.kassette.get(request)) is not None:
            return recorded
        antwort = self.inner.chat(request)
        self.kassette.put(request, antwort)
        return antwort
