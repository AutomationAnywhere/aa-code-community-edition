"""scripts/preflight.py: every check a bot must pass before it is pushed, their levels, waivers, and the hook in save."""

from __future__ import annotations
import copy
import json
from unittest.mock import MagicMock, patch

import pytest

from scripts import preflight as P
from scripts.aa_client import AAClient
from scripts.aa_node_helpers import bool_assign, comment, new_variable, num_assign, step, str_assign, string_eq, try_catch
from scripts.bot_builder import collect_packages_used, compile_steps, make_node
from tests.sample_catalog import catalog as sample_catalog

CAT = sample_catalog()
GOOD_DESCRIPTION = ("Rates a supplier's country as HIGH or LOW risk and looks the supplier up. Needs the country and name; "
                    "returns the tier. Use when a new supplier is requested.")
PROPERTIES = {"botCodeVersion": "7", "improvedNumberSupport": True, "timeout": "0s", "automationPriority": "PRIORITY_MEDIUM",
              "runInChildWindow": False, "runInChildWindowMode": "DESKTOP"}


def C(steps, target="api_task"):
    return compile_steps(target, CAT, steps)


def rest_get():
    return C([{"package": "Rest", "command_key": "rest#restget", "return_to": "dResponse", "fields": {
        "uriOption": "text", "uri": "https://example.com/suppliers", "authenticationMode": "NoAuthentication", "timeOut": 30000}}])


def variables():
    v = [
        new_variable("STRING", "sCountry", "Country the supplier is registered in (e.g. Canada), from the request form.", input_=True),
        new_variable("BOOLEAN", "bSuccess", "True if every step completed; false means sErrorMessage says what failed.", output=True),
        new_variable("STRING", "sErrorMessage", "What failed when bSuccess is false; an empty string when it worked.", output=True),
        new_variable("STRING", "sTier", "HIGH when the country is on the high-risk list, otherwise LOW (e.g. LOW).", output=True),
        new_variable("DICTIONARY", "dResponse", "Internal: the REST response."),
        new_variable("NUMBER", "nCount", "Internal: a counter."),
    ]
    v[4]["subtype"] = "STRING"
    return v


def bot(nodes, variables_=None, packages=None):
    return {"triggers": [], "nodes": nodes, "variables": variables() if variables_ is None else variables_,
            "packages": collect_packages_used(nodes, CAT) if packages is None else packages, "properties": PROPERTIES, "workItemTemplateName": None}


def good_nodes():
    """The shape every worker has: outputs first, the work in a Try, the failure returned as data in the Catch."""
    return [
        step("Initialize outputs", [bool_assign("bSuccess", True), str_assign("sErrorMessage", ""), str_assign("sTier", "LOW")]),
        try_catch([step("Rate the country", [string_eq("sCountry", "Freedonia", [str_assign("sTier", "HIGH")], [comment("Others stay LOW.")])]),
                   step("Look the supplier up", rest_get())],
                  [step("Report the failure", [bool_assign("bSuccess", False), str_assign("sErrorMessage", "The supplier lookup failed for $sCountry$.")])]),
    ]


def run(nodes=None, **kwargs):
    content = kwargs.pop("content", None) or bot(good_nodes() if nodes is None else nodes)
    kwargs.setdefault("target", "api_task")
    kwargs.setdefault("description", GOOD_DESCRIPTION)
    kwargs.setdefault("strict", True)
    return P.preflight(content, CAT, **kwargs)


def found(report, check):
    return [f for f in report.findings if f.check == check]


# ---------------------------------------------------------------- the registry

def test_every_check_has_a_level_and_a_one_line_summary():
    registered = P.checks()
    assert set(registered) >= {"editor", "types", "packages", "target", "uids", "error_handling", "failure_path", "interface", "description",
                               "sessions", "collections", "naming", "step_titles", "script", "number_format", "log_size", "dollar_text"}
    for name, info in registered.items():
        assert info["level"] in P.LEVELS and len(info["summary"]) > 15, name


