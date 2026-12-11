"""
aa_assets.py -- helpers for the Control Room assets that are NOT node-graph automations:
AI Skills (.prompt, content type application/vnd.aa.prompt) and AI Agents
(application/vnd.aa.aiagent), plus the interface-description lint that every task, skill and
agent tool needs. Every shape here was confirmed against real, live-edited assets
(tests/fixtures/ai_assets/*). See capabilities/ai-skill/references/ai-skills.md, capabilities/ai-agent/references/ai-agents.md and
solution-design.md for the why.

Typical use:

    client = AAClient.from_config()
    # 1. an AI Skill: replace its prompt text
    skill = client.get_bot_content(skill_id)
    set_skill_prompt(skill, NEW_PROMPT)            # raises on a stray dollar sign
    client.save_bot_content(skill_id, skill, target="ai_skill")   # FileCloneReadOnlyError if CLONED

    # 2. an AI Agent: add (or refresh) a tool from a live bot's current interface
    agent = client.get_bot_content(agent_id)
    bot = client.get_bot_content(tool_bot_id)
    node = make_agent_tool_node(bot["variables"], "Automation Anywhere\\\\Bots\\\\X\\\\Tools\\\\MyTool",
                                description="...", task_name="Doing the thing")
    upsert_agent_tool(agent, node)
    client.save_bot_content(agent_id, agent, target="ai_agent")
"""

from __future__ import annotations
import copy
import json
import re
import uuid
from pathlib import Path

from scripts.bot_builder import repository_file_url

MIN_DESCRIPTION_CHARS = 20
BOT_DESCRIPTION_MAX = 255  # Control Room's bot-level description cap; settable only at create_bot time

_TOKEN = re.compile(r"\$[A-Za-z_][A-Za-z0-9_.:]*\$")


# ---------------------------------------------------------------- interface lint
def lint_interface(variables: list, label: str = "", require_status_outputs: bool = True) -> list:
    """Problems in an automation's input/output variable interface that make it hard for an AI
    Agent (or a person) to use: a missing/very short description, an input or output with no
    direction, an output without the bSuccess/sErrorMessage pair every tool should have.
    `variables` is the bot's own top-level `variables` array. Returns a list of strings."""
    issues = []
    pre = f"{label}: " if label else ""
    outs = [v["name"] for v in variables if v.get("output")]
    ins = [v["name"] for v in variables if v.get("input")]
    for v in variables:
        if not (v.get("input") or v.get("output")):
            continue  # internal variable; descriptions are nice but not part of the contract
        if len((v.get("description") or "").strip()) < MIN_DESCRIPTION_CHARS:
            issues.append(f"{pre}{v['name']} has no meaningful description (needs what it is, format, an example, "
                          f"and where the value comes from or goes next)")
    if require_status_outputs and not {"bSuccess", "sErrorMessage"} <= set(outs):
        # Also when there are no outputs at all: a tool that returns nothing gives its caller no way to tell that it failed.
        have = f"outputs {outs}" if outs else "no outputs; they"
        issues.append(f"{pre}{have} should include bSuccess and sErrorMessage so a caller can tell failure from empty")
    if not ins and not outs:
        issues.append(f"{pre}has no input or output variables at all")
    return issues


def lint_bot_description(description: str, label: str = "") -> list:
    """Bot-level description (what an agent reads first). <=255 chars; say WHAT it does, what it
    needs, what it returns, and WHEN to use it. Not settable through the API after creation."""
    pre = f"{label}: " if label else ""
    issues = []
    if len(description) > BOT_DESCRIPTION_MAX:
        issues.append(f"{pre}description is {len(description)} chars; Control Room caps it at {BOT_DESCRIPTION_MAX}")
    if "<" in description or ">" in description:
        issues.append(f"{pre}description contains < or >, which Control Room refuses when the bot is created "
                      "(400 'must match pattern [^<>]*'); write 'to' instead of an arrow")
    if len(description.strip()) < 40:
        issues.append(f"{pre}description is too thin to tell an agent when to use this tool")
    return issues


