from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import build_state as bs

ROOT = Path(__file__).resolve().parents[1]


def test_missing_state_loads_fresh(tmp_path):
    state = bs.load_state(tmp_path / "state.json")
    assert state["phase"] == "plan" and state["assets"] == {} and state["processInfoId"] is None


def test_corrupt_state_loads_fresh(tmp_path):
    f = tmp_path / "state.json"
    f.write_text("{nope")
    assert bs.load_state(f)["assets"] == {}


def test_phase_assets_and_process_info_persist(tmp_path):
    f = tmp_path / "state.json"
    bs.set_phase("build", f)
    bs.set_asset("Fetch_API", "123", type="api_task", folder="Bots\\X", path=f)
    bs.set_asset("Fetch_API", "456", path=f)          # a later call keeps type and folder
    bs.set_process_info_id("789", f)
    state = json.loads(f.read_text())
    assert state["phase"] == "build" and state["processInfoId"] == "789"
    assert state["assets"]["Fetch_API"] == {"id": "456", "type": "api_task", "folder": "Bots\\X"}


def test_unknown_phase_is_refused(tmp_path):
    with pytest.raises(ValueError, match="unknown phase"):
        bs.set_phase("whenever", tmp_path / "state.json")


def test_rename_is_recorded_once(tmp_path):
    f = tmp_path / "state.json"
    bs.add_renamed_variable("rawInputs", "sRequest", "Step1", f)
    bs.add_renamed_variable("rawInputs", "sRequest", "Step1", f)
    assert bs.load_state(f)["renamed_variables"] == [{"old": "rawInputs", "new": "sRequest", "asset": "Step1"}]
    with pytest.raises(ValueError):
        bs.add_renamed_variable("", "x", path=f)


def test_issues_number_and_resolve(tmp_path):
    f = tmp_path / "state.json"
    bs.add_issue("form fails", f)
    state = bs.add_issue("agent has no tool", f)
    assert [i["number"] for i in state["issues"]] == [1, 2]
    state = bs.resolve_issue(1, f)
    assert [i["open"] for i in state["issues"]] == [False, True]
    assert "open_issues=1" in bs.summary(state)
    with pytest.raises(ValueError, match="no issue"):
        bs.resolve_issue(9, f)
    with pytest.raises(ValueError):
        bs.add_issue("  ", f)


def test_roles_save_keep_and_clear(tmp_path):
    p = str(tmp_path / "profile.json")
    assert bs.get_roles(p) == {}
    bs.set_role("build", "model-a", "medium", p)
    bs.set_role("light", "model-b", None, p)
    assert bs.get_roles(p) == {"build": {"model": "model-a", "effort": "medium"}, "light": {"model": "model-b"}}
    bs.set_role("build", "model-c", "high", p)                      # change later
    assert bs.get_roles(p)["build"] == {"model": "model-c", "effort": "high"}
    bs.clear_roles("light", p)
    assert list(bs.get_roles(p)) == ["build"]
    bs.clear_roles(None, p)
    assert bs.get_roles(p) == {} and "model_roles" not in json.loads(Path(p).read_text())


def test_roles_do_not_wipe_other_profile_keys(tmp_path):
    p = tmp_path / "profile.json"
    p.write_text(json.dumps({"default_folder": "Bots\\X"}))
    bs.set_role("diagnosis", "m", None, str(p))
    assert json.loads(p.read_text())["default_folder"] == "Bots\\X"


def test_bad_role_or_model_is_refused(tmp_path):
    p = str(tmp_path / "profile.json")
    with pytest.raises(ValueError, match="unknown role"):
        bs.set_role("boss", "m", None, p)
    with pytest.raises(ValueError, match="needs a model"):
        bs.set_role("build", " ", None, p)
    with pytest.raises(ValueError, match="unknown role"):
        bs.clear_roles("boss", p)


def test_cli_prints_one_line_and_writes_state(tmp_path, capsys):
    f = str(tmp_path / "state.json")
    assert bs._main(["--file", f, "asset", "A", "1"]) == 0
    out = capsys.readouterr().out.strip()
    assert out.count("\n") == 0 and "assets=1" in out
    assert bs._main(["--file", f, "phase", "nope"]) == 1


def test_cli_roles_round_trip(tmp_path, capsys):
    p = str(tmp_path / "profile.json")
    assert bs._main(["roles", "get", "--profile", p]) == 0
    assert "no model choice" in capsys.readouterr().out
    assert bs._main(["roles", "set", "--role", "light", "--model", "m", "--effort", "low", "--profile", p]) == 0
    capsys.readouterr()
    bs._main(["roles", "get", "--profile", p])
    assert json.loads(capsys.readouterr().out) == {"light": {"model": "m", "effort": "low"}}
    assert bs._main(["roles", "set", "--role", "light", "--profile", p]) == 1


def test_agent_files_carry_the_claude_code_mapping():
    def fm(name):
        text = (ROOT / "agents" / f"{name}.md").read_text()
        head = text.split("---")[1]
        return dict(line.split(": ", 1) for line in head.strip().splitlines() if ": " in line)
    assert (fm("aa-run-checker")["model"], fm("aa-run-checker")["effort"]) == ("haiku", "medium")
    assert (fm("aa-plan-reviewer")["model"], fm("aa-plan-reviewer")["effort"]) == ("sonnet", "medium")
    assert (fm("aa-diagnoser")["model"], fm("aa-diagnoser")["effort"]) == ("sonnet", "medium")
