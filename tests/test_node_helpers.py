"""aa_node_helpers: the assign helpers save text and numbers under the key Control Room expects."""
import pytest

from scripts.aa_node_helpers import Literal, PlainValue, if_bool_eq, new_variable, num_assign, str_assign, try_catch
from scripts.bot_builder import (escape_dollars, find_credential_field_issues, find_type_mismatches, has_variable_token, make_attribute,
                                  make_log_to_server_node, scan_text, variable_tokens)


def _value(node):
    return node["attributes"][0]["value"]


# ---------------------------------------------------------------- the dollar rule
# In an expression a literal dollar is written `$$`. Run live on 2026-11-10 (String: Assign, API Task): the expression
# "Price: $$100" returned "Price: $100"; "Hi $sName$, price $$100" returned "Hi Ada, price $100"; "=SUM($$C$$2:$$C$$4)"
# returned "=SUM($C$2:$C$4)"; {"string": "Price: $$100"} returned "Price: $$100" (a plain string is not unescaped).

@pytest.mark.parametrize("text, saved", [
    ("Price: $100", "Price: $$100"),
    ("Pay $abc and $def", "Pay $$abc and $$def"),          # two lone dollars must not pair up into a "variable"
    ("cost is 5$ and 6$", "cost is 5$$ and 6$$"),
    ("Price: $100 or $200", "Price: $$100 or $$200"),
    ("Price: $$100", "Price: $$100"),                      # already escaped the way a person types it: kept
    ("$.id", "$$.id"),                                     # a JSON path
])
def test_str_assign_escapes_a_literal_dollar(text, saved):
    assert _value(str_assign("sOut", text)) == {"type": "STRING", "expression": saved}


@pytest.mark.parametrize("text", ["", "plain text", "100 percent"])
def test_str_assign_text_without_a_dollar_is_a_plain_string(text):
    assert _value(str_assign("sOut", text)) == {"type": "STRING", "string": text}


@pytest.mark.parametrize("text", ["$sName$", "Hello $sName$!", '$dResponse{"Body"}$', '$dRow{"First Name"}$', "$sA$$sB$",
                                  '{"id": $nId.Number:toString$, "title": "$sTitle$"}', "$lItems[0]$", "$System:Date$"])
def test_str_assign_leaves_variable_tokens_alone(text):
    assert _value(str_assign("sOut", text)) == {"type": "STRING", "expression": text}


@pytest.mark.parametrize("text, saved", [
    ("Hi $sName$, price $100", "Hi $sName$, price $$100"),
    ("$sName$ pays $500 and $1,200.50", "$sName$ pays $$500 and $$1,200.50"),
    ("$sA$$sB$ costs $5", "$sA$$sB$ costs $$5"),
    ("$$5 for $sName$", "$$5 for $sName$"),
])
def test_str_assign_mixes_variables_and_literal_dollars(text, saved):
    assert _value(str_assign("sOut", text)) == {"type": "STRING", "expression": saved}


def test_str_assign_agrees_with_compile_steps_on_every_text():
    # One rule: the hand-built helper and the catalog-validated path must never disagree about the same text.
    for text in ["Price: $100", "Hello $sName$!", '$dRow{"First Name"}$', "plain", "Pay $abc and $def", "Price: $$100"]:
        assert _value(str_assign("sOut", text)) == make_attribute("sourceString", "TEXT", text)["value"]


def test_literal_doubles_every_dollar_for_token_lookalikes():
    formula = "=SUM($C$2:$C$4)"
    assert has_variable_token(formula)                      # $C$ looks like a token, so it needs Literal
    assert _value(str_assign("sFormula", Literal(formula))) == {"type": "STRING", "expression": "=SUM($$C$$2:$$C$$4)"}
    assert _value(str_assign("sTwo", Literal("a $$ b"))) == {"type": "STRING", "expression": "a $$$$ b"}     # two real dollars


def test_scan_and_tokens_ignore_escaped_dollars():
    assert variable_tokens("$$abc$$def") == []              # escaped on both sides: no variable named abc
    assert variable_tokens("$sA$$sB$") == ["$sA$", "$sB$"]  # two adjacent tokens, not a token and an escape
    assert variable_tokens("Hi $sName$, price $$100") == ["$sName$"]
    assert [k for k, _ in scan_text("a $x$ b $$ c $")] == ["text", "token", "text", "escaped", "text", "dollar"]
    assert escape_dollars("a $x$ b $$ c $") == "a $x$ b $$ c $$"


def test_other_text_builders_use_the_same_rule():
    assert make_attribute("p", "TEXT", "Price: $100")["value"] == {"type": "STRING", "expression": "Price: $$100"}
    assert make_attribute("p", "TEXTAREA", "Hi $sName$ $5")["value"] == {"type": "STRING", "expression": "Hi $sName$ $$5"}
    assert make_attribute("u", "CREDENTIAL", PlainValue("https://x/$sId$"))["value"] == {"type": "STRING", "expression": "https://x/$sId$"}
    assert make_attribute("u", "CREDENTIAL", PlainValue("https://x"))["value"] == {"type": "STRING", "string": "https://x"}
    log = make_log_to_server_node("cost $5 for $sName$")["attributes"][0]["value"]
    assert log == {"type": "STRING", "expression": "cost $$5 for $sName$"}
    assert make_attribute("f", "FILE", "C:/in/$sFile$.txt")["value"] == {"type": "FILE", "expression": "file://C:/in/$sFile$.txt"}


