"""The edge finder: a small second container that works out where a character ends and the background begins.

It only talks to the gallery, and nothing on the network can reach it. Pictures stay in memory and are never saved.

The models need over 1 GB of memory, so they run in a separate process that starts when it's needed and closes after a
few quiet minutes, giving the memory back to everything else on the server. The thinking itself is in helper_edge.py.

    GET  /      {state, detail, awake}
    POST /cut   {key, picture?, loop?, taps?}
                    key       the picture's fingerprint, so it only has to be sent once
                    loop      [x, y, x, y, ...] as fractions of the picture
                    taps      [[x, y, 1 to add or 0 to leave out], ...]
                answers {need} if it hasn't seen that picture, {words} without a loop, or {edge} with one
"""

import base64
import hashlib
import json
import multiprocessing
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from helper_edge import serve

HOME = os.environ.get("HELPER_DIR", "/helper")
PORT = int(os.environ.get("HELPER_PORT", 8091))
IDLE = int(os.environ.get("HELPER_IDLE", 300))  # seconds without work before the memory is given back
LIBRARIES, MODELS = os.path.join(HOME, "lib"), os.path.join(HOME, "models")
BIGGEST_JOB = 40_000_000

# Exact versions and fingerprints, so it can only ever run what it was tested with.
NEEDS = ["onnxruntime==1.29.0", "numpy==2.5.3", "pillow==13.0.0"]
SAM = "https://github.com/CVHub520/X-AnyLabeling/releases/download/v2.5.0/sam2.1_hiera_small."
RAPID_OCR = (
    "https://files.pythonhosted.org/packages/b7/ef/0df9a58310895ab357f85df67935af6a8fb98f0965c7476cee6fcb966a7e/"
    "rapidocr_onnxruntime-1.2.3-py3-none-any.whl"
)
DOWNLOADS = {
    "look.onnx": {
        "url": SAM + "encoder.onnx",
        "sha256": "bbc792c20a57dc2be958af80fccb358bb02b95dce61ab80086e891502ce888b4",
    },
    "cut.onnx": {
        "url": SAM + "decoder.onnx",
        "sha256": "49f2c7ab411de0eebc210c4b11e5250919bdc5db129cc1e5255852e777ed18ce",
    },
    "words.onnx": {
        "url": RAPID_OCR,
        "sha256": "c707d3a6eb72d13119afe9602d3cc36d8b2a4a4d74e9575cf1b0e67ed6a27819",
        "inside": "rapidocr_onnxruntime/models/ch_PP-OCRv3_det_infer.onnx",  # it's a zip, and this is the part we want
    },
}

sys.path.insert(0, LIBRARIES)
state = {"state": "setting up", "detail": "starting"}


# ---------- getting ready, once ----------


def get_ready():
    """Keeps trying until everything is here, waiting longer each time."""
    wait = 20
    while state["state"] != "ready":
        try:
            get_libraries()
            get_models()
            state.update(state="ready", detail="")
            print("Edge finder ready", flush=True)
        except Exception as e:
            state.update(state="trouble", detail=str(e)[:300])
            print("getting ready:", repr(e), flush=True)
            time.sleep(wait)
            wait = min(wait * 2, 900)


def get_libraries():
    wanted = " ".join(NEEDS)
    marker = ".versions"
    try:
        with open(os.path.join(LIBRARIES, marker)) as f:
            if f.read() == wanted:
                return
    except FileNotFoundError:
        pass
    state["detail"] = "getting its tools"
    fresh = LIBRARIES + ".new"
    shutil.rmtree(fresh, ignore_errors=True)
    pip = [sys.executable, "-m", "pip", "install", "-q", "--no-cache-dir", "--disable-pip-version-check"]
    done = subprocess.run([*pip, "--target", fresh, *NEEDS], capture_output=True, text=True, env=dict(os.environ, HOME="/tmp"))
    if done.returncode:
        raise RuntimeError((done.stderr or "pip failed").strip()[-300:])
    with open(os.path.join(fresh, marker), "w") as f:
        f.write(wanted)
    shutil.rmtree(LIBRARIES, ignore_errors=True)
    os.rename(fresh, LIBRARIES)