def test_a_capability_can_register_its_own_check_and_it_runs():
    @P.check("test_only_marker", "advice")
    def marker(ctx):
        """Test check: says how many nodes it saw at the top level."""
        return [f"saw {len(ctx.nodes)} top-level nodes"]
    try:
        assert found(run(), "test_only_marker")[0].message == "saw 2 top-level nodes"
        with pytest.raises(ValueError):
            P.check("test_only_marker", "advice")(lambda ctx: [])                # a name can be taken once
    finally:
        P._CHECKS.pop("test_only_marker")
    with pytest.raises(ValueError):
        P.check("x", "fatal")


# ---------------------------------------------------------------- a good bot

def test_a_well_built_worker_is_clean_in_strict_mode():
    report = run()
    assert report.findings == [] and report.ok and report.text() == "preflight: clean"


# ---------------------------------------------------------------- errors: always block

def test_editor_error_blocks_even_when_not_strict():
    nodes = good_nodes()
    nodes[0]["children"].append(str_assign("sTier", "hello $sNope$"))            # a variable that does not exist
    report = run(nodes, strict=False)
    assert found(report, "editor") and not report.ok and found(report, "editor")[0].level == "error"


def test_type_mismatch_is_an_error_and_is_seen_inside_a_catch():
    nodes = good_nodes()
    nodes[1]["branches"][0]["children"].append(str_assign("sErrorMessage", "count $nCount$"))     # a NUMBER in text, in the Catch
    report = run(nodes, strict=False)
    assert len(found(report, "types")) == 1 and not report.ok


def test_missing_package_in_the_manifest_is_an_error():
    content = bot(good_nodes())
    content["packages"] = [p for p in content["packages"] if p["name"] != "Step"]
    report = run(content=content, strict=False)
    assert "Step" in found(report, "packages")[0].message and not report.ok


def test_an_action_that_cannot_run_in_the_target_is_an_error():
    excel = make_node("readExcelRow", "Excel_MS", [{"name": "session", "value": {"type": "SESSION", "sessionName": {"type": "STRING", "string": "S"}}}],
                      return_to="lRow")
    nodes = good_nodes()
    nodes[1]["children"].append(excel)
    v = variables() + [dict(new_variable("LIST", "lRow", "Internal: one row."), subtype="STRING")]
    report = run(content=bot(nodes, v), strict=False)
    assert "does not run in api_task" in found(report, "target")[0].message
    assert found(run(content=bot(nodes, v), strict=False, target="taskbot_windows"), "target") == []


def test_the_same_node_placed_twice_is_an_error():
    twice = str_assign("sTier", "LOW")
    nodes = good_nodes()
    nodes[0]["children"] += [twice, twice]
    assert "share a uid" in found(run(nodes, strict=False), "uids")[0].message


def test_errors_cannot_be_waived():
    with pytest.raises(ValueError, match="cannot be waived"):
        run(waive={"types": "we accept the mismatch here"})


# ---------------------------------------------------------------- practice: block a new build, unless waived with a reason

def test_a_call_outside_any_try_is_flagged():
    nodes = [good_nodes()[0], step("Look the supplier up", rest_get())]
    report = run(nodes)
    assert "Rest: restGet" in found(report, "error_handling")[0].message and not report.ok
    assert run(nodes, strict=False).ok                                            # an existing bot can still be saved


def test_work_inside_the_try_or_its_catch_is_not_flagged():
    nodes = good_nodes()
    nodes[1]["branches"][0]["children"] += rest_get()                             # cleanup in the Catch is handled code too
    assert found(run(nodes), "error_handling") == []


def test_assignments_and_structure_outside_a_try_are_not_flagged():
    nodes = [step("Only assignments", [bool_assign("bSuccess", True), str_assign("sErrorMessage", ""), num_assign("nCount", 3),
                                       string_eq("sCountry", "", [bool_assign("bSuccess", False)], [comment("ok")])])]
    assert found(run(nodes), "error_handling") == []


