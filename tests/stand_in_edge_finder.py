"""A stand-in for the edge finder, for tests: quick, predictable, and able to misbehave on request.

It "finds" the loop shrunk a little toward its middle, plus or minus a circle around each tap. POST /mode sets how it
acts: ok, nothing (finds no edge), setup, crash, garbage, slow.
"""

import base64
import io
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image, ImageDraw, ImageFilter

GRID = 256
mode, seen, asked = ["ok"], set(), []


def edge(loop, taps):
    points = [(loop[i], loop[i + 1]) for i in range(0, len(loop), 2)]
    middle = [sum(p[k] for p in points) / len(points) for k in (0, 1)]
    shape = Image.new("L", (GRID, GRID))
    draw = ImageDraw.Draw(shape)
    if mode[0] != "nothing":
        draw.polygon([tuple((m + (v - m) * 0.85) * GRID for v, m in zip(p, middle)) for p in points], fill=255)
    for x, y, keep in taps:
        draw.ellipse([x * GRID - 14, y * GRID - 14, x * GRID + 14, y * GRID + 14], fill=255 if keep else 0)
    return shape.filter(ImageFilter.GaussianBlur(1)).tobytes()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply(200, {"state": "ready", "detail": "", "awake": True, "asked": asked})

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/mode":
            mode[0] = body.decode()
            seen.clear()
            return self.reply(200, {})
        job = json.loads(body)
        asked.append({k: v for k, v in job.items() if k != "picture"})
        if mode[0] == "setup":
            return self.reply(503, {"error": "setting up: getting look.onnx"})
        if mode[0] == "crash":
            return self.reply(500, {"error": "the edge finder stopped: it may have run out of memory"})
        if mode[0] == "garbage":
            self.send_response(200)
            self.end_headers()
            return self.wfile.write(b"<html>not json")
        if mode[0] == "slow":
            time.sleep(1.5)
        if job["key"] not in seen:
            if not job.get("picture"):
                return self.reply(200, {"need": True})
            Image.open(io.BytesIO(base64.b64decode(job["picture"]))).load()
            seen.add(job["key"])
        if job.get("loop"):
            return self.reply(200, {"edge": base64.b64encode(edge(job["loop"], job.get("taps") or [])).decode()})
        self.reply(200, {"words": base64.b64encode(bytes(GRID * 184 // 8)).decode()})


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
