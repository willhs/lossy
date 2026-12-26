"""Fail when code repeats one of the four mistakes that keep coming back here: a stale result
reused, a cut-off file taken as finished, exit 0 after a failure, spending outside the gate.

    python3 tools/rules_check.py             # exit 1 and one line per problem
    python3 tools/rules_check.py --list      # every finding, the kept ones included

| Rule | Mistake it stops | Do instead |
|---|---|---|
| reuse | a saved result reused after its inputs changed | keep a key of the inputs beside it and compare (`encode_stages.input_key`), then list the site in KEYED |
| cut-off | a half-written file taken as finished | `with manifest.writing(path) as part:` (JSON: `manifest.write_json_atomic`; ffmpeg: `manifest.ffmpeg_to`) |
| lost-output | exit 0 after a step that makes a file failed | raise, or record the unit as failed |
| dropped-outcome | exit 0 after a failed pass | pass its `exit_code` to `sys.exit` |
| unchecked-run | a failed command carried on from | `check=True`, or read the result |
| own-client | a Gemini client the spend cap does not see | `config.gemini_client` |
| paid-call | a paid call nothing bounds | list what bounds it in KEPT |

KEPT is today's findings, each with why it stands. Its counts only go down: a new site fails, and
so does an entry whose code is gone. A finding is named by file, function and target, not line.

Reads the .py files git would commit, outside OUT_OF_SCOPE. Standard library only, so it needs
no `uv sync`, keys or network. What it cannot see: a missing unit that raises nothing (a loop
that skips it), a failure printed outside an `except`, and a reuse decided from a dict in memory.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Tests, and finished experiments and demos kept as records.
OUT_OF_SCOPE = ("tests/", "docs/", "scenes/", "tools/model_pilot/", "tools/gen_music_demos.py",
                "tools/stitch_sunset.py")


@dataclass(frozen=True)
class Finding:
    rule: str
    path: str
    scope: str   # top-level function or Class.method; nested functions belong to it
    what: str    # source text of the file, call or handler
    line: int

    @property
    def key(self) -> tuple[str, str, str, str]:
        return (self.rule, self.path, self.scope, self.what)


MESSAGES = {
    "reuse": "is reused because the file exists; nothing compares what it was made from",
    "cut-off": "is written under its final name, so a kill leaves half a file that looks finished",
    "lost-output": "a step that makes a file failed, the error is printed and the code carries on",
    "dropped-outcome": "the pass's outcome is thrown away, so a failed pass exits 0",
    "unchecked-run": "the command's exit status is thrown away",
    "own-client": "builds a Gemini client the spend cap does not wrap; use config.gemini_client",
    "paid-call": "is a paid call with no listed bound on what it can spend",
}

# Reuse sites that do compare their inputs: every name must still appear in the function.
KEYED: dict[tuple[str, str, str], tuple[str, ...]] = {
    ("encode.py", "run_cast", "log_path"): ("cast_registry_key",),
    ("encode.py", "run_stage4", "log_path"): ("input_key",),
    ("encode_stages.py", "run_identity", "log_path"): ("key_of", "outdated"),
    ("encode_stages.py", "run_costumes", "log_path"): ("key_of", "outdated"),
    ("stitch.py", "_stitch_audio", "silence_path"): ("_stale_for_target",),
    ("stitch.py", "_stitch_audio", "adjusted_path"): ("_stale_for_target", "getmtime"),
    ("stitch.py", "_strip_letterbox_group", "dst"): ("getmtime",),
    ("stitch.py", "extract_native_audio", "out"): ("getmtime",),
    ("tools/cast_check.py", "ask_shots", "path"): ("run_key",),
    ("tools/claude_encode.py", "ClaudeClient.generate_content", "path"): ("request_key",),
    ("tools/face_swap.py", "load_plan", "path"): ("_inputs_key",),
    ("tools/speaker_score.py", "load_source", "path"): ("parsed_hash",),
}


def _keep(rule: str, path: str, scope: str, what: str, why: str):
    """One kept finding."""
    return (rule, path, scope, what), (1, why)


_STAGE_CACHE = "OPEN: kept by name only, so another video or threshold in the same dir reuses it"
_REPORT = "a report or experiment output written by hand-run tools; nothing resumes from it"
_NO_CAP = "OPEN: per call, no spend cap (audit R10); one call per shot or part"

KEPT: dict[tuple[str, str, str, str], tuple[int, str]] = dict([
    # reuse: today's failures. Do not add to these: keep a key of the inputs instead.
    _keep("reuse", "decode.py", "run_decode", "existing_clip_parts",
          "OPEN: research 0064 bug 13, clips with no progress file are taken for this encode's"),
    _keep("reuse", "decode.py", "run_audio", "clip_exists_for_shot",
          "OPEN: research 0064 bug 13, the same for audio clips"),
    _keep("reuse", "decode.py", "run_ab_manifest", "progress_path",
          "OPEN: A/B progress records neither the manifest nor the encode it was made from"),
    _keep("reuse", "decode.py", "run_ab_manifest", "os.path.join(clips_dir, clip_name)",
          "OPEN: an A/B clip on disk is adopted whatever prompt made it"),
    _keep("reuse", "decode.py", "generate_portraits", "portrait_path",
          "OPEN: a portrait is not redrawn when the description changes (runpod-vace only)"),
    _keep("reuse", "encode.py", "extract_keyframes", "out_path", _STAGE_CACHE),
    _keep("reuse", "encode.py", "extract_subtitles", "srt_path", _STAGE_CACHE),
    _keep("reuse", "encode.py", "detect_camera_motion", "motion_path", _STAGE_CACHE),
    _keep("reuse", "encode.py", "extract_audio", "wav_path", _STAGE_CACHE),
    _keep("reuse", "encode.py", "run_yamnet", "scores_path", _STAGE_CACHE),
    _keep("reuse", "encode.py", "detect_audio_labels", "labels_path", _STAGE_CACHE),
    _keep("reuse", "eval.py", "extract_eval_keyframes", "out_path",
          "OPEN: eval frames of an earlier reconstruction are reused"),
    _keep("reuse", "speaker_voices.py", "run_voices", "traits_path",
          "OPEN: checks model and padding, not the dialog lines the reads are numbered by"),
    _keep("reuse", "stitch.py", "extract_native_audio", "progress_path",
          "OPEN: shots outside the range are carried over and stamped with this encode"),
    _keep("reuse", "encode.py", "run_stage3", "characters_path",
          "carries the curated fields of the old registry over on purpose"),
    _keep("reuse", "encode.py", "run_cast", "pre",
          "stage 3 deletes characters.pre_cast.json when it rewrites the registry (research 0055)"),
    _keep("reuse", "dialog_turns.py", "run_split_dialog", "traits",
          "renumbers the saved reads to the new dialog lines: the change being applied"),
    # cut-off
    _keep("cut-off", "strategies_video.py", "RunPodWanStrategy._extract_last_frame", "out_path",
          "a temporary frame, extracted again for every part and checked before use"),
    _keep("cut-off", "tools/eval_audio_captioning.py", "extract_clips", "clip_path", _REPORT),
    _keep("cut-off", "tools/eval_audio_captioning.py", "write_report", "output_path", _REPORT),
    _keep("cut-off", "tools/eval_audio_captioning.py", "main", "results_path", _REPORT),
    _keep("cut-off", "tools/fidelity.py", "write_json", "path", _REPORT),
    _keep("cut-off", "tools/fidelity.py", "main", "os.path.join(args.out, 'contact_sheet.jpg')", _REPORT),
    _keep("cut-off", "tools/rd_curve.py", "av1_command", "os.path.join(out_dir, f'av1_{kbps}k')", _REPORT),
    # lost-output
    _keep("lost-output", "decode.py", "generate_portraits", "except Exception",
          "OPEN: a portrait that fails to draw is left out and the render goes on (runpod-vace only)"),
    # paid-call: each with what bounds it. A new one needs its bound written here.
    _keep("paid-call", "keyframes.py", "FalKleinGenerator._call", "fal_client.subscribe",
          "--keyframe-fal-cap"),
    _keep("paid-call", "strategies_audio.py", "SpeechStrategy.generate", "fal_client.subscribe",
          "one call per dialog line, about $2.70 for Star Wars IV (research 0064)"),
    _keep("paid-call", "decode.py", "generate_portraits", "fal_client.subscribe", "one call per character"),
    _keep("paid-call", "strategies_video.py", "ReplicateWanStrategy.generate", "replicate.run", _NO_CAP),
    _keep("paid-call", "strategies_video.py", "FalSeedanceStrategy.generate", "fal_client.subscribe", _NO_CAP),
    _keep("paid-call", "strategies_audio.py", "ElevenLabsStrategy.generate", "fal_client.subscribe", _NO_CAP),
    _keep("paid-call", "strategies_audio.py", "MMAudioStrategy.generate", "fal_client.subscribe", _NO_CAP),
    _keep("paid-call", "strategies_audio.py", "ReplicateMusicGenStrategy.generate", "replicate.run", _NO_CAP),
])


# ---------------------------------------------------------------------------
# Reading the source
# ---------------------------------------------------------------------------

def _text(node: ast.AST) -> str:
    return " ".join(ast.unparse(node).split())


def _callee(call: ast.Call) -> str:
    return _text(call.func)


def _scopes(tree: ast.Module):
    """(name, [nodes]) for each top-level function, each method, and the module's own code."""
    rest = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node.name, [node]
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    yield f"{node.name}.{item.name}", [item]
                else:
                    rest.append(item)
        else:
            rest.append(node)
    yield "<module>", rest


