"""Secure, out-of-chat connection to a Control Room.

`python3 scripts/connect.py` starts a one-shot web form bound to 127.0.0.1, opens it in the
user's browser, and exits once credentials have been verified and saved. The API key (or, for a Community Edition Control Room, the account password) is typed
into the browser form, goes straight to this process, and is saved in the computer's secret store
(macOS Keychain, Windows protected store, Linux keyring; an owner-only file only when none exists);
it never appears in the chat transcript, in a command line, or in this script's output (the
only thing printed is a JSON result with no secret in it).

Safeguards: loopback-only bind, random single-use path token, Host-header check (DNS-rebinding),
per-form CSRF token, no request-body logging, restrictive response headers, and a timeout.
"""

from __future__ import annotations

import argparse
import html
import json
import secrets
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.config import AA_HOME, ACTIVE_NAME, AUTH_METHODS, DEFAULT_AUTH_METHOD, list_profiles, save_config, valid_nickname  # noqa: E402

TIMEOUT_SECONDS = 300
MAX_BODY_BYTES = 8192

# Styled after the Control Room login page: light gray page, white 4px-radius card, light-weight gray
# title, 12px labels, steel-blue primary (#4e6b8c). Self-contained (no external fonts, images or scripts).
_LAYOUT = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} | Automation Anywhere</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#f5f5f5;color:#333;font:14px "Museo Sans","Helvetica Neue",Helvetica,Arial,sans-serif}}
.wrap{{max-width:420px;margin:0 auto;padding:48px 16px}}
.logo{{text-align:center;margin-bottom:24px}}
.logo svg{{width:180px;height:72px}}
.card{{background:#fff;border:1px solid #d8d8d8;border-radius:4px;padding:16px 24px 24px}}
h1{{margin:4px 0 12px;font-size:24px;font-weight:300;color:#666}}
label{{display:block;margin-top:12px;font-size:12px;font-weight:500;color:#333}}
input,select{{display:block;width:100%;height:32px;margin-top:4px;padding:0 10px;font:inherit;color:#333;background:#fff;border:1px solid #8c8c8c;border-radius:4px}}
input:focus,select:focus{{outline:none;border-color:#2e4d70;box-shadow:0 0 0 2px #a2c7e0}}
button{{display:block;width:100%;height:34px;margin-top:20px;font:inherit;font-size:16px;font-weight:300;color:#fff;background:#4e6b8c;border:1px solid transparent;border-radius:4px;cursor:pointer}}
button:hover{{background:#2e4d70}}
.note{{margin:12px 0 0;font-size:12px;color:#666;line-height:1.5}}
.err{{margin:8px 0 0;padding:8px 10px;color:#9e2d15;background:#fae5e1;border:1px solid #f5bfb4;border-radius:4px;font-size:13px}}
.ok{{color:#4e6b8c;font-weight:500}}
</style>
<div class="wrap"><div class="logo">{logo}</div><div class="card">{body}</div></div>"""

_FORM = """<h1>Connect to Control Room</h1>
<p class="note">This form runs on your own computer. Your API key or password goes only to this local process and to your
Control Room to verify it. It is never shown to the AI assistant.</p>
{error}
<form method="post" action="/{path}" autocomplete="off">
<input type="hidden" name="csrf" value="{csrf}">
<label>Nickname<input name="nickname" placeholder="e.g. dev, acme-prod" pattern="[A-Za-z0-9][A-Za-z0-9_-]{{0,39}}" maxlength="40" value="{nickname}" required></label>
<p class="note" style="margin-top:4px">A short name for this Control Room. Use it later to switch between several. Letters, digits, - and _ only.{existing}</p>
<label>Control Room URL<input name="base_url" placeholder="https://your-tenant.my.automationanywhere.digital" required></label>
<label>Username<input name="username" required></label>
<label>How do you sign in?<select name="auth_method"><option value="api_key">API key</option><option value="password">Password</option></select></label>
<label>API key or password (what you chose above)<input name="secret" type="password" autocomplete="off" required></label>
<p class="note"><b>API key</b> (preferred): generate one in Control Room, profile menu, then API key. Don't see it? Ask an admin for the
"generate API key" permission.<br><b>Password</b>: for Community Edition, which has no API keys. A password is your whole login, not just API
access, so use one you use nowhere else, ideally on an account made for this.</p>
<button type="submit">Verify and save</button>
</form>"""

_DONE_BODY = """<h1>Connected</h1>
<p class="note ok">Your Control Room connection is saved on this computer as the profile "{nickname}", now in use. You can close this tab and return to your assistant.</p>
<p class="note">{storage}</p>"""

_STORAGE_NOTE = {
    "keychain": "Your {what} is in the macOS Keychain, not in a file.",
    "secret-service": "Your {what} is in your system keyring (Secret Service), not in a file.",
    "dpapi": "Your {what} is encrypted to your Windows account, not stored as plain text.",
    "file": "No system keychain was available, so your {what} is in an owner-only file on this computer. "
            "Treat the folder ~/.aa-code-ce as private.",
}
_WHAT = {"api_key": "API key", "password": "password"}

_LOGO_PATH = Path(__file__).resolve().parent / "assets" / "aa-logo.svg"


def _logo() -> str:
    try:
        return _LOGO_PATH.read_text(encoding="utf-8")
    except OSError:
        return ""  # the form works without the logo


def _render(title: str, body: str) -> str:
    return _LAYOUT.format(title=title, logo=_logo(), body=body)


def _done_page(storage: str = "", method: str = DEFAULT_AUTH_METHOD, nickname: str = "") -> str:
    note = _STORAGE_NOTE.get(storage, "").format(what=_WHAT.get(method, "API key"))
    return _render("Connected", _DONE_BODY.format(storage=html.escape(note), nickname=html.escape(nickname)))


def _default_verify(base_url: str, username: str, secret: str, auth_method: str = DEFAULT_AUTH_METHOD) -> None:
    from scripts.aa_client import AAClient

    AAClient(base_url, username, secret, token_cache_path=_no_cache(), auth_method=auth_method).authenticate()


def _no_cache() -> str:
    import os
    import tempfile

    return os.path.join(tempfile.mkdtemp(prefix="aa-connect-"), "token.json")


class ConnectSession:
    """Holds one connect attempt's tokens and outcome; the HTTP handler is a thin shell around it."""

    def __init__(self, verify=_default_verify, save=save_config, config_path: str | None = None):
        self.path_token = secrets.token_urlsafe(16)
        self.csrf = secrets.token_urlsafe(16)
        self.verify = verify
        self.save = save
        self.config_path = config_path
        self.result: dict | None = None
        self.done = threading.Event()

    def handle_post(self, form: dict) -> tuple[int, str]:
        if not secrets.compare_digest(form.get("csrf", [""])[0], self.csrf):
            return 403, "Bad request."
        method = form.get("auth_method", [DEFAULT_AUTH_METHOD])[0].strip() or DEFAULT_AUTH_METHOD
        if method not in AUTH_METHODS:
            return 200, self.page("Choose API key or Password.")
        # The secret is stored under the name `api_key` whatever it is; `auth_method` says what it is.
        nickname = form.get("nickname", [""])[0].strip()
        if not valid_nickname(nickname):
            return 200, self.page("Nickname: 1-40 letters, digits, - or _, starting with a letter or digit.")
        if self.save is save_config and not self.config_path and ACTIVE_NAME is None and (AA_HOME / "config.json").exists():
            return 200, self.page("You already have one unnamed connection. Name it first by running: python3 scripts/profiles.py migrate <nickname>, then reopen this form.")
        values = {"base_url": form.get("base_url", [""])[0].strip(), "username": form.get("username", [""])[0].strip(),
                  "api_key": form.get("secret", [""])[0].strip()}
        if not all(values.values()):
            return 200, self.page("All fields are required.")
        from scripts.aa_client import check_control_room_url  # here, not at the top: the form must open before `requests` is installed

        try:
            values["base_url"] = check_control_room_url(values["base_url"])
        except ValueError as exc:
            return 200, self.page(str(exc))
        try:
            self.verify(values["base_url"], values["username"], values["api_key"], method)
        except Exception as exc:  # shown to the user in their own browser; never includes the key
            return 200, self.page(f"Could not sign in: {type(exc).__name__}. Check the URL, username and {_WHAT[method]}.")
        values["auth_method"] = method
        values["nickname"] = nickname
        storage = self.save(values, self.config_path) if self.config_path else self.save(values)
        self.result = {"ok": True, "base_url": values["base_url"], "username": values["username"], "auth_method": method, "nickname": nickname}
        if storage:
            self.result["key_storage"] = storage  # a store's name, never the key
        self.done.set()
        return 200, _done_page(storage or "", method, nickname)

    def page(self, error: str = "") -> str:
        err = f'<p class="err">{html.escape(error)}</p>' if error else ""
        saved = list_profiles()
        existing = f" Saved: {html.escape(', '.join(saved))}. Reusing a name replaces that profile." if saved else ""
        return _render("Connect", _FORM.format(path=self.path_token, csrf=self.csrf, error=err, nickname="", existing=existing))


def _make_handler(session: ConnectSession, port_getter):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # never log request lines or bodies
            pass

        def _host_ok(self) -> bool:
            return self.headers.get("Host", "") in (f"127.0.0.1:{port_getter()}", f"localhost:{port_getter()}")

        def _send(self, code: int, body: str):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self._host_ok() or self.path != f"/{session.path_token}":
                return self._send(404, "Not found.")
            self._send(200, session.page())

        def do_POST(self):
            if not self._host_ok() or self.path != f"/{session.path_token}":
                return self._send(404, "Not found.")
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY_BYTES:
                return self._send(413, "Too large.")
            form = parse_qs(self.rfile.read(length).decode("utf-8", "replace"))
            code, body = session.handle_post(form)
            self._send(code, body)

    return Handler


def run(session: ConnectSession | None = None, open_browser: bool = True, timeout: int = TIMEOUT_SECONDS) -> dict:
    session = session or ConnectSession()
    server = HTTPServer(("127.0.0.1", 0), lambda *a, **k: None)  # port allocated; handler set below
    port = server.server_address[1]
    server.RequestHandlerClass = _make_handler(session, lambda: port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/{session.path_token}"
    print(json.dumps({"status": "waiting", "open_this_url": url, "expires_in_seconds": timeout}), flush=True)
    if open_browser:
        webbrowser.open(url)
    session.done.wait(timeout)
    time.sleep(0.3)  # let the success page flush
    server.shutdown()
    return session.result or {"ok": False, "error": "timed out waiting for the form"}


def main(argv=None) -> int:
    argparse.ArgumentParser(description=__doc__.split("\n")[0]).parse_args(argv)
    result = run()
    print(json.dumps(result))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
