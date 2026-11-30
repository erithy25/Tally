"""A stand-in for Ollama, for the browser test of phase 8 (criterion H8.4). Standard library only.

    python fake_ollama.py <port> <load_seconds>

It answers the calls Tally makes: ``/api/version``, ``/api/generate`` without a prompt (loading the model:
takes ``load_seconds``), and ``/api/chat`` (always the plan "clear Halle 2 into the Lager"). Every call is
remembered with the time it arrived; ``GET /log`` returns the list, so the test can check what Tally asked
for and when.
"""

from __future__ import annotations

import contextlib
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PLAN = json.dumps(
    {
        "verstanden": True,
        "rueckfrage": "",
        "frist": "",
        "schritte": [
            {
                "aktion": "raeumen",
                "von": "Halle 2",
                "nach": "Lager",
                "kiste": "",
                "zone": "",
                "riskant": False,
                "risiko_grund": "",
            }
        ],
    }
)


def main() -> int:
    port, load_seconds = int(sys.argv[1]), float(sys.argv[2])
    calls: list[dict[str, object]] = []
    lock = threading.Lock()
    started = time.monotonic()

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, data: object) -> None:
            body = json.dumps(data).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _note(self, body: dict[str, object] | None) -> None:
            with lock:
                calls.append({"t": round(time.monotonic() - started, 3), "path": self.path, "body": body})

        def do_GET(self) -> None:
            if self.path == "/log":
                with lock:
                    self._reply(list(calls))
                return
            self._note(None)
            self._reply({"version": "0.0.0-nachbau"} if self.path == "/api/version" else {"models": []})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            self._note(body)
            if self.path == "/api/generate":
                time.sleep(load_seconds)  # loading the model into memory
                self._reply({"model": body.get("model"), "done": True, "done_reason": "load"})
            elif self.path == "/api/chat":
                self._reply({"message": {"role": "assistant", "content": PLAN}, "done": True})
            else:
                self._reply({"error": f"unknown path {self.path}"})

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Nachgebautes Ollama: http://127.0.0.1:{port}", flush=True)
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