# ---------------------------------------------------------------- AI Skills
def check_prompt_tokens(prompt: str, allowed_variables: list) -> None:
    """A skill prompt may contain only $variable$ tokens for the skill's own input variables.
    Any other `$` (a price like a dollar sign before a number, a literal token) breaks the
    deploy-time token scan. Write money as words/'dollars' in the prompt text itself."""
    tokens = _TOKEN.findall(prompt)
    unknown = [t for t in tokens if t.strip("$").split(".")[0] not in allowed_variables]
    if unknown:
        raise ValueError(f"prompt references unknown variable token(s) {unknown}; allowed: {allowed_variables}")
    stripped = _TOKEN.sub("", prompt)
    if "$" in stripped:
        raise ValueError("prompt contains a stray dollar sign outside a $variable$ token; it breaks token scanning")


def set_skill_prompt(skill: dict, prompt: str) -> dict:
    """Replace an AI Skill's prompt text in place. The same text lives in TWO places that must
    stay identical: `query.children[0].attributes[0].value.string` and the PROMPT entry of
    `messages` (the SYSTEM_PROMPT message is separate and left alone). Mutates and returns skill."""
    allowed = [v["variable"]["name"] for v in skill.get("variables", [])]
    check_prompt_tokens(prompt, allowed)
    skill["query"]["children"][0]["attributes"][0]["value"]["string"] = prompt
    n = 0
    for m in skill["messages"]:
        if m["type"] == "PROMPT":
            m["children"][0]["attributes"][0]["value"]["string"] = prompt
            n += 1
    if n != 1:
        raise ValueError(f"expected exactly one PROMPT message, found {n}")
    return skill


def set_skill_variable(skill: dict, name: str, description: str | None = None, sample: str | None = None) -> dict:
    """Set an input variable's description and/or its default+sample value (shown in the skill
    editor's test pane). A skill variable is wrapped: {"variable": {...}, "sampleValue": {...}}."""
    for v in skill["variables"]:
        if v["variable"]["name"] == name:
            if description is not None:
                v["variable"]["description"] = description
            if sample is not None:
                v["variable"]["defaultValue"]["string"] = sample
                v.setdefault("sampleValue", {"type": "STRING"})["string"] = sample
            return skill
    raise KeyError(name)


def get_skill_prompt(skill: dict) -> str:
    return skill["query"]["children"][0]["attributes"][0]["value"]["string"]


# ---------------------------------------------------------------- AI Agents
def agent_tool_names(agent: dict) -> list:
    """Names (last repository path segment) of the agent's user tools, in order."""
    out = []
    for t in agent["tools"]:
        au = _automation(t)
        if au:
            out.append(au["file"]["string"].rsplit("/", 1)[-1])
    return out


def _automation(tool: dict):
    if tool.get("toolType") != "USER_TOOL":
        return None
    for a in tool["node"]["attributes"]:
        if a["name"] in ("automation", "apitask"):
            return a["value"]["automation"]
    return None


