from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.aa_assets import (
    agent_prompt_mentions, agent_tool_names, check_prompt_tokens, lint_bot_description,
    lint_interface, make_agent_tool_node, remove_agent_tool, set_skill_prompt, set_skill_variable,
    upsert_agent_tool, _automation,
)

FIX = Path(__file__).parent / "fixtures" / "ai_assets"
AGENT = json.loads((FIX / "ExampleAgent.aiagent.json").read_text())
SKILL = json.loads((FIX / "DraftEmail.aiskill.json").read_text())


def _tool(name):
    return next(t for t in AGENT["tools"] if _automation(t) and _automation(t)["file"]["string"].endswith("/" + name))


def test_tool_node_rebuilds_a_real_agent_tool():
    real = _tool("TopDealsAnalyzer")
    au = real["node"]["attributes"][0]["value"]["automation"]
    vars_ = [dict(v) for v in au["variables"]]
    built = make_agent_tool_node(vars_, "Automation Anywhere\\Bots\\ExampleApp\\Tools\\TopDealsAnalyzer",
                                 au["annotation"]["string"], "x")
    got = built["node"]["attributes"][0]["value"]["automation"]
    assert got["file"] == au["file"]
    assert got["inputVariables"] == au["inputVariables"]
    # the description is stored twice (variables[] and outputAnnotations/inputVariables); we keep them in sync
    # (the real TopDealsAnalyzer snapshot had drifted: its outputAnnotation was an older text)
    desc = {v["name"]: v["description"] for v in got["variables"]}
    assert all(o["value"]["string"] == desc[o["key"]] for o in got["outputAnnotations"])
    assert {o["key"] for o in got["outputAnnotations"]} == {o["key"] for o in au["outputAnnotations"]}
    assert [v["name"] for v in got["variables"]] == [v["name"] for v in au["variables"]]


def test_taskbot_tool_uses_bot_command_with_remote_mode():
    real = _tool("UIAgent-ListingScraper")
    au = real["node"]["attributes"][0]["value"]["automation"]
    built = make_agent_tool_node(au["variables"], "Automation Anywhere\\Bots\\ExampleApp\\Tools\\UIAgent-ListingScraper",
                                 au["annotation"]["string"], "t", is_taskbot=True)
    assert built["node"]["commandName"] == real["node"]["commandName"] == "Bot"
    assert [a["name"] for a in built["node"]["attributes"]] == [a["name"] for a in real["node"]["attributes"]]


def test_tool_node_refuses_undescribed_variables():
    with pytest.raises(ValueError, match="no meaningful description"):
        make_agent_tool_node([{"name": "sX", "type": "STRING", "input": True, "description": ""},
                              {"name": "bSuccess", "type": "BOOLEAN", "output": True, "description": "x" * 30},
                              {"name": "sErrorMessage", "type": "STRING", "output": True, "description": "y" * 30}],
                             "Automation Anywhere\\Bots\\A\\B", "d" * 50, "t")


def test_upsert_replaces_in_place_and_adds_after_last_user_tool():
    agent = json.loads(json.dumps(AGENT))
    names = agent_tool_names(agent)
    node = json.loads(json.dumps(_tool("VinDecoder")))
    node["node"]["uid"] = "new"
    assert upsert_agent_tool(agent, node) == "replaced"
    assert agent_tool_names(agent) == names
    assert remove_agent_tool(agent, "VinDecoder")
    assert upsert_agent_tool(agent, node) == "added"
    assert agent_tool_names(agent)[-1] == "VinDecoder"
    assert agent["tools"][-1]["toolType"] == "INIT_TOOL"  # system tools stay after user tools


def test_agent_prompt_mentions_each_tool():
    m = agent_prompt_mentions(AGENT)
    assert m["VinDecoder"] and m["TopDealsAnalyzer"]


