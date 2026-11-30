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

    _STATS = (
        "total_duration",
        "load_duration",
        "prompt_eval_count",
        "prompt_eval_duration",
        "eval_count",
        "eval_duration",
    )

    def __init__(
        self,
        host: str = "http://127.0.0.1:11434",
        timeout_s: float = 600.0,
        *,
        keep_alive: int | str | None = None,
    ) -> None:
        """``keep_alive`` tells the server how long to keep the model in memory after each call (Ollama:
        seconds or a duration such as ``"10m"``; a negative number means for good). It is added when a
        request is sent and is not part of the request itself, so recorded answers keep their keys."""
        self.host = host.rstrip("/")
        self.timeout_s = timeout_s
        self.keep_alive = keep_alive
        self.last_stats: dict[str, Any] = {}

    def _hole(
        self, pfad: str, body: dict[str, Any] | None = None, *, timeout_s: float | None = None
    ) -> dict[str, Any]:
        """One call to the server: GET without ``body``, POST with it. The answer is a JSON object."""
        http_request = urllib.request.Request(
            f"{self.host}{pfad}",
            data=None if body is None else json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="GET" if body is None else "POST",
        )
        try:
            with urllib.request.urlopen(
                http_request, timeout=self.timeout_s if timeout_s is None else timeout_s
            ) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            # The server is there but refuses (for example a model that was never pulled).
            raise ModellFehler(f"Ollama meldet: {_fehlertext(exc)}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ModellFehler(f"Ollama unter {self.host} ist nicht erreichbar: {exc}") from exc
        try:
            reply = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ModellFehler("Ollama hat keine gültige Antwort geliefert") from exc
        if not isinstance(reply, dict):
            raise ModellFehler("Ollama hat keine gültige Antwort geliefert")
        if "error" in reply:
            raise ModellFehler(f"Ollama meldet: {reply['error']}")
        return reply

    def chat(self, request: Request) -> str:
        body = {**request, "stream": False}
        if self.keep_alive is not None:
            body["keep_alive"] = self.keep_alive
        reply = self._hole("/api/chat", body)
        self.last_stats = {key: reply[key] for key in self._STATS if key in reply}
        denktext = reply.get("message", {}).get("thinking")
        # Thinking is switched off in every request; text here means the server thought all the same.
        self.last_stats["denktext_zeichen"] = len(denktext) if isinstance(denktext, str) else 0
        content = reply.get("message", {}).get("content")
        if not isinstance(content, str):
            raise ModellFehler("Ollama hat keinen Antworttext geliefert")
        return content

    def version(self) -> str:
        return str(self._hole("/api/version", timeout_s=5.0).get("version", "?"))

    def geladen(self) -> list[dict[str, Any]]:
        """The models the server holds in memory right now (``/api/ps``), with ``size`` and ``size_vram``."""
        modelle = self._hole("/api/ps", timeout_s=10.0).get("models")
        return [modell for modell in modelle if isinstance(modell, dict)] if isinstance(modelle, list) else []

    def zeige(self, modell: str) -> dict[str, Any]:
        """What the server knows about ``modell`` (``/api/show``): details, and where it runs."""
        return self._hole("/api/show", {"model": modell}, timeout_s=30.0)

    def lade(self, modell: str) -> dict[str, Any]:
        """Ask the server to load ``modell`` into memory now, without asking it anything (Ollama: a
        ``/api/generate`` call without a prompt). Returns when the model is loaded."""
        body: dict[str, Any] = {"model": modell, "stream": False}
        if self.keep_alive is not None:
            body["keep_alive"] = self.keep_alive
        return self._hole("/api/generate", body)

    def entlade(self, modell: str) -> None:
        """Ask the server to drop ``modell`` from memory, so that the next question loads it afresh."""
        self._hole("/api/generate", {"model": modell, "keep_alive": 0, "stream": False}, timeout_s=60.0)


def _fehlertext(exc: urllib.error.HTTPError) -> str:
    """What the server said in an error answer, or at least its status line."""
    try:
        reply = json.loads(exc.read().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return f"HTTP {exc.code} {exc.reason}"
    if isinstance(reply, dict) and reply.get("error"):
        return str(reply["error"])
    return f"HTTP {exc.code} {exc.reason}"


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
