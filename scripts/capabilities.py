"""
capabilities.py -- the registry for the plugin's capability packs.

A capability is a folder under capabilities/<id>/ with a capability.json manifest. The core never hard-codes what
exists: it discovers manifests, checks they are compatible with this core, and routes requests to them. Adding a
capability means adding a folder; nothing in the core changes.

  python3 scripts/capabilities.py list                       # what is installed and whether it is usable
  python3 scripts/capabilities.py validate                   # manifest problems (also run by scripts/review.py)
  python3 scripts/capabilities.py route "build an ai skill"  # which capability handles a request
  python3 scripts/capabilities.py integration --need salesforce --packages Salesforce,REST   # preference order
  python3 scripts/capabilities.py extension --rest yes --local no --repeated yes   # no action exists: connector, package or neither?
"""

from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CAPABILITIES_DIR = ROOT / "capabilities"
KINDS = ("asset", "integration", "specialist")
STATUSES = ("stable", "experimental")
REQUIRED = ("id", "name", "version", "min_core", "kind", "summary", "triggers", "docs", "maintainers", "status")
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


# ---------------------------------------------------------------- versions
def parse_version(v: str) -> tuple:
    if not SEMVER.match(str(v)):
        raise ValueError(f"not a semantic version (x.y.z): {v!r}")
    return tuple(int(p) for p in v.split("."))


def core_version() -> str:
    return json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]


def is_compatible(min_core: str, core: str | None = None) -> bool:
    return parse_version(core or core_version()) >= parse_version(min_core)


# ---------------------------------------------------------------- loading and validation
def validate_manifest(m: dict, folder: Path | None = None, root: Path = ROOT) -> list:
    """Return a list of human-readable problems (empty = valid)."""
    problems = []
    for key in REQUIRED:
        if key not in m or m[key] in ("", None, []):
            problems.append(f"missing required field '{key}'")
    if problems:
        return problems
    if not re.match(r"^[a-z][a-z0-9-]*$", m["id"]):
        problems.append(f"id '{m['id']}' must be lowercase letters, digits and hyphens")
    if folder is not None and folder.name != m["id"]:
        problems.append(f"folder name '{folder.name}' does not match id '{m['id']}'")
    for key in ("version", "min_core"):
        if not SEMVER.match(str(m[key])):
            problems.append(f"'{key}' must be a semantic version x.y.z, got {m[key]!r}")
    if m["kind"] not in KINDS:
        problems.append(f"kind '{m['kind']}' must be one of {KINDS}")
    if m["status"] not in STATUSES:
        problems.append(f"status '{m['status']}' must be one of {STATUSES}")
    if not isinstance(m["triggers"], list) or not all(isinstance(t, str) for t in m["triggers"]):
        problems.append("'triggers' must be a list of phrases")
    if "examples" in m and (not isinstance(m["examples"], list) or not m["examples"]
                            or not all(isinstance(e, str) and e.strip() for e in m["examples"])):
        problems.append("'examples' must be a non-empty list of things a person could say")
    # Test files ship only in a development checkout (pytest.ini marks one); the plugin branch for Anthropic's directory
    # leaves them out, and a capability must not become unusable because its unit tests are not installed.
    tests = list(m.get("tests", [])) if (root / "pytest.ini").exists() else []
    for rel in list(m.get("docs", [])) + list(m.get("fixtures", [])) + tests:
        if not (root / rel).exists():
            problems.append(f"referenced path does not exist: {rel}")
    if "parent" in m and (not isinstance(m["parent"], str) or not re.match(r"^[a-z][a-z0-9-]*$", m["parent"]) or m["parent"] == m["id"]):
        problems.append("'parent' must be the id of a different capability")
    if "learning_areas" in m and (not isinstance(m["learning_areas"], list) or not m["learning_areas"]
                                  or not all(isinstance(x, str) and re.match(r"^[a-z][a-z0-9_]*$", x) for x in m["learning_areas"])):
        problems.append("'learning_areas' must be a non-empty list of learning areas (e.g. [\"taskbot\"])")
    if m["status"] == "stable" and m["kind"] == "asset" and not m.get("tests"):
        problems.append("a stable asset capability must list at least one test")
    return problems


