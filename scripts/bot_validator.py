#!/usr/bin/env python3
"""bot_validator.py -- an offline stand-in for the Control Room editor's validation of a saved bot.

The editor validates in the browser (no server call; see references/editor-validation.md), so a bot that saves and runs can still open
with red markers. This checks the same things without a browser. Two sources feed it:

* the package definitions (the catalog): which attributes are required, and the per-attribute rules (number limits, regex, file
  extension, variable type), exactly as each package declares them;
* the editor's own logic, mirrored here and tagged with the module it comes from: what a saved value means, what counts as empty,
  and expression syntax.

Not covered (the editor does these, this does not): typed property/method chains inside an expression (`$x.String:length$` is accepted
as long as `x` exists), arithmetic in NUMBER fields, branch/tree structure (Catch needs Try ...), window/UI-object/image/table fields.
A clean result narrows things down; it is not a guarantee. `scripts/editor_check.py` reads the editor's real answer from a browser.

  python3 scripts/bot_validator.py <file id>        # a bot in the Control Room, against the saved catalog
  python3 scripts/bot_validator.py bot.json         # a content file

To follow the editor after a Control Room release: re-read the modules named below in its published source maps and diff.
"""
from __future__ import annotations
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.bot_builder import _flatten_attribute_specs, credential_value_problem  # noqa: E402

# Types whose value is a container or a display element: a missing value is not an error the editor reports.
_NEVER_EMPTY = {"CHECKBOX", "BOOLEAN", "GROUP", "HELP", "DIVIDER", "DESKTOPOPERATIONBUTTON", "DESKTOPOPERATIONSELECT", "LIST",
                "DICTIONARY", "TABLE", "RECORD", "ENTRYLIST", "PROPERTIES", "TABS"}
_VARIABLE_NAME = re.compile(r"[A-Za-z0-9_\-@&]")


# ------------------------------------------------------------------ expressions  (rio-components editor/expression/utilities.js)

def expression_mismatched(text: str) -> bool:
    """isExpressionMismatched: an odd number of `$` outside quoted strings."""
    count, escaping, in_string = 0, False, False
    for ch in text or "":
        if escaping:
            escaping = False
        elif ch == "$":
            count += 0 if in_string else 1
        elif ch == '"':
            in_string = not in_string
        elif ch == "\\" and in_string:
            escaping = True
    return count % 2 == 1


def match_expression(text: str, parent_closer: str = None):
    """matchExpression: the `$...$` expression a string starts with (nested expressions inside [] {} () included), or None."""
    if not text or not text.startswith("$"):
        return None
    closers = {"[": "]", "{": "}", "(": ")"}
    i, in_string, closer, escaping = 1, False, None, False
    while i < len(text):
        ch = text[i]
        if escaping:
            escaping = False
        elif in_string:
            if ch == '"':
                in_string = False
            elif ch == "\\":
                escaping = True
        elif ch == "$":
            return text[: i + 1]
        elif ch == '"':
            in_string = True
        elif ch in closers:
            closer = closers[ch]
            i += 1
            if i < len(text) and text[i] == "$":
                inner = match_expression(text[i:], closer)
                i += len(inner) if inner else 1
            continue
        elif ch in "]})":
            if closer != ch and parent_closer == ch:
                return text[:i]
            closer = None
        elif ch in "_-:.@&" or _VARIABLE_NAME.match(ch):
            pass
        else:
            return text[: i + 1]
        i += 1
    return text


def expression_problems(text: str, known_names: set) -> list:
    """Syntax and 'does the variable exist' for every `$...$` in `text`. Messages are the editor's."""
    if expression_mismatched(text):
        return ["Invalid expression"]
    problems, pos = [], 0
    while True:
        at = text.find("$", pos)
        if at < 0:
            return problems
        token = match_expression(text[at:])
        if not token:
            pos = at + 1
            continue
        pos = at + len(token)
        if token == "$$":
            continue
        if token == "$" or not token.endswith("$"):
            problems.append("Invalid expression")
            continue
        base = re.match(r"\$([^.\[{(:$]+)([.\[{(:$])", token)
        if base is None or base.group(2) == ":":          # `$Package:variable$` style: not checked here
            continue
        if base.group(1) not in known_names:
            problems.append("Invalid expression")