def _walk(nodes: Sequence[ast.AST]):
    for node in nodes:
        yield from ast.walk(node)


@dataclass(frozen=True)
class Write:
    target: ast.expr
    line: int
    whole: bool   # the target only ever holds a complete file, or nothing reads it later


def _ffmpeg_output(node: ast.expr) -> ast.expr | None:
    """The output of an ffmpeg argument list (`[...]` or `[...] + x + [...]`), else None."""
    first = node
    while isinstance(first, ast.BinOp) and isinstance(first.op, ast.Add):
        first = first.left
    if not (isinstance(first, ast.List) and first.elts and isinstance(first.elts[0], ast.Constant)
            and first.elts[0].value == "ffmpeg"):
        return None
    last = node.right if isinstance(node, ast.BinOp) else node
    if not (isinstance(last, ast.List) and last.elts):
        return None
    args = [e for e in last.elts if not (isinstance(e, ast.Constant) and e.value == "-y")]
    if not args:
        return None
    out = args[-1]
    if isinstance(out, ast.Starred):
        return None
    if isinstance(out, ast.Constant) and out.value in ("-", "pipe:1", os.devnull):
        return None
    if _text(out) == "os.devnull":
        return None
    return out


def _opens_for_writing(call: ast.Call) -> ast.expr | None:
    name = _callee(call)
    if name in ("open", "io.open", "gzip.open") and call.args:
        target, mode_at = call.args[0], 1
    elif isinstance(call.func, ast.Attribute) and call.func.attr == "open" and name != "os.open":
        target, mode_at = call.func.value, 0
    else:
        return None
    mode = next((k.value for k in call.keywords if k.arg == "mode"),
                call.args[mode_at] if len(call.args) > mode_at else None)
    if isinstance(mode, ast.Constant) and isinstance(mode.value, str) and set(mode.value) & set("wx"):
        return target
    return None


