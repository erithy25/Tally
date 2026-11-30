"""HTTP front of the control room, standard library only.

:func:`handle` maps a request to a response without touching a socket, so it can be tested directly.
:func:`serve` wraps it in a ``ThreadingHTTPServer`` bound to this machine only.

    GET  /api/karte        the site map (static)
    GET  /api/zustand      everything the screen shows right now
    GET  /api/sitzung      the recording of this session (for replay)
    POST /api/ziel         {"text": "..."}                         a goal in plain language
    POST /api/erlaubnis    {"id": "E1", "erteilt": true, "wer": "Mira"}
    POST /api/ausfall      {"robot": "atlas-2", "art": "silent"}   demonstration only
    POST /api/aufgabe      {"task": "T3", "mensch": "m1", "antwort": "angenommen"}
                           a person's answer to a task: "angenommen", "erledigt" or "geht_nicht"
    POST /api/tempo        {"faktor": 5} and/or {"pausiert": true}
    GET  /...              the built screen (static files)
"""

from __future__ import annotations

import json
import mimetypes
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import PurePosixPath
from typing import Any

from tally.web.leitstand import EingabeFehler, Leitstand

MAX_BODY = 64 * 1024
Response = tuple[int, str, bytes]
_JSON = "application/json; charset=utf-8"


def _json(status: int, data: Any) -> Response:
    return status, _JSON, json.dumps(data, ensure_ascii=False).encode("utf-8")


def _error(status: int, message: str) -> Response:
    return _json(status, {"fehler": message})


def _body(raw: bytes) -> dict[str, Any]:
    try:
        data = json.loads(raw.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EingabeFehler("Die Anfrage ist kein gültiges JSON.") from exc
    if not isinstance(data, dict):
        raise EingabeFehler("Die Anfrage muss ein JSON-Objekt sein.")
    return data


def _text(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise EingabeFehler(f"Das Feld {key!r} fehlt.")
    return value


def handle(leitstand: Leitstand, method: str, path: str, raw: bytes = b"") -> Response:
    """Answer one request. Never raises for bad input: the answer says what was wrong."""
    path = path.split("?", 1)[0]
    try:
        if method == "GET":
            if path == "/api/zustand":
                return _json(200, leitstand.zustand())
            if path == "/api/karte":
                return _json(200, leitstand.karte())
            if path == "/api/sitzung":
                return _json(200, leitstand.sitzung())
            if path.startswith("/api/"):
                return _error(404, f"Die Adresse {path} gibt es nicht.")
            return _static(path)
        if method != "POST":
            return _error(405, f"Die Methode {method} wird nicht unterstützt.")
        data = _body(raw)
        if path == "/api/ziel":
            return _json(202, {"anfrage": leitstand.ziel(_text(data, "text"))})
        if path == "/api/erlaubnis":
            if not isinstance(data.get("erteilt"), bool):
                raise EingabeFehler("Das Feld 'erteilt' muss true oder false sein.")
            wer = data.get("wer") if isinstance(data.get("wer"), str) else ""
            leitstand.erlaubnis(_text(data, "id"), data["erteilt"], wer or "")
            return _json(200, {"ok": True})
        if path == "/api/ausfall":
            art = data.get("art", "silent")
            leitstand.ausfall(_text(data, "robot"), art if isinstance(art, str) else "")
            return _json(200, {"ok": True})
        if path == "/api/aufgabe":
            grund = data.get("grund") if isinstance(data.get("grund"), str) else ""
            leitstand.mensch_antwort(
                _text(data, "mensch"), _text(data, "task"), _text(data, "antwort"), grund or ""
            )
            return _json(200, {"ok": True})
        if path == "/api/tempo":
            faktor = data.get("faktor")
            pausiert = data.get("pausiert")
            if faktor is not None and (isinstance(faktor, bool) or not isinstance(faktor, int | float)):
                raise EingabeFehler("Das Feld 'faktor' muss eine Zahl sein.")
            if pausiert is not None and not isinstance(pausiert, bool):
                raise EingabeFehler("Das Feld 'pausiert' muss true oder false sein.")
            leitstand.setze_tempo(faktor, pausiert)
            return _json(200, {"tempo": leitstand.tempo, "pausiert": leitstand.pausiert})
        return _error(404, f"Die Adresse {path} gibt es nicht.")
    except EingabeFehler as exc:
        return _error(400, str(exc))


def _static(path: str) -> Response:
    relative = PurePosixPath(path.lstrip("/") or "index.html")
    if ".." in relative.parts or relative.is_absolute():
        return _error(404, "Die Datei gibt es nicht.")
    root = resources.files("tally.web").joinpath("static")
    target = root.joinpath(*relative.parts)
    if not target.is_file():
        return _error(404, "Die Datei gibt es nicht.")
    content_type = mimetypes.guess_type(relative.name)[0] or "application/octet-stream"
    if content_type.startswith("text/") or content_type in ("application/javascript", "application/json"):
        content_type += "; charset=utf-8"
    return 200, content_type, target.read_bytes()


def make_server(leitstand: Leitstand, port: int = 8765, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        server_version = "Tally"

        def _reply(self, response: Response) -> None:
            status, content_type, body = response
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            self._reply(handle(leitstand, "GET", self.path))

        def do_POST(self) -> None:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if length < 0 or length > MAX_BODY:
                self._reply(_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Die Anfrage ist zu groß."))
                return
            self._reply(handle(leitstand, "POST", self.path, self.rfile.read(length)))

        def log_message(self, format: str, *args: Any) -> None:
            return  # the logbook is the log; no access log on the terminal

    return ThreadingHTTPServer((host, port), Handler)


def serve(
    leitstand: Leitstand,
    port: int = 8765,
    host: str = "127.0.0.1",
    *,
    on_ready: Callable[[], object] | None = None,
) -> None:
    """Run until interrupted. Binds to this machine only unless ``host`` says otherwise. ``on_ready`` is
    called once the server accepts connections (used to open the browser)."""
    server = make_server(leitstand, port, host)
    leitstand.starte()
    if on_ready is not None:
        on_ready()  # the socket is bound and listening; requests queue until serve_forever runs
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        leitstand.stoppe()
