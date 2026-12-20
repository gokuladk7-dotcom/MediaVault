"""Single-user, loopback-only application host."""
import json
import os
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from core import Store

ROOT = Path(__file__).resolve().parent
LOCK = Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, mime="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        files = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/style.css": ("style.css", "text/css"),
                 "/ui.js": ("ui.js", "text/javascript; charset=utf-8")}
        if self.path not in files or self.headers.get("Host") != self.server.host:
            return self.reply(b"", status=404)
        name, mime = files[self.path]
        self.reply((ROOT / name).read_bytes(), mime)

    def do_POST(self):
        if (self.path != "/api" or self.headers.get("Host") != self.server.host
                or self.headers.get("Origin") != "http://" + self.server.host
                or self.headers.get("Content-Type") != "application/json"):
            return self.reply(b"", status=403)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 12_000_000:
                raise ValueError("Request exceeds 12 MB")
            req = json.loads(self.rfile.read(size))
            with LOCK:
                result = self.server.store.call(req)
            data = json.dumps(result).encode()
        except (KeyError, TypeError, AttributeError, IndexError, RecursionError,
                UnicodeError, json.JSONDecodeError, OverflowError):
            return self.reply(b'{"error":"Invalid input"}', status=400)
        except ValueError as e:
            return self.reply(json.dumps({"error": str(e)[:180]}).encode(), status=400)
        except Exception:
            return self.reply(b'{"error":"Operation failed. Check disk space and permissions."}', status=500)
        self.reply(data)


def serve(folder, port):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.host = "127.0.0.1:" + str(server.server_port)
    server.store = Store(folder)
    return server


if __name__ == "__main__":
    folder = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local/share") / "MediaVault"
    folder.mkdir(parents=True, exist_ok=True)
    with serve(folder, 8742) as server:
        url = "http://" + server.host
        print("MediaVault running at", url, " •  Ctrl+C to stop")
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

