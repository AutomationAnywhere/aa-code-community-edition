#!/usr/bin/env python3
"""explain.py -- gather the code behind a Process into one evidence pack, so a design document can be written from the code alone.

  python3 scripts/explain.py <process file id>            # the evidence pack as markdown on stdout (private workspace)
  python3 scripts/explain.py <process file id> --json     # the same as JSON

The pack holds, in the order a reader needs them: the process flow in words (steps, decisions with the exact condition, forms and their buttons, parallel
branches), then every asset the process calls (API Tasks, TaskBots, forms): its stored description, inputs and outputs with their stored descriptions, and an
outline of what its steps do. Nothing is read from anywhere but the saved files. The writing guide is skills/explain/SKILL.md.
"""
from __future__ import annotations
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_OPERATORS = {"EQ": "equals", "NEQ": "does not equal", "CONTAINS": "contains", "NOT_CONTAINS": "does not contain", "STARTS_WITH": "starts with",
              "ENDS_WITH": "ends with", "GT": "is greater than", "GTE": "is at least", "LT": "is less than", "LTE": "is at most", "EMPTY": "is empty",
              "NOT_EMPTY": "is not empty"}
_REF = re.compile(r"\$&([^{}$]+)\{(input|output|meta)\}\{([^{}$]+)\}\$")


def _say_one(m, labels):
    anchor, kind, name = m.group(1), m.group(2), m.group(3)
    if anchor == "ProcessRequest":
        label = (labels or {}).get("ProcessRequest", {}).get(name)
        return f"the start form's {label} field ({name})" if label else f"the start form's field {name}"
    if kind == "meta":
        return f"the button pressed on {anchor}" if name == "status" else f"{anchor}'s {name}"
    return f"{anchor}'s {kind} {name}"


def say_ref(text, labels=None) -> str:
    """A value as words: `$&Validate{output}{sResult}$` -> "Validate's output sResult"; plain text is quoted."""
    if not isinstance(text, str):
        return str(text)
    whole = _REF.fullmatch(text)
    if whole:
        return _say_one(whole, labels)
    if "$" in text:
        return _REF.sub(lambda m: "[" + _say_one(m, labels) + "]", text)
    return repr(text)


def _val(v):
    """What a saved attribute value says, flattened."""
    if not isinstance(v, dict):
        return json.dumps(v)
    for k in ("expression", "string", "number", "boolean", "variableName"):
        if k in v and v[k] not in (None, ""):
            return str(v[k])
    if v.get("type") in ("STRING", "DURATION") and not v.get("list") and not v.get("dictionary"):
        return ""
    if v.get("type") == "LIST":
        return "[" + ", ".join(_val(x) for x in v.get("list", [])) + "]"
    if v.get("type") == "DICTIONARY":
        return "{" + ", ".join(f"{d.get('key')}: {_val(d.get('value'))}" for d in v.get("dictionary", [])) + "}"
    text = json.dumps(v, separators=(",", ":"))
    return text if len(text) < 160 else text[:157] + "..."


def _attrs(node):
    return {a["name"]: a.get("value", {}) for a in node.get("attributes", [])}


def _path_of(auto):
    f = ((auto or {}).get("automation", {}).get("file", {}) or {}).get("string", "")
    return urllib.parse.unquote(f.replace("repository:///", "")).replace("/", "\\")


def _form_labels(form):
    return {el["id"]: el.get("label", "") for row in (form or {}).get("form", {}).get("rows", []) for el in row.get("columns", [])}


def _condition(node, labels):
    c = next((x for x in node.get("attributes", []) if x["name"] == "conditional"), {})
    a = {x["name"]: x["value"] for x in c.get("attributes", [])}
    op = _OPERATORS.get(_val(a.get("operator", {})), _val(a.get("operator", {})))
    case = "case sensitive" if a.get("caseSensitive", {}).get("boolean", True) not in (False, "false") else "ignoring case"
    return f"{say_ref(_val(a.get('source', {})), labels)} {op} {say_ref(_val(a.get('target', {})), labels)} ({case})"


