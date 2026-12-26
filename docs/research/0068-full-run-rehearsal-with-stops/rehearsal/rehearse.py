"""Drive the rehearsal, one act at a time (the order: "How it was done" in ../README.md).

    python rehearse.py ROOT world                      start the made-up world
    python rehearse.py ROOT publish                    this worktree's code -> the sealed "origin", launch pins
                                                       re-made for the made-up encode (in that copy only)
    python rehearse.py ROOT block 0|A|B|C [K=V ...]     run a launch block as the page prints it
    python rehearse.py ROOT until shots=N|clips=N|images=N|speech=N|final|gone:PATTERN|proc:PATTERN|line:TEXT
    python rehearse.py ROOT kill PATTERN [SIGNAL]      signal the rehearsal's processes whose command has PATTERN
    python rehearse.py ROOT control key=value ...      set a fault in the world
    python rehearse.py ROOT status | audit
    python rehearse.py ROOT stop                       end the world and anything else still running for this ROOT
"""
import collections
import glob
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request

TOOLS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(TOOLS, "..", "..", "..", ".."))
PAGE = "docs/research/0048-sw4-dress-rehearsal/README.md"
CHECK = "docs/research/0048-sw4-dress-rehearsal/check_ready.py"
WORLD = os.environ.get("REHEARSE_WORLD", "http://127.0.0.1:18765")
ROOT = os.path.abspath(sys.argv[1])
RUN = os.path.join(ROOT, "home/lossy-runs/star_wars_iv_v11")
MADE_UP = os.path.join(ROOT, "home/lossy-encode/sw4_v11")
LOG = os.path.join(RUN, "capped_run.log")
FILES = "characters.json costumes.json shots.json speakers.json voice_map.json"