def make_agent_tool_node(variables: list, repository_path: str, description: str, task_name: str,
                         is_taskbot: bool = False) -> dict:
    """Build a USER_TOOL node for an agent from a bot's CURRENT interface.

    variables: the target bot's top-level `variables` array (fetch it fresh -- the agent stores a
        SNAPSHOT of the interface and its descriptions; an LLM only ever sees this snapshot).
    repository_path: backslash path, e.g. "Automation Anywhere\\\\Bots\\\\ExampleApp\\\\Tools\\\\VinDecoder".
    description: the tool's annotation -- what the agent reads to decide WHEN to call it (<=255
        chars is the Control Room cap for the bot-level description; keep it that tight here too).
    task_name: short present-tense phrase shown in the run log ("Decoding the VINs"). Leave the
        placeholder default and every call shows the same generic text.
    is_taskbot: True for a TaskBot/UI Agent (commandName "Bot", runs on a device via REMOTE mode).
    Every input/output variable must have a description (see lint_interface); raises if not."""
    issues = lint_interface(variables, repository_path.rsplit("\\", 1)[-1], require_status_outputs=False)
    if issues:
        raise ValueError("; ".join(issues))
    vs, ins, outs = [], [], []
    for v in variables:
        if not (v.get("input") or v.get("output")):
            continue
        item = {"name": v["name"], "description": v["description"], "type": v["type"]}
        if v.get("defaultValue"):
            item["defaultValue"] = copy.deepcopy(v["defaultValue"])
        if v.get("input"):
            item["input"] = True
            ins.append({"key": v["name"], "value": {"type": "STRING", "string": v["description"]}})
        else:
            item["output"] = True
            # outputAnnotations are always typed STRING, even for BOOLEAN/NUMBER outputs
            outs.append({"key": v["name"], "value": {"type": "STRING", "string": v["description"]}})
        vs.append(item)
    attrs = [
        {"name": "automation", "value": {"type": "AUTOMATION", "automation": {
            "variables": vs, "inputVariables": ins, "outputAnnotations": outs,
            "inputOptions": [], "inputData": [], "metaData": [], "previewData": [],
            "file": {"type": "FILE", "string": repository_file_url(repository_path)},
            "annotation": {"type": "STRING", "string": description},
        }}},
    ]
    if is_taskbot:
        attrs += [
            {"name": "executionMode", "value": {"type": "STRING", "string": "REMOTE"}},
            {"name": "queueTimeoutHours", "value": {"type": "NUMBER", "number": "24"}},
            {"name": "queueTimeoutMinutes", "value": {"type": "NUMBER", "number": "0"}},
        ]
    attrs += [
        {"name": "taskName", "value": {"type": "STRING", "string": task_name}},
        {"name": "hideTask", "value": {"type": "BOOLEAN", "boolean": False}},
    ]
    return {"toolType": "USER_TOOL", "node": {
        "uid": str(uuid.uuid4()), "packageName": "AgentWorkflow",
        "commandName": "Bot" if is_taskbot else "Api", "attributes": attrs}}


def upsert_agent_tool(agent: dict, node: dict) -> str:
    """Add a user tool, or replace the existing one pointing at the same file (keeping its uid and
    position). New tools go after the last USER_TOOL, before the human-in-the-loop, End and Root
    system tools. Returns "added" or "replaced"."""
    target = _automation(node)["file"]["string"]
    for i, t in enumerate(agent["tools"]):
        au = _automation(t)
        if au and au["file"]["string"] == target:
            node["node"]["uid"] = t["node"]["uid"]
            agent["tools"][i] = node
            return "replaced"
    last = max((i for i, t in enumerate(agent["tools"]) if t.get("toolType") == "USER_TOOL"), default=-1)
    agent["tools"].insert(last + 1, node)
    return "added"


def remove_agent_tool(agent: dict, tool_name: str) -> bool:
    before = len(agent["tools"])
    agent["tools"] = [t for t in agent["tools"]
                      if not (_automation(t) and _automation(t)["file"]["string"].rsplit("/", 1)[-1] == tool_name)]
    return len(agent["tools"]) < before


def agent_prompt_text(agent: dict) -> str:
    """The agent's step-by-step system prompt (the long SYSTEM_PROMPT; the first two are ROLE and GOAL)."""
    return agent["prompts"][2]["attributes"][0]["value"]["string"]


def set_agent_prompt_text(agent: dict, text: str) -> dict:
    check_prompt_tokens(text, [])
    agent["prompts"][2]["attributes"][0]["value"]["string"] = text
    return agent


def agent_prompt_mentions(agent: dict) -> dict:
    """{tool name: bool} -- is each user tool referenced by name (as [ToolName]) in the agent's
    system prompt? A tool the prompt never names is a tool the agent is unlikely to use well."""
    text = agent_prompt_text(agent)
    return {n: f"[{n}]" in text for n in agent_tool_names(agent)}