def test_lint_interface():
    ok = [{"name": "sIn", "input": True, "description": "a long enough description text"},
          {"name": "bSuccess", "output": True, "description": "a long enough description text"},
          {"name": "sErrorMessage", "output": True, "description": "a long enough description text"}]
    assert lint_interface(ok) == []
    assert lint_interface([{"name": "sIn", "input": True, "description": ""}])
    assert lint_interface([{"name": "sOut", "output": True, "description": "a long enough description text"}])
    assert lint_bot_description("x" * 300)


def test_lint_interface_requires_status_outputs_even_with_no_outputs_at_all():
    described_input = [{"name": "sIn", "input": True, "description": "a long enough description text"}]
    issues = lint_interface(described_input)
    assert len(issues) == 1 and "bSuccess and sErrorMessage" in issues[0] and "no outputs" in issues[0]
    assert lint_interface(described_input, require_status_outputs=False) == []      # skills and agent tools opt out


def test_prompt_token_check():
    check_prompt_tokens("hello $sDealsJson$", ["sDealsJson"])
    with pytest.raises(ValueError):
        check_prompt_tokens("costs $5 and $sDealsJson$", ["sDealsJson"])
    with pytest.raises(ValueError):
        check_prompt_tokens("$sOther$", ["sDealsJson"])


def test_set_skill_prompt_updates_both_copies():
    skill = json.loads(json.dumps(SKILL))
    set_skill_prompt(skill, "new text $sDealsJson$")
    assert skill["query"]["children"][0]["attributes"][0]["value"]["string"] == "new text $sDealsJson$"
    prompt_msg = next(m for m in skill["messages"] if m["type"] == "PROMPT")
    assert prompt_msg["children"][0]["attributes"][0]["value"]["string"] == "new text $sDealsJson$"
    set_skill_variable(skill, "sDealsJson", description="deals", sample="[]")
    assert skill["variables"][0]["variable"]["description"] == "deals"


def _connection(roles=(("100003334", "my_role"),), status="AVAILABLE"):
    """A model connection detail shaped like GET /gai/prompttools/v1/modelconnection/{id} (parameters copied from a real one)."""
    params = [("arguments", "text", None), ("assistant", "json", None), ("max_tokens", "integer", "64000"), ("node_id", "text", None),
              ("prompt", "text", None), ("system_prompt", "text", None), ("temperature", "decimal", "1"), ("tool_choice", "text", "auto"),
              ("tools", "json", None)]
    return {"id": "67428084-20f7-4b46-8616-c3d29832d5b5", "name": "Example connection", "status": status,
            "vendor": {"name": "Automation Anywhere"}, "model": {"name": "claude-sonnet-4.5"},
            "selectedRoles": [{"id": int(i), "name": n} for i, n in roles],
            "modelParameters": [{"name": n, "dataType": t, "value": v} for n, t, v in params]}


def test_new_ai_skill_matches_real_skill_shape():
    from scripts.aa_assets import new_ai_skill, make_skill_call_node
    s = new_ai_skill("T", "A skill that does a thing well", "hi $sDealsJson$", "sys",
                     [{"name": "sDealsJson", "description": "the deals as a JSON array", "default": "[]"}], _connection())
    assert set(s) == set(SKILL)
    assert set(s["metadata"]["connectionDetails"]["customSettings"]) <= set(SKILL["metadata"]["connectionDetails"]["customSettings"])
    assert s["metadata"]["connectionDetails"]["model"] == SKILL["metadata"]["connectionDetails"]["model"]
    assert set(s["variables"][0]["variable"]) <= set(SKILL["variables"][0]["variable"])
    node = make_skill_call_node(s["variables"], "Automation Anywhere\\Bots\\X\\Skills\\T", {"sDealsJson": "sDealsJson"}, "sOut")
    assert node["packageName"] == "GenAIPrompt" and node["returns"]["topChoice"]["variableName"] == "sOut"
    with pytest.raises(ValueError):
        new_ai_skill("T", "A skill that does a thing well", "costs $5", "sys", [], _connection())


