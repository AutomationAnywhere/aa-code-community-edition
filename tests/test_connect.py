from __future__ import annotations

import json
import stat
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import HTTPServer

import pytest

from scripts import connect
from scripts.config import load_config, save_config

SECRET = "sekret-api-key-value-123"  # secret-scan: allow (test sentinel)


def _serve(session):
    server = HTTPServer(("127.0.0.1", 0), lambda *a, **k: None)
    port = server.server_address[1]
    server.RequestHandlerClass = connect._make_handler(session, lambda: port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{port}/{session.path_token}"


def _post(url, session, **over):
    data = {"csrf": session.csrf, "base_url": "https://cr.example.com/", "username": "me", "secret": SECRET, "nickname": "dev", **over}
    req = urllib.request.Request(url, urllib.parse.urlencode(data).encode(), method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def test_valid_submit_verifies_saves_and_never_returns_the_key(tmp_path):
    cfg = tmp_path / "config.json"
    verified = []
    s = connect.ConnectSession(verify=lambda *a: verified.append(a), save=save_config, config_path=str(cfg))
    server, url = _serve(s)
    try:
        status, body = _post(url, s)
    finally:
        server.shutdown()
    assert status == 200 and s.done.is_set()
    assert verified == [("https://cr.example.com", "me", SECRET, "api_key")]
    assert load_config(str(cfg))["api_key"] == SECRET
    assert stat.S_IMODE(cfg.stat().st_mode) == 0o600
    assert SECRET not in json.dumps(s.result) and SECRET not in body


def test_result_and_done_page_say_where_the_key_was_stored_but_never_the_key():
    s = connect.ConnectSession(verify=lambda *a: None, save=lambda *a, **k: "keychain", config_path="unused")
    server, url = _serve(s)
    try:
        status, body = _post(url, s)
    finally:
        server.shutdown()
    assert s.result["key_storage"] == "keychain"
    assert "Keychain" in body and SECRET not in body and SECRET not in json.dumps(s.result)


def test_done_page_warns_when_the_key_had_to_stay_in_a_file():
    s = connect.ConnectSession(verify=lambda *a: None, save=lambda *a, **k: "file", config_path="unused")
    server, url = _serve(s)
    try:
        _, body = _post(url, s)
    finally:
        server.shutdown()
    assert s.result["key_storage"] == "file"
    assert "owner-only file" in body


def test_wrong_path_token_is_404_and_does_not_leak_form(tmp_path):
    s = connect.ConnectSession(verify=lambda *a: None, save=lambda *a, **k: None)
    server, url = _serve(s)
    try:
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(url.rsplit("/", 1)[0] + "/guess")
    finally:
        server.shutdown()
    assert e.value.code == 404


def test_bad_csrf_is_rejected_and_nothing_is_saved():
    saved = []
    s = connect.ConnectSession(verify=lambda *a: None, save=lambda *a, **k: saved.append(a))
    server, url = _serve(s)
    try:
        status, _ = _post(url, s, csrf="wrong")
    finally:
        server.shutdown()
    assert status == 403 and not saved and not s.done.is_set()


def test_failed_verification_saves_nothing_and_error_omits_the_key():
    saved = []

    def boom(*a):
        raise RuntimeError(f"401 for key {SECRET}")

    s = connect.ConnectSession(verify=boom, save=lambda *a, **k: saved.append(a))
    server, url = _serve(s)
    try:
        status, body = _post(url, s)
    finally:
        server.shutdown()
    assert status == 200 and "Could not sign in" in body
    assert SECRET not in body and not saved and not s.done.is_set()


def test_foreign_host_header_is_refused():
    s = connect.ConnectSession(verify=lambda *a: None, save=lambda *a, **k: None)
    server, url = _serve(s)
    try:
        req = urllib.request.Request(url, headers={"Host": "evil.example.com"})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
    finally:
        server.shutdown()
    assert e.value.code == 404


def test_run_times_out_without_a_submission():
    result = connect.run(connect.ConnectSession(verify=lambda *a: None, save=lambda *a, **k: None), open_browser=False, timeout=0)
    assert result["ok"] is False


def test_form_page_is_branded_and_still_self_contained():
    s = connect.ConnectSession(verify=lambda *a: None, save=lambda *a, **k: None)
    page = s.page()
    assert "<svg" in page and "#F15E27" in page          # Automation Anywhere logo, inlined
    assert "http://" not in page.replace("http://www.w3.org", "") and "https://cdn" not in page  # no external assets
    assert 'type="password"' in page


def test_done_page_is_branded_too():
    assert "<svg" in connect._done_page()


@pytest.mark.parametrize("url", ["http://cr.example.com", "cr.example.com", "ftp://cr.example.com", "http://127.0.0.1.evil.com"])
def test_a_control_room_url_that_is_not_https_is_refused_before_the_key_is_used(url):
    verified, saved = [], []
    s = connect.ConnectSession(verify=lambda *a: verified.append(a), save=lambda *a, **k: saved.append(a))
    server, page_url = _serve(s)
    try:
        status, body = _post(page_url, s, base_url=url)
    finally:
        server.shutdown()
    assert status == 200 and "https://" in body and SECRET not in body
    assert not verified and not saved and not s.done.is_set()  # the key was never sent anywhere or stored


def test_nickname_is_required_and_validated():
    s = connect.ConnectSession(verify=lambda *a: None, save=lambda *a, **k: None)
    server, url = _serve(s)
    try:
        _, body = _post(url, s, nickname="bad name!")
    finally:
        server.shutdown()
    assert "Nickname" in body and not s.done.is_set()


def test_result_and_saved_config_carry_the_nickname(tmp_path):
    cfg = tmp_path / "config.json"
    s = connect.ConnectSession(verify=lambda *a: None, save=save_config, config_path=str(cfg))
    server, url = _serve(s)
    try:
        _post(url, s, nickname="acme-prod")
    finally:
        server.shutdown()
    assert s.result["nickname"] == "acme-prod" and load_config(str(cfg))["nickname"] == "acme-prod"