# ---------------------------------------------------------------- creating an AI Skill, calling it
_SETTINGS = {
    "arguments": {"type": "STRING", "string": ""}, "assistant": {"type": "STRING", "string": ""},
    "max_tokens": {"type": "NUMBER", "string": "", "number": "64000"}, "node_id": {"type": "STRING", "string": ""},
    "prompt": {"type": "STRING", "string": ""}, "response_completion_tokens": {"type": "STRING", "string": ""},
    "response_content": {"type": "STRING", "string": ""}, "response_model": {"type": "STRING", "string": ""},
    "response_prompt_tokens": {"type": "STRING", "string": ""}, "response_total_tokens": {"type": "STRING", "string": ""},
    "system_prompt": {"type": "STRING", "string": ""}, "temperature": {"type": "NUMBER", "string": "", "number": "1"},
    "tool_choice": {"type": "STRING", "string": "auto"}, "tools": {"type": "STRING", "string": ""},
    "data_filter": {"type": "LIST"},
}


def _text_block(text: str) -> dict:
    return {"id": f"__client-id-{uuid.uuid4()}", "type": "PLAIN_TEXT", "children": [], "attributes": [
        {"id": "", "name": "text", "attributes": [], "operator": "NONE", "value": {
            "type": "STRING", "string": text, "list": [], "dictionary": [], "properties": [],
            "variableMapFilter": [], "variableMapNames": []}}]}


def _message(kind: str, text: str) -> dict:
    return {"id": f"__client-id-{uuid.uuid4()}", "type": kind, "attributes": [], "children": [_text_block(text)]}


def _builtin_output_variables() -> list:
    """The four OUTPUT variables every AI Skill carries (result_response, result_error, result_success_status,
    result_citations), copied exactly from a skill the Control Room editor created
    (scripts/data/skill_output_variables.json)."""
    import json as _json
    from pathlib import Path as _Path
    return _json.loads((_Path(__file__).parent / "data" / "skill_output_variables.json").read_text())


#: The GenAIPrompt package version the editor stamps on a new skill (the tenant's current one; create_ai_skill uses the catalog's).
GENAI_PROMPT_VERSION = "13.2.5"


def new_ai_skill(name: str, description: str, prompt: str, system_prompt: str, variables: list, connection: dict,
                 package_version: str = GENAI_PROMPT_VERSION) -> dict:
    """Complete content for a NEW AI Skill, bound to a REAL model connection.

    connection: the detail dict from get_model_connection(client, id) (or pick_model_connection). It is required: a skill
    whose metadata.id is not the connection's id, or whose settings are not the connection's own model parameters,
    saves "fine" but is corrupt (will not open in the editor / fails at run time). Never invent connection details.

    variables: [{"name", "description", "default"}] -- string inputs, referenced in `prompt` as $name$.
    Create the file with client.create_bot(name, description, folder_id, target="ai_skill") then save, or use
    create_ai_skill() which does the whole editor-equivalent sequence."""
    if len(description) < MIN_DESCRIPTION_CHARS:
        raise ValueError("give the skill a real description (what it takes in, what it returns)")
    if not isinstance(connection, dict) or not connection.get("id") or not connection.get("modelParameters"):
        raise ValueError("connection must be a model connection detail from get_model_connection(); do not guess one")
    check_prompt_tokens(prompt, [v["name"] for v in variables])
    out_vars = []
    for v in variables:
        if len(v.get("description", "")) < MIN_DESCRIPTION_CHARS:
            raise ValueError(f"skill variable {v['name']} needs a description")
        out_vars.append({"variable": {
            "key": "", "name": v["name"], "description": v["description"], "type": "STRING", "subtype": "UNDEFINED",
            "defaultValue": {"type": "STRING", "string": v.get("default", ""), "list": [], "dictionary": [],
                             "properties": [], "variableMapFilter": [], "variableMapNames": []},
            "input": True, "output": False, "workItem": False, "schema": [], "sessionType": "",
            "inputRequired": True, "readOnly": False}})
    return {
        "metadata": {"id": connection["id"], "name": name, "description": description, "enableLogging": True,
                     "connectionDetails": connection_details(connection)},
        "query": {"id": f"__client-id-{uuid.uuid4()}", "type": "PROMPT", "attributes": [], "children": [_text_block(prompt)]},
        "messages": [_message("SYSTEM_PROMPT", system_prompt), _message("PROMPT", prompt)],
        "variables": out_vars + _builtin_output_variables(), "outputVariables": [], "desktopOperationInput": {"files": []},
        "packages": [{"name": "GenAIPrompt", "version": package_version}],
    }


