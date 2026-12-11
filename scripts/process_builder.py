"""Build Control Room Processes (`application/vnd.aa.workflow`) natively, with no AA Code MCP.

Node shapes were read from Processes the Control Room editor saved (`tests/fixtures/process/process_form_split_join_bots.json`, and public
sample Processes with If/Else, Form and Approval steps) and the builders are checked against them in `tests/test_process_builder.py`.
A Process is a list of steps. The start is a form (`root`); then API Task steps (`api`), TaskBot steps (`bot`), Form steps that send a person
a screen midway (`form_step`), steps that call another Process (`process_step`), decisions (`if_`, always with an else), parallel sections (`split`, which joins on its own) and `end`.

    form  = forms.new_form("Invoice", [forms.textbox("TextBox0", "Vendor")])
    steps = [
        api("Validate", "Bots/Claude/Inv/Validate", validate_interface, {"sVendor": ref("ProcessRequest", "TextBox0", "input")}),
        if_(ref("Validate", "sResult"), "EQ", "EXCEPTION",
            [form_step("Review", "Bots/Claude/Inv/Review", review_form, ["Approve", "Reject"], {...}), end()],
            [api("Post", ...), end()]),
    ]
    process = build(root("Invoice intake", "Bots/Claude/Inv/StartForm", form), steps)
    assert check(process) == []

Values move between steps as `$&<Step name>{output}{<variable>}$` (`ref`). The first step reads the start form as `$&ProcessRequest{input}{<element id>}$`.
`check` finds what makes publish answer only "Process validation failed": an If right after an If, a path with no End, a step name used twice.
The layout is a plain grid (the editor accepts it; it is readable, not pretty). Run a private Process with `AAClient.publish_private_process` + `run_process`.
"""
from __future__ import annotations
import copy
import re
import uuid
from urllib.parse import quote

from scripts import forms as _forms

_EVENT = "AutomationAnywhereWorkflowEvent"
_LOGIC = "AutomationAnywhereWorkflowLogic"
_TASK = "AutomationAnywhereWorkflowTask"
_PACKAGE_VERSIONS = {_EVENT: "1.0.6", _LOGIC: "1.2.3", _TASK: "2.1.0"}
ROOT_ANCHOR = "ProcessRequest"
_STEP, _COL = 200, 320            # grid spacing: rows, and the least width of a side-by-side column


# ---------------------------------------------------------------- small helpers
def uid() -> str:
    return str(uuid.uuid4())


def automation_path(path: str) -> str:
    """The plain URL form a step stores: `repository:///Automation%20Anywhere/Bots/<folder>/<Name>` (no ?fileId, no workspace)."""
    parts = [p for p in re.split(r"[\\/]", path) if p]
    if parts[:2] != ["Automation Anywhere", "Bots"]:
        parts = ["Automation Anywhere"] + (parts if parts[:1] == ["Bots"] else ["Bots"] + parts)
    return "repository:///" + "/".join(quote(p, safe="") for p in parts)


def ref(anchor: str, variable: str, kind: str = "output") -> str:
    """A value from an earlier step: `$&Validate{output}{sResult}$`; the start form is `ref("ProcessRequest", "TextBox0", "input")`."""
    return f"$&{anchor}{{{kind}}}{{{variable}}}$"


def button(anchor: str) -> str:
    """The label of the button a person pressed on a Form step, for a decision: `If button("Review") EQ "Approve"`. Confirmed live:
    `{meta}{status}`; `{output}{status}` and `$Review.status$` both fail."""
    return ref(anchor, "status", "meta")


def _s(name, text):
    return {"name": name, "value": {"type": "STRING", "string": text}}


def _node(package, command, attributes, anchor=None, **extra):
    n = {"uid": uid(), "layout": {}, "commandName": command, "packageName": package, "disabled": False, "attributes": attributes}
    if anchor is not None:
        n = {"uid": n["uid"], "layout": {}, "commandName": command, "packageName": package, "anchor": {"type": "STRING", "string": anchor},
             "disabled": False, "attributes": attributes}
    n.update(extra)
    return n


def _typed_value(vtype, value):
    """A step input: an expression when it holds a `$...$` reference, otherwise a literal of the variable's type."""
    text = str(value)
    if "$" in text:
        return {"type": vtype, "expression": text}
    if vtype == "NUMBER":
        return {"type": "NUMBER", "number": text}
    if vtype == "BOOLEAN":
        return {"type": "BOOLEAN", "boolean": text.lower()}
    return {"type": "STRING", "string": text}


def _interface_variables(interface):
    """The callee's input/output variables as a step lists them (name, type, default, input or output)."""
    out = []
    for v in interface:
        flag = "input" if v.get("input") else "output" if v.get("output") else None
        if flag:
            item = {"name": v["name"], "type": v["type"]}
            if "defaultValue" in v:
                item["defaultValue"] = v["defaultValue"]
            item[flag] = True
            out.append(item)
    return out


