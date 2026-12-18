"""Where the Control Room API key lives.

Order of preference: the AA_API_KEY environment variable (CI, or a secrets manager such as 1Password's `op run`),
then the operating system's own secret store, then -- only when neither is available -- a 0600 file (handled in
scripts/config.py, which says so out loud).

  macOS    Keychain, through the built-in `security` tool
  Linux    Secret Service (GNOME Keyring / KWallet), through `secret-tool` when it is installed
  Windows  DPAPI, which encrypts to the signed-in Windows user; the encrypted blob is kept in ~/.aa-code-ce/

The one rule for every backend: the secret reaches the helper on stdin, never as an argument (arguments are visible
to every process on the machine). Nothing here prints or logs a secret, and error text never contains one.

What this does NOT do: stop code that already runs as you, in an unlocked session, from asking the same store. It
keeps the key out of plaintext files, backups, sync folders, screen shares, git and chat.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

SERVICE = "aa-code-ce"
LEGACY_SERVICE = "aa-automation-builder"   # the name before the rename; logins saved under it are still found and moved
ENV_KEY = "AA_API_KEY"
ENV_PASSWORD = "AA_PASSWORD"   # the same slot for a password sign-in (Community Edition has no API keys)
ENV_BACKEND = "AA_SECRET_BACKEND"  # set to "file" to skip the OS store


class SecretStoreError(RuntimeError):
    pass


def account_for(base_url: str, username: str) -> str:
    """One stored item per tenant + user, so switching Control Rooms never overwrites another key."""
    return f"{username}@{base_url.strip().rstrip('/').lower()}"


def _run(args: list, input: str | None = None) -> tuple:
    proc = subprocess.run(args, input=input, capture_output=True, text=True, timeout=30)
    return proc.returncode, proc.stdout


class MacKeychain:
    name = "keychain"

    def __init__(self, run=_run):
        self._run = run

    @staticmethod
    def _quote(value: str) -> str:
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'

    def set(self, account: str, secret: str) -> None:
        if "\n" in secret or "\r" in secret:
            raise SecretStoreError("a key cannot contain a line break")
        # `security -i` reads its commands from stdin, which keeps the secret out of the argument list.
        line = (f"add-generic-password -U -s {self._quote(SERVICE)} -a {self._quote(account)} "
                f"-l {self._quote('Automation Anywhere Code sign-in')} -w {self._quote(secret)}\n")
        rc, _ = self._run(["security", "-i"], input=line)
        if rc != 0:
            raise SecretStoreError(f"the macOS Keychain refused the item (security exit {rc})")

    def _find(self, service: str, account: str) -> str | None:
        rc, out = self._run(["security", "find-generic-password", "-s", service, "-a", account, "-w"])
        return out.rstrip("\n") if rc == 0 and out.strip() else None

    def get(self, account: str) -> str | None:
        return self._find(SERVICE, account)

    def get_legacy(self, account: str) -> str | None:
        return self._find(LEGACY_SERVICE, account)

    def delete(self, account: str) -> None:
        for service in (SERVICE, LEGACY_SERVICE):
            self._run(["security", "delete-generic-password", "-s", service, "-a", account])


class SecretTool:
    name = "secret-service"

    def __init__(self, run=_run):
        self._run = run

    def set(self, account: str, secret: str) -> None:
        rc, _ = self._run(["secret-tool", "store", "--label", "Automation Anywhere Code sign-in",
                           "service", SERVICE, "account", account], input=secret)
        if rc != 0:
            raise SecretStoreError(f"the Secret Service refused the item (secret-tool exit {rc})")

    def _lookup(self, service: str, account: str) -> str | None:
        rc, out = self._run(["secret-tool", "lookup", "service", service, "account", account])
        return out.rstrip("\n") if rc == 0 and out.strip() else None

    def get(self, account: str) -> str | None:
        return self._lookup(SERVICE, account)

    def get_legacy(self, account: str) -> str | None:
        return self._lookup(LEGACY_SERVICE, account)

    def delete(self, account: str) -> None:
        for service in (SERVICE, LEGACY_SERVICE):
            self._run(["secret-tool", "clear", "service", service, "account", account])


class WindowsDpapi:
    """The blob is only decryptable by the same Windows user on the same machine."""
    name = "dpapi"

    _PROTECT = "$s=[Console]::In.ReadToEnd().Trim(); ConvertTo-SecureString $s -AsPlainText -Force | ConvertFrom-SecureString"
    _UNPROTECT = ("$b=[Console]::In.ReadToEnd().Trim(); $p=ConvertTo-SecureString $b; "
                  "[Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($p))")

    def __init__(self, run=_run, directory: Path | None = None):
        self._run = run
        self._dir = Path(directory) if directory else Path.home() / ".aa-automation-builder" / "secrets"

    def _blob(self, account: str) -> Path:
        return self._dir / (hashlib.sha256(account.encode()).hexdigest()[:24] + ".dpapi")

    def set(self, account: str, secret: str) -> None:
        rc, out = self._run(["powershell", "-NoProfile", "-NonInteractive", "-Command", self._PROTECT], input=secret)
        if rc != 0 or not out.strip():
            raise SecretStoreError(f"Windows could not protect the key (powershell exit {rc})")
        self._dir.mkdir(parents=True, exist_ok=True)
        self._blob(account).write_text(out.strip())

    def get(self, account: str) -> str | None:
        blob = self._blob(account)
        if not blob.exists():
            return None
        rc, out = self._run(["powershell", "-NoProfile", "-NonInteractive", "-Command", self._UNPROTECT], input=blob.read_text())
        return out.strip() if rc == 0 and out.strip() else None

    def delete(self, account: str) -> None:
        self._blob(account).unlink(missing_ok=True)


def default_backend():
    """The OS store for this machine, or None when there isn't a usable one (or the user turned it off)."""
    if os.environ.get(ENV_BACKEND, "").lower() == "file":
        return None
    if sys.platform == "darwin" and shutil.which("security"):
        return MacKeychain()
    if sys.platform.startswith("linux") and shutil.which("secret-tool"):
        return SecretTool()
    if sys.platform == "win32" and shutil.which("powershell"):
        return WindowsDpapi()
    return None