# ---------------------------------------------------------------- model connections (the GenAI prompttools API)
def list_model_connections(client, chat_only: bool = True) -> list:
    """Every model connection visible to the API user: [{"id","name","vendor","model","status"}]. chat_only mirrors the AI Skill
    editor's own filter (model_category = Chat), which is what a skill can use. Credentials in the raw response are dropped."""
    from scripts.aa_client import requests
    operands = ([{"field": "tags.name", "operator": "eq", "value": "model_category"},
                 {"field": "tags.value", "operator": "eq", "value": "Chat"}] if chat_only else [])
    found, offset = [], 0
    while True:
        resp = requests.post(f"{client.base_url}/gai/prompttools/v1/modelconnection/list", headers=client._headers(), timeout=30,
                             json={"filter": {"operator": "and", "operands": operands}, "sort": [],
                                   "page": {"offset": offset, "length": 200}})
        if resp.status_code == 403:
            raise PermissionError("This user's role is not allowed to list model connections (HTTP 403). That is a permission "
                                  "gap, not 'no connections exist': ask a Control Room admin to give the user's role access to "
                                  "AI model connections (or to create one), then retry.")
        resp.raise_for_status()
        data = resp.json()
        batch = data.get("modelConnections", [])
        found += batch
        offset += 200
        if not batch or offset >= (data.get("page") or {}).get("totalFilter", len(found)):
            break
    return [{"id": c["id"], "name": c["name"], "vendor": c["vendor"]["name"],
             "model": c["model"].get("displayName") or c["model"]["name"], "status": c.get("status")} for c in found]


def get_model_connection(client, connection_id: str) -> dict:
    """GET /gai/prompttools/v1/modelconnection/{id}: the detail new_ai_skill() needs (model parameters, which roles may use it)."""
    from scripts.aa_client import requests
    resp = requests.get(f"{client.base_url}/gai/prompttools/v1/modelconnection/{connection_id}", headers=client._headers(), timeout=30)
    resp.raise_for_status()
    return resp.json()


def current_user_role_ids(client):
    """Role ids (as strings) of the API user, from GET /v2/usermanagement/users/{id}. Returns None when this Control Room
    won't let the user read their own user record (403) -- the permission check is then impossible, not failed."""
    from scripts.aa_client import requests
    resp = requests.get(f"{client.base_url}/v2/usermanagement/users/{client.current_user_id()}", headers=client._headers(), timeout=30)
    if resp.status_code in (401, 403):
        return None
    resp.raise_for_status()
    return {str(r["id"]) for r in resp.json().get("roles", [])}


def connection_access(detail: dict, user_role_ids: set) -> dict:
    """Can this user use this connection? A connection is usable only if the user holds one of its selected roles (and it is
    AVAILABLE). Returns {"usable": bool, "reason": str, "roles": [names that grant access]}."""
    granting = [r["name"] for r in detail.get("selectedRoles", []) if str(r["id"]) in user_role_ids]
    if detail.get("status") != "AVAILABLE":
        return {"usable": False, "reason": f"connection status is {detail.get('status')}", "roles": []}
    if not granting:
        return {"usable": False, "reason": "none of your roles is allowed to use this connection (ask a Control Room admin to add "
                                           "one of your roles under the connection's roles, or pick another)", "roles": []}
    return {"usable": True, "reason": "", "roles": granting}


def usable_model_connections(client) -> list:
    """Chat model connections annotated with whether THIS user may use them: [{id,name,vendor,model,status,usable,reason}].
    Offer only usable ones; a skill built on a connection the user can't use fails at run time."""
    roles = current_user_role_ids(client)                 # None: the role check itself is not permitted
    out = []
    for c in list_model_connections(client):
        if roles is None:
            out.append({**c, "usable": None, "reason": "could not check your roles (your user cannot read its own role list); "
                                                       "listed connections may or may not be usable -- try one"})
            continue
        acc = connection_access(get_model_connection(client, c["id"]), roles)
        out.append({**c, "usable": acc["usable"], "reason": acc["reason"]})
    return out


