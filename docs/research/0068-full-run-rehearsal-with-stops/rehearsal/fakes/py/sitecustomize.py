"""Loaded by every Python in the rehearsal: nothing leaves this machine, and waiting is short.

* a socket to anything but this machine is refused;
* httpx sends every request to the made-up world, with the host it meant in X-Host;
* TMDB's cast list comes from film.json;
* time.sleep waits a hundredth, and the pod boot deadlines shrink with it;
* faces are recognised by a made-up embedder (no model files).
"""
import importlib.machinery
import io
import json
import os
import socket
import sys
import time

if "REHEARSE_WORLD" not in os.environ:
    raise SystemExit("rehearsal fakes loaded without REHEARSE_WORLD")
SCALE = float(os.environ.get("REHEARSE_SLEEP", "0.01"))
_sleep, _connect = time.sleep, socket.socket.connect
time.sleep = lambda s: _sleep(s * SCALE)


def _local_only(self, address):
    if self.family != socket.AF_UNIX and address[0] not in ("127.0.0.1", "localhost", "::1"):
        raise OSError(f"rehearsal: refused a real connection to {address}")
    return _connect(self, address)


socket.socket.connect = _local_only


def _httpx(module):
    send = module.HTTPTransport.handle_request
    world = module.URL(os.environ["REHEARSE_WORLD"])

    def handle_request(self, request):
        request.headers["X-Host"] = request.url.host
        request.url = request.url.copy_with(scheme=world.scheme, host=world.host, port=world.port)
        return send(self, request)
    module.HTTPTransport.handle_request = handle_request


def _urllib(module):
    real = module.urlopen

    def urlopen(url, *a, **kw):
        if "themoviedb.org" in str(getattr(url, "full_url", url)):
            with open(os.path.join(os.environ["REHEARSE_DIR"], "film", "film.json")) as f:
                cast = [{"character": c["display"], "name": f"Actor {c['mark']}"} for c in json.load(f)["characters"]]
            return io.BytesIO(json.dumps({"cast": cast}).encode())
        return real(url, *a, **kw)
    module.urlopen = urlopen


def _faces(module):
    import zlib

    def faces(self, png):
        rng = module.np.random.default_rng(zlib.crc32(png))
        v = rng.normal(size=128)
        return [v / module.np.linalg.norm(v)]
    module.FaceIdentity.faces = faces


def _pods(module):
    module.POD_READY_TIMEOUT = module.COMFYUI_READY_TIMEOUT = 600 * SCALE


PATCHES = {"httpx": _httpx, "urllib.request": _urllib, "faces": _faces, "runpod_pod": _pods}


class _Finder:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name not in PATCHES:
            return None
        spec = importlib.machinery.PathFinder.find_spec(name, path)
        if spec is None:
            return None
        run = spec.loader.exec_module

        def exec_module(module):
            run(module)
            PATCHES[name](module)
        spec.loader.exec_module = exec_module
        return spec


sys.meta_path.insert(0, _Finder)