# ------------------------------------------------------------------ one attribute  (taskbotNodeValidation.js, taskbotNodeValues.js)

def _rules(attr: dict) -> dict:
    out = {}
    for r in attr.get("rules") or []:
        out.setdefault(r.get("name"), []).append(r.get("value"))
    return out


def _is_empty(attr_type: str, value) -> bool:
    if attr_type in _NEVER_EMPTY:
        return False
    if not isinstance(value, dict):
        return True
    if attr_type == "CREDENTIAL":                    # Insecure string ({"type": "STRING"}) is empty like any text; the other modes are judged by the editor's mapping
        return value.get("type") == "STRING" and not (value.get("string") or value.get("expression"))
    if attr_type == "SESSION":
        name = value.get("sessionName")
        return not (value.get("expression") or (isinstance(name, dict) and (name.get("string") or name.get("expression"))) or name)
    if attr_type == "VARIABLE":
        return not value.get("variableName")
    if attr_type in ("SELECT", "RADIO", "TEXT", "TEXTAREA", "CODE", "HTML", "MARKDOWN", "NUMBER", "FILE", "FILE2", "REGEX", "DATETIME"):
        return not any(value.get(k) not in (None, "") for k in ("string", "expression", "number"))
    return set(value) <= {"type"}                    # CONDITIONAL, ITERATOR, EXCEPTION, AUTOMATION ...: their content sits beside or inside the value


def _number_problems(text: str, rules: dict) -> list:
    try:
        number = float(str(text).strip())
    except ValueError:
        return []
    out = []
    checks = (("GREATER_THAN", lambda n, r: n <= r, "Must be greater than {}"),
              ("GREATER_THAN_EQUALS", lambda n, r: n < r, "Must be greater than or equal to {}"),
              ("LESS_THAN", lambda n, r: n >= r, "Must be less than {}"),
              ("LESS_THAN_EQUALS", lambda n, r: n > r, "Must be less than or equal to {}"),
              ("EQUALS", lambda n, r: n != r, "Must equal {}"),
              ("NOT_EQUALS", lambda n, r: n == r, "Must not equal {}"))
    for name, bad, message in checks:
        for raw in rules.get(name, []):
            try:
                if bad(number, float(raw)):
                    out.append(message.format(raw))
            except (TypeError, ValueError):
                pass
    if "NUMBER_INTEGER" in rules and number != int(number):
        out.append("Must be a whole number")
    return out


def _text_problems(text: str, rules: dict) -> list:
    out = []
    tests = (("EQUALS", lambda v, r: v != r, "Must equal {}"), ("NOT_EQUALS", lambda v, r: v == r, "Must not equal {}"),
             ("CONTAINS", lambda v, r: r not in v, "Must contain {}"), ("BEGINS_WITH", lambda v, r: not v.startswith(r), "Must begin with {}"),
             ("ENDS_WITH", lambda v, r: not v.endswith(r), "Must end with {}"))
    for base, bad, message in tests:
        for suffix, fold in (("", False), ("_CASE_INSENSITIVE", True)):
            for raw in rules.get(base + suffix, []):
                if raw and bad(text.lower() if fold else text, raw.lower() if fold else raw):
                    out.append(message.format(raw))
    for raw in rules.get("REGEX_MATCH", []):
        try:
            if raw and not re.search(raw, text):
                out.append("Does not match the required pattern")
        except re.error:
            pass
    for raw in rules.get("REGEX_NOT_MATCH", []):
        try:
            if raw and re.search(raw, text):
                out.append("Matches a pattern that is not allowed")
        except re.error:
            pass
    return out


