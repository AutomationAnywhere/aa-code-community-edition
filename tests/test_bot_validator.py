"""Offline stand-in for the Control Room editor's own validation of a saved bot (scripts/bot_validator.py).

The rules come from two places, both exercised here: the package definitions (required fields, number/regex/file-extension/variable-type
rules on each attribute) and the editor's own logic (what a saved value means, what counts as empty, expression syntax)."""
import glob
import json
import os

import pytest

from scripts.bot_validator import validate_bot

CATALOG = {"Demo": {"packageKey": "demo", "packageVersion": "1.0.0", "commands": {"demo#run": {
    "commandName": "run", "label": "Run it", "attributes": [
        {"name": "title", "type": "TEXT", "required": True, "attributes": [], "options": []},
        {"name": "count", "type": "NUMBER", "required": False, "attributes": [], "options": [],
         "rules": [{"name": "GREATER_THAN_EQUALS", "value": "1"}, {"name": "LESS_THAN", "value": "100"}, {"name": "NUMBER_INTEGER", "value": ""}]},
        {"name": "code", "type": "TEXT", "required": False, "attributes": [], "options": [], "rules": [{"name": "REGEX_MATCH", "value": "^[a-z]+$"}]},
        {"name": "src", "type": "FILE", "required": False, "attributes": [], "options": [], "rules": [{"name": "FILE_EXTENSION", "value": ".csv"}]},
        {"name": "target", "type": "VARIABLE", "required": False, "attributes": [], "options": [], "rules": [{"name": "VARIABLE_TYPE", "value": "STRING"}]},
        {"name": "mode", "type": "RADIO", "required": True, "attributes": [], "options": [
            {"value": "a", "label": "A", "attributes": [{"name": "extra", "type": "TEXT", "required": True, "attributes": [], "options": []}]},
            {"value": "b", "label": "B", "attributes": []}]},
        {"name": "key", "type": "CREDENTIAL", "required": True, "attributes": [], "options": []},
    ]}}}}

VARS = [{"name": "sName", "type": "STRING"}, {"name": "nCount", "type": "NUMBER"}]
OK = {"title": {"type": "STRING", "string": "hello"}, "mode": {"type": "STRING", "string": "b"},
      "key": {"type": "CREDENTIAL", "credential": {"lockerName": "L", "name": "C", "attributeName": "A"}}}


def _bot(values, variables=VARS, return_to=None, packages=None):
    attrs = [{"name": k, "value": v} for k, v in values.items()]
    node = {"uid": "u1", "commandName": "run", "packageName": "Demo", "disabled": False, "attributes": attrs}
    if return_to:
        node["returnTo"] = return_to
    step = {"uid": "s", "commandName": "step", "packageName": "Step", "disabled": False,
            "attributes": [{"name": "title", "value": {"type": "STRING", "string": "A step"}}], "children": [node]}
    return {"nodes": [step], "variables": variables, "packages": packages or []}


def _issues(values, **kw):
    return validate_bot(_bot(values, **kw), CATALOG)


def test_a_complete_node_is_clean():
    assert _issues(OK) == []


def test_missing_required_field_is_cannot_be_empty_and_names_the_line_and_step():
    values = dict(OK); del values["title"]
    out = _issues(values)
    assert len(out) == 1 and out[0].startswith("line 2 Demo: Run it") and "title" in out[0] and "Cannot be empty" in out[0]


def test_empty_string_counts_as_empty():
    assert "Cannot be empty" in _issues({**OK, "title": {"type": "STRING", "string": ""}})[0]


def test_only_the_chosen_options_fields_are_required():
    assert _issues({**OK, "mode": {"type": "STRING", "string": "a"}})[0].count("extra") == 1
    assert _issues({**OK, "mode": {"type": "STRING", "string": "a"}, "extra": {"type": "STRING", "string": "x"}}) == []


@pytest.mark.parametrize("number,expect", [("0", "greater"), ("100", "less"), ("2.5", "whole"), ("5", None)])
def test_number_rules_apply_to_literals(number, expect):
    out = _issues({**OK, "count": {"type": "NUMBER", "number": number}})
    assert (expect is None and out == []) or (len(out) == 1 and expect in out[0].lower())


def test_number_rules_do_not_judge_a_variable():
    assert _issues({**OK, "count": {"type": "NUMBER", "expression": "$nCount$"}}) == []


def test_regex_rule_on_a_literal_but_not_on_an_expression():
    assert "pattern" in _issues({**OK, "code": {"type": "STRING", "string": "ABC"}})[0]
    assert _issues({**OK, "code": {"type": "STRING", "string": "abc"}}) == []
    assert _issues({**OK, "code": {"type": "STRING", "expression": "$sName$"}}) == []


