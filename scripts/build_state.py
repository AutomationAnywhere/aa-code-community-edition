"""
build_state.py -- the small state file a multi-asset build keeps, and the saved model choice per role.

  python3 scripts/build_state.py show [--file state.json]
  python3 scripts/build_state.py phase <name>
  python3 scripts/build_state.py asset <name> <id> [--type api_task] [--folder PATH]
  python3 scripts/build_state.py process-info <processInfoId>
  python3 scripts/build_state.py rename <old> <new> [--asset NAME]
  python3 scripts/build_state.py issue add "<text>" | issue resolve <number>
  python3 scripts/build_state.py roles get | set --role build --model M [--effort E] | clear [--role R]

`state.json` holds what a fresh session needs to carry on: asset ids, the Process's processInfoId, renamed variables, open issues
and the phase. Every command prints a one-line summary. The model choice per role (build, review, light, diagnosis, escalation) is saved in
the user's profile under `model_roles`, so it is asked once. See skills/build/references/build-workflow.md.
"""

from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts import config  # noqa: E402

DEFAULT_STATE = "state.json"
ROLES = ("build", "review", "light", "diagnosis", "escalation")
PHASES = ("plan", "plan_review", "user_review", "build", "verify", "done")


def _empty() -> dict:
    return {"phase": "plan", "assets": {}, "processInfoId": None, "renamed_variables": [], "issues": []}


def load_state(path: str | Path = DEFAULT_STATE) -> dict:
    """The saved state, or a fresh one if the file is missing or unreadable."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return _empty()
    return {**_empty(), **data} if isinstance(data, dict) else _empty()


def save_state(state: dict, path: str | Path = DEFAULT_STATE) -> None:
    Path(path).write_text(json.dumps(state, indent=2), encoding="utf-8")


def set_phase(phase: str, path: str | Path = DEFAULT_STATE) -> dict:
    if phase not in PHASES:
        raise ValueError(f"unknown phase {phase!r}; use one of {', '.join(PHASES)}")
    state = load_state(path)
    state["phase"] = phase
    save_state(state, path)
    return state


def set_asset(name: str, asset_id, type: str | None = None, folder: str | None = None, path: str | Path = DEFAULT_STATE) -> dict:
    """Record (or update) an asset. Fields not passed keep their earlier value."""
    if not name:
        raise ValueError("an asset needs a name")
    state = load_state(path)
    entry = state["assets"].get(name, {})
    entry["id"] = asset_id
    if type is not None:
        entry["type"] = type
    if folder is not None:
        entry["folder"] = folder
    state["assets"][name] = entry
    save_state(state, path)
    return state


def set_process_info_id(process_info_id, path: str | Path = DEFAULT_STATE) -> dict:
    state = load_state(path)
    state["processInfoId"] = process_info_id
    save_state(state, path)
    return state


def add_renamed_variable(old: str, new: str, asset: str | None = None, path: str | Path = DEFAULT_STATE) -> dict:
    """Record that a variable was renamed (a builder's name replaced by the planned one). Recording the same rename twice keeps one entry."""
    if not old or not new:
        raise ValueError("a rename needs the old and the new name")
    state = load_state(path)
    entry = {"old": old, "new": new, **({"asset": asset} if asset else {})}
    if entry not in state["renamed_variables"]:
        state["renamed_variables"].append(entry)
    save_state(state, path)
    return state


def add_issue(text: str, path: str | Path = DEFAULT_STATE) -> dict:
    if not text.strip():
        raise ValueError("an issue needs text")
    state = load_state(path)
    number = max([i["number"] for i in state["issues"]], default=0) + 1
    state["issues"].append({"number": number, "text": text.strip(), "open": True})
    save_state(state, path)
    return state


def resolve_issue(number: int, path: str | Path = DEFAULT_STATE) -> dict:
    state = load_state(path)
    for issue in state["issues"]:
        if issue["number"] == number:
            issue["open"] = False
            save_state(state, path)
            return state
    raise ValueError(f"no issue number {number}")


def summary(state: dict) -> str:
    open_issues = sum(1 for i in state["issues"] if i.get("open"))
    return (f"phase={state['phase']} assets={len(state['assets'])} processInfoId={state['processInfoId']} "
            f"renamed={len(state['renamed_variables'])} open_issues={open_issues}")


# ---------------------------------------------------------------- model choice per role (a preference, saved in the profile)
def get_roles(profile_path: str | None = None) -> dict:
    """The saved model choice, {role: {model, effort?}}; {} when none was saved."""
    roles = config.load_profile(profile_path).get("model_roles")
    return roles if isinstance(roles, dict) else {}


def set_role(role: str, model: str, effort: str | None = None, profile_path: str | None = None) -> dict:
    """Save the model (and effort) for one role, keeping the other roles."""
    if role not in ROLES:
        raise ValueError(f"unknown role {role!r}; use one of {', '.join(ROLES)}")
    if not model or not model.strip():
        raise ValueError("a role needs a model")
    roles = get_roles(profile_path)
    roles[role] = {"model": model.strip(), **({"effort": effort.strip()} if effort and effort.strip() else {})}
    config.save_profile({"model_roles": roles}, profile_path)
    return roles


def clear_roles(role: str | None = None, profile_path: str | None = None) -> dict:
    """Forget one role's choice, or all of them, so the user is asked again."""
    roles = get_roles(profile_path)
    if role is None:
        roles = {}
    elif role in ROLES:
        roles.pop(role, None)
    else:
        raise ValueError(f"unknown role {role!r}; use one of {', '.join(ROLES)}")
    config.save_profile({"model_roles": roles or None}, profile_path)
    return roles


def _main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", default=DEFAULT_STATE, help="state file (default: state.json in the current folder)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    p = sub.add_parser("phase"); p.add_argument("name")
    a = sub.add_parser("asset"); a.add_argument("name"); a.add_argument("id"); a.add_argument("--type"); a.add_argument("--folder")
    sub.add_parser("process-info").add_argument("id")
    r = sub.add_parser("rename"); r.add_argument("old"); r.add_argument("new"); r.add_argument("--asset")
    i = sub.add_parser("issue"); i.add_argument("action", choices=["add", "resolve"]); i.add_argument("value")
    ro = sub.add_parser("roles"); ro.add_argument("action", choices=["get", "set", "clear"])
    ro.add_argument("--role"); ro.add_argument("--model"); ro.add_argument("--effort"); ro.add_argument("--profile", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "roles":
            if args.action == "get":
                roles = get_roles(args.profile)
                print(json.dumps(roles) if roles else "no model choice saved")
            elif args.action == "set":
                if not args.role or not args.model:
                    raise ValueError("roles set needs --role and --model")
                roles = set_role(args.role, args.model, args.effort, args.profile)
                print(f"saved {args.role}; roles set: {', '.join(roles)}")
            else:
                roles = clear_roles(args.role, args.profile)
                print(f"cleared; roles set: {', '.join(roles) or 'none'}")
            return 0
        if args.cmd == "show":
            state = load_state(args.file)
        elif args.cmd == "phase":
            state = set_phase(args.name, args.file)
        elif args.cmd == "asset":
            state = set_asset(args.name, args.id, args.type, args.folder, args.file)
        elif args.cmd == "process-info":
            state = set_process_info_id(args.id, args.file)
        elif args.cmd == "rename":
            state = add_renamed_variable(args.old, args.new, args.asset, args.file)
        else:
            state = add_issue(args.value, args.file) if args.action == "add" else resolve_issue(int(args.value), args.file)
        print(summary(state))
        return 0
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(_main())
