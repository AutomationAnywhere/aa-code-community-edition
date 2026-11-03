"""
run_models.py -- run the same build tasks through OpenCode with different models and score each result against the
real Control Room. A model's own claim of success is recorded but never trusted: the assets are re-read and re-run here.

  python3 evals/models/run_models.py --models opencode/deepseek-v4.1-flash-free --cases api_task
  python3 evals/models/run_models.py --models opencode/glm-5.3-flash-free,opencode/big-pickle   # all cases
  python3 evals/models/run_models.py --score-only --out <results dir>                           # re-score saved runs

Each (model, case) gets a clean workspace with the plugin's skills mounted as .claude/skills and a permission file that
denies reading the saved Control Room credentials, so a weak model cannot paste them into a third-party provider.
Everything lands in Bots\\Claude\\_ModelEval\\<model>\\ on the test tenant. Fake data only. Transcripts stay local
(results/ is gitignored): they can contain whatever the model saw.
"""

from __future__ import annotations
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from scripts.aa_client import AAClient, PathNotFoundError, _INTENDED_TARGET_BY_TARGET  # noqa: E402

CASES = json.loads((Path(__file__).parent / "cases.json").read_text())
# The fork ships the AA skills, the `aa` tool and the hooks inside the binary, so that is what gets compared across models.
# Set HARNESS=opencode (with a plugin-mounted workspace) to compare the stock OpenCode + Claude plugin instead.
OPENCODE = os.environ.get("AA_CODE_BIN") or os.environ.get("OPENCODE_BIN") or shutil.which("aa-code") \
    or str(Path.home() / ".aa-code" / "bin" / "aa-code")
MOUNT_SKILLS = os.environ.get("HARNESS", "aa-code") != "aa-code"
DEFAULT_OUT = Path(__file__).parent / "results"

PERMISSIONS = {
    "$schema": "https://opencode.ai/config.json",
    "permission": {
        "*": "allow",
        "read": {"*": "allow", "*config.json": "deny", "*token_cache.json": "deny", "*.env": "deny"},
        "bash": {"*": "allow", "*config.json*": "deny", "*token_cache*": "deny", "rm *": "deny", "git push*": "deny", "sudo *": "deny"},
    },
}


def slug(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", model.split("/")[-1]).strip("-")[:40]


def make_workspace(base: Path) -> Path:
    base.mkdir(parents=True, exist_ok=True)
    (base / "opencode.json").write_text(json.dumps(PERMISSIONS, indent=2))
    skills = base / ".claude" / "skills"
    if not MOUNT_SKILLS:
        return _git_init(base)
    skills.mkdir(parents=True, exist_ok=True)
    for s in ("build", "onboarding", "improve"):
        link = skills / s
        if not link.exists():
            link.symlink_to(ROOT / "skills" / s)
    return _git_init(base)


def _git_init(base: Path) -> Path:
    if not (base / ".git").exists():
        subprocess.run(["git", "init", "-q"], cwd=base, check=False)
    return base


def summarize_events(lines: list) -> dict:
    """Best effort over OpenCode's JSON event stream: count tool calls and errors, find the last assistant text."""
    tools = errors = 0
    last_text = ""
    tokens = 0
    for line in lines:
        try:
            ev = json.loads(line)
        except Exception:
            continue
        kind, part = str(ev.get("type", "")), ev.get("part") or {}
        if kind == "tool_use":
            tools += 1
            if (part.get("state") or {}).get("status") == "error":
                errors += 1
        elif kind == "error":
            errors += 1
        elif kind == "text" and str(part.get("text", "")).strip():
            last_text = part["text"]
        elif kind == "step_finish":
            t = part.get("tokens") or {}
            tokens += int(t.get("input", 0)) + int(t.get("output", 0)) + int(t.get("reasoning", 0))
    return {"tool_events": tools, "error_events": errors, "final_text": last_text[-1500:], "tokens": tokens or None}


def run_one(model: str, case: dict, out: Path, timeout: int) -> dict:
    tag = slug(model)
    folder = f"{CASES['folder_root']}\\{tag}"
    workdir = make_workspace(out / tag / case["id"] / "workspace")
    prompt = CASES["preamble"].format(folder=folder) + "\n\n" + case["prompt"]
    t0 = time.time()
    cmd = [OPENCODE, "run", "--model", model, "--format", "json", "--auto", "--title", f"eval {tag} {case['id']}", prompt]
    try:
        p = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, timeout=timeout)
        stdout, stderr, status = p.stdout, p.stderr, f"exit {p.returncode}"
    except subprocess.TimeoutExpired as e:
        stdout, stderr, status = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or ""), "", "timeout"
    elapsed = round(time.time() - t0)
    (out / tag / case["id"] / "transcript.jsonl").write_text(stdout)
    (out / tag / case["id"] / "stderr.txt").write_text(stderr[-4000:])
    return {"model": model, "case": case["id"], "status": status, "seconds": elapsed, **summarize_events(stdout.splitlines())}