def test_file_extension_rule():
    assert ".csv" in _issues({**OK, "src": {"type": "FILE", "string": "file://C:/x/data.txt"}})[0]
    assert _issues({**OK, "src": {"type": "FILE", "string": "file://C:/x/DATA.CSV"}}) == []


def test_variable_attribute_must_exist_and_have_the_rules_type():
    assert "not found" in _issues({**OK, "target": {"type": "VARIABLE", "variableName": "sNope"}})[0].lower()
    assert "not allowed" in _issues({**OK, "target": {"type": "VARIABLE", "variableName": "nCount"}})[0].lower()
    assert _issues({**OK, "target": {"type": "VARIABLE", "variableName": "sName"}}) == []


def test_expression_syntax_and_unknown_variables():
    assert "Invalid expression" in _issues({**OK, "title": {"type": "STRING", "expression": "a $sName"}})[0]
    assert "Invalid expression" in _issues({**OK, "title": {"type": "STRING", "expression": "x $sMissing$"}})[0]
    assert _issues({**OK, "title": {"type": "STRING", "expression": "x $sName$ y $nCount.Number:toString$"}}) == []
    assert _issues({**OK, "title": {"type": "STRING", "expression": "$sName.String:length$ $sName[0]$"}}) == []


def test_credential_field_shapes_the_editor_flags():
    out = _issues({**OK, "key": {"type": "CREDENTIAL", "string": "https://x"}})
    assert len(out) == 1 and "key" in out[0] and "empty" in out[0].lower()


def test_a_session_name_that_is_not_text_is_flagged():
    """A SESSION field whose sessionName.string is itself a value dict is saved by compile but rejected by the server."""
    catalog = {"Demo": {"packageKey": "demo", "packageVersion": "1.0.0", "commands": {"demo#run": {
        "commandName": "run", "label": "Run it", "attributes": [
            {"name": "session", "type": "SESSION", "required": True, "attributes": [], "options": []}]}}}}
    good = {"type": "SESSION", "sessionName": {"type": "STRING", "string": "Quote"}}
    nested = {"type": "SESSION", "sessionName": {"type": "STRING", "string": {"type": "SESSION", "sessionName": {"type": "STRING", "string": "Quote"}}}}
    assert validate_bot(_bot({"session": good}), catalog) == []
    out = validate_bot(_bot({"session": nested}), catalog)
    assert len(out) == 1 and "session" in out[0].lower() and "name" in out[0].lower()


def test_return_to_must_name_a_declared_variable():
    assert "not found" in _issues(OK, return_to={"type": "VARIABLE", "variableName": "sNope"})[0].lower()
    assert _issues(OK, return_to={"type": "VARIABLE", "variableName": "sName"}) == []


def _typed_catalog(return_type, subtype=None):
    command = dict(CATALOG["Demo"]["commands"]["demo#run"], returnType=return_type, **({"returnSubtype": subtype} if subtype else {}))
    return {"Demo": dict(CATALOG["Demo"], commands={"demo#run": command})}


def _returns_into(variable_type, catalog, subtype=None):
    variable = {"name": "vOut", "type": variable_type, **({"subtype": subtype} if subtype else {})}
    return validate_bot(_bot(OK, variables=VARS + [variable], return_to={"type": "VARIABLE", "variableName": "vOut"}), catalog)


def test_a_return_value_must_go_to_a_variable_of_the_type_the_command_returns():
    """A String: Find returns a NUMBER; a BOOLEAN variable is the mismatch a fresh agent made and the editor did not catch until the run."""
    out = _returns_into("BOOLEAN", _typed_catalog("NUMBER"))
    assert len(out) == 1 and "NUMBER" in out[0] and "BOOLEAN" in out[0] and "vOut" in out[0] and "line 2" in out[0]
    assert _returns_into("NUMBER", _typed_catalog("NUMBER")) == []


def test_a_list_must_have_the_element_type_the_command_returns():
    assert "STRING" in _returns_into("LIST", _typed_catalog("LIST", "STRING"), subtype="NUMBER")[0]
    assert _returns_into("LIST", _typed_catalog("LIST", "STRING"), subtype="STRING") == []


def test_open_types_and_commands_that_fix_no_type_are_not_judged():
    assert _returns_into("STRING", _typed_catalog("ANY")) == []
    assert _returns_into("ANY", _typed_catalog("NUMBER")) == []
    assert _returns_into("BOOLEAN", CATALOG) == []


def _required_catalog(return_type):
    catalog = _typed_catalog(return_type)
    catalog["Demo"]["commands"]["demo#run"]["returnRequired"] = True
    return catalog