def _attribute_problems(attr: dict, value, variables: dict, known: set) -> list:
    kind, rules = attr["type"], _rules(attr)
    required = attr.get("required") or "NOT_EMPTY" in rules
    var_types = {n: t for n, t in variables.items()}

    if kind == "CREDENTIAL":
        if _is_empty(kind, value):
            return ["Cannot be empty"] if required else []
        problem = credential_value_problem(value, var_types)
        return [problem] if problem else []
    if kind == "VARIABLE":
        name = (value or {}).get("variableName") if isinstance(value, dict) else None
        if not name:
            return ["Cannot be empty"] if required else []
        if name not in variables:
            return ["Variable not found"]
        for allowed in rules.get("VARIABLE_TYPE", []):
            if allowed and allowed != "ANY" and variables[name] not in (allowed, "ANY"):
                return ["Variable not allowed here"]
        return []
    if _is_empty(kind, value):
        return ["Cannot be empty"] if required else []
    if kind == "SESSION":                               # the server refuses a save whose session name is not text
        name = value.get("sessionName") if isinstance(value, dict) else None
        inner = name.get("string", name.get("expression")) if isinstance(name, dict) else name
        if inner is not None and not isinstance(inner, str):
            return ["Session name must be text (a session_ref() belongs in returnTo, not in a session field)"]

    out = []
    if isinstance(value, dict):
        expression = value.get("expression")
        if isinstance(expression, str) and expression:
            return expression_problems(expression, known)
        if kind == "NUMBER" and value.get("number") not in (None, ""):
            out += _number_problems(value["number"], rules)
        elif kind in ("TEXT", "TEXTAREA") and isinstance(value.get("string"), str) and "$" not in value["string"]:
            out += _text_problems(value["string"], rules)
        elif kind in ("FILE", "FILE2") and isinstance(value.get("string"), str) and "$" not in value["string"]:
            wanted = [e.lower() for e in rules.get("FILE_EXTENSION", []) if e]
            if wanted and not any(value["string"].lower().endswith(e) for e in wanted):
                out.append("File must end in " + " or ".join(wanted))
    return out


# ------------------------------------------------------------------ nodes and bots

def _command(catalog: dict, node: dict):
    package = catalog.get(node.get("packageName"))
    if not package:
        return None
    commands, name = package.get("commands", {}), (node.get("commandName") or "").lower()
    found = commands.get(f"{package.get('packageKey', node['packageName'].lower())}#{name}")
    return found or next((c for c in commands.values() if (c.get("commandName") or "").lower() == name), None)


def _selection(value):
    """What a RADIO/SELECT/CHECKBOX holds, as the resolver of active child attributes wants it."""
    if not isinstance(value, dict):
        return None
    return value.get("boolean") if "boolean" in value else value.get("string")