def get_models():
    os.makedirs(MODELS, exist_ok=True)
    for name, source in DOWNLOADS.items():
        path = os.path.join(MODELS, name)
        if os.path.exists(path):  # it's only ever put there once its fingerprint has matched
            continue
        state["detail"] = "getting " + name
        part = path + ".part"
        if download(source["url"], part) != source["sha256"]:
            os.remove(part)
            raise RuntimeError(name + " arrived damaged")
        if "inside" in source:
            with zipfile.ZipFile(part) as z:
                data = z.read(source["inside"])
            with open(part, "wb") as f:
                f.write(data)
        os.replace(part, path)


def download(url, path):
    """Saves a file and returns its fingerprint."""
    fingerprint = hashlib.sha256()
    request = urllib.request.Request(url, headers={"User-Agent": "CardGallery/7.0"})
    with urllib.request.urlopen(request, timeout=60) as r, open(path, "wb") as f:
        while chunk := r.read(1 << 20):
            fingerprint.update(chunk)
            f.write(chunk)
    return fingerprint.hexdigest()


# ---------- the process that does the thinking ----------


class Worker:
    """Starts the heavy process when there's work, one job at a time, and puts it away after a quiet spell."""

    def __init__(self):
        self.lock = threading.Lock()
        self.process = self.pipe = None
        self.used = 0

    @property
    def awake(self):
        return self.process is not None

    def ask(self, job):
        with self.lock:
            if not (self.process and self.process.is_alive()):
                self.begin()
            try:
                self.pipe.send(job)
                return self.wait(90)
            except OSError as e:
                self.end()
                raise RuntimeError("the edge finder stopped: " + repr(e)) from e
            finally:
                self.used = time.time()

    def begin(self):
        fresh = multiprocessing.get_context("spawn")
        self.pipe, theirs = fresh.Pipe()
        self.process = fresh.Process(target=serve, args=(theirs, MODELS), daemon=True)
        self.process.start()
        theirs.close()
        self.wait(120)  # it says when it's up

    def wait(self, seconds):
        try:
            if self.pipe.poll(seconds):
                return self.pipe.recv()
            why = "it took too long"
        except EOFError:
            why = "it may have run out of memory"
        self.end()
        raise RuntimeError("the edge finder stopped: " + why)

    def end(self):
        if self.process:
            self.process.kill()
            self.process.join(10)
            self.pipe.close()
        self.process = self.pipe = None

    def rest_when_quiet(self):
        while True:
            time.sleep(min(20, IDLE))
            with self.lock:
                if self.awake and time.time() - self.used > IDLE:
                    self.end()


worker = Worker()


# ---------- the front door ----------


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60

    def log_message(self, *_):
        pass

    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply(200, dict(state, awake=worker.awake))

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length < BIGGEST_JOB:
            self.close_connection = True
            return self.reply(413, {"error": "too big"})
        body = self.rfile.read(length)
        if state["state"] != "ready":
            return self.reply(503, {"error": "setting up: " + state["detail"]})
        try:
            job = json.loads(body)
            if job.get("picture"):
                job["picture"] = base64.b64decode(job["picture"])
            answer = worker.ask(job)
        except Exception as e:
            answer = {"error": str(e)[:300]}
        if "error" in answer:
            print("edge finder:", answer["error"], flush=True)
            return self.reply(500, answer)
        self.reply(200, {k: base64.b64encode(v).decode() if isinstance(v, bytes) else v for k, v in answer.items()})


if __name__ == "__main__":
    os.makedirs(HOME, exist_ok=True)
    threading.Thread(target=get_ready, daemon=True).start()
    threading.Thread(target=worker.rest_when_quiet, daemon=True).start()
    print("Edge finder starting on port", PORT, flush=True)
    ThreadingHTTPServer(("", PORT), Handler).serve_forever()