def _raw_write(call: ast.Call) -> ast.expr | None:
    """The file a call writes directly, else None. Appending is not writing whole files."""
    target = _opens_for_writing(call)
    if target is not None:
        return target
    name = _callee(call)
    if isinstance(call.func, ast.Attribute) and call.func.attr in ("write_text", "write_bytes"):
        return call.func.value
    if name in ("np.save", "np.savez", "np.savez_compressed", "cv2.imwrite", "torchaudio.save") and call.args:
        return call.args[0]
    if name in ("shutil.copy", "shutil.copy2", "shutil.copyfile", "shutil.move") and len(call.args) > 1:
        return call.args[1]
    return None


def _temp_names(nodes: Sequence[ast.AST]) -> set[str]:
    """Names holding a throwaway path: nothing from another run is ever read back from one."""
    makers = ("tempfile.TemporaryDirectory", "tempfile.NamedTemporaryFile", "tempfile.mkdtemp",
              "tempfile.gettempdir", "tempfile.mktemp")
    names: set[str] = set()

    def temporary(expr: ast.AST) -> bool:
        return any((isinstance(n, ast.Call) and _callee(n) in makers)
                   or (isinstance(n, ast.Name) and n.id in names) for n in ast.walk(expr))

    for _ in range(2):   # ast.walk is not source order: a second pass follows one more hop
        for node in _walk(nodes):
            if isinstance(node, ast.withitem) and isinstance(node.optional_vars, ast.Name) \
                    and temporary(node.context_expr):
                names.add(node.optional_vars.id)
            elif isinstance(node, ast.Assign) and temporary(node.value):
                names |= {t.id for t in node.targets if isinstance(t, ast.Name)}
    return names