def _automation(path, variables, inputs):
    declared = {v["name"]: v for v in variables}
    unknown = sorted(set(inputs or {}) - {n for n, v in declared.items() if v.get("input")})
    if unknown:
        raise ValueError(f"not an input of {path}: {', '.join(unknown)} (inputs: {sorted(n for n, v in declared.items() if v.get('input'))})")
    return {"type": "AUTOMATION", "automation": {
        "variables": variables,
        "inputVariables": [{"key": k, "value": _typed_value(declared[k]["type"], v)} for k, v in (inputs or {}).items()],
        "outputAnnotations": [], "inputOptions": [], "inputData": [], "metaData": [], "previewData": [],
        "file": {"type": "FILE", "string": automation_path(path)}}}


# ---------------------------------------------------------------- steps
def root(title: str, form_path: str, form: dict, task_name: str = "Request Creation") -> dict:
    """The start: a request opened by a form. `form` is the start form's content (its elements become `$&ProcessRequest{input}{<id>}$`)."""
    variables = [dict(v, inputRequired=False) for v in _forms.form_variables(form)]
    auto = {"type": "AUTOMATION", "automation": {"variables": variables, "inputVariables": [], "outputAnnotations": [], "inputOptions": [],
                                                 "inputData": [], "metaData": [], "previewData": [],
                                                 "file": {"type": "FILE", "string": automation_path(form_path)}}}
    return _node(_EVENT, "Root", [_s("requestTitle", title), _s("taskName", task_name), _s("startWith", "FORM"),
                                  {"name": "automation", "value": auto}, _s("fileStorage", "aari"), _s("piiTag", "")], ROOT_ANCHOR)


def api(anchor: str, path: str, interface: list, inputs: dict | None = None, task_name: str = "") -> dict:
    """An API Task step. `interface` is the task's `variables` (from its content); `inputs` maps its input names to a literal or a `ref(...)`.
    `task_name` is the name people see for the step in the request (default: the step's name)."""
    return _node(_TASK, "Api", [_s("taskName", task_name or anchor), {"name": "hideTask", "value": {"type": "BOOLEAN", "boolean": False}},
                                {"name": "automation", "value": _automation(path, _interface_variables(interface), inputs)}, _s("piiTag", "")], anchor)


def bot(anchor: str, path: str, interface: list, inputs: dict | None = None, execution_mode: str = "REMOTE", task_name: str = "") -> dict:
    """A TaskBot step. In a private run it uses the user's default device; checked in, it needs a device pool."""
    return _node(_TASK, "Bot", [_s("taskName", task_name or anchor), {"name": "hideTask", "value": {"type": "BOOLEAN", "boolean": False}},
                                {"name": "automation", "value": _automation(path, _interface_variables(interface), inputs)},
                                _s("executionMode", execution_mode), {"name": "queueTimeout", "value": {"type": "DURATION", "string": "86400s"}},
                                _s("piiTag", "")], anchor)


def process_step(anchor: str, path: str, interface: list, inputs: dict | None = None, task_name: str = "",
                 target_roles: list | None = None) -> dict:
    """A step that calls another Process (for example the Document Workspace Process a learning instance import creates).
    `interface` is the called process's `variables`. A process may call another only one level deep. `target_roles`
    (role names) fills `targetUsers` as the editor does; leave it out to let the platform default apply."""
    attrs = [_s("taskName", task_name or anchor),
             {"name": "automation", "value": _automation(path, _interface_variables(interface), inputs)}]
    if target_roles:
        attrs.append({"name": "targetUsers", "value": {"type": "USERGROUP",
                                                       "userGroup": {"type": "ROLE", "names": list(target_roles)}}})
    attrs.append({"name": "hideTask", "value": {"type": "BOOLEAN", "boolean": False}})
    return _node(_TASK, "Process", attrs, anchor)


def form_step(anchor: str, path: str, form: dict, buttons: list, inputs: dict | None = None, contributor: str = "CREATOR",
              task_name: str = "") -> dict:
    """A Form step: sends a person a screen midway and waits. `buttons` are the labels they can press (the first is the primary one); a later
    decision tests `button(anchor)` against one of these labels. `inputs` sets element values (element id -> literal or `ref(...)`).
    `contributor` CREATOR sends it to whoever started the request. `task_name` is the title of the task the person sees."""
    kinds = ["PRIMARY"] + ["SECONDARY"] * (len(buttons) - 1)
    listed = [{"type": "DICTIONARY", "dictionary": [{"key": "type", "value": {"type": "STRING", "string": k}},
                                                    {"key": "label", "value": {"type": "STRING", "string": b}}]} for k, b in zip(kinds, buttons)]
    return _node(_TASK, "Form", [_s("taskName", task_name or anchor), {"name": "hideTask", "value": {"type": "BOOLEAN", "boolean": False}},
                                 _s("formMode", "INTERACTIVE"), {"name": "formButtons", "value": {"type": "LIST", "list": listed}},
                                 _s("taskExpirationTime", "NONE"), _s("taskContributor", contributor), _s("taskRequesterAndAssignment", "DEFAULT"),
                                 {"name": "taskShowInRequested", "value": {"type": "BOOLEAN", "boolean": False}},
                                 {"name": "automation", "value": _automation(path, _forms.form_variables(form), inputs)}, _s("piiTag", "")], anchor)


