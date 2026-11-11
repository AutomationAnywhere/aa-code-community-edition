"""
aa_node_helpers.py

Small hand-built node constructors for patching LIVE bot content in place
(the user edits these bots in Control Room, so build scripts that
regenerate a whole bot would clobber their changes). Every shape here is
copied from real nodes in the live Marketcheck/eBay bots:

  - Boolean assign:   source="constant", userDefined="true"/"false"
  - String assign:    sourceString (string literal, or expression with $var$)
  - Number assign:    assignToNumber / input
  - If (number/bool): CONDITIONAL attribute, operator EQ/GT, optional else
  - try/catch/finally: ErrorHandler.try with a BotException catch branch and an optional finally branch
  - List size:        List.listSize -> NUMBER variable

Dollar signs (see bot_builder.text_value): in an expression a literal dollar is
written `$$`. str_assign and the other text helpers escape a lone dollar for
you; hand-built {"expression": ...} values must double it themselves.
"""

from __future__ import annotations
import copy
import re
import uuid

from scripts.bot_builder import make_node, make_attribute, text_value, Literal, PlainValue  # noqa: F401 (Literal, PlainValue: re-exported)


def uid() -> str:
    return str(uuid.uuid4())


def _node(command, package, attributes, return_to=None, **extra):
    n = {"uid": uid(), "commandName": command, "packageName": package,
         "disabled": False, "attributes": attributes}
    if return_to:
        n["returnTo"] = {"type": "VARIABLE", "variableName": return_to}
    n.update(extra)
    return n


def comment(text):
    return _node("Comment", "Comment", [{"name": "comment", "value": {"type": "STRING", "string": text}}])


def bool_assign(var, value: bool):
    return _node("assign", "Boolean", [
        {"name": "source", "value": {"type": "STRING", "string": "constant"}},
        {"name": "userDefined", "value": {"type": "STRING", "string": "true" if value else "false"}},
    ], return_to=var)


def str_assign(var, text):
    """String: Assign. Write the text naturally: `$variable$` tokens are read as variables and any other dollar sign is
    escaped for you ("Price: $100" is saved as the expression "Price: $$100" and runs as "Price: $100"; `$$` you type yourself
    is kept). Pass `Literal("=SUM($C$2:$C$4)")` when a pair of dollars looks like a token and is not one. Same rule as
    compile_steps (bot_builder.text_value)."""
    return _node("assign", "String", [
        {"name": "sourceString", "value": text_value(text)},
    ], return_to=var)


def num_assign(var, n):
    """Number: Assign. A number (or numeric text) is saved as a literal; anything else is a formula and is saved as an
    expression: `"$sRaw.String:toNumber$"`, `"$nCelsius$ * 1.8 + 32"`. A formula saved under "number" pushes cleanly and then
    fails the run with "Unexpected: $"."""
    if isinstance(n, bool):
        raise TypeError("num_assign takes a number or a formula, not a boolean (use bool_assign)")
    if isinstance(n, str):
        try:
            float(n)
        except ValueError:
            return _node("assignToNumber", "Number", [
                {"name": "input", "value": {"type": "NUMBER", "expression": n}},
            ], return_to=var)
    return _node("assignToNumber", "Number", [
        {"name": "input", "value": {"type": "NUMBER", "number": str(n)}},
    ], return_to=var)


def increment(var, by=1):
    """Number: Assign with "$var$ + by". (Number: Increment has no confirmed
    real-world usage and left the counter unchanged when tried.)"""
    return _node("assignToNumber", "Number", [
        {"name": "input", "value": {"type": "NUMBER", "expression": f"${var}$ + {by}"}},
    ], return_to=var)


def list_size(list_var, return_var):
    return _node("listSize", "List", [
        {"name": "sourceList", "value": {"type": "VARIABLE", "variableName": list_var}},
    ], return_to=return_var)


def _if(condition_attr, children, else_children=None):
    n = _node("if", "If", [condition_attr], children=children)
    if else_children is not None:
        n["branches"] = [{"uid": uid(), "commandName": "else", "packageName": "If",
                          "children": else_children, "disabled": False}]
    return n


def if_number_gt(var, n, children, else_children=None):
    return _if({"name": "condition", "attributes": [
        {"name": "variable", "value": {"type": "NUMBER", "expression": f"${var}$"}},
        {"name": "operator", "value": {"type": "STRING", "string": "GT"}},
        {"name": "value", "value": {"type": "NUMBER", "number": str(n)}},
    ], "value": {"type": "CONDITIONAL", "conditionalName": "numberVariable", "packageName": "Number"}},
        children, else_children)


def if_bool_eq(var, value: bool, children, else_children=None):
    return _if({"name": "condition", "attributes": [
        {"name": "variable", "value": {"type": "BOOLEAN", "expression": f"${var}$"}},
        {"name": "operator", "value": {"type": "STRING", "string": "EQ"}},
        {"name": "value", "value": {"type": "BOOLEAN", "boolean": value}},
    ], "value": {"type": "CONDITIONAL", "conditionalName": "booleanVariable", "packageName": "Boolean"}},
        children, else_children)