def process_outline(proc: dict, forms: dict | None = None) -> list:
    """The flow of a Process in plain lines. `forms` maps a form's path (as saved in the process) to its content so fields can be named."""
    forms = forms or {}
    labels = {}
    out = []

    def form_for(auto):
        p = _path_of(auto).replace("\\", "/")
        for key, f in forms.items():
            if key.replace("\\", "/").lower() == p.lower() or p.lower().endswith(key.replace("\\", "/").lower()) or key.replace("\\", "/").lower().endswith(p.lower()):
                return f
        return None

    def inputs_of(auto):
        return "; ".join(f"{i['key']} = {say_ref(_val(i['value']), labels)}" for i in (auto or {}).get("automation", {}).get("inputVariables", []))

    placed, trail = {}, []

    def walk(nodes, depth):
        pad = "  " * depth
        for n in nodes:
            cmd, a = n["commandName"], _attrs(n)
            anchor = (n.get("anchor") or {}).get("string", "")
            if anchor and cmd != "SplitBranchStart":
                placed[anchor] = trail[-1] if trail else "the main path"
            if cmd == "Root":
                form = form_for(a.get("automation"))
                labels["ProcessRequest"] = _form_labels(form)
                fields = ", ".join(f"{v['name']} ({labels['ProcessRequest'].get(v['name'], '')})" for v in a["automation"]["automation"]["variables"])
                out.append(f"{pad}Start: a request opened by the form {_path_of(a.get('automation'))} titled {_val(a.get('requestTitle', {}))!r}; fields: {fields}")
            elif cmd in ("Api", "Bot"):
                kind = "API Task" if cmd == "Api" else "TaskBot"
                name = _val(a.get("taskName", {}))
                where = f" on a device ({_val(a.get('executionMode', {}))})" if cmd == "Bot" else ""
                note = " (in a private run it uses the user's default device)" if cmd == "Bot" and _val(a.get("executionMode", {})) == "REMOTE" else ""
                out.append(f"{pad}{kind} step {anchor}" + (f" ({name})" if name else "") + f" runs{where} {_path_of(a.get('automation'))}; inputs: {inputs_of(a.get('automation')) or 'none'}{note}")
            elif cmd == "Agent":
                name = _val(a.get("taskName", {}))
                who = a.get("targetUsers", {})
                group = who.get("userGroup")
                assigned = f"{group['type'].lower()} {', '.join(group['names'])}" if group else (_val(who) or "nobody named")
                returns = ", ".join(v["name"] for v in a["automation"]["automation"]["variables"] if v.get("output")) or "nothing"
                out.append(f"{pad}AI Agent step {anchor}" + (f" ({name})" if name else "") + f" runs {_path_of(a.get('automation'))}, assigned to {assigned}; "
                           f"inputs: {inputs_of(a.get('automation')) or 'none'}; returns: {returns}")
            elif cmd == "Form":
                form = form_for(a.get("automation"))
                buttons = []
                for b in a.get("formButtons", {}).get("list", []):
                    d = {x["key"]: x["value"].get("string", "") for x in b["dictionary"]}
                    buttons.append(f"{d.get('label')} ({d.get('type')})")
                name = _val(a.get("taskName", {}))
                fields = ", ".join(f"{k} ({v})" for k, v in _form_labels(form).items()) if form else ""
                out.append(f"{pad}Form step {anchor}" + (f" ({name})" if name else "") + f": shows {_path_of(a.get('automation'))} to {_val(a.get('taskContributor', {}))}; "
                           f"buttons: {', '.join(buttons)}; fields: {fields or 'unknown'}; pre-filled: {inputs_of(a.get('automation')) or 'none'}")
            elif cmd == "If":
                note = _val(a.get("message", {}))
                out.append(f"{pad}If {_condition(n, labels)}" + (f"  [{note}]" if note else ""))
                trail.append(f"the Then branch of the If where {_condition(n, labels)}")
                walk(n.get("children", []), depth + 1)
                trail.pop()
                for b in n.get("branches", []):
                    if b["commandName"] == "Elseif":
                        out.append(f"{pad}Else if {_condition(b, labels)}")
                        trail.append(f"an Else if branch ({_condition(b, labels)}) of the If where {_condition(n, labels)}")
                    else:
                        out.append(f"{pad}Else")
                        trail.append(f"the Else branch of the If where {_condition(n, labels)}")
                    walk(b.get("children", []), depth + 1)
                    trail.pop()
            elif cmd == "Split":
                out.append(f"{pad}In parallel:")
                for b in n.get("branches", []):
                    out.append(f"{pad}  Branch {(b.get('anchor') or {}).get('string', '')}:")
                    trail.append(f"the parallel branch {(b.get('anchor') or {}).get('string', '')}")
                    walk([c for c in b.get("children", []) if c["commandName"] != "SplitBranchEnd"], depth + 2)
                    trail.pop()
                out.append(f"{pad}Then, once every branch has finished:")
                walk([c for c in n.get("children", []) if c["commandName"] != "SplitMerge"], depth)
            elif cmd == "End":
                out.append(f"{pad}End ({_val(a.get('status', {}))})")
            elif cmd == "Goto":
                target = _val(a.get("target", {}))
                out.append(f"{pad}Go to {target}: the process continues at that step, which is in {placed.get(target, 'the main path')}")
            elif cmd not in ("SplitMerge", "SplitBranchEnd", "SplitBranchStart"):
                out.append(f"{pad}{cmd} {anchor}")

    walk(proc["nodes"], 0)   # first pass only learns where every step sits, so a Go to can name a target that comes later
    out.clear()
    walk(proc["nodes"], 0)
    return out