def test_bsuccess_never_set_to_false_is_flagged():
    nodes = good_nodes()
    nodes[1]["branches"][0]["children"] = [step("Report the failure", [str_assign("sErrorMessage", "It failed.")])]
    assert found(run(nodes), "failure_path")
    assert found(run(), "failure_path") == []


def test_bsuccess_filled_from_a_sub_task_counts_as_a_failure_path():
    sub = make_node("runApiTask", "ApiTask", [])
    sub["returnTo"] = {"type": "DICTIONARY", "dictionary": [{"key": "bSuccess", "value": {"type": "VARIABLE", "variableName": "bSuccess"}}]}
    nodes = [step("Initialize outputs", [bool_assign("bSuccess", True)]), try_catch([sub], [comment("x")])]
    assert found(run(content=bot(nodes, packages=[])), "failure_path") == []


def test_a_package_this_control_room_does_not_have_is_an_error_not_a_crash():
    nodes = good_nodes()
    nodes[1]["children"].append(make_node("sendMessage", "Slack", []))
    report = run(content=bot(nodes, packages=[]), strict=False)
    assert "Slack, which is not in this Control Room's catalog" in found(report, "packages")[0].message and not report.ok


def test_interface_rules_are_practice_checks():
    v = variables()
    v[0]["description"] = "country"
    report = run(content=bot(good_nodes(), v))
    assert "sCountry has no meaningful description" in found(report, "interface")[0].message
    no_status = [x for x in variables() if x["name"] not in ("bSuccess", "sErrorMessage")]
    nodes = [step("Set the tier", [str_assign("sTier", "LOW")])]
    assert "bSuccess and sErrorMessage" in found(run(content=bot(nodes, no_status)), "interface")[0].message


def test_a_thin_description_is_flagged_and_none_is_not_checked():
    assert found(run(description="does stuff"), "description")
    assert found(run(description=None), "description") == []


def test_unclosed_session_naming_step_title_and_collections():
    nodes = good_nodes()
    nodes[1]["children"].append(step("", C([{"package": "Json", "command_key": "json#startsession", "return_to": {"type": "SESSION", "sessionName": "A"},
                                              "fields": {"inputType": "text", "data": "{}"}}])))
    v = variables() + [new_variable("STRING", "Answer", "Internal."), new_variable("LIST", "lRows", "Internal.")]
    report = run(content=bot(nodes, v))
    assert found(report, "sessions") and found(report, "step_titles")
    assert "Answer" in found(report, "naming")[0].message and "lRows" in found(report, "collections")[0].message


def test_python_is_flagged_until_waived_with_a_real_reason():
    nodes = good_nodes()
    nodes[1]["children"].append(step("Compute the score", C([{"package": "Python", "command_key": "python#runscript", "return_to": "sTier",
                                                             "fields": {"script": "print(1)"}}])))
    report = run(nodes)
    message = found(report, "script")[0].message
    assert "Python (1 action)" in message and "catalog.py search" in message and not report.ok
    with pytest.raises(ValueError, match="needs a reason"):
        run(nodes, waive={"script": "ok"})
    waived = run(nodes, waive={"script": "The scoring model ships only as a Python module from the risk team."})
    assert waived.ok and waived.waived == {"script": "The scoring model ships only as a Python module from the risk team."}
    assert "waived: The scoring model" in waived.text()


def test_a_waiver_for_something_that_was_not_found_is_not_reported():
    assert run(waive={"script": "No script is used, this waiver is left over."}).waived == {}


def test_an_unknown_waiver_name_is_refused():
    with pytest.raises(ValueError, match="no preflight check named"):
        run(waive={"scripts": "a typo in the check name"})


def test_blocked_text_names_the_waivers_to_give():
    text = run([good_nodes()[0], step("Look the supplier up", rest_get())]).text()
    assert text.startswith("preflight: BLOCKED") and 'waive={"error_handling": "<why>", "failure_path": "<why>"}' in text