def load_all(directory: Path = CAPABILITIES_DIR, core: str | None = None) -> list:
    """Every manifest found, annotated with `_usable` and `_reason`. A broken or incompatible capability is reported,
    never fatal: one bad contribution must not stop the plugin from working."""
    found = []
    if not directory.is_dir():
        return found
    for folder in sorted(p for p in directory.iterdir() if p.is_dir()):
        f = folder / "capability.json"
        if not f.exists():
            continue
        try:
            m = json.loads(f.read_text())
        except json.JSONDecodeError as e:
            found.append({"id": folder.name, "_usable": False, "_reason": f"capability.json is not valid JSON: {e}", "_folder": folder})
            continue
        problems = validate_manifest(m, folder)
        m["_folder"] = folder
        if problems:
            m["_usable"], m["_reason"] = False, "; ".join(problems)
        elif not is_compatible(m["min_core"], core):
            m["_usable"], m["_reason"] = False, f"needs core >= {m['min_core']} (this is {core or core_version()}); update the plugin"
        else:
            m["_usable"], m["_reason"] = True, ""
        found.append(m)
    ids = {c["id"]: c for c in found}
    for c in found:   # a child is only usable when its parent is: it extends the parent's builder, it does not replace it
        parent = c.get("parent")
        if c.get("_usable") and parent:
            if parent not in ids:
                c["_usable"], c["_reason"] = False, f"parent capability '{parent}' is not installed"
            elif not ids[parent].get("_usable"):
                c["_usable"], c["_reason"] = False, f"parent capability '{parent}' is unusable"
            elif ids[parent].get("parent"):
                c["_usable"], c["_reason"] = False, "capabilities nest one level only (a parent cannot itself have a parent)"
    return found


def children(parent_id: str, capabilities: list | None = None) -> list:
    """Usable sub-capabilities of `parent_id` (e.g. the UI automation inside TaskBots)."""
    caps = capabilities if capabilities is not None else load_all()
    return [c for c in caps if c.get("parent") == parent_id and c.get("_usable")]


# ---------------------------------------------------------------- routing
def route(request: str, capabilities: list | None = None) -> list:
    """Rank usable capabilities for a free-text request by trigger phrases. Returns [(score, capability)], best first.
    A routing hint, not a decision: the build skill still reads the winner's docs and may ask the user."""
    caps = capabilities if capabilities is not None else load_all()
    text = request.lower()
    ranked = []
    for c in caps:
        if not c.get("_usable"):
            continue
        score = sum(len(t.split()) for t in c["triggers"] if t.lower() in text)
        if score:
            ranked.append((score, c))
    return sorted(ranked, key=lambda x: (-x[0], x[1]["id"]))


def overview(capabilities: list | None = None) -> list:
    """What to tell someone who asks "what can you do?": every usable capability that has examples, a part after the thing it is part of.
    Each: {id, name, status, summary, examples, parent}. Built from the manifests, so it is only ever what is installed and working."""
    caps = capabilities if capabilities is not None else load_all()
    usable = [c for c in caps if c.get("_usable") and c.get("examples")]
    top = [c for c in usable if not c.get("parent")]
    ordered = [x for c in top for x in [c] + [k for k in usable if k.get("parent") == c["id"]]]
    ordered += [c for c in usable if c.get("parent") and c["parent"] not in {t["id"] for t in top}]
    return [{"id": c["id"], "name": c["name"], "status": c["status"], "summary": c["summary"], "examples": c["examples"],
             "parent": c.get("parent")} for c in ordered]


# ---------------------------------------------------------------- integration preference order
def integration_options(need: str, tenant_packages=(), preferences: dict | None = None, custom_connectors=(),
                        user_asked_for_package: bool = False, repeated_use: bool = False) -> dict:
    """How to reach an external system, in the order the plugin prefers.

      1. An out-of-the-box package already in the Control Room (always wins -- no question asked).
      2. The choice this user already made for this need (profile `integration_preferences`).
      3. An existing custom connector in the Control Room.
      4. REST / Python from the build (no new asset to maintain).
      5. A new custom package -- only if the user asked for one, or this is a platform used repeatedly.

    Returns {"options": [...ordered...], "ask": bool, "reason": str}. When more than one option below #1 is viable and
    the user has no saved preference, `ask` is True: present the tradeoff in one line and let them pick."""
    need_l = need.lower()
    oob = [p for p in tenant_packages if need_l in p.lower()]
    if oob:
        return {"options": [{"tier": "oob_package", "detail": oob[0]}], "ask": False, "reason": "an out-of-the-box package exists; it always wins"}
    preferred = (preferences or {}).get(need_l)
    if preferred:
        return {"options": [{"tier": preferred, "detail": "saved preference"}], "ask": False, "reason": "using the choice saved for this need"}
    options = []
    conn = [c for c in custom_connectors if need_l in c.lower()]
    if conn:
        options.append({"tier": "custom_connector", "detail": conn[0]})
    options.append({"tier": "rest_python", "detail": "call the service's REST API from the build"})
    if user_asked_for_package or repeated_use:
        options.append({"tier": "custom_package", "detail": "build a custom package (WINDOWS/MAC_OS targets only)"})
    ask = len(options) > 1
    return {"options": options, "ask": ask,
            "reason": "several viable approaches and no saved preference; ask the user" if ask else "only REST/Python is viable"}