def bot_outline(content: dict) -> list:
    """What a TaskBot or API Task does, step by step, from its saved nodes (comments included: they are part of the code)."""
    out = []

    def walk(nodes, depth):
        for n in nodes:
            if n.get("disabled"):
                continue
            pad = "  " * depth
            a = _attrs(n)
            parts = []
            for attr in n.get("attributes", []):
                text = _val(attr.get("value", {}))
                if attr.get("value", {}).get("type") == "CONDITIONAL":
                    text = "; ".join(f"{x['name']}={_val(x['value']) or '(empty)'}" for x in attr.get("attributes", []))
                    parts.append(f"{attr['name']}=({attr['value'].get('conditionalName')}: {text})")
                elif text not in ("", "{}", "[]"):
                    parts.append(f"{attr['name']}={text}")
            if not parts and n.get("commandName") == "assign":
                parts.append("to empty")
            ret = n.get("returnTo")
            line = f"{pad}{n.get('packageName')}.{n.get('commandName')}" + (f": {'; '.join(parts)}" if parts else "") + (f" -> {_val(ret)}" if ret else "")
            out.append(line)
            walk(n.get("children", []), depth + 1)
            for b in n.get("branches", []) or []:
                out.append(f"{pad}  [{b.get('commandName')}]")
                walk(b.get("children", []), depth + 2)

    walk(content.get("nodes", []), 0)
    return out


def _vars(content):
    return [{"name": v["name"], "type": v.get("type"), "direction": "input" if v.get("input") else "output" if v.get("output") else "internal",
             "description": v.get("description", ""), "default": _val(v["defaultValue"]) if v.get("defaultValue") else ""} for v in content.get("variables", [])]


_TYPE_LABELS = {"application/vnd.aa.headlessbot": "API Task", "application/vnd.aa.taskbot": "TaskBot", "application/vnd.aa.aiagent": "AI Agent",
                "application/vnd.aa.prompt": "AI Skill", "application/vnd.aa.form": "form", "application/vnd.aa.workflow": "Process"}