def test_a_required_output_must_be_assigned():
    """Excel FindNextEmptyCell returns a required STRING; a builder-made node without returnTo is refused by the editor."""
    out = validate_bot(_bot(OK), _required_catalog("STRING"))
    assert len(out) == 1 and "must be assigned" in out[0] and "STRING" in out[0] and "line 2" in out[0]
    assert validate_bot(_bot(OK, return_to={"type": "VARIABLE", "variableName": "sName"}), _required_catalog("STRING")) == []
    assert validate_bot(_bot(OK), _typed_catalog("STRING")) == []          # an optional output may be left unset


def test_a_required_output_of_type_any_is_not_judged():
    """Recorder Capture marks its output required with type ANY, and editor-saved bots leave it unset for actions that return nothing."""
    assert validate_bot(_bot(OK), _required_catalog("ANY")) == []


def test_the_catalog_keeps_a_required_output_flag():
    from scripts.build_catalog import _return_types
    assert _return_types({"returnType": "STRING", "returnRequired": True}) == {"returnType": "STRING", "returnRequired": True}
    assert _return_types({"returnType": "STRING", "returnRequired": False}) == {"returnType": "STRING"}


def test_unknown_commands_and_disabled_nodes_are_left_alone():
    bot = _bot(OK); bot["nodes"][0]["children"][0]["commandName"] = "mystery"
    assert validate_bot(bot, CATALOG) == []
    bot = _bot({}); bot["nodes"][0]["children"][0]["disabled"] = True
    assert validate_bot(bot, CATALOG) == []


def test_a_catalog_without_rules_still_checks_required_fields():
    thin = json.loads(json.dumps(CATALOG))
    for a in thin["Demo"]["commands"]["demo#run"]["attributes"]:
        a.pop("rules", None)
    assert validate_bot(_bot({**OK, "count": {"type": "NUMBER", "number": "0"}}), thin) == []
    assert validate_bot(_bot({k: v for k, v in OK.items() if k != "title"}), thin)


# ---- against what the editor itself accepted -------------------------------------------------------------------------------
_REAL = sorted(glob.glob(os.path.join(os.path.dirname(__file__), "fixtures", "real_bots", "*.json")))


@pytest.mark.parametrize("path", _REAL, ids=[os.path.basename(p) for p in _REAL])
def test_bots_a_person_built_in_the_editor_validate_clean(path):
    from scripts.build_catalog import load_catalog
    bot = json.load(open(path))
    if not isinstance(bot, dict) or "nodes" not in bot:
        pytest.skip("not a bot")
    catalog = load_catalog()
    if not all(p["name"] in catalog for p in bot.get("packages", [])):
        pytest.skip("needs a catalog with these packages (onboarding)")
    assert validate_bot(bot, catalog) == []


def test_cli_reports_and_sets_the_exit_code(tmp_path, monkeypatch, capsys):
    from scripts import bot_validator, build_catalog
    monkeypatch.setattr(build_catalog, "load_catalog", lambda *a, **k: CATALOG)
    f = tmp_path / "bot.json"
    f.write_text(json.dumps(_bot({k: v for k, v in OK.items() if k != "title"})))
    assert bot_validator.main([str(f)]) == 1 and "Cannot be empty" in capsys.readouterr().out
    f.write_text(json.dumps(_bot(OK)))
    assert bot_validator.main([str(f)]) == 0


def test_dollar_text_that_names_no_variable_gets_the_literal_hint():
    """An Excel formula with absolute references, saved as an expression, fails the deploy; the fix is to store it as a string."""
    out = _issues({**OK, "title": {"type": "STRING", "expression": "=SUM($C$2:$C$4)"}})
    assert out and all("Invalid expression" in o for o in out) and "Literal(" in out[0]
    assert _issues({**OK, "title": {"type": "STRING", "string": "=SUM($C$2:$C$4)"}}) == []
    typo = _issues({**OK, "title": {"type": "STRING", "expression": "$sName$ and $sNope$"}})
    assert typo and "Literal(" not in typo[0]                      # it names a real variable: a typo, not literal text


def test_a_variable_default_with_dollar_text_stored_as_an_expression_is_flagged():
    variables = VARS + [{"name": "sNote", "type": "STRING", "defaultValue": {"type": "STRING", "expression": "Pay $500 and $1,200.50"}}]
    out = validate_bot(_bot(OK, variables=variables), CATALOG)
    assert len(out) == 1 and "sNote" in out[0] and "defaultValue" in out[0]
    variables[-1]["defaultValue"] = {"type": "STRING", "string": "Pay $500 and $1,200.50"}
    assert validate_bot(_bot(OK, variables=variables), CATALOG) == []
