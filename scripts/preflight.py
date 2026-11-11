"""
preflight.py -- every check a bot must pass before it is pushed, in one call.

    report = preflight(content, catalog, target="api_task", description="...", strict=True)
    if not report.ok: print(report.text())

Checks used to be nine functions a build had to remember to call. They are registered here once, each with a level:

  error     the bot will not deploy or run, or the editor will show it broken. Always blocks, cannot be waived.
            `AAClient.save_bot_content` runs these on every save.
  practice  a rule every new build follows (error handling, status outputs, closed sessions, names, descriptions, built-in
            actions before Python). Blocks a new build (`strict=True`, which `build_flow.build_automation` uses) unless it is
            waived BY NAME WITH A REASON: `waive={"script": "the vendor only ships a Python SDK"}`. A waiver is reported, never silent.
  advice    worth knowing, never blocks.

Adding a check: write `def check_x(ctx) -> list[str]` and decorate it with `@check("x", "practice")`. Nothing else needs to
change: the build flow, the save hook and the command line all read the registry. A capability pack can register its own.

    python3 scripts/preflight.py bot.json [--target api_task] [--strict] [--description "..."]   # exit 1 when it blocks
    python3 scripts/preflight.py --list                                                          # every check and its level
"""

from __future__ import annotations
import json
import os
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts import bot_builder as B  # noqa: E402
from scripts.aa_assets import lint_bot_description, lint_interface  # noqa: E402
from scripts.bot_validator import _command, validate_bot  # noqa: E402

LEVELS = ("error", "practice", "advice")

#: Packages that run code the bot author wrote (kept in step with catalog.SCRIPT_PACKAGES).
SCRIPT_PACKAGES = {"Python", "PythonAPITask", "PythonScript", "VBScript", "JavaScript", "DLL"}

#: Actions that cannot fail on their own: structure, assignments and logging. Everything else talks to something (a service,
#: a file, an application, a session) and belongs inside a Try.
SAFE_PACKAGES = {"Step", "Comment", "If", "Loop", "ErrorHandler", "String", "Number", "Boolean", "List", "Dictionary", "LogToFile", "Delay",
                 "Datetime", "SystemVariablesPackage"}


@dataclass
class Finding:
    check: str
    level: str
    message: str

    def __str__(self) -> str:
        return f"[{self.level}:{self.check}] {self.message}"


@dataclass
class Context:
    """What a check may read. `catalog` is None on a machine with no catalog; checks that need it then return nothing."""
    content: dict
    catalog: dict | None = None
    target: str | None = None
    description: str | None = None

    @property
    def nodes(self) -> list:
        return self.content.get("nodes") or []

    @property
    def variables(self) -> list:
        return self.content.get("variables") or []


@dataclass
class Report:
    findings: list = field(default_factory=list)
    waived: dict = field(default_factory=dict)          # check name -> reason, only for checks that actually found something
    strict: bool = False

    def of(self, level: str) -> list:
        return [f for f in self.findings if f.level == level]

    @property
    def errors(self) -> list:
        return self.of("error")

    @property
    def practices(self) -> list:
        return self.of("practice")

    @property
    def advice(self) -> list:
        return self.of("advice")

    @property
    def blocking(self) -> list:
        """What stops this bot from being pushed: errors always, unwaived practice findings in a strict (new build) run."""
        return self.errors + ([f for f in self.practices if f.check not in self.waived] if self.strict else [])

    @property
    def ok(self) -> bool:
        return not self.blocking

    def text(self) -> str:
        if not self.findings:
            return "preflight: clean"
        lines = [f"preflight: {'BLOCKED' if self.blocking else 'ok'} -- {len(self.errors)} error(s), {len(self.practices)} practice, {len(self.advice)} advice"]
        for f in self.findings:
            waived = f"  (waived: {self.waived[f.check]})" if f.check in self.waived and f.level == "practice" else ""
            lines.append(f"  {f}{waived}")
        unwaived = sorted({f.check for f in self.blocking if f.level == "practice"})
        if unwaived:
            lines.append("  Fix each practice finding, or waive it by name with the reason: waive={" + ", ".join(f'"{c}": "<why>"' for c in unwaived) + "}")
        return "\n".join(lines)

    def as_dict(self) -> dict:
        return {"ok": self.ok, "strict": self.strict, "waived": self.waived,
                "findings": [{"check": f.check, "level": f.level, "message": f.message} for f in self.findings]}


