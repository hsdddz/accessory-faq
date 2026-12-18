"""Local HTTP transport for FAQ engines."""

import json
import threading
from http.server import BaseHTTPRequestHandler
from .core import ROOT


ASSETS = {
    "/": ("customer.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}


def handler_for(engine):
    request_lock = threading.RLock()

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(15)
            super().setup()

        def send(self, status, data, content_type="application/json; charset=utf-8"):
            raw = (
                data
                if isinstance(data, bytes)
                else json.dumps(data, ensure_ascii=False).encode()
            )
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            try:
                self.end_headers()
                self.wfile.write(raw)
            except (BrokenPipeError, ConnectionResetError):
                # A browser can cancel a request before the response is sent.
                self.close_connection = True

        def do_GET(self):
            if self.path in ASSETS:
                filename, media_type = ASSETS[self.path]
                return self.send(
                    200,
                    (ROOT / "web" / filename).read_bytes(),
                    media_type + "; charset=utf-8",
                )
            if self.path == "/api/status":
                return self.send(200, engine.status())
            if self.path == "/api/guide" and getattr(engine, "supports_guide", False):
                return self.send(200, engine.guide())
            if self.path == "/api/examples":
                return self.send(200, engine.examples())
            self.send(404, {"error": "Not found"})

        def do_POST(self):
            if self.path != "/api/ask":
                return self.send(404, {"error": "Not found"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length < 1 or length > 8192:
                    raise ValueError("请求长度无效。")
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError("请求格式无效。")
                # Reading idle sockets must not block other visitors. Model and
                # session mutations remain serialized after the body is read.
                with request_lock:
                    kwargs = (
                        {"session": payload.get("session")}
                        if getattr(engine, "supports_sessions", False)
                        else {}
                    )
                    if getattr(engine, "supports_guide", False):
                        kwargs["guide_id"] = payload.get("guide_id")
                    result = engine.ask(
                        payload.get("text"), payload.get("choice"), **kwargs
                    )
            except (ValueError, TypeError) as exc:
                return self.send(400, {"error": str(exc)})
            self.send(200, result)

        def log_message(self, *args):
            pass

    return Handler