# ---------------------------------------------------------------- connector or package
def extension_choice(rest_api=None, local_or_non_http=None, repeated_use=None) -> dict:
    """"I need an action that doesn't exist": a custom connector, a custom package, or neither?
    (Only reached when no out-of-the-box package covers it; see integration_options.) Each answer is "yes", "no" or None (unknown).

      rest_api            the system has a REST/JSON API we can call
      local_or_non_http   the work is not plain HTTP calls: local files or desktop apps, SOAP/binary/SDK-only systems, signed or
                          multi-step authentication, form/multipart/streamed bodies, or logic that has to run on the device
      repeated_use        several automations, or other people or an AI agent, will call it

    A connector is one HTTP call per action and runs in API Tasks and TaskBots; a package is Java, can do anything, and runs only
    in TaskBots on a Windows/macOS device. Returns {"recommend": tier or None, "why": [...], "ask": [unanswered keys]}."""
    answers = {"rest_api": rest_api, "local_or_non_http": local_or_non_http, "repeated_use": repeated_use}
    if local_or_non_http == "yes":
        return {"recommend": "custom_package", "ask": [], "why": [
            "the work is more than HTTP calls (local files or desktop apps, a non-REST protocol, custom authentication, or logic on the device), and a connector is one HTTP call per action",
            "a package runs only in TaskBots on a Windows or macOS device, never in API Tasks; say so before building"]}
    ask = [k for k, v in answers.items() if v is None and (k != "repeated_use" or rest_api != "no")]
    if rest_api == "no" and local_or_non_http == "no":
        return {"recommend": None, "ask": [], "why": ["not a REST API and not local work: ask the user to describe what the action has to do"]}
    if ask:
        return {"recommend": None, "ask": ask, "why": ["still need: " + ", ".join(ask)]}
    if repeated_use == "no":
        return {"recommend": "rest_python", "ask": [], "why": [
            "a one-off call needs no new asset: use the REST Web Service action (or a Python script)",
            "offer a connector if more automations start calling it"]}
    return {"recommend": "custom_connector", "ask": [], "why": [
        "a REST API called from more than one place is what a connector is for: no Java, built from the API's OpenAPI file",
        "a connector's actions work in API Tasks and TaskBots; a package would limit this to TaskBots on a device"]}


# ---------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    sub.add_parser("validate")
    sub.add_parser("examples")
    r = sub.add_parser("route"); r.add_argument("request")
    i = sub.add_parser("integration"); i.add_argument("--need", required=True); i.add_argument("--packages", default="")
    i.add_argument("--connectors", default=""); i.add_argument("--asked", action="store_true"); i.add_argument("--repeated", action="store_true")
    e = sub.add_parser("extension", help="connector, package or neither, for an action no package has")
    for flag in ("rest", "local", "repeated"):
        e.add_argument("--" + flag, choices=["yes", "no"])
    args = ap.parse_args(argv)
    if args.cmd == "list":
        caps = load_all()
        ordered = [(c, 0) for c in caps if not c.get("parent")]
        ordered = [x for c, _ in ordered for x in [(c, 0)] + [(k, 1) for k in caps if k.get("parent") == c["id"]]]
        ordered += [(c, 1) for c in caps if c.get("parent") and c["parent"] not in {k["id"] for k in caps}]
        for c, depth in ordered:
            state = "ok" if c["_usable"] else f"UNUSABLE: {c['_reason']}"
            print(f"{'  ' * depth + c['id']:<20} {c.get('version', '?'):<8} {c.get('status', '?'):<13} {state}")
    elif args.cmd == "examples":
        for o in overview():
            tag = "" if o["status"] == "stable" else f"  [{o['status']}: works as far as verified]"
            print(f"{('  ' if o['parent'] else '') + o['name']}{tag}\n{'  ' if o['parent'] else ''}  {o['summary']}")
            print("\n".join(f"{'  ' if o['parent'] else ''}  - \"{e}\"" for e in o["examples"]) + "\n")
    elif args.cmd == "validate":
        bad = [(c["id"], c["_reason"]) for c in load_all() if not c["_usable"]]
        for cid, why in bad:
            print(f"{cid}: {why}")
        print("all capabilities valid" if not bad else f"{len(bad)} problem(s)")
        return 1 if bad else 0
    elif args.cmd == "route":
        ranked = route(args.request)
        print("\n".join(f"{s}  {c['id']}  ({c['name']})" + (f"  [part of {c['parent']}]" if c.get("parent") else "") for s, c in ranked) or "no capability matched; ask the user what they want built")
    elif args.cmd == "extension":
        print(json.dumps(extension_choice(args.rest, args.local, args.repeated), indent=1))
    elif args.cmd == "integration":
        split = lambda s: [x.strip() for x in s.split(",") if x.strip()]
        print(json.dumps(integration_options(args.need, split(args.packages), None, split(args.connectors), args.asked, args.repeated), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