def _label(file_type, is_form, is_agent):
    """What an asset really is (the saved file type), not the generic 'bot': an API Task runs in the cloud, a TaskBot on a device."""
    return _TYPE_LABELS.get(file_type) or ("form" if is_form else "AI Agent" if is_agent else "automation")


def _agent_tool_paths(content):
    """Where each user tool of an AI Agent lives (the agent stores a path to the API Task or TaskBot, plus a snapshot of its interface)."""
    paths = []
    for tool in content.get("tools", []):
        if tool.get("toolType") == "USER_TOOL":
            for a in tool["node"]["attributes"]:
                if a["name"] in ("automation", "apitask"):
                    paths.append(_path_of(a["value"]))
    return paths


def gather(client, process_file: dict, proc: dict, workspace: str = "private") -> dict:
    """The process, plus every asset its steps call (looked up by the path saved in the process) and the tools of every AI Agent, each read once."""
    assets, forms = {}, {}
    todo = [_path_of(auto) for n in _walk(proc["nodes"]) for auto in [_attrs(n).get("automation")] if auto]
    while todo:
        path = todo.pop(0)
        if not path or path in assets:
            continue
        full = path if path.lower().startswith("automation anywhere") else "Automation Anywhere\\" + path
        info = client.find_file_by_path(full, workspace=workspace)
        content = client.get_bot_content(info["id"])
        is_form = "form" in content
        is_agent = "tools" in content and "prompts" in content
        if is_form:
            forms[path] = content
        if is_agent:
            todo += _agent_tool_paths(content)
        assets[path] = {"id": info["id"], "name": info["name"], "path": info["path"], "type": info.get("type"), "description": info.get("description", ""),
                        "kind": "form" if is_form else "agent" if is_agent else "bot", "label": _label(info.get("type"), is_form, is_agent), "content": content}
    pack = {"process": process_file, "flow": process_outline(proc, forms), "assets": assets}
    pack["observations"] = observations(pack, proc)
    return pack