def agent_step(anchor: str, path: str, interface: list, inputs: dict | None = None, task_name: str = "", assign_to: dict | None = None) -> dict:
    """An AI Agent step: the agent works toward its goal with its own tools and hands back its output variables (`ref(anchor, "<output>")`).
    `interface` is the agent's `variables` (inputs the process passes in, outputs it returns). `assign_to` says who the agent task is assigned
    to and is required: `{"team": ["Name"]}` or `{"role": ["Name"]}` (the editor rejects `$createdByUser$` here, unlike on a Form step).
    `task_name` is the name people see."""
    if not assign_to:
        raise ValueError('name who the agent task is assigned to: assign_to={"team": ["Team name"]} or {"role": ["Role name"]}')
    kind, names = next(iter(assign_to.items()))
    who = {"type": "USERGROUP", "userGroup": {"type": kind.upper(), "names": list(names)}}
    return _node(_TASK, "Agent", [{"name": "automation", "value": _automation(path, _interface_variables(interface), inputs)},
                                  _s("taskName", task_name or anchor), {"name": "hideTask", "value": {"type": "BOOLEAN", "boolean": False}},
                                  {"name": "targetUsers", "value": who}], anchor)


def goto(target: str) -> dict:
    """Continue at another step of the Process (by its name) instead of running a copy of it. It ends its path, like an End: use it to send
    a branch back into steps that another branch owns (a review branch that goes on to the same commit step), so those steps exist once."""
    return _node(_EVENT, "Goto", [_s("target", target)])


def end(status: str = "SUCCESS") -> dict:
    """Where a path stops. Every path, including every branch of every decision, must reach one. `status` is SUCCESS, FAIL or CANCEL."""
    return _node(_EVENT, "End", [_s("status", status)])


def _boolean_conditional(source, operator, target):
    """A decision on a BOOLEAN value (a step's `bSuccess` output, say). Shape read back from an If the editor accepted: conditionalName
    `Boolean`, the source a BOOLEAN reference, the operator `EQ`/`NEQ`, the target a BOOLEAN `true`/`false`, and no `caseSensitive`. A text
    compare of a boolean output (`EQ "true"`) is what the editor flags."""
    if operator not in ("EQ", "NEQ"):
        raise ValueError(f"a Boolean condition takes EQ or NEQ, not {operator!r}")
    if "$" not in source:
        raise ValueError("a Boolean condition tests a reference to a step output, e.g. ref('GetNextAlert', 'bSuccess')")
    return {"attributes": [{"name": "source", "value": {"type": "BOOLEAN", "expression": source}},
                           {"name": "operator", "value": {"type": "STRING", "string": operator}},
                           {"name": "target", "value": {"type": "BOOLEAN", "boolean": bool(target)}}],
            "name": "conditional", "value": {"type": "CONDITIONAL", "conditionalName": "Boolean", "packageName": _LOGIC}}


def _conditional(source, operator, target, case_sensitive=True):
    if isinstance(target, bool):
        return _boolean_conditional(source, operator, target)

    def val(x):
        # The editor saves a reference as an `expression` and plain text as `string`. (A reference stored as `string` is compared as literal
        # text, so the If silently always takes its else branch.)
        return {"type": "STRING", "expression": x} if "$" in x else {"type": "STRING", "string": x}
    return {"attributes": [{"name": "source", "value": val(source)}, {"name": "operator", "value": {"type": "STRING", "string": operator}},
                           {"name": "target", "value": val(target)}, {"name": "caseSensitive", "value": {"type": "BOOLEAN", "boolean": case_sensitive}}],
            "name": "conditional", "value": {"type": "CONDITIONAL", "conditionalName": "String", "packageName": _LOGIC}}


def if_(source: str, operator: str, target: str, then: list, otherwise: list, label: str = "", elifs: list | None = None) -> dict:
    """A decision: if `source` <operator> `target` do `then`, else do `otherwise` (an else is required). Pass the target as a Python `True`/`False`
    to test a BOOLEAN output (`if_(ref("GetNextAlert", "bSuccess"), "EQ", True, ...)`); a text target makes a String condition. `elifs` are (source, operator, target,
    steps[, label]) tuples tried in order. `label` is the note shown in the request when the branch is taken (the editor leaves the request title blank). Steps that follow the decision belong inside each branch, never after the If. An If must not be
    the first step inside another If's branch, or directly after another If."""
    branches = []
    for item in elifs or []:
        s, o, t, steps = item[:4]
        lab = item[4] if len(item) > 4 else ""
        n = _node(_LOGIC, "Elseif", [_s("requestTitle", ""), _s("message", lab), _s("description", lab), _conditional(s, o, t)], children=steps)
        branches.append(n)
    branches.append(_node(_LOGIC, "Else", [_s("requestTitle", ""), _s("message", "Other")], children=otherwise))
    n = _node(_LOGIC, "If", [_s("requestTitle", ""), _s("message", label), _s("description", label), _conditional(source, operator, target)],
              children=then)
    n["branches"] = branches
    return n


