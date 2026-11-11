from __future__ import annotations

import json

import pytest

from scripts import config as C, profiles


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "AA_HOME", tmp_path)
    monkeypatch.setattr(C, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(C, "ACTIVE_FILE", tmp_path / "active_profile")
    monkeypatch.delenv(C.ENV_PROFILE, raising=False)
    return tmp_path


def _conn(url="https://a.example.com", **extra):
    return {"base_url": url, "username": "u", "api_key": "k", **extra}


def test_nickname_rules():
    assert C.valid_nickname("dev") and C.valid_nickname("acme-prod_2")
    assert not C.valid_nickname("") and not C.valid_nickname("../x") and not C.valid_nickname("-x") and not C.valid_nickname("a" * 41)


def test_nicknamed_save_goes_to_its_own_folder_and_becomes_active(home):
    C.save_config(_conn(nickname="dev"), backend=None)
    C.save_config(_conn("https://b.example.com", nickname="prod"), backend=None)
    assert C.list_profiles() == ["dev", "prod"]
    assert json.loads((home / "profiles" / "dev" / "config.json").read_text())["base_url"] == "https://a.example.com"
    assert C.active_profile_name() == "prod"            # the most recently onboarded one is in use


def test_use_switches_and_rejects_unknown(home):
    C.save_config(_conn(nickname="dev"), backend=None)
    C.save_config(_conn("https://b.example.com", nickname="prod"), backend=None)
    C.use_profile("dev")
    assert C.active_profile_name() == "dev"
    with pytest.raises(ValueError, match="No profile named"):
        C.use_profile("nope")


def test_env_var_overrides_active_for_one_command(home, monkeypatch):
    C.save_config(_conn(nickname="dev"), backend=None)
    monkeypatch.setenv(C.ENV_PROFILE, "prod")
    assert C.active_profile_name() == "prod"
    monkeypatch.setenv(C.ENV_PROFILE, "../evil")
    assert C.active_profile_name() == "dev"             # an invalid name is ignored, never used as a path


def test_migrate_moves_flat_setup_and_drops_token(home):
    (home / "config.json").write_text(json.dumps(_conn()))
    (home / "profile.json").write_text("{}")
    (home / "catalog").mkdir(); (home / "catalog" / "AI.json").write_text("{}")
    (home / "token_cache.json").write_text("{}")
    (home / "learnings.jsonl").write_text("")
    moved = C.migrate_flat_to_profile("dev")
    assert set(moved) == {"config.json", "profile.json", "catalog"}
    assert (home / "profiles" / "dev" / "catalog" / "AI.json").exists()
    assert not (home / "config.json").exists() and not (home / "token_cache.json").exists()
    assert (home / "learnings.jsonl").exists()           # learnings stay shared
    assert json.loads((home / "profiles" / "dev" / "config.json").read_text())["nickname"] == "dev"
    assert C.active_profile_name() == "dev"


def test_migrate_never_overwrites(home):
    C.save_config(_conn(nickname="dev"), backend=None)
    (home / "config.json").write_text(json.dumps(_conn("https://other.example.com")))
    assert C.migrate_flat_to_profile("dev") == []
    assert json.loads((home / "profiles" / "dev" / "config.json").read_text())["base_url"] == "https://a.example.com"


def test_cli_list_use_and_bad_args(home, capsys):
    C.save_config(_conn(nickname="dev"), backend=None)
    C.save_config(_conn("https://b.example.com", nickname="prod"), backend=None)
    assert profiles.main(["use", "dev"]) == 0
    assert profiles.main(["use", "nope"]) == 1
    assert profiles.main(["list"]) == 0
    out = capsys.readouterr().out
    assert "* dev" in out and "k" not in json.loads(out.splitlines()[-1])["profiles"][0].get("api_key", "")
    assert profiles.main(["bogus"]) == 2
