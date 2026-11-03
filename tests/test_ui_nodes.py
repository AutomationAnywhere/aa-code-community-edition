from __future__ import annotations

import base64
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from scripts import ui_nodes
from scripts.aa_client import AAClient
from scripts.bot_builder import make_attribute_value

FIX = Path(__file__).parent / "fixtures" / "ui_bots"


def _blob(node):
    ui = next(a for a in node["attributes"] if a["name"] == "uiObject")["value"]["uiObject"]
    return ui, json.loads(base64.b64decode(ui["blob"]))


def test_recorder_node_rewrites_selectors_in_blob_and_criteria():
    n = ui_nodes.recorder_node("textbox", "//input[@name='q']", "input[name='q']", "input", value="$sQuery$")
    ui, blob = _blob(n)
    props = {p["name"]: p["value"] for p in blob["objNode"]["properties"]}
    assert props["DOMXPath"] == "//input[@name='q']" and props["CSS Selector"] == "input[name='q']" and props["HTML Tag"] == "INPUT"
    assert props["HTML ID"] == props["outerHTML"] == ""
    assert {k for k, c in ui["criteria"].items() if c["enabled"]} == {"HTML Tag", "DOMXPath", "CSS Selector", "HTML HasFrame"}
    assert ui["criteria"]["UniqueID"]["value"]["string"] == blob["objNode"]["uniqueID"]
    at = {a["name"]: a["value"] for a in n["attributes"]}
    assert at["textboxAction"]["string"] == "SETTEXT" and at["typeOfInput"]["string"] == "VALUE"        # SETTEXT is the default
    assert at["value"] == {"type": "STRING", "expression": "$sQuery$"}
    assert next(a for a in n["attributes"] if a["name"] == "uiObject")["value"]["uiObjectWindow"]["expression"] == "$Browser1$"


def test_recorder_nodes_get_fresh_ids_and_do_not_mutate_templates():
    a = ui_nodes.recorder_node("button", "//button", "button", "button")
    b = ui_nodes.recorder_node("button", "//button", "button", "button")
    assert a["uid"] != b["uid"] and _blob(a)[1]["objNode"]["uniqueID"] != _blob(b)[1]["objNode"]["uniqueID"]
    assert "customerfirstname" in json.dumps(ui_nodes._TEMPLATES["textbox_settext"])


def test_recorder_get_property_reads_into_a_variable_and_validates_kind():
    n = ui_nodes.recorder_node("label", "//div[@class='msg']", "div.msg", "DIV", read_property="HTML InnerText", return_to="sResult")
    assert n["returnTo"] == {"type": "VARIABLE", "variableName": "sResult"}
    assert [a["value"]["string"] for a in n["attributes"] if a["name"] == "value"] == ["HTML InnerText"]
    with pytest.raises(ValueError):
        ui_nodes.recorder_node("dropdown", "x", "x", "x")
    with pytest.raises(ValueError):
        ui_nodes.recorder_node("textbox", "x", "x", "input")                 # SETTEXT without a value


def test_other_control_kinds_use_their_own_action_attribute():
    names = lambda n: {a["name"]: a["value"] for a in n["attributes"]}
    assert names(ui_nodes.recorder_node("combobox", "//select[@id='s']", "select#s", "SELECT", value="$sState$"))["comboboxAction"]["string"] == "SELECTITEMBYTEXT"
    assert names(ui_nodes.recorder_node("radio", "//input[@id='r']", "input#r", "INPUT"))["radioAction"]["string"] == "SELECT"
    btn = ui_nodes.recorder_node("button", "//button[@id='go']", "button#go", "BUTTON")
    assert names(btn)["buttonAction"]["string"] == "CLICK" and "value" not in names(btn)
    click = ui_nodes.recorder_node("textbox", "//input[@id='x']", "input#x", "INPUT", action="CLICK")
    assert names(click)["textboxAction"]["string"] == "CLICK" and "typeOfInput" not in names(click)


def test_keystrokes_open_browser_and_window_variable():
    k = ui_nodes.keystrokes_node("sFirstName")
    assert {a["name"]: a["value"] for a in k["attributes"]}["stringToType"] == {"type": "STRING", "expression": "$sFirstName$"}
    o = ui_nodes.open_browser_node("sSiteUrl")
    assert o["packageName"] == "Browser" and {a["name"]: a["value"] for a in o["attributes"]}["url"]["expression"] == "$sSiteUrl$"
    v = ui_nodes.window_variable("Browser1", "https://example.com/", "Example")
    assert v["type"] == "WINDOW" and v["defaultValue"]["window"]["browserTabUrl"] == "https://example.com/"


def test_reference_ui_bots_use_the_documented_packages():
    names = lambda f: {p["name"] for p in json.loads((FIX / f).read_text())["packages"]}
    assert {"Recorder", "Keystrokes", "Browser"} <= names("RPAChallenge_Recorder.json")
    assert {"BrowserAutomation", "Browser"} <= names("RPAChallenge_Solver.json") and "Recorder" not in names("RPAChallenge_Solver.json")
    assert "UIAgent" in names("UiAgentListingReader_macOS.json")
    assert {"Recorder", "Excel_MS"} <= names("HumanitarianResponseChallenge.json") and "Keystrokes" not in names("HumanitarianResponseChallenge.json")


def test_boolean_attribute_type_builds_like_checkbox():
    assert make_attribute_value("BOOLEAN", False) == make_attribute_value("CHECKBOX", False)


