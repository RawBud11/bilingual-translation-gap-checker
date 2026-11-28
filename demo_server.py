"""Local demo help center for the fictional company Puentara.

Serves demo_site/ on 127.0.0.1 only. It records every request (method, path,
User-Agent, time) so tests can prove what the crawler did and did not request.

Run alone to browse the site:  python demo_server.py [--port 8000]
check_gaps.py --demo starts it in a background thread for you.
"""

import argparse
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SITE_DIR = Path(__file__).resolve().parent / "demo_site"

# Old URL -> new URL. The planted "redirect" in the demo link report.
REDIRECTS = {"/en/articles/old-fees/": "/en/articles/fees/"}

# robots_mode lets tests switch robots.txt to an error answer.
ROBOTS_MODES = {"normal": 200, "404": 404, "403": 403, "500": 500}


class _Handler(BaseHTTPRequestHandler):
    server_version = "PuentaraDemo/0.1"

    def _record(self):
        self.server.request_log.append({
            "method": self.command,
            "path": self.path,
            "user_agent": self.headers.get("User-Agent", ""),
            "time": time.monotonic(),
        })

    def _send(self, status, body=b"", content_type="text/html; charset=utf-8", headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        self._record()
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        if path == "/robots.txt":
            status = ROBOTS_MODES[self.server.robots_mode]
            body = (SITE_DIR / "robots.txt").read_bytes() if status == 200 else b"error"
            return self._send(status, body, "text/plain; charset=utf-8")
        if path in REDIRECTS:
            return self._send(301, b"", headers={"Location": REDIRECTS[path]})
        if path == "/":
            return self._send(302, b"", headers={"Location": "/en/"})
        file = (SITE_DIR / path.lstrip("/") / "index.html") if path.endswith("/") else None
        # resolve() + parent check keeps "../" paths inside demo_site/.
        if file and file.resolve().is_relative_to(SITE_DIR) and file.is_file():
            return self._send(200, file.read_bytes())
        return self._send(404, b"<!DOCTYPE html><html lang=\"en\"><body><h1>Not found</h1></body></html>")

    # The crawler only sends GET. These exist so a stray HEAD or POST would
    # still show up in the request log and fail the "GET only" test.
    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        self._record()
        self._send(405, b"read-only demo")

    def log_message(self, format, *args):
        if self.server.verbose:
            sys.stderr.write("%s\n" % (format % args))


class _Server(ThreadingHTTPServer):
    # On Windows, SO_REUSEADDR lets a second server bind a port that is already
    # in use, so a busy --port would go unnoticed. Turn it off there only.
    allow_reuse_address = os.name != "nt"


class DemoServer:
    """Start with .start(), stop with .stop(). .url is the base URL, .log the requests."""

    def __init__(self, port=0, robots_mode="normal", verbose=False):
        if robots_mode not in ROBOTS_MODES:
            raise ValueError(f"robots_mode must be one of {sorted(ROBOTS_MODES)}")
        self.httpd = _Server(("127.0.0.1", port), _Handler)
        self.httpd.request_log = []
        self.httpd.robots_mode = robots_mode
        self.httpd.verbose = verbose
        self.thread = None

    @property
    def port(self):
        return self.httpd.server_address[1]

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"

    @property
    def log(self):
        return self.httpd.request_log

    def start(self):
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Serve the fictional Puentara demo help center.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    server = DemoServer(port=args.port, verbose=True)
    print(f"Demo help center (fictional company Puentara): {server.url}/en/  (Ctrl+C to stop)")
    try:
        server.httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.httpd.server_close()


if __name__ == "__main__":
    main()