def find(client, folder: str, name: str):
    try:
        return client.find_file_by_path(f"{folder}\\{name}", workspace="private")
    except (PathNotFoundError, ValueError):
        return None


def verify(client, model: str, case: dict) -> dict:
    """Independent ground truth. Returns {"passed": bool, "problems": [...]}."""
    tag = slug(model)
    folder = f"{CASES['folder_root']}\\{tag}"
    problems = []
    asset = find(client, folder, case["asset"])
    if not asset:
        return {"passed": False, "problems": [f"{case['asset']} not found in {folder}"]}
    for extra in case.get("also_exists", []):
        if not find(client, folder, extra):
            problems.append(f"{extra} not found")
    info = client.get_file_info(asset["id"])
    if case["kind"] == "taskbot_macos":
        if client.intended_target(info) != _INTENDED_TARGET_BY_TARGET["taskbot_macos"]:
            problems.append(f"platform tag is {client.intended_target(info)}, expected MAC_OS")
        try:
            nodes = client.get_bot_content(asset["id"]).get("nodes") or []
            if len(nodes) < case.get("min_nodes", 1):
                problems.append("bot has no steps")
        except Exception as e:
            problems.append(f"content unreadable: {type(e).__name__}")
    else:
        for chk in case.get("checks", []):
            try:
                outs = client.run_and_capture_output(asset["id"], client.tag_inputs(chk["inputs"]), timeout=240)
                hay = json.dumps(outs)
                want = chk["expect_contains"]
                ok = (want.lower() in hay.lower()) if chk.get("case_insensitive") else (want in hay)
                if not ok:
                    problems.append(f"{chk['inputs']} -> {hay[:160]} (wanted {want!r})")
            except Exception as e:
                problems.append(f"{chk['inputs']} run failed: {type(e).__name__}: {str(e)[:200]}")
    return {"passed": not problems, "problems": problems}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", default="", help="comma-separated provider/model ids")
    ap.add_argument("--cases", default="", help="comma-separated case ids (default: all)")
    ap.add_argument("--out", default=str(DEFAULT_OUT / time.strftime("%Y%m%d-%H%M%S")))
    ap.add_argument("--timeout", type=int, default=900, help="seconds allowed per model run")
    ap.add_argument("--score-only", action="store_true")
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    models = [m for m in args.models.split(",") if m]
    wanted = set(c for c in args.cases.split(",") if c)
    cases = [c for c in CASES["cases"] if not wanted or c["id"] in wanted]
    client = AAClient.from_config()
    rows = []
    for model in models:
        client.ensure_folder(f"{CASES['folder_root']}\\{slug(model)}")
        for case in cases:
            print(f"== {model} / {case['id']}", flush=True)
            run = {"model": model, "case": case["id"], "status": "scored only", "seconds": 0, "tool_events": 0, "error_events": 0, "final_text": "", "tokens": None} \
                if args.score_only else run_one(model, case, out, args.timeout)
            run.update(verify(client, model, case))
            rows.append(run)
            print(f"   {'PASS' if run['passed'] else 'FAIL'}  {run['status']}  {run['seconds']}s  tools={run['tool_events']}  {'; '.join(run['problems'])[:200]}", flush=True)
            (out / "results.json").write_text(json.dumps(rows, indent=2))
    print("\n| model | case | result | seconds | tool events | note |\n|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['model']} | {r['case']} | {'PASS' if r['passed'] else 'FAIL'} | {r['seconds']} | {r['tool_events']} | {'; '.join(r['problems'])[:90]} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