def _branch_exit(steps: list) -> list:
    """A Split branch's steps with its Branch exit (SplitBranchEnd) in place. Normally the exit goes last. When the branch ends with an If, the
    editor wants an exit inside each of the If's paths instead (an exit after the If is flagged; confirmed in the editor, 2026-11-05), so it is
    put at the end of each path. A path that already ends in an exit, an End or a Go to is left as it is."""
    steps = list(steps)
    if steps and steps[-1]["commandName"] == "If":
        last = steps[-1]
        for path in [last] + list(last.get("branches", []) or []):
            kids = list(path.get("children", []) or [])
            if not (kids and kids[-1]["commandName"] in ("SplitBranchEnd", "End", "Goto")):
                kids.append(_node(_LOGIC, "SplitBranchEnd", []))
            path["children"] = kids
        return steps
    if steps and steps[-1]["commandName"] == "SplitBranchEnd":
        return steps
    return steps + [_node(_LOGIC, "SplitBranchEnd", [])]


def split(branches: dict) -> dict:
    """Parallel branches that join again (`{"Name": [steps], ...}`). Steps listed after the split in the Process run after the join.
    A branch name is a step anchor: it must not equal the name of any step (`Welcome` branch holding a `Welcome` step is refused as a duplicate).
    A branch may end with a decision, e.g. a review gate: `{"Route": [api(...), if_(cond, [form_step(...)], [])]}`. Its Branch exit is then put
    inside each path of the If. The Then path needs a step of its own (the editor rejects a Then path that is only the exit); the Else path may
    be empty. If the step belongs on the Else side, swap the condition."""
    n = _node(_LOGIC, "Split", [], children=[_node(_LOGIC, "SplitMerge", [])])
    n["branches"] = [_node(_LOGIC, "SplitBranchStart", [_s("type", "ALWAYS_RUN")], name, children=_branch_exit(steps))
                     for name, steps in branches.items()]
    return n


# ---------------------------------------------------------------- assembling
def walk(nodes):
    for n in nodes:
        yield n
        yield from walk(n.get("children", []) or [])
        yield from walk(n.get("branches", []) or [])


def _fold(seq):
    """Steps after a Split run after its join, so they live in the Split's children, behind its SplitMerge."""
    out = []
    for i, n in enumerate(seq):
        for key in ("children", "branches"):
            for ch in n.get(key, []) or []:
                if key == "branches":
                    ch["children"] = _fold(ch.get("children", []))
            if key == "children" and n["commandName"] not in ("Split",):
                n["children"] = _fold(n.get("children", []))
        out.append(n)
        if n["commandName"] == "Split":
            n["children"] = [n["children"][0]] + _fold(list(n["children"][1:]) + list(seq[i + 1:]))
            break
    return out


def _put(n, x, y, first=False):
    n["layout"] = {"x": x, "y": y}
    n["layout"].update({"outgoingEdgeSelfHandle": "HANDLEBOTTOM"} if first else {"incomingEdgeSelfHandle": "HANDLETOP", "incomingEdgeSourceHandle": "HANDLEBOTTOM"})


def _place(seq, x, y):
    """Lay a list of steps down a column; decisions and splits fan out sideways. Returns (next y, width used)."""
    width = _COL
    for n in seq:
        cmd = n["commandName"]
        _put(n, x, y)
        if cmd == "If":
            cx, end_y = x, y
            groups = [(None, n.get("children", []))] + [(b, b.get("children", [])) for b in n.get("branches", [])]
            for branch, kids in groups:
                top = y + _STEP
                if branch is not None:
                    _put(branch, cx, top)
                    top += _STEP
                ey, w = _place(kids, cx, top)
                end_y, cx = max(end_y, ey), cx + max(w, _COL)
            y, width = end_y, max(width, cx - x)
        elif cmd == "Split":
            bx, end_y = x, y
            for b in n["branches"]:
                _put(b, bx, y + _STEP)
                ey, w = _place(b["children"], bx, y + 2 * _STEP)
                end_y, bx = max(end_y, ey), bx + max(w, _COL)
            merge = n["children"][0]
            _put(merge, x, end_y + _STEP)
            y, w = _place(n["children"][1:], x, end_y + 2 * _STEP)
            width = max(width, bx - x, w)
        else:
            y += _STEP
    return y, width