def test_find_file_by_path_falls_back_to_exact_match_when_substring_page_misses_it(tmp_path):
    c = AAClient(base_url="https://example.cloud.automationanywhere.digital", username="u", api_key="k",
                 token_cache_path=str(tmp_path / "t.json"))
    c.authenticate = lambda: "tok"
    bots = {"id": "9", "path": "Automation Anywhere\\Bots", "name": "Bots"}
    def post(url, headers=None, json=None, timeout=None):
        op = json["filter"]["operator"]
        r = MagicMock()
        r.raise_for_status = lambda: None
        if op == "substring":
            r.json.return_value = {"list": [{"id": "1", "path": "Automation Anywhere\\Bots\\Other"}]}
        else:
            r.json.return_value = {"list": [bots]} if json["filter"]["value"] == bots["path"] else {"list": []}
        return r
    with patch("scripts.aa_client.requests.post", side_effect=post):
        assert c.find_file_by_path("Automation Anywhere\\Bots", workspace="private")["id"] == "9"


# ---------------------------------------------------------------- id anchors, wildcard windows, closing (from the ShirtShack training bot)
def _training_nodes():
    bot = json.loads((FIX / "ShirtShack_Recorder_Training.json").read_text())
    return [c for s in bot["nodes"] for c in s.get("children", [])]


def test_id_based_selector_turns_on_the_html_id_criterion():
    n = ui_nodes.recorder_node("textbox", "//input[@id='email']", "input#email", "INPUT", value="x@y.test")
    ui, blob = _blob(n)
    props = {p["name"]: p["value"] for p in blob["objNode"]["properties"]}
    assert props["HTML ID"] == "email" and ui["criteria"]["HTML ID"]["enabled"] and ui["criteria"]["HTML ID"]["value"]["string"] == "email"


def test_no_id_in_selector_means_no_id_criterion_and_explicit_id_wins():
    ui, _ = _blob(ui_nodes.recorder_node("button", "//button[@name='go']", "button[name='go']", "BUTTON"))
    assert not ui["criteria"]["HTML ID"]["enabled"]
    ui, _ = _blob(ui_nodes.recorder_node("button", "//button[1]", "button", "BUTTON", html_id="go", html_name="goName"))
    assert ui["criteria"]["HTML ID"]["enabled"] and ui["criteria"]["HTML Name"]["value"]["string"] == "goName"


def test_generated_node_matches_the_hand_recorded_one_on_the_anchors():
    mine = _blob(ui_nodes.recorder_node("textbox", "//input[@id='email']", "input#email", "INPUT", value="x"))[0]["criteria"]
    real = _blob(_training_nodes()[1])[0]["criteria"]            # first Recorder.capture in the training bot (the email field)
    for k in ("DOMXPath", "CSS Selector", "HTML ID", "HTML Tag"):
        assert mine[k]["enabled"] and real[k]["enabled"] and mine[k]["value"] == real[k]["value"]


def test_training_bot_anchors_every_element_on_a_selector():
    for n in (c for c in _training_nodes() if c["packageName"] == "Recorder"):
        c = _blob(n)[0]["criteria"]
        assert c["DOMXPath"]["enabled"] and c["DOMXPath"]["value"]["string"] and c["CSS Selector"]["value"]["string"]


def test_wildcard_titles():
    assert ui_nodes.wildcard_title("Shop · Shane's Shirt Shack".split("·")[1]) == "*Shane's Shirt Shack*"
    assert ui_nodes.wildcard_title("*Already*") == "*Already*"
    v = ui_nodes.window_variable("Browser1", "https://example.com/", "Example", wildcard=True)
    assert v["defaultValue"]["window"]["name"] == "*Example*"
    assert ui_nodes.window_variable("B", "u", "Example")["defaultValue"]["window"]["name"] == "Example"


def test_close_browser_node_matches_the_working_shape():
    mine = ui_nodes.close_browser_node("Browser6", timeout_seconds=240)   # the recorded bot used 240
    real = next(c for c in _training_nodes() if c["packageName"] == "Browser" and c["commandName"] == "close")
    strip = lambda n: {a["name"]: a["value"] for a in n["attributes"]}
    assert strip(mine) == strip(real) and mine["packageName"] == "Browser"


def test_training_bot_opens_and_closes_its_browser():
    cmds = [(c["packageName"], c["commandName"]) for c in _training_nodes()]
    assert cmds.count(("Browser", "openbrowser")) == cmds.count(("Browser", "close")) == 1


def test_saucedemo_checkout_fixture_closes_its_browser_and_types_with_keystrokes():
    s = json.dumps(json.loads((FIX / "SauceDemoCheckout_macOS.json").read_text()))
    assert s.count('"commandName": "openbrowser"') == 1 and s.count('"commandName": "close"') == 2   # work path + catch path
    assert '"packageName": "Keystrokes"' in s and "*Swag Labs*" in s


# ---------------------------------------------------------------- page hint (evidence: docs/ui-text-entry-evidence.md)
def test_classify_server_rendered_form_prefers_settext():
    html = '<form><input type="text" name="username" id="username"><input type="password" id="password"></form>'
    assert ui_nodes.classify_page(html) == {"rendering": "server", "mount": "", "text_entry": "settext"}


@pytest.mark.parametrize("shell,mount", [('<div id="root"></div><script src="/app.js"></script>', 'id="root"'),
                                         ('<div id="app"></div>', 'id="app"'), ("<app-root></app-root>", "<app-root")])
def test_classify_client_rendered_shell_means_probe_first(shell, mount):
    r = ui_nodes.classify_page(f"<html><body>{shell}</body></html>")
    assert r["rendering"] == "client" and r["mount"] == mount and r["text_entry"] == "probe_first"


def test_classify_mixed_or_empty_is_unknown_and_probes():
    assert ui_nodes.classify_page('<div id="root"><input type="text"></div>')["text_entry"] == "probe_first"
    assert ui_nodes.classify_page("")["rendering"] == "unknown"
    assert ui_nodes.classify_page('<input type="hidden"><input type="submit">')["rendering"] == "unknown"
