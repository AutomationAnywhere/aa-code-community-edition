"""The API key's home: OS secret store when there is one, a 0600 file only as the last resort.

Fake runners stand in for `security` / `secret-tool` / PowerShell so these tests never touch a real keychain.
The one rule every backend must keep: the secret travels on stdin, never in an argument (arguments show up in
process listings).
"""

import json
import os
import sys

import pytest

from scripts import config as cfg
from scripts import secret_store as ss

# Built from pieces so the repo's own secret scan has nothing to flag.
SECRET = "k9" + "Qz7" + "Lm2Xv" + "Pr4Tn8" + "Wb6Yc1" + "Hd3Gs5"
BASE = "https://Example.Cloud.AutomationAnywhere.digital/"
USER = "micah_test"


class FakeRunner:
    """Records every call; `outputs` maps a command's first word to (returncode, stdout)."""

    def __init__(self, outputs=None):
        self.calls, self.outputs = [], outputs or {}

    def __call__(self, args, input=None):
        self.calls.append((list(args), input))
        return self.outputs.get(args[0], (0, ""))


class MemoryBackend:
    name = "memory"

    def __init__(self, fail_set=False, lose_value=False):
        self.items, self.fail_set, self.lose_value = {}, fail_set, lose_value

    def set(self, account, secret):
        if self.fail_set:
            raise ss.SecretStoreError("locked")
        self.items[account] = secret

    def get(self, account):
        return None if self.lose_value else self.items.get(account)

    def delete(self, account):
        self.items.pop(account, None)


# ------------------------------------------------------------------ account naming

def test_account_is_stable_across_url_case_and_trailing_slash():
    assert ss.account_for(BASE, USER) == ss.account_for(BASE.lower().rstrip("/"), USER)


# ------------------------------------------------------------------ macOS Keychain

def test_macos_set_sends_the_secret_on_stdin_never_in_an_argument():
    run = FakeRunner()
    ss.MacKeychain(run).set("acct", SECRET)
    args, stdin = run.calls[0]
    assert args == ["security", "-i"]
    assert SECRET in stdin and "add-generic-password" in stdin and ss.SERVICE in stdin
    assert all(SECRET not in a for a in args)


def test_macos_set_escapes_quotes_so_the_secret_cannot_inject_a_command():
    run = FakeRunner()
    ss.MacKeychain(run).set("acct", 'abc"; delete-generic-password -s other; "')
    _, stdin = run.calls[0]
    assert stdin.count("\n") == 1  # exactly one command line
    assert '\\"' in stdin


def test_macos_set_rejects_a_secret_with_a_newline():
    with pytest.raises(ss.SecretStoreError):
        ss.MacKeychain(FakeRunner()).set("acct", "line1\nline2")


def test_macos_get_returns_the_stored_value_and_none_when_missing():
    assert ss.MacKeychain(FakeRunner({"security": (0, SECRET + "\n")})).get("acct") == SECRET
    assert ss.MacKeychain(FakeRunner({"security": (44, "")})).get("acct") is None


def test_macos_set_failure_raises_without_echoing_the_secret():
    with pytest.raises(ss.SecretStoreError) as exc:
        ss.MacKeychain(FakeRunner({"security": (1, "boom")})).set("acct", SECRET)
    assert SECRET not in str(exc.value)


# ------------------------------------------------------------------ Linux Secret Service

def test_linux_set_uses_stdin_and_lookup_returns_value():
    run = FakeRunner({"secret-tool": (0, SECRET)})
    b = ss.SecretTool(run)
    b.set("acct", SECRET)
    args, stdin = run.calls[0]
    assert args[:2] == ["secret-tool", "store"] and stdin == SECRET
    assert all(SECRET not in a for a in args)
    assert b.get("acct") == SECRET
    assert run.calls[1][0][:2] == ["secret-tool", "lookup"]


# ------------------------------------------------------------------ Windows (DPAPI, user-scoped)

def test_windows_set_sends_the_secret_on_stdin_and_stores_only_the_blob(tmp_path):
    run = FakeRunner({"powershell": (0, "01000000d08c9ddf-protected-blob")})
    b = ss.WindowsDpapi(run, directory=tmp_path)
    b.set("acct", SECRET)
    args, stdin = run.calls[0]
    assert stdin == SECRET and all(SECRET not in a for a in args)
    blobs = list(tmp_path.glob("*.dpapi"))
    assert len(blobs) == 1 and SECRET not in blobs[0].read_text()


# ------------------------------------------------------------------ store_key / fetch_key