def build(root_node: dict, steps: list, variables: list | None = None, lanes: list | None = None, assign: dict | None = None) -> dict:
    """The Process content: the start, then the steps, laid out on a grid, with the packages the editor lists.
    `lanes` (ordered lane titles, top to bottom) lays the Process out in swim lanes, one per participant; `assign` maps a step name to its lane and
    only needs the steps that change participant (see `scripts/swimlanes.py`). Without `lanes` the Process has none."""
    nodes = _fold([root_node] + list(copy.deepcopy(steps)))
    _put(nodes[0], 140, 140, first=True)
    _place(nodes[1:], 140, 140 + _STEP)
    used = {n["packageName"] for n in walk(nodes)}
    proc = {"triggers": [], "nodes": nodes, "orphans": [], "swimlanes": [], "swimlaneStacking": "TOP_TO_BOTTOM",
            "variables": variables or [], "packages": [{"name": p, "version": v, "settingsAttributes": []} for p, v in _PACKAGE_VERSIONS.items() if p in used],
            "properties": {"processCodeVersion": "2"}}
    if lanes:
        from scripts import swimlanes   # imported here: swimlanes needs nothing from this module, and a Process without lanes needs nothing from it
        swimlanes.add_swimlanes(proc, lanes, assign)
        swimlanes.auto_layout(proc)
    return proc


# ---------------------------------------------------------------- a Process around one worker (the default shape)
def start_form_for(interface: list, title: str) -> tuple:
    """A start form with one text box per INPUT of a worker (an API Task or TaskBot), and the map from each input to its box.
    Returns (form, {input name: element id}). The boxes are named TextBox0, TextBox1 ... as the editor names them; each label
    is the input's name and its hint is the input's description, so the person starting the request reads what to type.
    A worker with no inputs gets a form with one label, because a Process starts with a form."""
    inputs = [v for v in interface if v.get("input")]
    mapping = {v["name"]: f"TextBox{i}" for i, v in enumerate(inputs)}
    boxes = [_forms.textbox(mapping[v["name"]], v["name"], hint=(v.get("description") or "")[:200]) for v in inputs]
    return _forms.new_form(title, boxes or [_forms.label("Label0", title)]), mapping


def worker_process(title: str, form_path: str, form: dict, field_of: dict, worker_path: str, interface: list, kind: str = "api_task",
                   step_name: str = "Run", task_name: str = "") -> dict:
    """The smallest complete Process: the start form, ONE worker step fed from the form, and an end.

    This is the default shape of every solution: a single API Task or TaskBot is still built inside a Process, so a form, an
    approval, a second worker, a decision or an AI agent step can be added later without rebuilding anything. When the worker
    returns `bSuccess`, the Process ends FAIL when it is false (a Boolean decision, the form the editor accepts), so a failed
    worker does not look like a finished request.

    kind: "api_task" or "taskbot". field_of: {worker input name: start-form element id} from start_form_for.
    A start-form field is text. An input of another type gets the text as an expression of that type: confirmed for STRING
    only, so `warnings(proc)` is where to look, and converting inside the worker (`$sAmount.String:toNumber$`) is the proven way."""
    if kind not in ("api_task", "taskbot"):
        raise ValueError("kind must be 'api_task' or 'taskbot'")
    declared = {v["name"]: v for v in interface if v.get("input")}
    unknown = sorted(set(field_of) - set(declared))
    if unknown:
        raise ValueError(f"not an input of the worker: {', '.join(unknown)}")
    inputs = {name: ref(ROOT_ANCHOR, element, "input") for name, element in field_of.items()}
    make = api if kind == "api_task" else bot
    worker = make(step_name, worker_path, interface, inputs, task_name=task_name or step_name)
    has_status = any(v.get("name") == "bSuccess" and v.get("output") and v.get("type") == "BOOLEAN" for v in interface)
    tail = [if_(ref(step_name, "bSuccess"), "EQ", True, [end("SUCCESS")], [end("FAIL")], label="Did the work succeed?")] if has_status else [end("SUCCESS")]
    return build(root(title, form_path, form), [worker] + tail)


def non_text_inputs(interface: list, field_of: dict) -> list:
    """Worker inputs fed from a start form that are not STRING: the form gives text, so say which ones to convert in the worker."""
    return [f"{v['name']} ({v.get('type')})" for v in interface if v.get("input") and v["name"] in field_of and v.get("type") != "STRING"]


# ---------------------------------------------------------------- checks
def _anchor(n):
    return (n.get("anchor") or {}).get("string")


def _lists(nodes):
    yield nodes
    for n in nodes:
        yield from _lists(n.get("children", []) or [])
        for b in n.get("branches", []) or []:
            yield from _lists(b.get("children", []) or [])


def _ends(seq):
    """Whether a list of steps ends every path in an End (or a Goto)."""
    seq = [n for n in seq if n["commandName"] not in ("SplitBranchEnd",)]
    if not seq:
        return False
    last = seq[-1]
    cmd = last["commandName"]
    if cmd in ("End", "Goto"):
        return True
    if cmd == "If":
        return _ends(last.get("children", [])) and all(_ends(b.get("children", [])) for b in last.get("branches", []))
    if cmd == "Split":
        return _ends([c for c in last["children"] if c["commandName"] != "SplitMerge"])
    return False


