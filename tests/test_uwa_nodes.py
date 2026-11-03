from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import uwa_nodes as u
from scripts.bot_builder import CredentialRef, UnknownFieldError, compile_steps

FIX = Path(__file__).parent / "fixtures" / "ui_bots"
CATALOG = {"Universal Web Automation": json.loads((FIX / "uwa_catalog.json").read_text())}
REAL = ("UWA_SauceDemo_Deterministic.json", "UWA_SauceDemo_FSD_SinglePrompt.json")


def _flat(nodes):
    for n in nodes:
        yield n
        for k in ("children", "branches"):
            if n.get(k):
                yield from _flat(n[k])


def _attrs(node):
    out = {}
    for a in node["attributes"]:
        v = a["value"]
        out[a["name"]] = v.get("string") if "string" in v else v.get("expression", v.get("number", v.get("credential")))
    return out


def _fixture(name):
    return json.loads((FIX / name).read_text())


def _uwa(nodes):
    return [n for n in _flat(nodes) if n.get("packageName") == "Universal Web Automation"]


def test_every_builder_compiles_against_the_catalog_and_names_the_session():
    key = CredentialRef("L", "TypeSafe", "API_KEY")
    steps = [u.launch("S", "https://x.test"), u.maximize("S"), u.navigate("S", "https://x.test/a"), u.wait_visible("S", "#a"),
             u.set_text("S", "#a", "$sA$"), u.click("S", "#go"), u.get_text("S", ".t"), u.select_dropdown("S", "select", "lohi"),
             u.insert_keystrokes("S", "1"), u.run_js("S", "return 1;"), u.close("S"),
             u.fsd_type_safe("S", "do it", typesafe_key=key, openai_key=key, output_schema='{"a": "string"}'),
             u.fsd_multi_turn("S", "do it", openai_key=key)]
    nodes = compile_steps("taskbot_windows", CATALOG, steps)
    assert len(nodes) == len(steps)
    assert all(_attrs(n)["sessionName"] == "S" for n in nodes)


def test_builders_match_the_attributes_in_the_real_bot():
    real_by_cmd = {}
    for n in _uwa(_fixture(REAL[0])["nodes"]):
        real_by_cmd.setdefault(n["commandName"], _attrs(n))
    built = {n["commandName"]: _attrs(n) for n in compile_steps("taskbot_windows", CATALOG, [
        u.launch("$sSessionName$", "https://www.saucedemo.com", browser="firefox"),
        u.wait_visible("$sSessionName$", "#user-name"),
        u.set_text("$sSessionName$", "#user-name", "$sUsername$"),
        u.click("$sSessionName$", "#login-button"),
        u.select_dropdown("$sSessionName$", ".product_sort_container", "$sSortOption$")])}
    for cmd in ("LaunchBrowser", "Wait", "SetText", "ClickObject", "SelectDropdown"):
        assert {k: v for k, v in real_by_cmd[cmd].items() if k in built[cmd]} == built[cmd], cmd


def test_result_value_and_return_to():
    assert u.result_value() == "$dResult{result}$"
    n = compile_steps("taskbot_windows", CATALOG, [u.get_text("S", ".t")])[0]
    assert n["returnTo"] == {"type": "VARIABLE", "variableName": "dResult"}


def test_fsd_credentials_and_unknown_fields():
    key = CredentialRef("ExampleLocker", "TypeSafe", "API_KEY")
    n = compile_steps("taskbot_windows", CATALOG, [u.fsd_type_safe("S", "go", typesafe_key=key, openai_key=key)])[0]
    cred = next(a for a in n["attributes"] if a["name"] == "typeSafeApiKeySS")["value"]
    assert cred == {"type": "CREDENTIAL", "credential": {"name": "TypeSafe", "lockerName": "ExampleLocker", "attributeName": "API_KEY"}}
    assert n["returnTo"]["variableName"] == "dFsd"
    with pytest.raises(UnknownFieldError):
        compile_steps("taskbot_windows", CATALOG, [{"package": u.PKG, "command_key": "universal web automation#settext",
                                            "fields": {"sessionName": "S", "bogus": "x"}}])


def test_guarded_body_closes_on_both_paths_like_the_real_bot():
    init, try_node = u.guarded_body("taskbot_windows", CATALOG, "S", [u.launch("S", "https://x.test"), u.click("S", "#go")])
    assert init["commandName"] == "step" and try_node["commandName"] == "try"
    assert [n["commandName"] for n in try_node["children"]] == ["LaunchBrowser", "ClickObject", "CloseBrowser"]
    catch = try_node["branches"][0]
    inner = catch["children"][-1]
    assert catch["commandName"] == "catch" and inner["commandName"] == "try" and inner["children"][0]["commandName"] == "CloseBrowser"
    assert [r["returnTo"]["variableName"] for r in catch["children"][:2]] == ["bSuccess", "sErrorMessage"]


def test_real_bots_open_one_session_and_close_it_on_every_path():
    for name in REAL:
        cmds = [n["commandName"] for n in _uwa(_fixture(name)["nodes"])]
        assert cmds.count("LaunchBrowser") == 1 and cmds.count("CloseBrowser") == 2    # end of the Try + inside the Catch


def test_fixtures_carry_no_personal_locker_names():
    for name in REAL:
        assert "Micah" not in (FIX / name).read_text()