def store_key(base_url: str, username: str, key: str, backend="default") -> str | None:
    """Put the key in the OS store and prove it by reading it back. Returns the backend's name, or None if the key
    is NOT safely stored (the caller then decides what to do -- never assume success)."""
    backend = default_backend() if backend == "default" else backend
    if backend is None:
        return None
    account = account_for(base_url, username)
    try:
        backend.set(account, key)
        if backend.get(account) != key:
            return None
    except (SecretStoreError, OSError, subprocess.SubprocessError):
        return None
    return backend.name


def fetch_key(base_url: str, username: str, backend="default", env_name: str = ENV_KEY) -> str | None:
    env = os.environ.get(env_name, "").strip()
    if env:
        return env
    backend = default_backend() if backend == "default" else backend
    if backend is None:
        return None
    account = account_for(base_url, username)
    try:
        found = backend.get(account)
        legacy = getattr(backend, "get_legacy", None)
        if found is None and legacy is not None:
            found = legacy(account)
            if found:                      # saved before the rename: keep a copy under the new name (the old item stays)
                try:
                    backend.set(account, found)
                except (SecretStoreError, OSError, subprocess.SubprocessError):
                    pass
        return found
    except (SecretStoreError, OSError, subprocess.SubprocessError):
        return None


def forget_key(base_url: str, username: str, backend="default") -> None:
    backend = default_backend() if backend == "default" else backend
    if backend is not None:
        try:
            backend.delete(account_for(base_url, username))
        except (SecretStoreError, OSError, subprocess.SubprocessError):
            pass