def _texts(n):
    for a in n.get("attributes", []):
        stack = [a.get("value", a)]
        stack += [x.get("value") for x in a.get("attributes", [])]
        while stack:
            v = stack.pop()
            if isinstance(v, dict):
                for k in ("expression", "string"):
                    if isinstance(v.get(k), str):
                        yield v[k]
                stack += [x for x in v.values() if isinstance(x, (dict, list))]
            elif isinstance(v, list):
                stack += v


def _reference_problems(nodes, defined, goto_notes=None):
    """References must point at a step that has already run on the way here. Parallel branches of a Split cannot see each other; the steps after
    the join see every branch. A Go to lands in the middle of another path: a value that only the other path produced is an empty text there (the
    editor and the run accept it), so those are collected in `goto_notes` as warnings rather than returned as problems."""
    problems, gotos, found = [], [], []

    def visit(items, defined, report=problems, record=True):
        for n in items:
            for text in _texts(n):
                for m in re.finditer(r"\$&([^{}$]+)\{", text):
                    if m.group(1) not in defined and m.group(1) != ROOT_ANCHOR:
                        report.append(f"{_anchor(n) or n['commandName']} uses a value from {m.group(1)!r}, which does not exist or comes later")
                        if report is problems:
                            found.append((report[-1], id(n), m.group(1)))
            if n["commandName"] == "Goto" and record:
                gotos.append((_attr(n, "target").get("string", ""), set(defined)))
            if _anchor(n):
                defined = defined | {_anchor(n)}
            if n["commandName"] == "Split":
                joined = set(defined)
                for b in n.get("branches", []):
                    joined |= visit(b.get("children", []), set(defined), report, record)
                defined = joined
                visit([c for c in n.get("children", []) if c["commandName"] != "SplitMerge"], defined, report, record)
                defined = defined | _anchors_in(n.get("children", []))
            else:
                for kids in [n.get("children", [])] + [b.get("children", []) for b in n.get("branches", [])]:
                    visit(kids, set(defined), report, record)
        return defined

    visit(nodes, set(defined))
    for target, at_goto in list(gotos):
        for seq in _lists(nodes):
            for i, n in enumerate(seq):
                if _anchor(n) == target:
                    # the shared step on the direct path reading a value only the Go to path produced is the same empty text, from the other side
                    region = {id(m) for m in walk(seq[i:])}
                    for text, node_id, ref in found:
                        if node_id in region and ref in at_goto and text in problems:
                            problems.remove(text)
                            if goto_notes is not None and text not in goto_notes:
                                goto_notes.append(f"Go to {target!r}: {text.replace('which does not exist or comes later', 'which the other path into this step never ran, so it is an empty text there')}")
                    late = []
                    visit(seq[i:], set(at_goto), late, record=False)
                    if goto_notes is not None:
                        goto_notes += [f"Go to {target!r}: {p.replace('which does not exist or comes later', 'which the path to this Go to never ran, so it is an empty text on that path')}"
                                       for p in late if p not in goto_notes]
    return problems


def _anchors_in(nodes):
    return {a for n in walk(nodes) for a in [_anchor(n)] if a}


def _attr(node, name):
    for a in node.get("attributes", []):
        if a["name"] == name:
            return a["value"]
    return {}


def _is_string_reference(nodes, expression: str) -> bool:
    """Whether a step input is a single reference to a value known to be text: a start-form field (all STRING) or a STRING output of a step."""
    m = re.fullmatch(r"\$&([A-Za-z_][A-Za-z0-9_]*)\{(input|output)\}\{([^}]+)\}\$", expression.strip())
    if not m:
        return False
    anchor, kind, name = m.groups()
    if anchor == ROOT_ANCHOR:
        return kind == "input"
    for n in walk(nodes):
        if _anchor(n) == anchor:
            declared = {v["name"]: v.get("type") for v in _attr(n, "automation").get("automation", {}).get("variables", [])}
            return declared.get(name) == "STRING"
    return False