def pick_model_connection(client, name_or_id: str) -> dict:
    """Detail of the named (or id'd) connection, after checking it exists, is AVAILABLE and the user may use it. Raises with the
    list of usable alternatives otherwise."""
    conns = usable_model_connections(client)
    for c in conns:
        if name_or_id in (c["id"], c["name"]):
            if c["usable"] is False:
                raise PermissionError(f"Model connection {c['name']!r} is not usable: {c['reason']}. Usable: "
                                      + ", ".join(x["name"] for x in conns if x["usable"]))
            return get_model_connection(client, c["id"])
    raise ValueError(f"No Chat model connection {name_or_id!r}. Usable: " + ", ".join(x["name"] for x in conns if x["usable"]))


def connection_details(detail: dict) -> dict:
    """metadata.connectionDetails for a skill, built from the connection's own model parameters (never hard-coded):
    integer/decimal parameters become NUMBER settings, everything else STRING; data_filter is a LIST."""
    settings = {}
    for p in detail.get("modelParameters", []):
        value = p.get("value")
        if p.get("dataType") in ("integer", "decimal"):
            entry = {"type": "NUMBER", "string": ""}
            if value not in (None, ""):
                entry["number"] = str(value)
        else:
            entry = {"type": "STRING", "string": "" if value is None else str(value)}
        settings[p["name"]] = {**entry, "list": [], "dictionary": [], "properties": [], "variableMapFilter": [], "variableMapNames": []}
    # The editor adds data_filter (a LIST) to every skill whatever the connection lists; without it the skill will not open.
    settings.setdefault("data_filter", {"type": "LIST", "list": [], "dictionary": [], "properties": [],
                                        "variableMapFilter": [], "variableMapNames": []})
    out = {"name": detail["name"], "model": detail["model"]["name"], "vendor": detail["vendor"]["name"], "customSettings": settings}
    if detail.get("multiModalConfig"):
        out["multiModalConfig"] = detail["multiModalConfig"]
    return out


def lint_skill_shape(skill: dict) -> list:
    """What a skill saved through the API lacks compared with one the editor creates. Such a skill runs fine but will not
    open in the editor ("corrupt"). Empty list = same shape as the editor's."""
    problems = []
    if "data_filter" not in skill.get("metadata", {}).get("connectionDetails", {}).get("customSettings", {}):
        problems.append("metadata.connectionDetails.customSettings has no data_filter (the editor adds it to every skill)")
    versions = [p.get("version") for p in skill.get("packages", []) if p.get("name") == "GenAIPrompt"]
    if versions and versions[0] != GENAI_PROMPT_VERSION:
        problems.append(f"GenAIPrompt package is {versions[0]}, the editor stamps {GENAI_PROMPT_VERSION}")
    return problems


def repair_skill_shape(skill: dict) -> tuple:
    """(repaired copy, [what changed]) -- adds what lint_skill_shape finds missing; nothing else is touched."""
    fixed, changes = copy.deepcopy(skill), []
    settings = fixed["metadata"]["connectionDetails"]["customSettings"]
    if "data_filter" not in settings:
        settings["data_filter"] = {"type": "LIST", "list": [], "dictionary": [], "properties": [], "variableMapFilter": [], "variableMapNames": []}
        changes.append("added data_filter")
    for p in fixed.get("packages", []):
        if p.get("name") == "GenAIPrompt" and p.get("version") != GENAI_PROMPT_VERSION:
            changes.append(f"GenAIPrompt {p['version']} -> {GENAI_PROMPT_VERSION}")
            p["version"] = GENAI_PROMPT_VERSION
    return fixed, changes


def _catalog_genai_version() -> str:
    """The GenAIPrompt version in this machine's package catalog (the tenant's current one), else the built-in default."""
    try:
        from scripts.config import AA_HOME
        data = json.loads((Path(AA_HOME) / "catalog" / "GenAIPrompt.json").read_text())
        return str(data.get("packageVersion") or GENAI_PROMPT_VERSION)
    except (OSError, ValueError, KeyError):
        return GENAI_PROMPT_VERSION