def _json_session(command, **fields):
    return C([{"package": "Json", "command_key": f"json#{command}", **({"return_to": {"type": "SESSION", "sessionName": "A"}} if command == "startsession" else {}),
               "fields": fields}])


def test_a_session_closed_in_the_finally_is_closed_on_every_path():
    work = _json_session("startsession", inputType="text", data="{}")
    close = try_catch(_json_session("endsession", session="A"), [comment("Nothing was open.")])
    nodes = [good_nodes()[0], try_catch([step("Read the answer", work)],
                                        [step("Report the failure", [bool_assign("bSuccess", False), str_assign("sErrorMessage", "Reading the answer failed.")])],
                                        [step("Clean up", [close])])]
    report = run(nodes)
    assert found(report, "sessions") == [] and found(report, "error_handling") == [] and report.ok


def test_a_session_closed_only_in_the_try_body_is_still_flagged():
    work = _json_session("startsession", inputType="text", data="{}") + _json_session("endsession", session="A")
    nodes = [good_nodes()[0], try_catch([step("Read the answer", work)],
                                        [step("Report the failure", [bool_assign("bSuccess", False), str_assign("sErrorMessage", "Reading the answer failed.")])])]
    assert "closed only inside the same Try" in found(run(nodes), "sessions")[0].message


def test_work_in_a_finally_counts_as_handled_and_the_message_names_finally():
    nodes = good_nodes()
    nodes[1] = try_catch(nodes[1]["children"], nodes[1]["branches"][0]["children"], rest_get())
    assert found(run(nodes), "error_handling") == []
    exposed = run([good_nodes()[0], step("Look the supplier up", rest_get())])
    assert "in a Finally" in found(exposed, "error_handling")[0].message


# ---------------------------------------------------------------- advice: never blocks

def test_advice_never_blocks():
    nodes = good_nodes()
    nodes[0]["children"].append({"uid": "u-dollar", "commandName": "assign", "packageName": "String", "disabled": False,
                                 "attributes": [{"name": "sourceString", "value": {"type": "STRING", "string": "Price: $100"}}],
                                 "returnTo": {"type": "VARIABLE", "variableName": "sTier"}})
    nodes[0]["children"].append(str_assign("sErrorMessage", "$nCount.Number:toString$"))
    report = run(nodes)
    assert "written $$" in found(report, "dollar_text")[0].message and found(report, "number_format")
    assert report.ok and report.advice and report.blocking == []


def test_text_built_by_the_helpers_never_trips_the_dollar_advice():
    nodes = good_nodes()
    nodes[0]["children"].append(str_assign("sErrorMessage", "Price: $100"))
    assert found(run(nodes), "dollar_text") == []


def test_script_source_is_not_checked_for_dollar_text():
    nodes = good_nodes()
    nodes[1]["children"].append(step("Run", C([{"package": "Python", "command_key": "python#runscript", "return_to": "sTier",
                                               "fields": {"script": 'import re; re.match(r"^a$", "a")'}}])))
    assert found(run(nodes, waive={"script": "A regular expression check the String package cannot do."}), "dollar_text") == []


# ---------------------------------------------------------------- the report

def test_only_limits_the_levels_that_run_and_no_catalog_still_works():
    nodes = [good_nodes()[0], step("Look the supplier up", rest_get())]
    assert P.preflight(bot(nodes), CAT, only=("error",)).findings == []
    no_catalog = P.preflight(bot(nodes), None, strict=True)
    assert found(no_catalog, "error_handling") and found(no_catalog, "editor") == []


def test_require_raises_with_the_whole_report():
    with pytest.raises(P.PreflightError) as e:
        P.require(bot([good_nodes()[0], step("Look the supplier up", rest_get())]), CAT, strict=True, target="api_task")
    assert "error_handling" in str(e.value) and e.value.report.blocking
    assert P.require(bot(good_nodes()), CAT, strict=True, target="api_task", description=GOOD_DESCRIPTION).ok