def _writes(nodes: Sequence[ast.AST]) -> list[Write]:
    """Every file this code writes, and whether each write is safe against a kill."""
    renamed_from: set[str] = set()
    helper_names: set[str] = set()   # bound by `with writing(...) as name`
    helper_args: set[int] = set()    # argument lists handed to ffmpeg_to, which renames
    for node in _walk(nodes):
        if isinstance(node, ast.Call) and node.args:
            if _callee(node) in ("os.replace", "os.rename"):
                renamed_from.add(_text(node.args[0]))
            if _callee(node).endswith("ffmpeg_to"):
                helper_args.add(id(node.args[0]))
        if isinstance(node, ast.withitem) and isinstance(node.context_expr, ast.Call) \
                and _callee(node.context_expr).split(".")[-1] == "writing" and node.optional_vars:
            helper_names.add(_text(node.optional_vars))
    temps = _temp_names(nodes)

    def whole(target: ast.expr) -> bool:
        return (_text(target) in renamed_from | helper_names
                or any(isinstance(n, ast.Name) and n.id in temps for n in ast.walk(target)))

    out, inner = [], set()
    for node in _walk(nodes):
        if isinstance(node, ast.Call):
            target = _raw_write(node)
            if target is not None:
                out.append(Write(target, node.lineno, whole(target)))
            name = _callee(node).split(".")[-1]
            if name in ("writing", "write_json_atomic") and node.args:
                out.append(Write(node.args[0], node.lineno, True))
            if name in ("replace", "rename") and _callee(node).startswith("os.") and len(node.args) > 1:
                out.append(Write(node.args[1], node.lineno, True))
        if isinstance(node, (ast.List, ast.BinOp)) and id(node) not in inner:
            target = _ffmpeg_output(node)
            if target is not None:
                inner |= {id(n) for n in ast.walk(node)}
                out.append(Write(target, node.lineno, id(node) in helper_args or whole(target)))
    return out


# ---------------------------------------------------------------------------
# The rules
# ---------------------------------------------------------------------------

def _exists_target(node: ast.AST) -> ast.expr | None:
    if not isinstance(node, ast.Call):
        return None
    if _callee(node) in ("os.path.exists", "os.path.isfile") and node.args:
        return node.args[0]
    if isinstance(node.func, ast.Attribute) and node.func.attr in ("exists", "is_file") and not node.args:
        return node.func.value
    return None


def _adopts(body: list[ast.stmt]) -> bool:
    """Does a branch taken because a file exists end the unit: skip it, or hand the file back?"""
    last = body[-1]
    if isinstance(last, ast.Continue):
        return True
    if not isinstance(last, ast.Return) or last.value is None:
        return False
    empty = isinstance(last.value, ast.Constant) and last.value.value in (None, False, 0, "")
    return not empty


def _only_removes(body: list[ast.stmt]) -> bool:
    return all(isinstance(s, ast.Expr) and isinstance(s.value, ast.Call)
               and _callee(s.value) in ("os.remove", "os.unlink") for s in body)


# `manifest` helpers whose answer is "these clips are already made".
_ADOPTERS = ("clip_exists_for_shot", "existing_clip_parts")


def _loaders(trees: dict[str, ast.Module]) -> dict[str, int]:
    """Functions that test whether a path they were handed exists: name -> that argument's position.

    ``load_log(path)`` resuming a saved file is the same reuse as doing it inline.
    """
    found = {}
    for tree in trees.values():
        for fn in tree.body:
            if not isinstance(fn, ast.FunctionDef):
                continue
            params = [a.arg for a in fn.args.args]
            for node in ast.walk(fn):
                target = _exists_target(node)
                if isinstance(target, ast.Name) and target.id in params:
                    found[fn.name] = params.index(target.id)
    return found