def save_ai_skill(client, file_id: str, name: str, content: dict) -> None:
    """Save a skill's whole content the way the editor does (PUT /gai/prompttools/v1/prompt-templates/{id}); a plain content PUT
    is not enough for a skill. The file must be editable (not a CLONED copy)."""
    from scripts.aa_client import requests
    path = client.get_file_info(file_id)["path"]
    H = client._headers()
    body = {"fileId": file_id, "name": name, "path": path,
            "uri": "repository:///" + path.replace("\\", "/").replace(" ", "%20") + f"?fileId={file_id}&workspace=PRIVATE&version=0&label=",
            "promptTemplate": content}
    resp = requests.put(f"{client.base_url}/gai/prompttools/v1/prompt-templates/{file_id}", headers={**H, "Content-Type": "application/json"},
                        data=json.dumps(body), timeout=60)
    if resp.status_code >= 400:
        raise RuntimeError(f"saving the AI skill failed: HTTP {resp.status_code} {resp.text[:600]}")


def repair_ai_skill(client, file_id: str) -> list:
    """Bring a skill saved by an older plugin version to the editor's shape (see lint_skill_shape); returns what changed."""
    content = client.get_bot_content(file_id)
    fixed, changes = repair_skill_shape(content)
    if changes:
        save_ai_skill(client, file_id, content["metadata"]["name"], fixed)
    return changes


def create_ai_skill(client, name: str, description: str, folder_id: str, prompt: str, system_prompt: str, variables: list,
                    connection: dict) -> str:
    """Create a new AI Skill the way the Control Room editor does (create file -> empty content -> dependencies -> prompt-template
    PUT) and return its file id. `connection` comes from pick_model_connection(). Sample values are required by the editor, so
    every variable needs a non-empty default."""
    from scripts.aa_client import requests
    for v in variables:
        if not v.get("default"):
            raise ValueError(f"skill variable {v['name']} needs a non-empty sample/default value")
    content = new_ai_skill(name, description, prompt, system_prompt, variables, connection, package_version=_catalog_genai_version())
    file_id = client.create_bot(name, description, folder_id, target="ai_skill")
    H = client._headers()
    requests.put(f"{client.base_url}/v2/repository/files/{file_id}/content", headers={**H, "Content-Type": "application/vnd.aa.prompt"},
                 params={"hasErrors": "false"}, data=json.dumps({"nodes": []}), timeout=30).raise_for_status()
    requests.put(f"{client.base_url}/v2/repository/files/{file_id}/dependencies", headers={**H, "Content-Type": "application/json"},
                 data=json.dumps({"childFileIds": []}), timeout=30).raise_for_status()
    save_ai_skill(client, file_id, name, content)
    return file_id