def test_report_as_dict_round_trips_through_json():
    data = json.loads(json.dumps(run([good_nodes()[0], step("Look the supplier up", rest_get())]).as_dict()))
    assert data["ok"] is False and data["strict"] is True and data["findings"][0]["check"] == "error_handling"


def test_cli_lists_checks_and_exits_1_when_blocked(tmp_path, capsys):
    assert P.main(["--list"]) == 0
    assert "error_handling" in capsys.readouterr().out
    path = tmp_path / "bot.json"
    path.write_text(json.dumps(bot([good_nodes()[0], step("Look the supplier up", rest_get())])), encoding="utf-8")
    with patch("scripts.build_catalog.load_catalog", return_value=CAT):
        assert P.main([str(path), "--strict", "--target", "api_task"]) == 1
        assert "BLOCKED" in capsys.readouterr().out
        assert P.main([str(path), "--target", "api_task"]) == 0
        assert P.main([str(path), "--strict", "--target", "api_task", "--json",
                       "--waive", "error_handling=The lookup is read-only and its caller already has a Try.",
                       "--waive", "failure_path=This probe only reads; its caller decides what a failure is."]) == 0


# ---------------------------------------------------------------- the hook in AAClient.save_bot_content

@pytest.fixture()
def client(tmp_path):
    c = AAClient("https://cr.example.com", "me", "key", token_cache_path=str(tmp_path / "token.json"))
    c._token = "t"
    c._headers = lambda: {"X-Authorization": "t"}
    return c


def _put_ok():
    resp = MagicMock(status_code=200, text="{}")
    resp.json.return_value = {"hasErrors": False}
    return resp


def test_save_refuses_a_bot_with_an_error_and_sends_nothing(client):
    nodes = good_nodes()
    nodes[0]["children"].append(str_assign("sTier", "hello $sNope$"))
    with patch("scripts.build_catalog.load_catalog", return_value=CAT), patch("scripts.aa_client.requests.put") as put:
        with pytest.raises(P.PreflightError) as e:
            client.save_bot_content("1", bot(nodes), "api_task")
    assert put.call_count == 0 and "editor" in str(e.value)


def test_save_lets_practice_findings_through(client):
    nodes = [good_nodes()[0], step("Look the supplier up", rest_get())]             # no Try: a practice finding, not an error
    with patch("scripts.build_catalog.load_catalog", return_value=CAT), patch("scripts.aa_client.requests.put", return_value=_put_ok()) as put:
        client.save_bot_content("1", bot(nodes), "api_task")
    assert put.call_count == 1


def test_save_with_preflight_off_sends_the_bot_as_it_is(client):
    nodes = good_nodes()
    nodes[0]["children"].append(str_assign("sTier", "hello $sNope$"))
    with patch("scripts.build_catalog.load_catalog", return_value=CAT), patch("scripts.aa_client.requests.put", return_value=_put_ok()) as put:
        client.save_bot_content("1", bot(nodes), "api_task", preflight="off")
    assert put.call_count == 1


def test_save_does_not_check_what_is_not_a_bot(client):
    with patch("scripts.build_catalog.load_catalog", side_effect=AssertionError("must not load the catalog")), \
            patch("scripts.aa_client.requests.put", return_value=_put_ok()) as put:
        client.save_bot_content("1", {"form": {}}, "form")
        client.save_bot_content("2", {"nodes": [{"x": 1}]}, "process")
        client.save_bot_content("3", {"prompt": "x"}, "ai_skill")
    assert put.call_count == 3


def test_save_without_a_catalog_does_not_block(client):
    nodes = good_nodes()
    nodes[0]["children"].append(str_assign("sTier", "hello $sNope$"))
    with patch("scripts.build_catalog.load_catalog", return_value={}), patch("scripts.aa_client.requests.put", return_value=_put_ok()) as put:
        client.save_bot_content("1", bot(nodes), "api_task")
    assert put.call_count == 1


def test_preflight_does_not_change_the_bot_it_checks():
    content = bot(good_nodes())
    before = copy.deepcopy(content)
    run(content=content)
    assert content == before