class PreflightError(Exception):
    """A bot that must not be pushed. `report` holds every finding."""

    def __init__(self, report: Report, what: str = "bot"):
        self.report = report
        super().__init__(f"{what} not saved.\n{report.text()}")


# ------------------------------------------------------------------ the registry

_CHECKS: dict = {}      # name -> (level, function, one-line summary)


def check(name: str, level: str):
    """Register a check. The function takes a Context and returns a list of messages (empty when it finds nothing)."""
    if level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}")

    def register(fn):
        if name in _CHECKS and _CHECKS[name][1] is not fn:
            raise ValueError(f"a preflight check named {name!r} is already registered")
        _CHECKS[name] = (level, fn, (fn.__doc__ or "").strip().split("\n")[0])
        return fn
    return register


def checks() -> dict:
    """{name: {"level", "summary"}} for every registered check, in the order they run."""
    return {name: {"level": level, "summary": summary} for name, (level, _, summary) in _CHECKS.items()}


# ------------------------------------------------------------------ errors: will not deploy or run

@check("editor", "error")
def check_editor(ctx: Context) -> list:
    """What the Control Room editor flags: required fields, value rules, bad expressions, unknown variables, wrong return type."""
    return validate_bot(ctx.content, ctx.catalog) if ctx.catalog else []


@check("types", "error")
def check_types(ctx: Context) -> list:
    """A variable embedded in a field of another type with no conversion ($nLat$ in a text field)."""
    return B.find_type_mismatches(ctx.nodes, ctx.variables)


@check("collections", "practice")
def check_collections(ctx: Context) -> list:
    """A LIST or DICTIONARY variable with no subtype (a REST response must be a DICTIONARY of STRING or the deploy fails)."""
    return B.find_unsubtyped_collections(ctx.nodes, ctx.variables)


@check("packages", "error")
def check_packages(ctx: Context) -> list:
    """A package that is not in this Control Room, or is missing from the bot's packages list ('Missing package version')."""
    if not ctx.catalog:
        return []
    used = {n.get("packageName") for n, _ in B.iter_nodes(ctx.nodes) if n.get("packageName") and not n.get("disabled")}
    unknown = sorted(used - set(ctx.catalog))
    out = [f"uses {', '.join(unknown)}, which is not in this Control Room's catalog: the package is not enabled here, or the catalog "
           "needs a refresh (build_catalog.refresh_catalog). See what is available: catalog.py packages"] if unknown else []
    if unknown or "packages" not in ctx.content:
        return out
    declared = {p.get("name") for p in ctx.content.get("packages") or []}
    missing = sorted({p["name"] for p in B.collect_packages_used(ctx.nodes, ctx.catalog)} - declared)
    return [f"the packages list is missing {', '.join(missing)}: build it with collect_packages_used(nodes, catalog), never by hand"] if missing else []


@check("target", "error")
def check_target(ctx: Context) -> list:
    """An action that cannot run in this automation type (an Excel desktop action in an API Task)."""
    if not ctx.catalog or ctx.target not in B.TARGET_REQUIRED_TAGS:
        return []
    wanted, out = B.TARGET_REQUIRED_TAGS[ctx.target], []
    for node, path in B.iter_nodes(ctx.nodes):
        entry = _command(ctx.catalog, node)
        if entry and wanted.isdisjoint(entry.get("allowedAgentTargets") or []):
            out.append(f"{path}: {node.get('packageName')}: {entry.get('label') or node.get('commandName')} does not run in {ctx.target} "
                       f"(it runs in {entry.get('allowedAgentTargets')}). Find one that does: catalog.py search \"...\" --target {ctx.target}")
    return out


@check("uids", "error")
def check_uids(ctx: Context) -> list:
    """Two nodes with the same uid (one node object placed in the bot twice)."""
    seen, twice = set(), []
    for node, path in B.iter_nodes(ctx.nodes):
        uid = node.get("uid")
        if uid and uid in seen:
            twice.append(path)
        seen.add(uid)
    return [f"{len(twice)} node(s) share a uid with an earlier node ({', '.join(twice[:4])}): the same node was placed twice. "
            "Build a new node for each place (call the helper again) so every node has its own uid."] if twice else []


# ------------------------------------------------------------------ practice: every new build follows these

