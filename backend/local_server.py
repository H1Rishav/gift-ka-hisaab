"""Run the API on your laptop with no AWS account (mock AI, local files).

    python local_server.py            # http://localhost:8787

To use real AWS services from your laptop instead, set AI_MODE=aws (and the
other variables from backend/.env.example) and `pip install boto3`.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def load_env_file():
    path = os.path.join(HERE, ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


load_env_file()
os.environ.setdefault("ADD_CORS", "1")
PORT = int(os.environ.get("PORT", "8787"))
os.environ.setdefault("LOCAL_BASE_URL", f"http://localhost:{PORT}")

from app import config  # noqa: E402
from app.blobs import get_blobs  # noqa: E402
from app.handler import dispatch  # noqa: E402

CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "authorization,content-type",
    "Access-Control-Allow-Methods": "GET,POST,PUT,PATCH,DELETE,OPTIONS",
}
TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "wav": "audio/wav", "webm": "audio/webm",
         "m4a": "audio/mp4", "mp3": "audio/mpeg", "ogg": "audio/ogg"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("  %s %s\n" % (self.command, self.path))

    def _send(self, status, body, headers=None):
        self.send_response(status)
        for k, v in {**CORS, **(headers or {})}.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def do_OPTIONS(self):
        self._send(204, b"")

    def _api(self):
        url = urlparse(self.path)
        headers = {k.lower(): v for k, v in self.headers.items()}
        res = dispatch(self.command, url.path, headers, self._body().decode("utf-8", "replace"), parse_qs(url.query))
        self._send(res["statusCode"], res["body"].encode(), {"Content-Type": "application/json"})

    def do_GET(self):
        url = urlparse(self.path)
        if url.path.startswith("/local-file/"):
            key = url.path[len("/local-file/"):]
            try:
                data = get_blobs().read(key)
            except Exception:
                return self._send(404, b"not found")
            return self._send(200, data, {"Content-Type": TYPES.get(key.rsplit(".", 1)[-1], "application/octet-stream"),
                                          "Cache-Control": "max-age=3600"})
        self._api()

    def do_PUT(self):
        url = urlparse(self.path)
        if url.path.startswith("/local-upload/"):
            key = url.path[len("/local-upload/"):]
            data = self._body()
            if len(data) > 15 * 1024 * 1024:
                return self._send(413, b"too big")
            get_blobs().write(key, data, self.headers.get("Content-Type"))
            return self._send(200, b"")
        self._api()

    do_POST = _api
    do_PATCH = _api
    do_DELETE = _api


if __name__ == "__main__":
    s = config.settings
    print(f"Gift ka Hisaab API on http://localhost:{PORT}  (ai={s.ai_mode}, auth={s.auth_mode}, store={s.store_mode})")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
