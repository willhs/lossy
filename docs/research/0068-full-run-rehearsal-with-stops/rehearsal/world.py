"""The outside world, made up: a RunPod account, its ComfyUI pods and fal speech, on one local port.

    python world.py DIR PORT

It keeps its own bill, in DIR/ledger.jsonl, one line per thing charged for. The pipeline never sees
that file: it sees a balance. Pod time is simulated, not waited for:

    boot 900 s, an image 10 s, a clip 30 s + 20.5 s per second of video (research 0025, 0054), all at the
    pod's hourly rate; speech $0.05 per 1,000 characters (fal's own account, not RunPod's).

Faults are set by POST /control: {"die_in_clips": n} the pod vanishes while drawing the nth clip from now;
{"fail_images": n} the next n images fail; {"bad_pods": n} the next n pods cannot download their models;
{"no_capacity": n} the next n rounds find nothing to rent; {"slow": s} each clip takes s real seconds.
GET /status: balance, pods, what is being drawn.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np

from picture import H, SHEET, W, paint

DIR, PORT = sys.argv[1], int(sys.argv[2])
SECURE = {"NVIDIA RTX A6000": 0.59}
BOOT_S, IMAGE_S = 900, 10
LOCK = threading.RLock()
STATE = {"balance": 52.0, "pods": {}, "next_port": 20001, "drawing": None, "clips": 0, "images": 0, "rented": 0}
FAULT = {"die_in_clips": 0, "fail_images": 0, "bad_pods": 0, "no_capacity": 0, "slow": 0}
FILES = {}
REFUSED = ("Line 400,", "Line 900,")   # lines the made-up speech provider will not say


def bill(kind, usd, account="runpod", **what):
    with LOCK:
        if account == "runpod":
            STATE["balance"] -= usd
        with open(os.path.join(DIR, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"t": time.time(), "kind": kind, "account": account, "usd": usd, **what}) + "\n")


class Pod:
    def __init__(self, name, rate):
        self.id, self.name, self.rate = uuid.uuid4().hex[:12], name, rate
        with LOCK:
            self.port, STATE["next_port"] = STATE["next_port"], STATE["next_port"] + 1
        self.dir = os.path.join(DIR, "pods", str(self.port))
        os.makedirs(os.path.join(self.dir, "input"))
        with open(os.path.join(self.dir, "version"), "w") as f:
            f.write('__version__ = "0.30.0"\n')
        self.jobs, self.running, self.queue = {}, None, threading.Lock()
        self.alive_since = time.time()

    def info(self):
        return {"id": self.id, "name": self.name, "desiredStatus": "RUNNING", "runtime": {"ports": [
            {"privatePort": 22, "isIpPublic": True, "ip": "127.0.0.1", "publicPort": self.port}]}}

    def end(self):
        with LOCK:
            if STATE["pods"].pop(self.id, None) is None:
                return False
            bill("idle", (time.time() - self.alive_since) * self.rate / 3600, pod=self.id)
        shutil.rmtree(self.dir, ignore_errors=True)
        return True


def media(cmd, stdin, path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *cmd, path], input=stdin, check=True)
    with open(path, "rb") as f:
        data = f.read()
    os.remove(path)
    return data


def draw_clip(code, frames):
    still = np.repeat(paint(code)[None], frames, 0)
    for n in range(frames):
        x = n * 2 % (W - 30)
        still[n, 140:165, x:x + 30] = 80   # something moves, so the film check does not call it frozen
    return media(["-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", "25", "-i", "-",
                  "-f", "lavfi", "-i", f"sine=f={200 + code % 400}:r=48000:d={frames / 25}",
                  "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac"],
                 still.tobytes(), os.path.join(DIR, f"{uuid.uuid4().hex}.mp4"))


def work(pod, pid, graph):
    """One ComfyUI job, start to finish. Billed when it starts, as pod time is."""
    images = [n["inputs"]["image"] for n in graph.values() if n["class_type"] == "LoadImage"]
    text = next(n["inputs"]["text"] for n in graph.values() if n["class_type"] == "CLIPTextEncode")
    seed = next(n["inputs"]["noise_seed"] for n in graph.values() if n["class_type"] == "RandomNoise")
    is_image = any(n["class_type"] == "SaveImage" for n in graph.values())
    key = hashlib.sha1(json.dumps([text, seed, images]).encode()).hexdigest()[:16]
    with pod.queue:
        pod.running = pid
        if is_image:
            sheet = not images
            bill("sheet" if sheet else "keyframe", IMAGE_S * pod.rate / 3600, pod=pod.id, key=key, seed=seed)
            with LOCK:
                STATE["images"] += 1
                fail, FAULT["fail_images"] = FAULT["fail_images"] > 0, max(0, FAULT["fail_images"] - 1)
            if fail:
                pod.jobs[pid] = {"status": {"status_str": "error", "messages": ["made-up failure"]}}
                pod.running = None
                return
            code = SHEET + int(re.search(r"(\d+) mm", text)[1]) if sheet else seed
            size = (1024, 1024) if sheet else (W, H)
            data, name = cv2.imencode(".png", cv2.resize(paint(code), size))[1].tobytes(), f"{pid}.png"
        else:
            frames = next(n["inputs"]["length"] for n in graph.values() if "length" in n["inputs"])
            chain = next((re.match(r"chain_(\d+)_(\d+)", i) for i in images if i.startswith("chain_")), None)
            shot, part = (int(chain[1]), int(chain[2]) + 1) if chain else (seed, 0)
            with LOCK:
                STATE["drawing"] = {"shot": shot, "part": part, "pod": pod.id}
                FAULT["die_in_clips"] -= FAULT["die_in_clips"] > 0
                die = FAULT["die_in_clips"] == 0 and FAULT.pop("armed", False)
            if die:
                bill("clip lost with its pod", 30 * pod.rate / 3600, pod=pod.id, shot=shot, part=part)
                pod.end()
                return
            time.sleep(FAULT["slow"])
            data, name = draw_clip(shot, frames), f"{pid}.mp4"
            bill("clip", (30 + 20.5 * frames / 25) * pod.rate / 3600, pod=pod.id, shot=shot, part=part, frames=frames,
                 key=key, image=bool(images))
            with LOCK:
                STATE["clips"] += 1
                STATE["drawing"] = None
        FILES[name] = data
        pod.jobs[pid] = {"status": {"status_str": "success"}, "outputs": {"33": {"images": [
            {"filename": name, "subfolder": "", "type": "output"}]}}}
        pod.running = None


def runpod(call, a):
    if call == "balance":
        with LOCK:
            idle = sum((time.time() - p.alive_since) * p.rate / 3600 for p in STATE["pods"].values())
            return {"ok": STATE["balance"] - idle}
    if call == "get_pods":
        return {"ok": [p.info() for p in STATE["pods"].values()]}
    pod = STATE["pods"].get(a.get("pod_id"))
    if call == "create_pod":
        if a["cloud_type"] == "COMMUNITY" or FAULT["no_capacity"] > 0:   # community was never free in 0030
            if a["cloud_type"] == "SECURE" and a["gpu_type_id"] == "NVIDIA L40S":
                FAULT["no_capacity"] -= 1
            return {"error": "There are no longer any instances available with the requested specifications."}
        if STATE["balance"] < 0.5:
            return {"error": "Your account balance is too low to rent this pod. Please add funds."}
        pod = Pod(a["name"], SECURE.get(a["gpu_type_id"], 0.8))
        with LOCK:
            STATE["pods"][pod.id] = pod
            STATE["rented"] += 1
            if FAULT["bad_pods"] > 0:
                FAULT["bad_pods"] -= 1
                open(os.path.join(pod.dir, "bad_disk"), "w").close()
        bill("boot", BOOT_S * pod.rate / 3600, pod=pod.id)
        return {"ok": {"id": pod.id}}
    if pod is None:
        return {"error": "pod not found"}
    return {"ok": pod.info()} if call == "get_pod" else {"ok": pod.end() and None}


def fal(a):
    text = a["text"]
    if text.startswith(REFUSED):
        return {"error": "content_policy_violation: this text was refused"}
    name = f"{uuid.uuid4().hex}.mp3"
    seconds = 0.4 + len(text) / 30
    FILES[name] = media(["-f", "lavfi", "-i", f"sine=f=900:r=44100:d={seconds}"], None, os.path.join(DIR, name))
    bill("speech", len(text) * 0.05 / 1000, account="fal", key=hashlib.sha1((a["voice"] + text).encode()).hexdigest()[:16],
         text=text[:12])
    return {"audio": {"url": f"https://fal.media/{name}"}}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def reply(self, body, code=200, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def comfy(self, body):
        pod = STATE["pods"].get(self.headers["X-Host"].split("-8188.")[0])
        path = self.path.split("?")[0]
        if pod is None:
            return self.reply(b"404 page not found", 404, "text/plain")
        if path == "/prompt":
            graph = body["prompt"]
            lacking = [n["inputs"]["image"] for n in graph.values() if n["class_type"] == "LoadImage"
                       and not os.path.exists(os.path.join(pod.dir, "input", n["inputs"]["image"]))]
            if lacking:
                return self.reply({"error": f"invalid image file: {lacking}"}, 400)
            pid = uuid.uuid4().hex
            threading.Thread(target=work, args=(pod, pid, graph), daemon=True).start()
            return self.reply({"prompt_id": pid})
        if path.startswith("/history/"):
            pid = path.split("/")[-1]
            return self.reply({pid: pod.jobs[pid]} if pid in pod.jobs else {})
        if path == "/view":
            name = re.search(r"filename=([^&]+)", self.path)[1]
            return self.reply(FILES.pop(name), kind="application/octet-stream")
        if path == "/queue":
            return self.reply({"queue_running": [[0, pod.running]] if pod.running else [], "queue_pending": []})
        return self.reply({})

    def do_GET(self):
        self.handle_any(None)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.handle_any(json.loads(self.rfile.read(n) or b"{}"))

    def handle_any(self, body):
        host = self.headers.get("X-Host", "")
        try:
            if host.endswith(".proxy.runpod.net"):
                self.comfy(body)
            elif host == "fal.media":
                self.reply(FILES.pop(self.path[1:]), kind="audio/mpeg")
            elif self.path == "/fal":
                self.reply(fal(body))
            elif self.path.startswith("/runpod/"):
                self.reply(runpod(self.path[8:], body))
            elif self.path == "/control":
                with LOCK:
                    if "top_up" in body:
                        STATE["balance"] += body.pop("top_up")
                    if "end_pod" in body:
                        STATE["pods"][body.pop("end_pod")].end()
                    FAULT.update(body)
                    if body.get("die_in_clips"):
                        FAULT["armed"] = True
                self.reply(FAULT)
            elif self.path == "/status":
                self.reply({**STATE, "pods": [p.id for p in STATE["pods"].values()], "fault": FAULT,
                            "balance": runpod("balance", {})["ok"]})
            else:
                self.reply({"error": f"nothing at {host}{self.path}"}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass   # the caller was killed: that is the rehearsal


ThreadingHTTPServer.daemon_threads = True
print(f"world on {PORT}", flush=True)
ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