def _paths(node, prefix=""):
    """Every key path (with value types) in a JSON document; list items are merged so only the shape counts."""
    out = set()
    if isinstance(node, dict):
        for k, v in node.items():
            out.add((f"{prefix}/{k}", type(v).__name__))
            out |= _paths(v, f"{prefix}/{k}")
    elif isinstance(node, list):
        for v in node:
            out |= _paths(v, f"{prefix}[]")
    return out


def test_new_skill_has_exactly_the_shape_of_a_skill_the_editor_created():
    """tests/fixtures/ai_assets/skill_template_aiae_skills_ui.json is a skill made in the Control Room editor (opens fine there).
    Skills built without its data_filter setting or the current GenAIPrompt package saved cleanly, ran, and then would not
    open in the editor. Its sampleValue entries are only a placeholder the author typed in (optional), so they are not compared."""
    from scripts.aa_assets import new_ai_skill
    ui = json.loads((FIX / "skill_template_aiae_skills_ui.json").read_text())
    conn = _connection()
    conn["modelParameters"] = [{"name": n, "dataType": t, "value": v} for n, t, v in [
        ("arguments", "text", ""), ("assistant", "json", ""), ("max_tokens", "integer", 64000), ("node_id", "text", ""),
        ("prompt", "text", ""), ("response_completion_tokens", "text", ""), ("response_content", "text", ""),
        ("response_model", "text", ""), ("response_prompt_tokens", "text", ""), ("response_total_tokens", "text", ""),
        ("system_prompt", "text", ""), ("temperature", "decimal", 1), ("tool_choice", "text", "auto"), ("tools", "json", "")]]
    built = new_ai_skill("T", "A skill that does a thing well", "hi $sample_variable$", "sys",
                         [{"name": "sample_variable", "description": "the text to answer about", "default": "TEST"}], conn)
    def structural(skill):
        return {p for p in _paths(skill) if "sampleValue" not in p}
    assert structural(built) - structural(ui) == set(), "we emit something the editor's own skill does not have"
    assert structural(ui) - structural(built) == set(), "the editor's skill has something ours lacks"
    assert built["packages"] == ui["packages"]


def test_a_skill_missing_the_editors_fields_is_detected_and_repaired():
    from scripts.aa_assets import new_ai_skill, lint_skill_shape, repair_skill_shape
    skill = new_ai_skill("T", "A skill that does a thing well", "hi $sIn$", "sys",
                         [{"name": "sIn", "description": "the text to answer about", "default": "hello"}], _connection())
    assert lint_skill_shape(skill) == []
    old = json.loads(json.dumps(skill))                                   # what the plugin used to save
    del old["metadata"]["connectionDetails"]["customSettings"]["data_filter"]
    old["packages"] = [{"name": "GenAIPrompt", "version": "13.1.1"}]
    problems = lint_skill_shape(old)
    assert len(problems) == 2 and any("data_filter" in p for p in problems) and any("GenAIPrompt" in p for p in problems)
    fixed, changes = repair_skill_shape(old)
    assert lint_skill_shape(fixed) == [] and len(changes) == 2
    assert fixed["metadata"]["id"] == old["metadata"]["id"]               # nothing else is touched


def test_a_skill_without_sample_values_is_not_a_problem():
    """sampleValue is an optional placeholder for the editor's test pane, not something that makes a skill unopenable."""
    from scripts.aa_assets import new_ai_skill, lint_skill_shape
    skill = new_ai_skill("T", "A skill that does a thing well", "hi $sIn$", "sys",
                         [{"name": "sIn", "description": "the text to answer about"}], _connection())
    assert all("sampleValue" not in v for v in skill["variables"] if v["variable"]["input"])
    assert lint_skill_shape(skill) == []