def _editor_rule_problems(nodes):
    """The rules the Control Room editor applies before it will call a Process error-free (read from the editor's own rule catalog: required
    attributes, tree rules and limits). A Process the editor flags is saved with hasErrors=true."""
    problems = []
    root = nodes[0] if nodes else {}
    if not (_attr(root, "requestTitle").get("string") or _attr(root, "requestTitle").get("expression")):
        problems.append("the start has no request title: the editor requires one")
    for seq in _lists(nodes):
        for i, n in enumerate(seq[:-1]):
            if n["commandName"] in ("End", "Goto"):
                problems.append(f"a step is placed after {n['commandName']}: an end node must not have any nodes after it")
    for n in walk(nodes):
        cmd = n["commandName"]
        if cmd == "End" and _attr(n, "status").get("string") not in ("SUCCESS", "FAIL", "CANCEL"):
            problems.append(f"End status {_attr(n, 'status').get('string')!r} is not one the editor offers (SUCCESS, FAIL or CANCEL)")
        if cmd in ("Api", "Bot", "Form", "Agent"):
            auto = _attr(n, "automation").get("automation", {})
            if not auto.get("file", {}).get("string"):
                problems.append(f"{_anchor(n)} names no automation: the editor requires one")
        if cmd == "Api":
            # Verified live 2026-11-05: an API Task FILE input mapped from a STRING expression (e.g. a start-form field) fails the task with
            # "Path can't be not be null" at line 0, while the request still ends SUCCESS. A STRING input with the same path ran. (Bot steps not tested.)
            for iv in _attr(n, "automation").get("automation", {}).get("inputVariables", []):
                if iv.get("value", {}).get("type") == "FILE" and _is_string_reference(nodes, iv["value"].get("expression") or ""):
                    problems.append(f"{_anchor(n)} passes {iv['value']['expression']!r} into the FILE input {iv['key']!r}: the task fails with "
                                    "\"Path can't be not be null\" while the request still shows SUCCESS; make the input a STRING and pass the path as text")
        if cmd == "Agent" and not _attr(n, "targetUsers"):
            problems.append(f"{_anchor(n)} has nobody to assign the agent task to: the editor requires a task assignment")
        if cmd == "Goto":
            target = _attr(n, "target").get("string", "")
            if not target:
                problems.append("a Go to names no step: the editor requires a target")
            elif target == ROOT_ANCHOR:
                problems.append("a Go to cannot go back to the start of the Process: pick a step")
            elif target not in _anchors_in(nodes):
                problems.append(f"a Go to names {target!r}, which is not a step of this Process")
        if cmd == "Bot":
            seconds = _attr(n, "queueTimeout").get("string", "")
            if not (seconds.endswith("s") and seconds[:-1].isdigit() and 60 <= int(seconds[:-1]) <= 86400):
                problems.append(f"{_anchor(n)} queue timeout {seconds!r} must be between 1 minute (60s) and 24 hours (86400s)")
        if cmd == "Form":
            labels = []
            for b in _attr(n, "formButtons").get("list", []):
                labels += [d["value"].get("string", "") for d in b["dictionary"] if d["key"] == "label"]
            if not 1 <= len(labels) <= 4:
                problems.append(f"{_anchor(n)} has {len(labels)} buttons: the editor allows 1 to 4")
            if len(set(labels)) != len(labels):
                problems.append(f"{_anchor(n)} has two buttons with the same label")
            for label in labels:
                if not re.fullmatch(r"[A-Za-z0-9 -]+", label):
                    problems.append(f"{_anchor(n)} button {label!r}: a label may hold only letters, digits, hyphens and spaces")
        if cmd == "If":
            branches = [b["commandName"] for b in n.get("branches", [])]
            if not branches or branches[-1] != "Else" or branches.count("Else") != 1:
                problems.append("an If must end with exactly one Else branch, and the Else must come last")
        if cmd == "Split" and len(n.get("branches", [])) < 2:
            problems.append("a Split needs at least 2 branches")
    return problems


def _if_label(n):
    """The note an If shows in the request (its `message`), for naming it in a problem."""
    return _attr(n, "message").get("string", "")