def try_catch(children, catch_children, finally_children=None):
    """Try / Catch, and a Finally when `finally_children` is given.

    The Finally runs whatever happened: after the Try when it succeeds, after the Catch when it fails. Run live 2026-11-10 in an
    API Task: success gave `try;finally;after;`, a forced failure gave `try;catch;finally;after;`. It is where cleanup goes
    (close the session, the workbook, the browser), so it is written once instead of in the Try and again in the Catch.
    An action in a Finally that can itself fail (closing something that never opened) needs its own Try, or it fails the bot
    after the Catch has already handled the first failure."""
    branches = [{
        "uid": uid(), "commandName": "catch", "packageName": "ErrorHandler",
        "children": catch_children, "disabled": False,
        "attributes": [{"name": "exceptionType", "value": {
            "type": "EXCEPTION", "exceptionName": "BotException", "packageName": "ErrorHandler"}}],
    }]
    if finally_children is not None:
        branches.append({"uid": uid(), "commandName": "finally", "packageName": "ErrorHandler",
                         "children": finally_children, "disabled": False, "attributes": []})
    return {
        "uid": uid(), "commandName": "try", "packageName": "ErrorHandler",
        "children": children, "disabled": False,
        "branches": branches,
    }


def step(title, children):
    return make_node("step", "Step", [make_attribute("title", "TEXT", title)], children=children)


def variable(template: dict, name: str, description: str, output: bool = False, input_: bool = False) -> dict:
    """Clone a variable-definition dict (from the same bot) under a new name."""
    v = copy.deepcopy(template)
    v["name"] = name
    v["description"] = description
    v["input"] = input_
    v["output"] = output
    return v


def new_variable(var_type: str, name: str, description: str, output: bool = False, input_: bool = False) -> dict:
    v = {"name": name, "description": description, "type": var_type, "readOnly": False,
         "input": input_, "output": output}
    if var_type == "NUMBER":
        v["defaultValue"] = {"type": "NUMBER", "number": "0"}
    elif var_type == "STRING":
        v["defaultValue"] = {"type": "STRING", "string": ""}
    return v


# --- helpers added from the VinDecoder build (confirmed live) ---------------
def string_eq(var, value, children, else_children=None):
    """If a STRING variable equals a literal. matchCase/isIgnoreCarriage are required attributes."""
    return _if({"name": "condition", "attributes": [
        {"name": "variable", "value": {"type": "STRING", "expression": f"${var}$"}},
        {"name": "operator", "value": {"type": "STRING", "string": "EQ"}},
        {"name": "value", "value": {"type": "STRING", "string": value}},
        {"name": "matchCase", "value": {"type": "BOOLEAN", "boolean": True}},
        {"name": "isIgnoreCarriage", "value": {"type": "BOOLEAN", "boolean": False}},
    ], "value": {"type": "CONDITIONAL", "conditionalName": "stringVariable", "packageName": "String"}},
        children, else_children)


def session(name):
    """A session reference (Json / Python / Database sessions), e.g. return_to for Json: Start session."""
    return {"type": "SESSION", "sessionName": {"type": "STRING", "string": name}, "sessionTarget": "LOCAL"}


def var_ref(name):
    return {"type": "VARIABLE", "variableName": name}


def excel_row_iterator(session_name: str, record_var: str) -> dict:
    """The compound `iterator` attribute for a Loop that visits every row of the open Excel worksheet
    (`loop.iterators.excel`, package Excel_MS). Each pass puts the row in `record_var` -- a RECORD variable keyed by
    the header names, read as `$record_var{Header}$`. `session_name` must match the Open (its returnTo) and the Close.
    Confirmed by a macOS TaskBot that ran on a device (tests/fixtures/live_runs/ExcelDownloadLoop_macOS.json)."""
    return {
        "name": "iterator", "returnTo": {"type": "VARIABLE", "variableName": record_var},
        "attributes": [
            {"name": "loopSelection", "value": {"type": "STRING", "string": "ALL_ROWS"}},
            {"name": "readOption", "value": {"type": "STRING", "string": "READ_CELL_VALUE"}},
            {"name": "session", "value": {"type": "SESSION", "sessionName": {"type": "STRING", "string": session_name},
                                          "sessionTarget": "LOCAL"}},
        ],
        "value": {"type": "ITERATOR", "iteratorName": "loop.iterators.excel", "packageName": "Excel_MS"},
    }