def observations(pack: dict, proc: dict) -> list:
    """Things the code shows that a design document should consider, computed from the saved files (each one is a lead to check, not a verdict).
    Most serious first: failures nobody tests, an End that can never fail, forms that go to the person who started the request, an agent with a human-in-the-loop
    tool; then mock, other-folder and operating-system-specific assets; then unused start-form fields, unused outputs (one line per output name) and unread
    bot inputs (one line per asset)."""
    serious, assets_notes, unused = [], [], []
    nodes = proc.get("nodes", [])
    body = json.dumps([n for n in nodes if n.get("commandName") != "Root"])
    root = next((n for n in nodes if n.get("commandName") == "Root"), None)
    tested, has_status, outputs = f"{{output}}{{bSuccess}}" in body or f"{{output}}{{sErrorMessage}}" in body, False, {}
    for n in _walk(nodes):
        cmd, anchor = n.get("commandName"), (n.get("anchor") or {}).get("string", "")
        auto = _attrs(n).get("automation", {}).get("automation", {})
        if cmd in ("Api", "Bot", "Agent"):
            for v in auto.get("variables", []):
                if not v.get("output"):
                    continue
                if v["name"] in ("bSuccess", "sErrorMessage"):
                    has_status = True
                elif f"&{anchor}{{output}}{{{v['name']}}}" not in body:
                    outputs.setdefault(v["name"], []).append(anchor)
        if cmd == "Form" and _val(_attrs(n).get("taskContributor", {})) == "CREATOR":
            serious.append(f"Form step {anchor} goes to CREATOR, the person who started the request: no separate approver.")
    if has_status and not tested:
        serious.insert(0, "No step reads bSuccess or sErrorMessage from any API Task or TaskBot: a step that fails is not handled by the process.")
    ends = [_val(_attrs(n).get("status", {})) for n in _walk(nodes) if n.get("commandName") == "End"]
    if ends and "FAIL" not in ends:
        serious.insert(1 if serious and serious[0].startswith("No step reads") else 0,
                       f"No End has the status FAIL (ends: {', '.join(sorted(set(ends)))}): the process cannot finish as failed.")
    process_dir = (pack.get("process") or {}).get("path", "").rsplit("\\", 1)[0].lower()
    mocks = []
    for path, asset in pack.get("assets", {}).items():
        c, name = asset["content"], asset["name"]
        if asset["kind"] == "agent" and any(tool.get("toolType") == "HITL_TOOL" for tool in c.get("tools", [])):
            prompt = json.dumps(c.get("prompts", []))
            if re.search(r"(do not|don't|never|without)[^.\\n]{0,30}ask(ing)? (a |the )?(human|person|user)", prompt, re.I):
                serious.insert(0, f"AI Agent {name} has a human in the loop tool but its prompt says not to ask a person: the two contradict each other.")
            else:
                serious.append(f"AI Agent {name} has a human in the loop tool: check that its prompt says when to use it (or not).")
        if asset["kind"] == "bot":
            text = json.dumps(c.get("nodes", []))
            if "mock data" in text.lower():
                mocks.append(name)
            unread = [v["name"] for v in c.get("variables", []) if v.get("input") and not re.search(r"\$" + re.escape(v["name"]) + r"[$.\[\s:]", text)]
            if unread:
                unused.append(f"Input{'s' if len(unread) > 1 else ''} {', '.join(unread)} of {name} {'are' if len(unread) > 1 else 'is'} never read inside it.")
        if process_dir and asset["kind"] != "form" and not path.lower().startswith(process_dir + "\\"):
            assets_notes.append(f"{name} comes from another folder ({path.rsplit(chr(92), 1)[0]}): it is shared with, or was built for, another solution.")
        match = re.search(r"\b(macOS|Windows)\b", asset.get("description") or "", re.I)
        if match and asset["kind"] == "bot":
            assets_notes.append(f"{name} is {'macOS' if match.group(1).lower() == 'macos' else 'Windows'}-specific by its description: it needs a device of that kind.")
    if mocks:
        assets_notes.insert(0, f"Mock data, by their own comments: {', '.join(mocks)}. Nothing here touches a real system.")
    if root:
        for v in _attrs(root).get("automation", {}).get("automation", {}).get("variables", []):
            if f"&ProcessRequest{{input}}{{{v['name']}}}" not in body:
                unused.insert(0, f"Start-form field {v['name']} is never passed to any step.")
    unused = [f"Output {name} is never used by the process (step{'s' if len(steps) > 1 else ''} {', '.join(steps)})." for name, steps in outputs.items()] + unused
    return serious + assets_notes + unused


def agent_outline(content: dict) -> list:
    """What an AI Agent is told and given: its goal, role, prompt text as saved, model connection and tools (with what each tool says about itself)."""
    def text(prompt_attr):
        for p in content.get("prompts", []):
            for x in p.get("attributes", []):
                if x["name"] == prompt_attr:
                    return _val(x.get("value", {}))
        return ""

    goal = next((_val(p["value"]) for p in content.get("properties", []) if p["name"] == "USER_GOAL"), "")
    conn = content.get("modelConnection", {})
    out = [f"Goal: {goal}", f"Role: {text('ROLE')}", f"Goal statement: {text('GOAL')}",
           f"Model connection name: {conn.get('name')} (vendor {conn.get('vendor')}, model {conn.get('modelName')})", "", "Prompt (verbatim):"]
    out += [f"    {line}" for line in text("ACTION_PLAN").splitlines()]
    out += ["", "Tools:"]
    for tool in content.get("tools", []):
        kind = tool.get("toolType")
        if kind == "HITL_TOOL":
            out.append("- Human in the loop: the agent can ask a person for help")
        elif kind == "USER_TOOL":
            attrs = {a["name"]: a["value"] for a in tool["node"]["attributes"]}
            auto = attrs.get("automation", {}).get("automation", {})
            run = "TaskBot" if tool["node"]["commandName"] == "Bot" else "API Task"
            notes = {i["key"]: _val(i["value"]) for i in auto.get("inputVariables", [])}
            notes_out = {i["key"]: _val(i["value"]) for i in auto.get("outputAnnotations", [])}
            ins = ", ".join(f"{v['name']} ({notes.get(v['name'], v.get('description', ''))})" for v in auto.get("variables", []) if v.get("input"))
            outs = ", ".join(f"{v['name']} ({notes_out.get(v['name'], v.get('description', ''))})" for v in auto.get("variables", []) if v.get("output"))
            out.append(f"- {_path_of(attrs['automation']).rsplit(chr(92), 1)[-1]} ({run}, shown as {_val(attrs.get('taskName', {}))!r}): "
                       f"{(auto.get('annotation') or {}).get('string', '')}"
                       + (f" inputs it supplies: {ins}." if ins else "") + (f" returns: {outs}." if outs else ""))
    return out