def _nested_expressions(value, found):
    """Every `expression` string anywhere inside a saved value (list entries, dictionary entries, conditional sub-attributes ...)."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k == "expression" and isinstance(v, str) and v:
                found.append(v)
            else:
                _nested_expressions(v, found)
    elif isinstance(value, list):
        for v in value:
            _nested_expressions(v, found)


def _lines(nodes, out):
    for n in nodes or []:
        out.append(n)
        _lines(n.get("children"), out)
        _lines(n.get("branches"), out)
    return out


def _session_names(nodes) -> set:
    names = set()
    for n in nodes:
        rt = n.get("returnTo") or {}
        if rt.get("type") == "SESSION":
            name = rt.get("sessionName")
            names.add(name.get("string") if isinstance(name, dict) else name)
    return names


def _return_type_problem(command: dict, variable_type, variable_subtype) -> str:
    """The editor offers a command's return value only to a variable of the type the command returns (a String: Find returns a NUMBER, so a
    BOOLEAN or STRING variable is a mismatch). A command that fixes no type, or a variable of an open type (ANY), is not checked."""
    wanted, wanted_sub = command.get("returnType"), command.get("returnSubtype")
    if not wanted or not variable_type or "ANY" in (wanted, variable_type):
        return ""
    if wanted != variable_type:
        return f"the command returns {wanted}, but the variable is {variable_type}"
    if wanted in ("LIST", "DICTIONARY") and wanted_sub not in (None, "ANY") and variable_subtype not in (None, "", "ANY") and wanted_sub != variable_subtype:
        return f"the command returns a {wanted} of {wanted_sub}, but the variable is a {wanted} of {variable_subtype}"
    return ""


_LITERAL_HINT = (" (a literal $ in an expression is written $$; if these $ signs are meant literally, e.g. an Excel formula like "
                 "=SUM($C$2:$C$4) or a price, build the value with bot_builder.Literal(...), which doubles them)")


def _literal_hint(value, message: str, known: set) -> str:
    """An expression that names no known variable at all is most likely literal text with $ signs, which deploys only as a string."""
    text = (value or {}).get("expression") if isinstance(value, dict) else None
    if message != "Invalid expression" or not isinstance(text, str):
        return ""
    names = set(re.findall(r"\$([A-Za-z_][A-Za-z0-9_]*)", text))
    return "" if names & known else _LITERAL_HINT


def _default_value_problems(variables: list, known: set) -> list:
    """A variable's default stored as an expression is scanned for $variable$ tokens at deploy, so text such as 'Pay $500 and $1,200.50'
    fails the deploy with a generic preprocessing error (verified live for an API Task input default, 2026-11-04); one $ alone is fine."""
    issues = []
    for v in variables:
        default = v.get("defaultValue") or {}
        text = default.get("expression") if isinstance(default, dict) else None
        if isinstance(text, str) and expression_problems(text, known):
            issues.append(f"variable {v.get('name')} -- defaultValue: Invalid expression{_LITERAL_HINT}")
    return issues


def validate_bot(content: dict, catalog: dict) -> list:
    """Issues the editor would flag on `content` (a saved bot: nodes, variables ...), as 'line N Package: Command -- field: message'."""
    variables = {v["name"]: v.get("type") for v in content.get("variables", [])}
    subtypes = {v["name"]: v.get("subtype") for v in content.get("variables", [])}
    nodes = _lines(content.get("nodes"), [])
    known = set(variables) | _session_names(nodes)
    issues = _default_value_problems(content.get("variables", []), known)

    for line, node in enumerate(nodes, start=1):
        if node.get("disabled"):
            continue
        command = _command(catalog, node)
        if command is None:
            continue
        where = f"line {line} {node.get('packageName')}: {command.get('label') or node.get('commandName')}"
        values = {a["name"]: a.get("value") for a in node.get("attributes", [])}
        fields = {name: _selection(v) for name, v in values.items()}
        covered = set()
        for attr in _flatten_attribute_specs(command.get("attributes", []), fields):
            if attr.get("hidden"):
                continue
            covered.add(attr["name"])
            for message in _attribute_problems(attr, values.get(attr["name"]), variables, known):
                issues.append(f"{where} -- {attr['name']}: {message}{_literal_hint(values.get(attr['name']), message, known)}")
        # Expressions in attributes this does not model (conditions, iterators, list entries ...) still have to parse and name real variables.
        for name, value in values.items():
            if name in covered:
                continue
            expressions = []
            _nested_expressions(value, expressions)
            for entry in node.get("attributes", []):
                if entry["name"] == name:
                    _nested_expressions(entry.get("attributes"), expressions)
            for text in expressions:
                issues += [f"{where} -- {name}: {m}" for m in expression_problems(text, known)]
        return_to = node.get("returnTo") or {}
        # ANY is exempt: Recorder Capture says its output is required, yet editor-saved bots leave it unset for actions that return nothing.
        if command.get("returnRequired") and command.get("returnType") != "ANY" and not return_to:
            issues.append(f"{where} -- returnTo: this command's output must be assigned to a variable"
                          + (f" of type {command['returnType']}" if command.get("returnType") else ""))
        if return_to.get("type") == "VARIABLE" and return_to.get("variableName") not in variables:
            issues.append(f"{where} -- returnTo: Variable not found")
        elif return_to.get("type") == "VARIABLE":
            name = return_to["variableName"]
            problem = _return_type_problem(command, variables.get(name), subtypes.get(name))
            if problem:
                issues.append(f"{where} -- returnTo: {name}: {problem}")
    return issues


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1:
        print(__doc__)
        return 2
    from scripts.build_catalog import load_catalog
    if os.path.exists(argv[0]):
        content = json.load(open(argv[0]))
    else:
        from scripts.aa_client import AAClient
        content = AAClient.from_config().get_bot_content(argv[0])
    catalog = load_catalog()
    if not any(a.get("rules") for p in catalog.values() for c in p.get("commands", {}).values() for a in c.get("attributes", [])):
        print("note: this catalog predates rule capture, so number/regex/file-extension/variable-type rules are skipped; "
              "refresh it (scripts.build_catalog.refresh_catalog) to include them.")
    issues = validate_bot(content, catalog)
    print("\n".join(issues) or "no issues found by the offline checks (the editor itself may still flag more)")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