def ask(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    with urllib.request.urlopen(WORLD + path, data) as r:
        return json.load(r)


def sealed(*cmd, **env):
    return subprocess.run([os.path.join(TOOLS, "sealed.sh"), ROOT, *cmd], env={**os.environ, **env}, check=False)


def ours(pattern, world=False):
    """This rehearsal's own processes (only they carry this REHEARSE_DIR) whose command line has the pattern."""
    found = []
    for d in glob.glob("/proc/[0-9]*"):
        try:
            with open(d + "/environ", "rb") as e, open(d + "/cmdline", "rb") as c:
                if f"REHEARSE_DIR={ROOT}\0".encode() in e.read():
                    cmd = c.read().replace(b"\0", b" ").decode(errors="replace")
                    if pattern in cmd and (world or "world.py" not in cmd):
                        found.append((int(d[6:]), cmd.strip()[:150]))
        except OSError:
            continue
    return found


def ledger():
    with open(os.path.join(ROOT, "ledger.jsonl")) as f:
        return [json.loads(x) for x in f]


def publish():
    stage = os.path.join(ROOT, "stage")
    if not os.path.isdir(stage):
        subprocess.run(["git", "clone", "-q", os.path.join(ROOT, "origin.git"), stage], check=True)
    names = subprocess.run(["git", "-C", REPO, "ls-files", "-z"], capture_output=True, check=True).stdout
    subprocess.run(["rsync", "-a", "--from0", "--files-from=-", REPO + "/", stage + "/"], input=names, check=True)
    have = subprocess.run(["sha256sum", *FILES.split()], cwd=MADE_UP, capture_output=True, text=True, check=True).stdout
    sums = {line.split()[1]: line.split()[0] for line in have.splitlines()}
    total = subprocess.run(["sha256sum"], input=have, capture_output=True, text=True, check=True).stdout
    with open(os.path.join(MADE_UP, "shots.json")) as f:
        json.load(f)
    fp = subprocess.run([os.path.join(REPO, ".venv/bin/python"), "-c",
                         "import manifest, sys; print(manifest.encode_fingerprint(sys.argv[1]))", MADE_UP],
                        cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
    path = os.path.join(stage, CHECK)
    with open(path) as f:
        text = f.read()
    text = re.sub(r'^FINGERPRINT = "\w+"', f'FINGERPRINT = "{fp}"', text, flags=re.M)
    if "REHEARSE_PINS" in os.environ:   # "shots, clips" of a smaller film, for a quick try
        text = re.sub(r"^SHOTS, CLIPS = .*", "SHOTS, CLIPS = " + os.environ["REHEARSE_PINS"], text, flags=re.M)
    for name, digest in sums.items():
        text = re.sub(rf'"{name}": "\w+"', f'"{name}": "{digest}"', text)
    with open(path, "w") as f:
        f.write(text)
    path = os.path.join(stage, PAGE)
    with open(path) as f:
        text = f.read()
    with open(path, "w") as f:
        f.write(text.replace("412d79a1dafcf6a3", total[:16]))
    who = ["-c", "user.name=r", "-c", "user.email=r@example.invalid"]
    subprocess.run(["git", *who, "commit", "-qam", "rehearsal"], cwd=stage, check=False)
    subprocess.run(["git", "push", "-q", "origin", "HEAD:main"], cwd=stage, check=True)
    print("published", fp, total[:16])


def block(name, env):
    """The launch page's block, word for word, from the sealed origin's copy of the page."""
    text = subprocess.run(["git", "-C", os.path.join(ROOT, "origin.git"), "show", f"main:{PAGE}"],
                          capture_output=True, text=True, check=True).stdout
    body = re.search(rf"^# ---- {name}\. .*?^\)$", text, re.M | re.S)[0]
    path = os.path.join(ROOT, f"block_{name}.sh")
    with open(path, "w") as f:
        f.write(body + "\n")
    t0 = time.time()
    rc = sealed("bash", path, **env).returncode
    print(f"[rehearse] block {name}: exit {rc} after {time.time() - t0:.0f} s")
    return rc


def until(what, limit=3000):
    """Wait for one thing to be true. Says so and fails if it never is."""
    t0, finals = time.time(), _finals()
    while time.time() - t0 < limit:
        if what == "final":
            hit = _finals() > finals or not ours("tools/capped_run.py")
        elif what.startswith("line:"):
            hit = what[5:] in _log_text()
        elif what.startswith("proc:"):
            hit = bool(ours(what[5:]))
        elif what.startswith("gone:"):
            hit = not ours(what[5:])
        else:
            key, n = what.split("=")
            hit = (sum(x["kind"] == "speech" for x in ledger()) if key == "speech"
                   else _done() if key == "shots" else ask("/status")[key]) >= int(n)
        if hit:
            print(f"[rehearse] {what}: yes, after {time.time() - t0:.1f} s")
            return 0
        if what.split("=")[0] in ("shots", "clips", "images") and not ours("tools/capped_run.py"):
            print(f"[rehearse] {what}: NEVER, nothing is running")
            return 1
        time.sleep(0.05)
    print(f"[rehearse] {what}: NOT within {limit} s")
    return 1


def _log_text():
    try:
        with open(LOG) as f:
            return f.read()
    except OSError:
        return ""


def _finals():
    return _log_text().count("FINAL rc=")


def _done():
    try:
        with open(os.path.join(RUN, "decode_progress_runpod-ltx25-keyframe.json")) as f:
            return len(json.load(f)["completed"])
    except (OSError, ValueError):
        return 0


def status():
    s = ask("/status")
    print(json.dumps({"shots_done": _done(), **{k: s[k] for k in ("balance", "pods", "rented", "clips", "images",
                                                                  "drawing", "fault")}}))
    for pid, cmd in ours(""):
        print("  running", pid, cmd)
    print("  journal", os.listdir(os.path.join(RUN, "runpod_journal")) if os.path.isdir(
        os.path.join(RUN, "runpod_journal")) else None)


def audit():
    """The world's own bill, and anything it was paid for twice."""
    rows = ledger()
    usd, n = collections.Counter(), collections.Counter()
    for r in rows:
        usd[r["kind"]] += r["usd"]
        n[r["kind"]] += 1
    for k in usd:
        print(f"  {k:24} {n[k]:6}  ${usd[k]:.4f}")
    print(f"  RunPod ${sum(r['usd'] for r in rows if r.get('account') == 'runpod'):.4f}")
    for kind, key in (("clip", lambda r: (r["shot"], r["part"])), ("keyframe", lambda r: r["seed"]),
                      ("sheet", lambda r: (r["key"], r["seed"])), ("speech", lambda r: r["key"]),
                      ("gemini", lambda r: r["key"])):
        seen = collections.Counter(key(r) for r in rows if r["kind"] == kind)
        twice = {k: c for k, c in seen.items() if c > 1}
        print(f"  {kind}: {len(seen)} different, {sum(seen.values())} paid, more than once: "
              f"{len(twice)} {list(twice.items())[:12]}")


if __name__ == "__main__":
    act, rest = sys.argv[2], sys.argv[3:]
    if act == "world":
        subprocess.Popen([sys.executable, os.path.join(TOOLS, "world.py"), ROOT, WORLD.rsplit(":", 1)[1]],
                         start_new_session=True, stdout=open(os.path.join(ROOT, "world.log"), "a"),
                         stderr=subprocess.STDOUT, env={"PATH": "/usr/bin:/bin", "REHEARSE_DIR": ROOT})
    elif act == "publish":
        publish()
    elif act == "block":
        sys.exit(block(rest[0], dict(x.split("=", 1) for x in rest[1:])))
    elif act == "until":
        sys.exit(until(rest[0], *map(float, rest[1:])))
    elif act == "kill":
        sig = getattr(signal, rest[1] if len(rest) > 1 else "SIGKILL")
        for pid, cmd in ours(rest[0]):
            os.kill(pid, sig)
            print("[rehearse]", sig.name, pid, cmd)
    elif act == "control":
        print(ask("/control", {k: float(v) if "." in v else int(v) if v.isdigit() else v
                               for k, v in (x.split("=", 1) for x in rest)}))
    elif act == "status":
        status()
    elif act == "audit":
        audit()
    elif act == "stop":
        for pid, cmd in ours("", world=True):
            os.kill(pid, signal.SIGTERM)
            print("[rehearse] ended", pid, cmd)