def _reuse(nodes: Sequence[ast.AST], writes: list[Write], loaders: dict[str, int]):
    """(what, line) for each file taken as good because it is there.

    Three shapes: tested for (here or by a loader) before this function writes it; a branch that
    skips or returns because it exists; a `manifest` helper that adopts clips on disk. Not reuse:
    a test after the write (did it work?), one that only removes, and `if not exists:` giving up.
    """
    first_write: dict[str, int] = {}
    for w in writes:
        text = _text(w.target)
        first_write[text] = min(w.line, first_write.get(text, w.line))

    skip: set[int] = set()
    for node in _walk(nodes):
        if not isinstance(node, ast.If):
            continue
        if _only_removes(node.body):
            skip |= {id(n) for n in ast.walk(node.test)}
        elif isinstance(node.test, ast.UnaryOp) and isinstance(node.test.op, ast.Not):
            target = _exists_target(node.test.operand)
            made = {_text(w.target) for w in writes if node.lineno <= w.line <= (node.end_lineno or w.line)}
            if target is not None and _text(target) not in made:
                skip.add(id(node.test.operand))   # "nothing to do", not "make it once"

    for node in _walk(nodes):
        if not isinstance(node, (ast.expr, ast.stmt)):
            continue
        target = _exists_target(node)
        if target is None and isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            at = loaders.get(node.func.id)
            if at is not None and len(node.args) > at:
                target = node.args[at]
        if target is not None and id(node) not in skip \
                and node.lineno <= first_write.get(_text(target), 0):
            yield _text(target), node.lineno
        if isinstance(node, ast.Call) and _callee(node).split(".")[-1] in _ADOPTERS:
            yield _callee(node).split(".")[-1], node.lineno
        if isinstance(node, ast.If) and not isinstance(node.test, ast.UnaryOp) and _adopts(node.body):
            for part in ast.walk(node.test):
                target = _exists_target(part)
                if target is not None and node.lineno <= first_write.get(_text(target), node.lineno):
                    yield _text(target), node.lineno


_MAKERS = ("_run_ffmpeg", "ffmpeg_to", "_ffmpeg_to", "writing", "write_json_atomic")


def _makes_output(body: list[ast.stmt]) -> bool:
    """Does this code make a file, or buy something?"""
    for node in _walk(body):
        if isinstance(node, ast.Call):
            sdk, _, method = _callee(node).partition(".")
            if _raw_write(node) is not None or method in _PAID.get(sdk, ()) \
                    or _callee(node).split(".")[-1] in _MAKERS:
                return True
    return False


def _only_reports(handler: ast.ExceptHandler) -> bool:
    """An `except` that prints and does nothing else (removing a file is not dealing with it)."""
    said = False
    stack: list[ast.AST] = list(handler.body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.Raise, ast.Return, ast.Assign, ast.AugAssign, ast.AnnAssign,
                             ast.NamedExpr, ast.Yield)):
            return False
        if isinstance(node, ast.Call):
            if _callee(node) in ("print", "sys.stderr.write", "traceback.print_exc"):
                said = True
                continue
            if _callee(node) not in ("os.remove", "os.unlink", "os.path.exists"):
                return False
        stack.extend(ast.iter_child_nodes(node))
    return said


_PAID = {"fal_client": ("subscribe", "run", "submit", "stream", "subscribe_async", "run_async", "submit_async"),
         "replicate": ("run", "stream", "async_run", "predictions.create")}
_PAID_HOSTS = ("fal.run", "api.replicate.com", "generativelanguage.googleapis.com", "aiplatform.googleapis.com",
               "api.anthropic.com", "api.openai.com", "api.elevenlabs.io")


def _outcome_functions(trees: dict[str, ast.Module]) -> set[str]:
    return {n.name for tree in trees.values() for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.returns is not None
            and _text(n.returns).strip("'\"") == "DecodeOutcome"}


def _scope_findings(path: str, scope: str, nodes: Sequence[ast.AST], outcomes: set[str],
                    loaders: dict[str, int]) -> list[Finding]:
    found: list[Finding] = []

    def add(rule: str, what: str, line: int) -> None:
        found.append(Finding(rule, path, scope, what, line))

    writes = _writes(nodes)
    for w in writes:
        if not w.whole:
            add("cut-off", _text(w.target), w.line)

    seen: set[str] = set()   # one finding per file per function, however often it is tested
    for what, line in sorted(_reuse(nodes, writes, loaders), key=lambda r: r[1]):
        if what not in seen:
            seen.add(what)
            add("reuse", what, line)

    for node in _walk(nodes):
        if isinstance(node, ast.Try) and _makes_output(node.body):
            for handler in node.handlers:
                kind = _text(handler.type) if handler.type else ""
                if kind != "KeyboardInterrupt" and _only_reports(handler):
                    add("lost-output", f"except {kind}".strip(), handler.lineno)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            name = _callee(node.value)
            if name.split(".")[-1] in outcomes:
                add("dropped-outcome", name, node.lineno)
            if name in ("subprocess.run", "subprocess.call", "os.system") and not any(
                    k.arg == "check" and getattr(k.value, "value", False) is True for k in node.value.keywords):
                add("unchecked-run", name, node.lineno)
        if isinstance(node, ast.Call):
            name = _callee(node)
            if name in ("genai.Client", "google.genai.Client") and path != "config.py":
                add("own-client", name, node.lineno)
            sdk, _, method = name.partition(".")
            if method in _PAID.get(sdk, ()):
                add("paid-call", name, node.lineno)
        if isinstance(node, ast.ImportFrom):
            if node.module == "google.genai" and any(a.name == "Client" for a in node.names):
                add("own-client", "from google.genai import Client", node.lineno)
            if node.module in _PAID:
                add("paid-call", f"from {node.module} import", node.lineno)
        if isinstance(node, ast.Import) and any(a.name in _PAID and a.asname for a in node.names):
            add("paid-call", "import under another name", node.lineno)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and path != "tools/rules_check.py" \
                and any(f"//{h}" in node.value or f".{h}" in node.value for h in _PAID_HOSTS):
            add("paid-call", "a paid API address", node.lineno)
    return found