def _walk(nodes):
    for n in nodes:
        yield n
        yield from _walk(n.get("children", []) or [])
        yield from _walk(n.get("branches", []) or [])


def _file_facts(info: dict) -> list:
    """Version, status and last-modified date of the file, when the file info has them (an unpublished NEW file with no production version is a fact worth stating)."""
    bits = [f"Version {info['version']}" if info.get("version") else "", f"status {info['botStatus']}" if info.get("botStatus") else "",
            f"production version {info['productionVersion']}" if info.get("productionVersion") else ("no production version" if "productionVersion" in info else ""),
            f"last modified {info['lastModified']}" if info.get("lastModified") else ""]
    bits = [b for b in bits if b]
    return [", ".join(bits) + ".", ""] if bits else []


def render(pack: dict) -> str:
    p = pack["process"]
    lines = [f"# Evidence pack: {p['name']} (file id {p.get('id')}, {p.get('path', '')})", "", f"Stored description: {p.get('description') or '(none)'}", ""] + _file_facts(p) + ["## Process flow", ""]
    lines += pack["flow"]
    for path, asset in pack["assets"].items():
        lines += ["", f"## Asset: {asset['name']}  ({asset.get('label') or asset['kind']}, id {asset['id']}, {path})", "", f"Stored description: {asset['description'] or '(none)'}", ""]
        c = asset["content"]
        if asset["kind"] == "form":
            f = c["form"]
            lines.append(f"Form title: {f['properties'].get('title')}")
            for row in f.get("rows", []):
                for el in row["columns"]:
                    flags = [k for k in ("mandatory", "readOnly", "hidden") if el.get(k)]
                    lines.append(f"- {el['type']} {el['id']}: {el.get('label') or el.get('defaultValue', '')!r}" + (f" ({', '.join(flags)})" if flags else ""))
            continue
        if asset["kind"] == "agent":
            lines += agent_outline(c) + ["", "Variables:"]
            lines += [f"- {v['direction']} {v['name']} ({v['type']}): {v['description'] or 'no description'}" for v in _vars(c)]
            continue
        lines.append("Variables:")
        lines += [f"- {v['direction']} {v['name']} ({v['type']}): {v['description'] or 'no description'}" + (f" default {v['default']!r}" if v["default"] else "") for v in _vars(c)]
        lines += ["", "Steps:"] + [f"    {l}" for l in bot_outline(c)]
    if pack.get("observations"):
        lines += ["", "## Possible observations (computed from the code; check each before using it)", ""] + [f"- {o}" for o in pack["observations"]]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(__doc__)
        return 2
    from scripts.aa_client import AAClient
    client = AAClient.from_config()
    info = client.get_file_info(argv[0])
    pack = gather(client, info, client.get_bot_content(argv[0]))
    print(json.dumps(pack, indent=1) if "--json" in argv else render(pack))
    return 0


if __name__ == "__main__":
    sys.exit(main())
