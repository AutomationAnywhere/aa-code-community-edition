"""The plugin was renamed from aa-automation-builder to aa-code-ce (and in 3.0.0 to automation-anywhere; data stays in ~/.aa-code-ce).

Saved logins, the catalog and the learnings log must follow the user: the data folder is copied to the new name on first use,
the Keychain / Secret Service item is found under its old service name and re-saved under the new one, and the old copies
are never deleted. The chat guard must keep protecting BOTH names, because old files and items can still exist.
"""
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import config, secret_store
from scripts.hooks import secret_guard

ROOT = Path(__file__).resolve().parent.parent
OLD = "aa-automation-builder"
NEW = "aa-code-ce"          # the data folder and Keychain service keep this name
PLUGIN = "automation-anywhere"  # the plugin itself was renamed again in 3.0.0 (directory naming rules)


# ------------------------------------------------------------------ the names
def test_the_plugin_and_its_marketplace_use_the_new_name():
    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
    assert plugin["name"] == PLUGIN
    assert market["name"] == PLUGIN + "-marketplace" and market["plugins"][0]["name"] == PLUGIN


def test_the_data_folder_and_keychain_service_use_the_new_name():
    assert config.AA_HOME.name == ".aa-code-ce" and config.LEGACY_HOME.name == ".aa-automation-builder"
    assert secret_store.SERVICE == NEW and secret_store.LEGACY_SERVICE == OLD


def test_the_old_name_survives_only_in_the_places_that_must_know_it():
    allowed = {"CHANGELOG.md", "ARCHITECTURE.md", "INSTALL.md", "README.md", "install.sh", "install.ps1",
               "scripts/config.py", "scripts/secret_store.py", "scripts/hooks/secret_guard.py", "scripts/setup.py",
               "tests/test_rename_migration.py", "tests/test_secret_guard.py"}
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    offenders = []
    for rel in tracked:
        path = ROOT / rel
        if rel in allowed or not path.is_file() or path.suffix in (".png", ".zip"):
            continue
        try:
            if OLD in path.read_text(encoding="utf-8"):
                offenders.append(rel)
        except UnicodeDecodeError:
            continue
    assert offenders == []


# ------------------------------------------------------------------ the data folder
def _legacy_home(tmp_path):
    legacy = tmp_path / ".aa-automation-builder"
    (legacy / "catalog").mkdir(parents=True)
    (legacy / "secrets").mkdir()
    (legacy / "venv" / "bin").mkdir(parents=True)
    (legacy / "config.json").write_text(json.dumps({"base_url": "https://x", "username": "me"}))
    os.chmod(legacy / "config.json", 0o600)
    (legacy / "profile.json").write_text('{"prefix": "AB"}')
    (legacy / "learnings.jsonl").write_text('{"a": 1}\n')
    (legacy / "catalog" / "Rest.json").write_text("{}")
    (legacy / "secrets" / "ab12.dpapi").write_text("blob")
    (legacy / "token_cache.json").write_text('{"token": "stale"}')
    (legacy / "venv" / "bin" / "python").write_text("#!/bin/sh")
    return legacy


def test_the_old_folder_is_copied_to_the_new_name_and_left_in_place(tmp_path):
    legacy, new = _legacy_home(tmp_path), tmp_path / ".aa-code-ce"
    assert config.migrate_legacy_home(legacy, new) is True
    for rel in ("config.json", "profile.json", "learnings.jsonl", "catalog/Rest.json", "secrets/ab12.dpapi"):
        assert (new / rel).read_text() == (legacy / rel).read_text()
    assert (legacy / "config.json").exists()                           # nothing is deleted from the old folder
    if sys.platform != "win32":
        assert stat.S_IMODE((new / "config.json").stat().st_mode) == 0o600
        assert stat.S_IMODE(new.stat().st_mode) & 0o077 == 0


def test_the_private_python_environment_and_the_stale_token_are_not_copied(tmp_path):
    legacy, new = _legacy_home(tmp_path), tmp_path / ".aa-code-ce"
    config.migrate_legacy_home(legacy, new)
    assert not (new / "venv").exists() and not (new / "token_cache.json").exists()


def test_migrating_twice_changes_nothing_and_never_overwrites_newer_files(tmp_path):
    legacy, new = _legacy_home(tmp_path), tmp_path / ".aa-code-ce"
    config.migrate_legacy_home(legacy, new)
    (new / "profile.json").write_text('{"prefix": "NEW"}')
    (legacy / "profile.json").write_text('{"prefix": "OLD-EDIT"}')
    assert config.migrate_legacy_home(legacy, new) is False
    assert json.loads((new / "profile.json").read_text()) == {"prefix": "NEW"}


