"""Minimal static server so the built project guide PDF can be previewed."""

import http.server
import os
import re
import socketserver
from urllib.parse import unquote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PDF = "NEURAL_COMMAND_PROJECT_GUIDE.pdf"

CLIPS = [
    ("hard_low_light.mp4", "Dim, grainy, flickering objects (2-frame black-out every 11 frames)"),
    ("hard_crowded_crossing.mp4", "Two same-colour circles pass head-on through each other"),
    ("hard_subtle_speed.mp4", "1.8x speed burst for 1.4 s, no heading change"),
    ("hard_short_pause.mp4", "2.4 s stop, just under the 3.0 s loiter rule"),
    ("hard_grey_intruder.mp4", "Grey and dim intruders under the S/V mask floors"),
]

_CARDS = "\n".join(
    f'<article><h2>{name}</h2><p>{desc}</p>'
    f'<video controls preload="metadata" src="/samples/hard/{name}"></video>'
    f'<a class="dl" download href="/samples/hard/{name}">Download MP4</a></article>'
    for name, desc in CLIPS
)

VIEWER = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Hard test clips — Neural Command</title>
<style>
  :root { color-scheme: dark; }
  body { margin: 0; padding: 24px; background: #12161b; color: #e7edf3;
         font: 15px/1.5 system-ui, sans-serif; }
  h1 { margin: 0 0 4px; font-size: 22px; }
  p.lead { margin: 0 0 20px; color: #9fb0c0; }
  .grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); }
  article { background: #1a2027; border: 1px solid #2a3440; border-radius: 10px; padding: 12px; }
  h2 { margin: 0 0 4px; font-size: 15px; }
  article p { margin: 0 0 10px; color: #9fb0c0; font-size: 13px; }
  video { width: 100%; border-radius: 6px; background: #000; display: block; }
  a.dl { display: inline-block; margin-top: 10px; padding: 7px 12px; border-radius: 6px;
         background: #2f81f7; color: #fff; text-decoration: none; font-weight: 600; }
  a.dl:hover { background: #4a95ff; }
  a.guide { color: #8ab4f8; }
</style></head>
<body>
<h1>Hard-to-detect test clips</h1>
<p class="lead">Five synthetic clips that each stress one weak point of the pipeline. <a class="guide" href="/__PDF__">Project guide PDF</a></p>
<div class="grid">__CARDS__</div>
</body></html>
""".replace("__PDF__", PDF).replace("__CARDS__", _CARDS)


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def _send(self, body, ctype, status=200, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = unquote(self.path.split("?")[0])
        if path in ("/", "/index.html"):
            return self._send(VIEWER.encode("utf-8"), "text/html; charset=utf-8")
        full = os.path.join(ROOT, path.lstrip("/"))
        if not os.path.isfile(full):
            return self._send(b"not found", "text/plain; charset=utf-8", 404)
        with open(full, "rb") as fh:
            data = fh.read()
        ctype = self.guess_type(full)
        header = self.headers.get("Range")
        if header:
            match = re.match(r"bytes=(\d*)-(\d*)", header)
            start = int(match.group(1) or 0)
            end = int(match.group(2)) if match.group(2) else len(data) - 1
            end = min(end, len(data) - 1)
            chunk = data[start:end + 1]
            return self._send(
                chunk,
                ctype,
                206,
                {"Accept-Ranges": "bytes", "Content-Range": f"bytes {start}-{end}/{len(data)}"},
            )
        return self._send(data, ctype, 200, {"Accept-Ranges": "bytes"})

    def log_message(self, *args):
        pass


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    with Server(("0.0.0.0", 3000), Handler) as server:
        print("serving on 0.0.0.0:3000", flush=True)
        server.serve_forever()