def test_new_skill_has_builtin_outputs_and_call_node_maps_only_inputs():
    from scripts.aa_assets import new_ai_skill, make_skill_call_node
    tpl = json.loads((Path(__file__).parent / "fixtures" / "ai_assets" / "skill_template_ui_minimal.json").read_text())
    s = new_ai_skill("T", "A skill that does a thing well", "hi $sIn$", "sys",
                     [{"name": "sIn", "description": "the input text the skill should answer about", "default": ""}], _connection())
    outs = [v["variable"]["name"] for v in s["variables"] if v["variable"]["output"]]
    assert outs == [v["variable"]["name"] for v in tpl["variables"]] == [
        "result_response", "result_error", "result_success_status", "result_citations"]
    node = make_skill_call_node(s["variables"], "Automation Anywhere\\Bots\\X\\T", {"sIn": "sIn"}, "sOut",
                                error_variable="sErr", success_variable="bOk")
    snap = node["attributes"][0]["value"]["automation"]
    assert [v["name"] for v in snap["variables"]] == ["sIn"] and [i["key"] for i in snap["inputVariables"]] == ["sIn"]
    assert set(node["returns"]) == {"topChoice", "error", "success"}
    assert snap["inputData"][0]["value"]["string"] and snap["file"]["string"].startswith("repository:///")


def test_skill_is_bound_to_the_connection_by_id_and_its_own_parameters():
    from scripts.aa_assets import new_ai_skill, connection_details
    conn = _connection()
    s = new_ai_skill("T", "A skill that does a thing well", "hi", "sys", [], conn)
    assert s["metadata"]["id"] == conn["id"]                      # a random uuid here makes the skill corrupt
    cd = s["metadata"]["connectionDetails"]
    assert (cd["name"], cd["model"], cd["vendor"]) == ("Example connection", "claude-sonnet-4.5", "Automation Anywhere")
    assert set(cd["customSettings"]) == {p["name"] for p in conn["modelParameters"]} | {"data_filter"}   # the editor always adds data_filter
    assert cd["customSettings"]["max_tokens"]["number"] == "64000" and cd["customSettings"]["tool_choice"]["string"] == "auto"
    assert connection_details(conn) == cd


def test_new_skill_refuses_to_guess_a_connection():
    from scripts.aa_assets import new_ai_skill
    for bad in (None, {}, {"id": "x"}, "AIAE - Skills"):
        with pytest.raises(ValueError):
            new_ai_skill("T", "A skill that does a thing well", "hi", "sys", [], bad)


def test_connection_access_needs_a_matching_role_and_an_available_status():
    from scripts.aa_assets import connection_access
    assert connection_access(_connection(), {"100003334"})["usable"] is True       # user role ids are strings, selectedRoles ints
    no = connection_access(_connection(), {"1"})
    assert no["usable"] is False and "roles" in no["reason"]
    assert connection_access(_connection(status="UNAVAILABLE"), {"100003334"})["usable"] is False


def test_new_ai_agent_is_built_from_the_template_with_tool_prompt_inputs_and_connection():
    from scripts.aa_assets import new_ai_agent, make_agent_tool_node, agent_prompt_mentions, agent_tool_names
    bot_vars = [{"name": "sRequestText", "description": "One customer request in plain English, for example: my invoice is wrong. Comes from the agent.", "type": "STRING", "input": True, "output": False,
                 "defaultValue": {"type": "STRING", "string": ""}},
                {"name": "bSuccess", "description": "True if the request was triaged; false means sErrorMessage says why. Check before using other outputs.", "type": "BOOLEAN", "input": False, "output": True,
                 "defaultValue": {"type": "BOOLEAN", "boolean": "false"}}]
    tool = make_agent_tool_node(bot_vars, "Automation Anywhere\\Bots\\X\\TriageRequest", "Triages one request; call once per request.", "Triaging a request")
    conn = _connection()
    a = new_ai_agent("Triage messages.", "You are a coordinator.", "Triage each request.", "# Process\n1. Run [TriageRequest].",
                     [{"name": "customer_message", "description": "the customer's message in plain English"}], conn, [tool])
    assert set(a) == set(AGENT)
    assert agent_tool_names(a) == ["TriageRequest"] and agent_prompt_mentions(a) == {"TriageRequest": True}
    assert [t["toolType"] for t in a["tools"]] == ["USER_TOOL", "HITL_TOOL", "SYSTEM_TOOL", "SYSTEM_TOOL", "INACTIVE_TOOL", "INIT_TOOL"]
    assert a["modelConnection"]["name"] == "Example connection" and a["modelConnection"]["modelName"] == "claude-sonnet-4.5"
    assert [v["name"] for v in a["variables"]] == ["customer_message"] and a["properties"][0]["value"]["string"] == "Triage messages."
    assert a["prompts"][0]["attributes"][0]["value"]["string"] == "You are a coordinator."
    for bad_args in (dict(connection={}), dict(tools=[])):
        kw = dict(goal="g", role="r", goal_statement="s", process_prompt="p", inputs=[], connection=conn, tools=[tool]); kw.update(bad_args)
        with pytest.raises(ValueError):
            new_ai_agent(**kw)