def _parse(files: dict[str, str]) -> tuple[dict[str, ast.Module], list[str]]:
    trees, broken = {}, []
    for path, text in files.items():
        try:
            trees[path] = ast.parse(text)
        except SyntaxError as e:
            broken.append(f"{path}:{e.lineno or 1}: does not parse, so it cannot be checked")
    return trees, broken


def findings_in(files: dict[str, str]) -> list[Finding]:
    """Every finding in ``{path: source}``, the kept ones included."""
    trees, _ = _parse(files)
    outcomes, loaders = _outcome_functions(trees), _loaders(trees)
    return [f for path, tree in sorted(trees.items()) for scope, nodes in _scopes(tree)
            for f in _scope_findings(path, scope, nodes, outcomes, loaders)]


def _names_in(tree: ast.Module, scope: str) -> set[str]:
    nodes = dict(_scopes(tree)).get(scope, [])
    return {n.id if isinstance(n, ast.Name) else n.attr
            for n in _walk(nodes) if isinstance(n, (ast.Name, ast.Attribute))}


def judge(files: dict[str, str], kept=None, keyed=None) -> list[str]:
    """What is wrong with ``{path: source}``: new findings, lost input checks, stale entries."""
    kept = KEPT if kept is None else kept
    keyed = KEYED if keyed is None else keyed
    trees, wrong = _parse(files)
    by_key: dict[tuple, list[Finding]] = defaultdict(list)
    for f in findings_in(files):
        by_key[f.key].append(f)

    for key, found in by_key.items():
        rule, path, scope, what = key
        if rule == "reuse" and (path, scope, what) in keyed:
            missing = [n for n in keyed[(path, scope, what)] if n not in _names_in(trees[path], scope)]
            if missing:
                wrong.append(f"{path}:{found[0].line}: [reuse] {what} in {scope} no longer calls "
                             f"{', '.join(missing)}, which compared what it was made from")
            continue
        allowed = kept.get(key, (0, ""))[0]
        if len(found) > allowed:
            lines = ",".join(str(f.line) for f in found)
            extra = f" ({len(found)} here, {allowed} kept)" if allowed else ""
            wrong.append(f"{path}:{lines}: [{rule}] {what} in {scope}: {MESSAGES[rule]}{extra}")

    for key, (allowed, _) in kept.items():
        if len(by_key.get(key, ())) < allowed:
            wrong.append(f"tools/rules_check.py: KEPT lists {allowed} x {key}, found "
                         f"{len(by_key.get(key, ()))}: lower or remove the entry")
    for path, scope, what in keyed:
        if ("reuse", path, scope, what) not in by_key:
            wrong.append(f"tools/rules_check.py: KEYED lists {(path, scope, what)}, which is gone: remove it")
    return sorted(wrong)


def sources(repo: str = REPO) -> dict[str, str]:
    done = subprocess.run(["git", "-C", repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard",
                           "--", "*.py"], capture_output=True, check=False)
    if done.returncode != 0:   # an unreadable repo is not a clean one
        sys.exit(f"rules_check: git ls-files failed: {done.stderr.decode(errors='replace').strip()}")
    files = {}
    for path in filter(None, done.stdout.decode().split("\0")):
        if path.startswith(OUT_OF_SCOPE):
            continue
        try:
            with open(os.path.join(repo, path), encoding="utf-8", errors="replace") as f:
                files[path] = f.read()
        except FileNotFoundError:
            continue   # deleted, not yet staged
    return files


def main(argv: list[str]) -> int:
    files = sources()
    if "--list" in argv:
        for f in findings_in(files):
            print(f"{f.rule:<16} {f.path}:{f.line}  {f.scope}  {f.what}")
        return 0
    wrong = judge(files)
    for line in wrong:
        print(line)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