def test_script_source_without_a_variable_is_left_exactly_as_written():
    script = 'import re\nok = re.match(r"^[0-9]+$", s)\nsql = "DO $$ BEGIN END $$"'
    assert make_attribute("script", "CODE", script)["value"] == {"type": "STRING", "string": script}
    with_token = 'x = "$sIn$"; ok = re.match(r"^a$", x)'
    assert make_attribute("script", "CODE", with_token)["value"] == {"type": "STRING", "expression": 'x = "$sIn$"; ok = re.match(r"^a$$", x)'}


def test_type_mismatch_check_ignores_escaped_dollars():
    variables = [new_variable("NUMBER", "nLat", "d"), new_variable("STRING", "sOut", "d")]
    assert find_type_mismatches([str_assign("sOut", Literal("$nLat$"))], variables) == []     # literal text, not the variable
    assert len(find_type_mismatches([str_assign("sOut", "$nLat$")], variables)) == 1


@pytest.mark.parametrize("n, expected", [(0, "0"), (3, "3"), (40.71, "40.71"), ("12", "12"), ("-1.5", "-1.5")])
def test_num_assign_saves_a_number_as_a_literal(n, expected):
    assert _value(num_assign("nX", n)) == {"type": "NUMBER", "number": expected}


@pytest.mark.parametrize("formula", ["$sRaw.String:toNumber$", "$nCelsius$ * 1.8 + 32", "$nA$ + $nB$"])
def test_num_assign_saves_a_formula_as_an_expression(formula):
    # Under "number" it pushes cleanly and the run fails with "Unexpected: $".
    assert _value(num_assign("nX", formula)) == {"type": "NUMBER", "expression": formula}


def test_num_assign_refuses_a_boolean():
    with pytest.raises(TypeError):
        num_assign("nX", True)


VARIABLES = [new_variable("NUMBER", "nLat", "d"), new_variable("STRING", "sOut", "d")]


def test_find_type_mismatches_sees_else_and_catch_branches():
    bad = str_assign("sOut", "lat=$nLat$")                  # a NUMBER variable in a STRING field, no conversion
    assert len(find_type_mismatches([bad], VARIABLES)) == 1
    assert len(find_type_mismatches([if_bool_eq("bX", True, [], [bad])], VARIABLES)) == 1
    assert len(find_type_mismatches([try_catch([], [bad])], VARIABLES)) == 1
    nested = if_bool_eq("bX", True, [], [try_catch([], [if_bool_eq("bY", True, [], [bad])])])
    assert len(find_type_mismatches([nested], VARIABLES)) == 1


def test_find_type_mismatches_reports_nothing_new_on_a_clean_branch():
    ok = str_assign("sOut", "lat=$nLat.Number:toString$")
    assert find_type_mismatches([if_bool_eq("bX", True, [ok], [ok]), try_catch([ok], [ok])], VARIABLES) == []


def test_find_credential_field_issues_sees_else_and_catch_branches():
    bad = {"uid": "1", "commandName": "restGet", "packageName": "Rest", "disabled": False,
           "attributes": [{"name": "token", "value": {"type": "CREDENTIAL", "string": "typed-in"}}]}
    assert len(find_credential_field_issues([bad], [])) == 1
    assert len(find_credential_field_issues([if_bool_eq("bX", True, [], [bad])], [])) == 1
    assert len(find_credential_field_issues([try_catch([], [bad])], [])) == 1


# ---------------------------------------------------------------- Try / Catch / Finally
# Run live 2026-11-10 (API Task): with this shape a successful Try gave "try;tryEnd;finally;after;" and a forced failure
# gave "try;catch;finally;after;". The Finally runs either way, and the bot carries on after it.

def test_try_catch_without_a_finally_is_unchanged():
    node = try_catch([str_assign("sOut", "a")], [str_assign("sOut", "b")])
    assert node["commandName"] == "try" and node["packageName"] == "ErrorHandler"
    assert [b["commandName"] for b in node["branches"]] == ["catch"]
    assert node["branches"][0]["attributes"][0]["value"] == {"type": "EXCEPTION", "exceptionName": "BotException", "packageName": "ErrorHandler"}


def test_try_catch_with_a_finally_adds_it_as_the_last_branch():
    cleanup = str_assign("sOut", "closed")
    node = try_catch([str_assign("sOut", "a")], [str_assign("sOut", "b")], [cleanup])
    assert [b["commandName"] for b in node["branches"]] == ["catch", "finally"]
    final = node["branches"][1]
    assert final["packageName"] == "ErrorHandler" and final["children"] == [cleanup] and final["attributes"] == [] and final["disabled"] is False
    assert len({node["uid"], node["branches"][0]["uid"], final["uid"]}) == 3


def test_an_empty_finally_is_still_a_finally():
    assert [b["commandName"] for b in try_catch([], [], [])["branches"]] == ["catch", "finally"]


def test_checks_see_inside_a_finally():
    bad = str_assign("sOut", "lat=$nLat$")
    assert len(find_type_mismatches([try_catch([], [], [bad])], VARIABLES)) == 1