def test_new_ai_agent_can_return_output_variables_to_a_process():
    from scripts.aa_assets import new_ai_agent, make_agent_tool_node
    bot_vars = [{"name": "sRequestText", "description": "One customer request in plain English, for example: my invoice is wrong. Comes from the agent.", "type": "STRING", "input": True, "output": False,
                 "defaultValue": {"type": "STRING", "string": ""}}]
    tool = make_agent_tool_node(bot_vars, "Automation Anywhere\\Bots\\X\\TriageRequest", "Triages one request; call once per request.", "Triaging a request")
    a = new_ai_agent("g", "r", "s", "# Process\n1. Run [TriageRequest].", [{"name": "customer_message", "description": "the customer's message in plain English"}],
                     _connection(), [tool], outputs=[{"name": "sAssessment", "description": "Two sentences for the reviewer: what you found and what you recommend."}])
    by_name = {v["name"]: v for v in a["variables"]}
    assert (by_name["customer_message"]["input"], by_name["customer_message"]["output"]) == (True, False)
    assert (by_name["sAssessment"]["input"], by_name["sAssessment"]["output"], by_name["sAssessment"]["inputRequired"]) == (False, True, False)
    assert by_name["sAssessment"]["description"].startswith("Two sentences")


def test_403_on_role_lookup_means_unknown_not_unusable_and_403_on_list_is_a_clear_permission_error(tmp_path):
    from unittest.mock import MagicMock, patch
    from scripts.aa_assets import current_user_role_ids, usable_model_connections, list_model_connections
    from scripts.aa_client import AAClient
    c = AAClient(base_url="https://example.cloud.automationanywhere.digital", username="u", api_key="k", token_cache_path=str(tmp_path / "t"))
    c.authenticate = lambda: "tok"
    c.current_user_id = lambda: "1"
    resp = lambda code, body=None: MagicMock(status_code=code, json=lambda: body or {}, raise_for_status=lambda: None)
    listing = {"modelConnections": [{"id": "i", "name": "N", "vendor": {"name": "V"}, "model": {"name": "m"}, "status": "AVAILABLE"}], "page": {"totalFilter": 1}}
    with patch("scripts.aa_client.requests.get", return_value=resp(403)), patch("scripts.aa_client.requests.post", return_value=resp(200, listing)):
        assert current_user_role_ids(c) is None
        out = usable_model_connections(c)
        assert out[0]["usable"] is None and "could not check" in out[0]["reason"]
    with patch("scripts.aa_client.requests.post", return_value=resp(403)):
        with pytest.raises(PermissionError, match="not 'no connections exist'"):
            list_model_connections(c)


def test_bot_description_with_angle_brackets_is_flagged():
    """Control Room answers 400 "must match pattern [^<>]*" when a new bot's description has < or >."""
    issues = lint_bot_description("Fetches rates and returns USD->EUR so a bot can convert amounts later on.")
    assert any("<" in i and ">" in i for i in issues)
