"""Local development server - runs the exact same climate_core.handle() router
that the Lambda and Azure adapters call.  Standard library only.

    python local/server.py --port 8080
    curl "http://localhost:8080/insights?city=Bengaluru"
"""
import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "core"))
import climate_core as core  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    def _do(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else None
        status, payload = core.handle(self.command, u.path, parse_qs(u.query), body,
                                      self.headers.get("Content-Type", ""), provider="local")
        raw = json.dumps(payload, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Instance-Id", payload["meta"]["instance_id"])
        self.end_headers()
        self.wfile.write(raw)

    do_GET = do_POST = _do

    def log_message(self, fmt, *args):
        if not self.server.quiet:
            super().log_message(fmt, *args)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    srv.quiet = a.quiet
    print(f"GreenTech climate service on http://127.0.0.1:{a.port}")
    srv.serve_forever()