def _protected_uids(nodes: list) -> set:
    """uids of every node that sits inside an ErrorHandler (a Try's body, its Catch or its Finally)."""
    inside = set()
    for node, _ in B.iter_nodes(nodes):
        if node.get("packageName") == "ErrorHandler":
            for inner, _ in B.iter_nodes((node.get("children") or []) + (node.get("branches") or [])):
                inside.add(inner.get("uid"))
    return inside


@check("error_handling", "practice")
def check_error_handling(ctx: Context) -> list:
    """An action that can fail (a REST call, a file, a session, an application) outside any Try/Catch."""
    protected = _protected_uids(ctx.nodes)
    exposed = [f"{n.get('packageName')}: {n.get('commandName')}" for n, _ in B.iter_nodes(ctx.nodes)
               if n.get("packageName") not in SAFE_PACKAGES and n.get("packageName") and not n.get("disabled") and n.get("uid") not in protected]
    if not exposed:
        return []
    shown = ", ".join(dict.fromkeys(exposed[:6])) + (" ..." if len(exposed) > 6 else "")
    return [f"{len(exposed)} action(s) that can fail run outside any Try/Catch ({shown}). Wrap the work in a Try; in the Catch set "
            "bSuccess to false and sErrorMessage to what failed, and close what was opened in a Finally "
            "(aa_node_helpers.try_catch(work, on_failure, cleanup)), so a failure is returned as data and nothing is left open."]


def _writes(node: dict) -> set:
    """Names of the variables a node writes through its returnTo (one variable, or a mapping of a sub-task's outputs)."""
    rt = node.get("returnTo") or {}
    if rt.get("type") == "VARIABLE":
        return {rt.get("variableName")}
    if rt.get("type") == "DICTIONARY":
        return {e.get("value", {}).get("variableName") for e in rt.get("dictionary") or []}
    return set()


def _assigns_true(node: dict) -> bool:
    if node.get("packageName") != "Boolean" or node.get("commandName") != "assign":
        return False
    attrs = {a.get("name"): a.get("value") or {} for a in node.get("attributes") or []}
    return str(attrs.get("userDefined", {}).get("string", "")).lower() == "true"


@check("failure_path", "practice")
def check_failure_path(ctx: Context) -> list:
    """bSuccess is an output but nothing ever sets it to false, so the bot reports success whatever happens."""
    if not any(v.get("name") == "bSuccess" and v.get("output") for v in ctx.variables):
        return []
    writers = [n for n, _ in B.iter_nodes(ctx.nodes) if "bSuccess" in _writes(n)]
    if any(not _assigns_true(n) for n in writers):
        return []
    return ["bSuccess is never set to false: add a failure path (a Catch, or a check on a result) that sets bSuccess to false and "
            "sErrorMessage to what went wrong."]


@check("interface", "practice")
def check_interface(ctx: Context) -> list:
    """Inputs and outputs with no real description, or no bSuccess / sErrorMessage outputs."""
    return lint_interface(ctx.variables)


@check("description", "practice")
def check_description(ctx: Context) -> list:
    """A bot description that does not tell a person or an agent what it does and when to use it."""
    return lint_bot_description(ctx.description) if ctx.description is not None else []


@check("sessions", "practice")
def check_sessions(ctx: Context) -> list:
    """Something the bot opens (workbook, browser, session, connection) and does not close on every path."""
    return B.find_unclosed_sessions(ctx.nodes)


@check("naming", "practice")
def check_naming(ctx: Context) -> list:
    """Variables without the type prefix (sName, nCount, lItems, dRow, bDone)."""
    return B.find_naming_issues(ctx.variables)


@check("step_titles", "practice")
def check_step_titles(ctx: Context) -> list:
    """A Step with no title."""
    return B.find_missing_step_titles(ctx.nodes)


@check("script", "practice")
def check_script(ctx: Context) -> list:
    """Python (or another script package) is used: built-in actions come first."""
    used = {}
    for node, _ in B.iter_nodes(ctx.nodes):
        if node.get("packageName") in SCRIPT_PACKAGES and not node.get("disabled"):
            used[node["packageName"]] = used.get(node["packageName"], 0) + 1
    if not used:
        return []
    what = ", ".join(f"{name} ({count} action{'s' if count != 1 else ''})" for name, count in sorted(used.items()))
    return [f"this bot runs script code: {what}. Built-in actions are easier to read and maintain, so look first: "
            "python3 scripts/catalog.py search \"<what the script does>\" (and `catalog.py conditions`, `iterators`). "
            "If nothing fits, waive this with the reason: waive={\"script\": \"<why no built-in action does it>\"}."]


