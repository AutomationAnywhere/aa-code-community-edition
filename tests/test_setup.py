from __future__ import annotations

from scripts import setup as S


def test_check_reports_next_step_for_a_fresh_machine(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "AA_HOME", tmp_path)
    monkeypatch.setattr(S, "ACTIVE_HOME", tmp_path)
    monkeypatch.setattr(S, "load_config", lambda: {})
    monkeypatch.setattr(S, "load_profile", lambda: {})
    monkeypatch.setattr(S, "key_storage", lambda: "none")
    r = S.check(try_auth=False)
    assert r["config_present"] is False and r["ready_to_build"] is False
    assert "onboarding" in r["next_step"]
    assert r["catalog_packages"] == 0 and r["local_learnings"] == 0


def test_check_ready_when_everything_present(tmp_path, monkeypatch):
    (tmp_path / "catalog").mkdir()
    (tmp_path / "catalog" / "Rest.json").write_text("{}")
    monkeypatch.setattr(S, "AA_HOME", tmp_path)
    monkeypatch.setattr(S, "ACTIVE_HOME", tmp_path)
    monkeypatch.setattr(S, "load_config", lambda: {"base_url": "https://x.example", "username": "u", "api_key": "k"})
    monkeypatch.setattr(S, "load_profile", lambda: {"test_email": "a@example.com"})
    monkeypatch.setattr(S, "requests_available", lambda: True)
    monkeypatch.setattr(S, "key_storage", lambda: "keychain")
    import scripts.aa_client as C
    monkeypatch.setattr(C.AAClient, "from_config", classmethod(lambda cls, *a, **k: cls("https://x.example", "u", "k")))
    monkeypatch.setattr(C.AAClient, "authenticate", lambda self: "tok")
    r = S.check()
    assert r["auth_ok"] is True and r["ready_to_build"] is True and r["next_step"] == "ready"
    assert r["profile"] == {"test_email": "a@example.com"}


def test_deps_helper_adds_private_site_packages(tmp_path, monkeypatch):
    from scripts import _deps as D
    import sys as _s
    sp = tmp_path / "venv" / "lib" / f"python{_s.version_info.major}.{_s.version_info.minor}" / "site-packages"
    sp.mkdir(parents=True)
    monkeypatch.setattr(D, "VENV", tmp_path / "venv")
    import sys
    before = list(sys.path)
    assert D.use_private_site_packages() is True and str(sp) in sys.path
    sys.path[:] = before


def test_check_advises_securing_a_key_that_sits_in_a_file(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "AA_HOME", tmp_path)
    monkeypatch.setattr(S, "ACTIVE_HOME", tmp_path)
    monkeypatch.setattr(S, "load_config", lambda: {"base_url": "https://x.example", "username": "u", "api_key": "k"})
    monkeypatch.setattr(S, "load_profile", lambda: {})
    monkeypatch.setattr(S, "key_storage", lambda: "file")
    monkeypatch.setattr(S, "default_backend", lambda: object())
    r = S.check(try_auth=False)
    assert r["key_storage"] == "file" and "secure-key" in r["key_advice"]


def test_check_does_not_nag_when_the_key_is_already_in_a_secure_store(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "AA_HOME", tmp_path)
    monkeypatch.setattr(S, "ACTIVE_HOME", tmp_path)
    monkeypatch.setattr(S, "load_config", lambda: {"base_url": "https://x.example", "username": "u", "api_key": "k"})
    monkeypatch.setattr(S, "load_profile", lambda: {})
    monkeypatch.setattr(S, "key_storage", lambda: "keychain")
    assert S.check(try_auth=False)["key_advice"] is None


def test_check_explains_a_key_that_vanished_from_the_store(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "AA_HOME", tmp_path)
    monkeypatch.setattr(S, "ACTIVE_HOME", tmp_path)
    monkeypatch.setattr(S, "load_config", lambda: {"base_url": "https://x.example", "username": "u", "api_key_storage": "keychain"})
    monkeypatch.setattr(S, "load_profile", lambda: {})
    monkeypatch.setattr(S, "key_storage", lambda: "keychain")
    r = S.check(try_auth=False)
    assert r["config_present"] is False and "keychain" in r["next_step"] and "fresh key" in r["next_step"]


def test_secure_key_command_reports_without_printing_a_key(monkeypatch, capsys):
    monkeypatch.setattr(S, "secure_existing_key", lambda: "keychain")
    assert S.main(["secure-key"]) == 0
    out = capsys.readouterr().out
    assert "Keychain" in out or "keychain" in out
    monkeypatch.setattr(S, "secure_existing_key", lambda: None)
    assert S.main(["secure-key"]) == 1


# ------------------------------------------------------------------ reset: start onboarding over

class _Vault:
    name = "memory"

    def __init__(self, items):
        self.items = dict(items)

    def set(self, account, secret):
        self.items[account] = secret

    def get(self, account):
        return self.items.get(account)

    def delete(self, account):
        self.items.pop(account, None)


def _old_home(tmp_path):
    home = tmp_path / "home"
    (home / "catalog").mkdir(parents=True)
    (home / "catalog" / "Rest.json").write_text("{}")
    (home / "secrets").mkdir()
    (home / "secrets" / "abc.dpapi").write_text("blob")
    (home / "config.json").write_text('{"base_url": "https://x.example", "username": "u", "api_key": "PLAINTEXT-KEY"}')
    (home / "config.json.bak").write_text('{"api_key": "PLAINTEXT-KEY"}')
    for name in ("token_cache.json", "hook_state.json", "profile.json"):
        (home / name).write_text("{}")
    (home / "learnings.jsonl").write_text('{"x": 1}\n')
    (home / "submitted.json").write_text("[]")
    return home


def test_reset_preview_changes_nothing(tmp_path):
    home = _old_home(tmp_path)
    plan = S.reset_connection(home=home, confirmed=False)
    assert (home / "config.json").exists() and (home / "secrets" / "abc.dpapi").exists()
    assert "config.json" in plan["remove"] and "secrets" in plan["remove"] and plan["done"] is False


def test_reset_removes_the_connection_and_keeps_the_learnings(tmp_path):
    home = _old_home(tmp_path)
    vault = _Vault({"u@https://x.example": "k"})
    plan = S.reset_connection(home=home, confirmed=True, backend=vault)
    assert plan["done"] is True and vault.items == {}
    for gone in ("config.json", "config.json.bak", "token_cache.json", "hook_state.json", "profile.json", "catalog", "secrets"):
        assert not (home / gone).exists(), gone
    assert (home / "learnings.jsonl").exists() and (home / "submitted.json").exists()


def test_reset_on_a_clean_machine_is_a_harmless_no_op(tmp_path):
    plan = S.reset_connection(home=tmp_path / "nothing", confirmed=True, backend=_Vault({}))
    assert plan["remove"] == [] and plan["done"] is True


def test_reset_command_needs_yes_and_never_prints_a_key(tmp_path, monkeypatch, capsys):
    home = _old_home(tmp_path)
    monkeypatch.setattr(S, "AA_HOME", home)
    monkeypatch.setattr(S, "ACTIVE_HOME", home)
    assert S.main(["reset"]) == 0
    assert (home / "config.json").exists()
    out = capsys.readouterr().out
    assert "--yes" in out and "PLAINTEXT-KEY" not in out
    monkeypatch.setattr(S, "default_backend", lambda: _Vault({}))
    assert S.main(["reset", "--yes"]) == 0
    out = capsys.readouterr().out
    assert not (home / "config.json").exists() and "PLAINTEXT-KEY" not in out
    assert "new API key" in out and "onboarding" in out
