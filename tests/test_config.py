from __future__ import annotations

import json
import stat

import pytest

from scripts.config import load_config, save_config


def test_load_config_returns_empty_dict_when_file_missing(tmp_path):
    assert load_config(str(tmp_path / "does_not_exist.json")) == {}


def test_save_then_load_config_round_trips(tmp_path):
    path = str(tmp_path / "config.json")
    config = {"base_url": "https://example.digital", "username": "u", "api_key": "k"}

    save_config(config, path)

    assert load_config(path) == {**config, "auth_method": "api_key"}   # older logins load as API-key logins


def test_save_config_restricts_file_permissions(tmp_path):
    path = tmp_path / "config.json"
    save_config({"base_url": "https://example.digital", "username": "u", "api_key": "k"}, str(path))

    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_save_config_rejects_missing_required_keys(tmp_path):
    with pytest.raises(ValueError, match="api_key"):
        save_config({"base_url": "https://example.digital", "username": "u"}, str(tmp_path / "config.json"))


def test_load_config_tolerates_malformed_json(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{not valid json")

    assert load_config(str(path)) == {}


def test_save_profile_merges_instead_of_overwriting(tmp_path):
    from scripts.config import load_profile, save_profile
    p = str(tmp_path / "profile.json")
    save_profile({"default_folder": "Bots\\Claude", "test_email": "a@example.com"}, p)
    save_profile({"model_connection": "X"}, p)
    assert load_profile(p) == {"default_folder": "Bots\\Claude", "test_email": "a@example.com", "model_connection": "X"}
    save_profile({"test_email": None}, p)                                    # None removes a key
    assert "test_email" not in load_profile(p)
    save_profile({"only": 1}, p, replace=True)
    assert load_profile(p) == {"only": 1}