def check(proc: dict) -> list:
    """Problems that make publish answer only "Process validation failed", or make a run misbehave. Empty means none found."""
    problems, nodes = [], proc["nodes"]
    for seq in _lists(nodes):
        for a, b in zip(seq, seq[1:]):
            if a["commandName"] == "If":
                if b["commandName"] == "If":
                    problems.append("an If is directly followed by another If; put a step between them")
                elif b["commandName"] == "SplitBranchEnd":
                    problems.append(f"If {_if_label(a)!r} is directly followed by SplitBranchEnd: an If that ends a Split branch needs a "
                                    "SplitBranchEnd inside each of its paths (Then and Else), not after the If")
                else:
                    problems.append(f"If {_if_label(a)!r} is directly followed by {b['commandName']}: steps after a decision belong inside its branches")
    for n in walk(nodes):
        if n["commandName"] == "If" and (n.get("children") or [{}])[0].get("commandName") == "SplitBranchEnd":
            # Confirmed in the editor (2026-11-05) for If/Else inside a Split branch: a Then path that is only the Branch exit is flagged
            # ("End node not allowed"); an Else path that is only the Branch exit is fine. Elseif paths and End/Goto paths were not tested.
            problems.append(f"If {_if_label(n)!r}: the If's Then path needs at least one step before its Branch exit; swap the condition so "
                            "the step is on Then, or add a step")
        if n["commandName"] == "If":
            for label, kids in [("then", n.get("children", []))] + [(b["commandName"], b.get("children", [])) for b in n.get("branches", [])]:
                if kids and kids[0]["commandName"] == "If":
                    problems.append(f"an If is the first step in the {label} branch of another If; put a step before it")
    body = [n for n in nodes[1:]]
    if not _ends(body):
        problems.append("a path does not end: every path, including every branch of every decision, must reach an End step")
    seen, order = {}, []
    for n in walk(nodes):
        a = _anchor(n)
        if a:
            seen[a] = seen.get(a, 0) + 1
            order.append(a)
    problems += [f"step name {a!r} is used twice" for a, c in seen.items() if c > 1]
    problems += [f"step name {a!r} must use letters, digits and underscores only: a space makes any reference to its values fail the run "
                 "(it publishes, then the run is refused with a preprocessing error)" for a in seen if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", a)]
    problems += _reference_problems(nodes, set())
    problems += _editor_rule_problems(nodes)
    if proc.get("swimlanes"):
        # Only the lane structure here. How the lines are drawn is worked out from coordinates, so it is a warning
        # (see `warnings`) and never marks a runnable Process as having errors.
        from scripts import swimlanes
        problems += swimlanes.check_swimlanes(proc)
    return problems


def warnings(proc: dict) -> list:
    """Things that run but deserve a second look. Today: a step that a Go to jumps into reads a value from a step that the Go to's own path never ran;
    on that path the value is an empty text (confirmed live), which is right for a 'corrected value, if any' and wrong for anything else.
    With swim lanes, also the layout findings (a line through a step, two lines along one stretch, crossings), worked out from coordinates:
    tell the user and ask them to look at the canvas."""
    notes = []
    _reference_problems(proc["nodes"], set(), notes)
    for n in walk(proc["nodes"]):
        if n["commandName"] not in ("If", "Elseif"):
            continue
        cond = next((x for x in n.get("attributes", []) if x["name"] == "conditional"), None)
        if not cond or cond["value"].get("conditionalName") != "String":
            continue
        parts = {x["name"]: x["value"] for x in cond.get("attributes", [])}
        src, tgt = parts.get("source", {}).get("expression", ""), parts.get("target", {}).get("string", "")
        if src.startswith("$&") and tgt.lower() in ("true", "false"):
            notes.append(f"{_anchor(n) or 'An If'} compares {src} with the text {tgt!r}. If that output is a boolean, the editor flags a text compare: "
                         "pass True or False as the target to build a Boolean condition.")
    if proc.get("swimlanes"):
        from scripts import swimlanes
        layout = swimlanes.check_layout(proc)
        notes += [f"Layout: {m}" for m in layout["errors"] + layout["warnings"]]
    return notes


# ---------------------------------------------------------------- changing an existing process
def parts(proc: dict):
    """A saved Process split into (start node, step nodes), the two things `build` takes, so a loaded Process can be edited and rebuilt."""
    return copy.deepcopy(proc["nodes"][0]), copy.deepcopy(proc["nodes"][1:])


def find_step(proc_or_nodes, anchor: str) -> dict:
    """The step (or the start) with this name, anywhere in the Process (inside branches too). Raises KeyError naming the steps there are."""
    nodes = proc_or_nodes["nodes"] if isinstance(proc_or_nodes, dict) else proc_or_nodes
    for n in walk(nodes):
        if _anchor(n) == anchor:
            return n
    raise KeyError(f"no step named {anchor!r}; the steps are {sorted(_anchors_in(nodes))}")


def clone_step(node: dict, new_anchor: str, inputs: dict | None = None, task_name: str | None = None) -> dict:
    """A copy of an Api, Bot, Form or Agent step under a new name, with new inputs (name -> literal or `ref(...)`; replaces the copied ones) and task name.
    Use it to reuse a step in another branch of a Process you are changing; the original is left as it is."""
    n = copy.deepcopy(node)
    n["uid"], n["layout"], n["anchor"] = uid(), {}, {"type": "STRING", "string": new_anchor}
    for a in n["attributes"]:
        if a["name"] == "taskName" and task_name is not None:
            a["value"]["string"] = task_name
        if a["name"] == "automation" and inputs is not None:
            auto = a["value"]["automation"]
            declared = {v["name"]: v for v in auto["variables"] if v.get("input")}
            unknown = sorted(set(inputs) - set(declared))
            if unknown:
                raise ValueError(f"not an input of {_anchor(node)}: {', '.join(unknown)} (inputs: {sorted(declared)})")
            auto["inputVariables"] = [{"key": k, "value": _typed_value(declared[k]["type"], v)} for k, v in inputs.items()]
    return n


def save_process(client, file_id, proc: dict) -> list:
    """Save a Process and tell the Control Room whether it is in good standing: `hasErrors` is true when `check` (the plugin's offline copy of the editor's
    rules) finds a problem. Returns the problems (empty when none). This does not ask the editor itself; for the editor's own verdict open the file in a
    signed-in browser and run `scripts/editor_check.py` (`python3 scripts/editor_check.py url <id> process`).
    The editor also records what a Process calls: after saving, `client.set_dependencies` is not required for a private run to work."""
    problems = check(proc)
    client.save_bot_content(file_id, proc, "process", has_errors=bool(problems))
    return problems