def test_store_key_verifies_by_reading_back():
    mem = MemoryBackend()
    assert ss.store_key(BASE, USER, SECRET, backend=mem) == "memory"
    assert ss.fetch_key(BASE, USER, backend=mem) == SECRET


def test_store_key_reports_failure_instead_of_claiming_it_is_safe():
    assert ss.store_key(BASE, USER, SECRET, backend=MemoryBackend(fail_set=True)) is None
    assert ss.store_key(BASE, USER, SECRET, backend=MemoryBackend(lose_value=True)) is None
    assert ss.store_key(BASE, USER, SECRET, backend=None) is None


def test_environment_variable_wins_over_the_store(monkeypatch):
    mem = MemoryBackend()
    ss.store_key(BASE, USER, SECRET, backend=mem)
    monkeypatch.setenv("AA_API_KEY", "from-the-environment")
    assert ss.fetch_key(BASE, USER, backend=mem) == "from-the-environment"


def test_file_override_disables_the_os_store(monkeypatch):
    monkeypatch.setenv("AA_SECRET_BACKEND", "file")
    assert ss.default_backend() is None


# ------------------------------------------------------------------ config integration

def test_save_config_keeps_the_key_out_of_the_file_when_a_store_works(tmp_path):
    path, mem = str(tmp_path / "config.json"), MemoryBackend()
    where = cfg.save_config({"base_url": BASE, "username": USER, "api_key": SECRET}, path, backend=mem)
    on_disk = json.loads(open(path).read())
    assert where == "memory"
    assert "api_key" not in on_disk and on_disk["api_key_storage"] == "memory"
    assert SECRET not in open(path).read()
    assert cfg.load_config(path, backend=mem)["api_key"] == SECRET


def test_save_config_falls_back_to_the_private_file_and_says_so(tmp_path):
    path = str(tmp_path / "config.json")
    where = cfg.save_config({"base_url": BASE, "username": USER, "api_key": SECRET}, path, backend=MemoryBackend(fail_set=True))
    on_disk = json.loads(open(path).read())
    assert where == "file" and on_disk["api_key"] == SECRET and "api_key_storage" not in on_disk
    assert cfg.key_storage(path) == "file"
    assert oct(os.stat(path).st_mode & 0o777) == "0o600"


def test_save_config_with_an_explicit_path_and_no_backend_never_touches_the_os_store(tmp_path):
    path = str(tmp_path / "config.json")
    assert cfg.save_config({"base_url": BASE, "username": USER, "api_key": SECRET}, path) == "file"


def test_secure_existing_key_moves_a_plaintext_key_into_the_store(tmp_path):
    path, mem = str(tmp_path / "config.json"), MemoryBackend()
    cfg.save_config({"base_url": BASE, "username": USER, "api_key": SECRET}, path)
    assert cfg.secure_existing_key(path, backend=mem) == "memory"
    assert SECRET not in open(path).read()
    assert cfg.load_config(path, backend=mem)["api_key"] == SECRET
    assert cfg.key_storage(path) == "memory"


def test_secure_existing_key_leaves_the_file_alone_when_the_store_fails(tmp_path):
    path = str(tmp_path / "config.json")
    cfg.save_config({"base_url": BASE, "username": USER, "api_key": SECRET}, path)
    assert cfg.secure_existing_key(path, backend=MemoryBackend(fail_set=True)) is None
    assert cfg.load_config(path)["api_key"] == SECRET


def test_missing_key_in_the_store_loads_as_no_key_not_a_crash(tmp_path):
    path, mem = str(tmp_path / "config.json"), MemoryBackend()
    cfg.save_config({"base_url": BASE, "username": USER, "api_key": SECRET}, path, backend=mem)
    assert "api_key" not in cfg.load_config(path, backend=MemoryBackend())


# ------------------------------------------------------------------ the real macOS Keychain (opt-in)

@pytest.mark.skipif(sys.platform != "darwin" or not os.environ.get("AA_TEST_REAL_KEYCHAIN"),
                    reason="touches the real login keychain; run with AA_TEST_REAL_KEYCHAIN=1 on a Mac")
def test_real_keychain_round_trip_and_cleanup():
    b = ss.MacKeychain()
    account = "probe-" + os.urandom(4).hex() + "@https://example.invalid"
    try:
        b.set(account, SECRET)
        assert b.get(account) == SECRET
        b.set(account, SECRET + "x")  # -U: updating in place, not a duplicate-item error
        assert b.get(account) == SECRET + "x"
    finally:
        b.delete(account)
    assert b.get(account) is None