def test_a_new_folder_that_only_holds_session_state_still_receives_the_old_files(tmp_path):
    legacy, new = _legacy_home(tmp_path), tmp_path / ".aa-code-ce"
    new.mkdir()
    (new / "hook_state.json").write_text("{}")                          # a hook ran before anything else did
    assert config.migrate_legacy_home(legacy, new) is True
    assert (new / "config.json").exists() and (new / "hook_state.json").read_text() == "{}"


def test_nothing_happens_without_an_old_folder(tmp_path):
    assert config.migrate_legacy_home(tmp_path / "nope", tmp_path / ".aa-code-ce") is False
    assert not (tmp_path / ".aa-code-ce").exists()


# ------------------------------------------------------------------ the keychain item
class FakeSecurity:
    """Just enough of macOS `security` to tell which service name an item was saved or read under."""

    def __init__(self, items=None):
        self.items = dict(items or {})   # (service, account) -> secret

    def __call__(self, args, input=None):
        if args[:2] == ["security", "-i"]:
            service, account, secret = re.search(r'-s "([^"]*)" -a "([^"]*)".* -w "([^"]*)"', input).groups()
            self.items[(service, account)] = secret
            return 0, ""
        if args[1] == "find-generic-password":
            key = (args[args.index("-s") + 1], args[args.index("-a") + 1])
            return (0, self.items[key] + "\n") if key in self.items else (44, "")
        if args[1] == "delete-generic-password":
            key = (args[args.index("-s") + 1], args[args.index("-a") + 1])
            return (0, "") if self.items.pop(key, None) is not None else (44, "")
        raise AssertionError(args)


ACCOUNT = secret_store.account_for("https://cr.example.com", "me")


def test_new_logins_are_saved_under_the_new_service_name():
    fake = FakeSecurity()
    secret_store.store_key("https://cr.example.com", "me", "s3cret", backend=secret_store.MacKeychain(run=fake))
    assert list(fake.items) == [(NEW, ACCOUNT)]


def test_a_login_saved_under_the_old_name_is_still_found_and_moved_to_the_new_one():
    fake = FakeSecurity({(OLD, ACCOUNT): "old-secret"})
    backend = secret_store.MacKeychain(run=fake)
    assert secret_store.fetch_key("https://cr.example.com", "me", backend=backend) == "old-secret"
    assert fake.items[(NEW, ACCOUNT)] == "old-secret"                   # re-saved under the new name
    assert fake.items[(OLD, ACCOUNT)] == "old-secret"                   # and the old item is left alone


def test_forgetting_a_login_removes_it_under_both_names():
    fake = FakeSecurity({(OLD, ACCOUNT): "a", (NEW, ACCOUNT): "b"})
    secret_store.forget_key("https://cr.example.com", "me", backend=secret_store.MacKeychain(run=fake))
    assert fake.items == {}


def test_a_missing_login_is_still_none():
    backend = secret_store.MacKeychain(run=FakeSecurity())
    assert secret_store.fetch_key("https://cr.example.com", "me", backend=backend) is None


def test_the_linux_secret_service_also_falls_back_to_the_old_name():
    calls = []

    def run(args, input=None):
        calls.append(args)
        return (0, "linux-secret\n") if args[:2] == ["secret-tool", "lookup"] and args[3] == OLD else (1, "")

    got = secret_store.fetch_key("https://cr.example.com", "me", backend=secret_store.SecretTool(run=run))
    assert got == "linux-secret"
    assert any(a[0] == "secret-tool" and a[1] == "store" and NEW in a for a in calls)


# ------------------------------------------------------------------ the chat guard keeps both names covered
@pytest.mark.parametrize("name", [OLD, NEW])
def test_the_guard_blocks_reading_the_secret_files_and_items_under_either_name(name):
    assert secret_guard._SECRET_FILES.search(f"cat ~/.{name}/config.json")
    assert secret_guard._KEY_STORE_READ.search(f"security find-generic-password -s {name} -a me")
    deny = secret_guard.pretool_hook({"tool_name": "Grep", "tool_input": {"path": f"/Users/x/.{name}", "pattern": "k"}})
    assert deny["hookSpecificOutput"]["permissionDecision"] == "deny"


# ------------------------------------------------------------------ start over
def test_start_over_reminds_the_user_that_the_old_folder_is_still_there(tmp_path, monkeypatch, capsys):
    from scripts import setup as S
    old = tmp_path / "old"
    old.mkdir()
    (old / "config.json").write_text("{}")
    monkeypatch.setattr(S, "LEGACY_HOME", old)
    monkeypatch.setattr(S, "AA_HOME", tmp_path / "new")
    plan = S.reset_connection(home=tmp_path / "new", confirmed=False)
    assert plan["legacy_home"] == str(old)
    S._reset([])
    assert str(old) in capsys.readouterr().out