# ------------------------------------------------------------------ advice: worth knowing

@check("number_format", "advice")
def check_number_format(ctx: Context) -> list:
    """$n.Number:toString$ drops the decimals of a fractional value."""
    return B.find_lossy_number_conversions(ctx.nodes)


@check("log_size", "advice")
def check_log_size(ctx: Context) -> list:
    """A Log to Server line long enough for Control Room to drop it without an error."""
    return B.find_oversized_log_text(ctx.nodes)


def _plain_dollar_strings(value, found: list) -> None:
    if isinstance(value, dict):
        if value.get("type") == "STRING" and isinstance(value.get("string"), str) and "$" in value["string"]:
            found.append(value["string"])
        for v in value.values():
            _plain_dollar_strings(v, found)
    elif isinstance(value, list):
        for v in value:
            _plain_dollar_strings(v, found)


@check("dollar_text", "advice")
def check_dollar_text(ctx: Context) -> list:
    """Text with a dollar sign saved as a plain string: it runs, but the editor marks a lone $ as an error."""
    out = []
    for node, path in B.iter_nodes(ctx.nodes):
        if node.get("packageName") in SCRIPT_PACKAGES:
            continue                                         # script source is deliberately left as written
        for a in node.get("attributes") or []:
            found = []
            _plain_dollar_strings(a.get("value"), found)
            for text in found:
                short = text if len(text) <= 60 else text[:57] + "..."
                out.append(f"{path}.{a.get('name')}: {short!r} is a plain string with a dollar sign. In the editor a literal $ is written $$; "
                           "build the value with str_assign / compile_steps (bot_builder.text_value), which save it as an expression with $$.")
    return out


# ------------------------------------------------------------------ run

def preflight(content: dict, catalog: dict | None = None, target: str | None = None, description: str | None = None,
              strict: bool = False, waive: dict | None = None, only: tuple | None = None) -> Report:
    """Run every registered check on a bot's content and return the Report.

    strict: this is a new build, so practice findings block unless waived. waive: {check name: reason}; only practice checks
    can be waived and every reason must say something. only: run just these levels, e.g. ("error",) for a save."""
    waive = dict(waive or {})
    for name, reason in waive.items():
        if name not in _CHECKS:
            raise ValueError(f"no preflight check named {name!r} (checks: {', '.join(_CHECKS)})")
        if _CHECKS[name][0] != "practice":
            raise ValueError(f"{name!r} is {_CHECKS[name][0]} level and cannot be waived; only practice checks can")
        if not isinstance(reason, str) or len(reason.strip()) < 10:
            raise ValueError(f"the waiver for {name!r} needs a reason a reviewer can read (a sentence, not {reason!r})")
    ctx = Context(content=content, catalog=catalog, target=target, description=description)
    report = Report(strict=strict)
    for name, (level, fn, _) in _CHECKS.items():
        if only and level not in only:
            continue
        for message in fn(ctx) or []:
            report.findings.append(Finding(name, level, message))
    report.waived = {name: reason.strip() for name, reason in waive.items() if any(f.check == name for f in report.findings)}
    return report


def require(content: dict, catalog: dict | None = None, **kwargs) -> Report:
    """preflight(...) that raises PreflightError when the bot must not be pushed."""
    report = preflight(content, catalog, **kwargs)
    if not report.ok:
        raise PreflightError(report)
    return report


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", help="a bot's content as JSON ('-' for standard input)")
    ap.add_argument("--target", choices=sorted(B.TARGET_REQUIRED_TAGS))
    ap.add_argument("--description", default=None)
    ap.add_argument("--strict", action="store_true", help="a new build: practice findings block")
    ap.add_argument("--waive", action="append", default=[], metavar="CHECK=REASON")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--list", action="store_true", help="list the checks and their levels")
    a = ap.parse_args(argv)
    if a.list:
        for name, info in checks().items():
            print(f"{info['level']:9} {name:15} {info['summary']}")
        return 0
    if not a.file:
        ap.error("give a file, or --list")
    from scripts.build_catalog import load_catalog
    content = json.load(sys.stdin if a.file == "-" else open(a.file, encoding="utf-8"))
    try:
        catalog = load_catalog() or None
    except OSError:
        catalog = None
    report = preflight(content, catalog, target=a.target, description=a.description, strict=a.strict,
                       waive=dict(w.split("=", 1) for w in a.waive))
    print(json.dumps(report.as_dict(), indent=2) if a.json else report.text())
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