def new_ai_agent(goal: str, role: str, goal_statement: str, process_prompt: str, inputs: list, connection: dict, tools: list,
                 outputs: list | None = None) -> dict:
    """Complete content for a NEW AI Agent, from a template of a real Control Room agent (human-in-the-loop, End and Root system
    tools included) with the user tools, prompts, inputs and model connection replaced.

    goal: what the agent is for (USER_GOAL, shown in the editor).  role: one-sentence persona.  goal_statement: what it must
    accomplish.  process_prompt: the long "# Assumptions / # Process / # Guidelines" prompt -- name every tool as [ToolName].
    inputs: [{"name","description"}] the agent receives (STRING).  outputs: [{"name","description"}] it hands back (STRING) -- a Process step reads
    them as `$&Step{output}{name}$`; say in the prompt which output to fill in before ending.  connection: detail from pick_model_connection() (an agent
    connection -- e.g. one named for agents; the user must be allowed to use it).  tools: nodes from make_agent_tool_node().
    Create the file with client.create_bot(name, description, folder_id, target="ai_agent") then save_bot_content(..., target="ai_agent")."""
    import json as _json
    from pathlib import Path as _Path
    if not isinstance(connection, dict) or not connection.get("id"):
        raise ValueError("connection must be a model connection detail from pick_model_connection(); do not guess one")
    if not tools:
        raise ValueError("an agent needs at least one tool")
    for i in list(inputs) + list(outputs or []):
        if len(i.get("description", "")) < MIN_DESCRIPTION_CHARS:
            raise ValueError(f"agent variable {i['name']} needs a description")
    agent = _json.loads((_Path(__file__).parent / "data" / "agent_template.json").read_text())
    agent["properties"][0]["value"]["string"] = goal
    for p, text in zip(agent["prompts"], (role, goal_statement)):
        p["attributes"][0]["value"]["string"] = text
    agent["variables"] = [{"name": i["name"], "description": i["description"], "input": True, "inputRequired": True,
                           "output": False, "type": "STRING", "defaultValue": {}} for i in inputs] + [
        {"name": o["name"], "description": o["description"], "input": False, "inputRequired": False, "output": True,
         "type": "STRING", "defaultValue": {}} for o in outputs or []]
    agent["modelConnection"] = {"name": connection["name"], "vendor": connection["vendor"]["name"],
                                "modelName": connection["model"]["name"], "description": connection.get("description", ""),
                                "status": connection.get("status", "AVAILABLE")}
    for node in tools:
        upsert_agent_tool(agent, node)
    set_agent_prompt_text(agent, process_prompt)
    return agent


def make_skill_call_node(skill_variables: list, skill_repository_path: str, input_mapping: dict,
                         return_variable: str, error_variable: str = "", success_variable: str = "") -> dict:
    """GenAIPrompt.GenAIPromptCommand node that runs an AI Skill from an API Task.

    skill_variables: the skill's `variables` array (the {"variable": {...}} wrapped list); this node embeds a
        FLATTENED snapshot of it (the inner dicts). Re-fetch if the skill's variables changed.
    input_mapping: {skill_variable: caller_variable} -- becomes `$caller_variable$` expressions.
    return_variable: caller STRING variable that receives the model's reply (`returns.topChoice`).
    error_variable / success_variable: caller variables (STRING / BOOLEAN) for the package's `error` and `success`
        returns. ALWAYS map them while building: a failed skill call otherwise looks like an empty answer.
    Only the skill's INPUT variables are embedded/mapped (its result_* outputs are not node inputs; mapping them
    fails deployment with a generic 'preprocessing' error). The skill is named in two places -- inputData FilePath and
    automation.file -- and the engine runs automation.file; both are set here from skill_repository_path.
    The node's return keys are topChoice, topChoiceCitations, error, success (nothing else compiles).
    The caller bot's `packages` must include {"name": "GenAIPrompt", "version": <current>} -- collect_packages_used
    does not pick it up from this node, add it explicitly."""
    flat = [copy.deepcopy(v["variable"]) for v in skill_variables if v["variable"].get("input", True)]
    return {
        "uid": str(uuid.uuid4()), "commandName": "GenAIPromptCommand", "packageName": "GenAIPrompt", "disabled": False,
        "attributes": [{"name": "promptData", "value": {"type": "AUTOMATION", "automation": {
            "variables": flat,
            "inputVariables": [{"key": k, "value": {"type": "STRING", "expression": f"${v}$"}} for k, v in input_mapping.items()],
            "outputAnnotations": [], "inputOptions": [],
            "inputData": [{"key": "FilePath", "value": {
                "type": "STRING", "string": skill_repository_path, "list": [], "dictionary": [],
                "properties": [], "variableMapFilter": [], "variableMapNames": []}}],
            "previewData": [], "file": {"type": "FILE", "string": repository_file_url(skill_repository_path)}}}}],
        "returns": {"topChoice": {"type": "VARIABLE", "variableName": return_variable},
                    **({"error": {"type": "VARIABLE", "variableName": error_variable}} if error_variable else {}),
                    **({"success": {"type": "VARIABLE", "variableName": success_variable}} if success_variable else {})},
    }


# ---------------------------------------------------------------- model connections
