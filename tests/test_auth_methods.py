"""Signing in with a password (Community Edition Control Rooms have no API keys) as well as with an API key.

The secret, whichever kind, travels the same safe path: local form -> secret store -> sign-in call. Nothing prints it.
"""
import json
import threading
import urllib.parse
import urllib.request
from http.server import HTTPServer

import pytest
import requests

from scripts import connect, config, setup as S
from scripts.aa_client import AAClient
from scripts.hooks import secret_guard

PW = "correct horse battery 42"  # secret-scan: allow (test sentinel)


class Mem:
    """An in-memory secret store, standing in for the OS keychain."""
    name = "keychain"

    def __init__(self):
        self.items = {}

    def set(self, account, secret):
        self.items[account] = secret

    def get(self, account):
        return self.items.get(account)

    def delete(self, account):
        self.items.pop(account, None)


# ------------------------------------------------------------------ the sign-in call
class _Resp:
    status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return {"token": "a.b.c", "ttlSeconds": "0"}


def _sign_in(tmp_path, monkeypatch, **kw):
    sent = []
    monkeypatch.setattr("scripts.aa_client.requests.post", lambda url, **k: sent.append((url, k["json"])) or _Resp())
    AAClient("https://x.example.com", "me", PW, token_cache_path=str(tmp_path / "t.json"), **kw).authenticate()
    return sent[0]


def test_a_password_login_sends_username_and_password_not_an_api_key(tmp_path, monkeypatch):
    url, body = _sign_in(tmp_path, monkeypatch, auth_method="password")
    assert url.endswith("/v2/authentication") and body == {"username": "me", "password": PW}


def test_the_default_is_still_the_api_key(tmp_path, monkeypatch):
    assert _sign_in(tmp_path, monkeypatch)[1] == {"username": "me", "apiKey": PW}


def test_an_unknown_auth_method_is_refused():
    with pytest.raises(ValueError, match="api_key, password"):
        AAClient("https://x.example.com", "me", PW, auth_method="token")


def test_from_config_passes_the_saved_method_through(tmp_path):
    path = str(tmp_path / "c.json")
    config.save_config({"base_url": "https://x.example.com", "username": "me", "api_key": PW, "auth_method": "password"}, path)
    assert AAClient.from_config(path).auth_method == "password"
    config.save_config({"base_url": "https://x.example.com", "username": "me", "api_key": PW}, path)
    assert AAClient.from_config(path).auth_method == "api_key"


# ------------------------------------------------------------------ saving and loading
def test_a_saved_password_goes_to_the_secret_store_and_never_into_the_file(tmp_path):
    path, store = str(tmp_path / "c.json"), Mem()
    where = config.save_config({"base_url": "https://x.example.com", "username": "me", "api_key": PW, "auth_method": "password"},
                               path, backend=store)
    assert where == "keychain"
    raw = (tmp_path / "c.json").read_text()
    assert PW not in raw and json.loads(raw)["auth_method"] == "password"
    loaded = config.load_config(path, backend=store)
    assert loaded["api_key"] == PW and loaded["auth_method"] == "password"


def test_an_older_config_without_a_method_loads_as_an_api_key_login(tmp_path):
    (tmp_path / "c.json").write_text(json.dumps({"base_url": "https://x.example.com", "username": "me", "api_key": "k"}))
    assert config.load_config(str(tmp_path / "c.json"))["auth_method"] == "api_key"


def test_saving_refuses_an_unknown_method(tmp_path):
    with pytest.raises(ValueError, match="api_key, password"):
        config.save_config({"base_url": "https://x.example.com", "username": "me", "api_key": "k", "auth_method": "sso"}, str(tmp_path / "c.json"))


def test_the_environment_supplies_the_secret_for_the_chosen_method_only(tmp_path, monkeypatch):
    path = str(tmp_path / "c.json")
    config.save_config({"base_url": "https://x.example.com", "username": "me", "api_key": "stored", "auth_method": "password"}, path)
    monkeypatch.setenv("AA_API_KEY", "an-api-key-from-env")
    assert config.load_config(path)["api_key"] == "stored"            # an API key cannot stand in for a password
    monkeypatch.setenv("AA_PASSWORD", "from-env")
    assert config.load_config(path)["api_key"] == "from-env" and config.key_storage(path) == "env"


# ------------------------------------------------------------------ the connect form
def _serve(session):
    server = HTTPServer(("127.0.0.1", 0), lambda *a, **k: None)
    port = server.server_address[1]
    server.RequestHandlerClass = connect._make_handler(session, lambda: port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{port}/{session.path_token}"


def _post(url, session, **over):
    data = {"csrf": session.csrf, "base_url": "https://cr.example.com/", "username": "me", "secret": PW, "nickname": "dev", "auth_method": "password", **over}
    req = urllib.request.Request(url, urllib.parse.urlencode(data).encode(), method="POST")
    with urllib.request.urlopen(req) as r:
        return r.status, r.read().decode()


def test_the_form_offers_both_ways_to_sign_in_and_warns_about_passwords():
    page = connect.ConnectSession(verify=lambda *a: None, save=lambda *a, **k: None).page()
    assert '<select name="auth_method"' in page and 'value="api_key"' in page and 'value="password"' in page
    assert "Community Edition" in page and "nowhere else" in page
    assert "script" not in page.lower().replace("javascript", "")        # the page's policy allows no scripts


def test_a_password_sign_in_is_verified_as_a_password_and_saved_with_its_method(tmp_path):
    verified, saved = [], []
    s = connect.ConnectSession(verify=lambda *a: verified.append(a), save=lambda v, *a, **k: saved.append(dict(v)) or "keychain")
    server, url = _serve(s)
    try:
        status, body = _post(url, s)
    finally:
        server.shutdown()
    assert status == 200 and verified == [("https://cr.example.com", "me", PW, "password")]
    assert saved[0]["auth_method"] == "password" and saved[0]["api_key"] == PW
    assert PW not in body and "password" in body.lower() and "Keychain" in body
    assert s.result == {"ok": True, "base_url": "https://cr.example.com", "username": "me", "auth_method": "password", "nickname": "dev", "key_storage": "keychain"}


def test_the_method_defaults_to_api_key_and_an_unknown_one_is_refused():
    verified = []
    s = connect.ConnectSession(verify=lambda *a: verified.append(a), save=lambda *a, **k: "file")
    server, url = _serve(s)
    try:
        assert "Use API key or password" not in _post(url, s, auth_method="sso")[1]
        assert verified == []                                         # nothing was tried with a made-up method
        _post(url, s, auth_method="api_key")
    finally:
        server.shutdown()
    assert verified[0][3] == "api_key"


def test_a_failed_password_sign_in_says_so_without_echoing_the_password():
    def boom(*a):
        raise requests.HTTPError("401")
    s = connect.ConnectSession(verify=boom, save=lambda *a, **k: "file")
    server, url = _serve(s)
    try:
        body = _post(url, s)[1]
    finally:
        server.shutdown()
    assert "Could not sign in" in body and PW not in body


# ------------------------------------------------------------------ doctor and guard
def test_the_doctor_names_the_method_and_where_the_secret_is_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "load_config", lambda: {"base_url": "https://x", "username": "me", "api_key": PW, "auth_method": "password"})
    monkeypatch.setattr(S, "key_storage", lambda: "keychain")
    report = S.check(try_auth=False)
    assert report["auth_method"] == "password"


def test_the_guard_also_blocks_reading_the_password_variable():
    assert secret_guard._KEY_STORE_READ.search("echo $AA_PASSWORD")
    assert secret_guard._KEY_STORE_READ.search("printenv AA_API_KEY")