# --- debugging with logs ------------------------------------------------------------------------------------
# Log to Server works in TaskBots AND API Tasks; Log text to file only in TaskBots (it writes on the bot-runner
# device). Both are switched on by a `bLogging` input so they cost nothing in normal runs. See
# skills/build/references/debugging-with-logs.md.
def logging_variable(name: str = "bLogging") -> dict:
    """The input that turns debug logging on for a run (default off)."""
    return {"name": name, "description": "Set to true to write debug log lines (server log, and a log file on TaskBots). Leave false normally.",
            "type": "BOOLEAN", "readOnly": False, "input": True, "output": False,
            "defaultValue": {"type": "BOOLEAN", "boolean": "false"}}


def make_log_to_file_node(path: str, content: str, append: bool = True, timestamp: bool = True, encoding: str = "UTF8") -> dict:
    """Log text to file (TaskBots only). `path` is a bare path or a `$var$` expression (the saved value gets "file://");
    `append=False` overwrites. Confirmed against a live bot's node."""
    return make_node("logToFile", "LogToFile", [
        make_attribute("filePath", "FILE", path),
        make_attribute("logContent", "TEXTAREA", content),
        make_attribute("appendTimestamp", "CHECKBOX", timestamp),
        make_attribute("logOption", "RADIO", "APPEND_FILE" if append else "OVERWRITE_FILE"),
        make_attribute("encodingValue", "SELECT", encoding),
    ])


def debug_log(text: str, variables: list | None = None, file_path: str | None = None, flag: str = "bLogging",
              level: str = "Info") -> dict:
    """`If <flag> is true: Log to Server [+ Log to file]`. Pass file_path only for a TaskBot. Put `$var$` tokens in `text`
    to see values; keep the text plain (no braces/newlines) because the server log drops some special characters."""
    from scripts.bot_builder import make_log_to_server_node
    children = [make_log_to_server_node(text, variable_names=variables, log_level=level)]
    if file_path:
        children.append(make_log_to_file_node(file_path, text))
    return if_bool_eq(flag, True, children)


def connector_call(catalog: dict, package: str, action: str, inputs: dict | None = None, return_to: str | None = None,
                   base_url: str | None = None, session: str = "Default") -> dict:
    """A compile_steps step that runs one action of a published custom connector.

    `action` is the action's name as the connector author wrote it ("Get a post"); `inputs` use the API's own field names
    ({"id": 3, "userId": 7}). The editor numbers the real attribute names by position (id3, userid4), so this resolves them
    from the catalog. `base_url` is the connector's base URL (a connector with no authentication wants it on every action; one with
    authentication only on its Authentication action, where `session` names the login the later actions reuse). The result is a dictionary (response, statusCode -- a NUMBER, headers, plus each mapped field):
    save it to a DICTIONARY variable with `return_to` and read it with $dResult{title}$. Confirmed shapes and the live run:
    skills/build/references/custom-connectors.md."""
    entry = catalog.get(package)
    if entry is None:
        raise ValueError(f"{package!r} is not in the catalog; publish the connector, then refresh the catalog (setup.py).")
    key = f"{package.lower()}#" + re.sub(r"[^a-z0-9]", "", action.lower())
    command = entry["commands"].get(key)
    if command is None:
        raise ValueError(f"{package} has no action {action!r}; it has: " + ", ".join(c["label"] for c in entry["commands"].values()))
    wants_base_url = any(a["name"] == "baseUrl" for a in command["attributes"])
    if wants_base_url and not base_url:
        raise ValueError(f"{action!r} needs the connector's base_url (see the connector's definition, baseUrl).")

    def norm(text):
        return re.sub(r"[^a-z0-9]", "", str(text).lower())

    by_label = {}   # the editor names an input <label><position>: update's userId is the 4th attribute -> userid4
    for position, attr in enumerate(command["attributes"], start=1):
        if attr["name"] in ("session", "baseUrl"):
            continue
        suffix = str(position)
        label = attr["name"][: -len(suffix)] if attr["name"].endswith(suffix) else attr["name"]
        by_label[norm(label)] = attr
    given = {norm(k): (k, v) for k, v in (inputs or {}).items()}
    unknown = [k for nk, (k, _) in given.items() if nk not in by_label]
    if unknown:
        raise ValueError(f"{action!r} has no input {unknown[0]!r}; its inputs are (case ignored): "
                         + ", ".join(_label_of(a) for a in by_label.values()))
    missing = [_label_of(a) for nl, a in by_label.items() if a.get("required") and nl not in given]
    if missing:
        raise ValueError(f"{action!r} needs a value for {', '.join(repr(m) for m in missing)}.")

    fields = {"session": session}
    if wants_base_url:
        fields["baseUrl"] = PlainValue(base_url)
    for nl, (_, value) in given.items():
        fields[by_label[nl]["name"]] = value
    step_ = {"package": package, "command_key": key, "fields": fields}
    if return_to:
        step_["return_to"] = {"type": "VARIABLE", "variableName": return_to}
    return step_


def _label_of(attr: dict) -> str:
    """An input's label is not kept in the catalog, so show its name without the position number."""
    return re.sub(r"\d+$", "", attr["name"])
