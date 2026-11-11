"""Load/save the local, gitignored Control Room connection config.

This is separate from the token cache (`token_cache.json`, which holds a
short-lived bearer token) -- `config.json` holds the long-lived connection
details (base_url/username/api_key) so a user only has to type them once,
during onboarding, rather than on every session or in every project.
"""

from __future__ import annotations
import json
import os
import re
import shutil
from pathlib import Path

from scripts import secret_store

#: Everything onboarding produces (connection config, token cache, the
#: captured catalog, and the tenant schema/metainfo dumps) lives here --
#: one fixed, per-machine location, NOT inside any particular project
#: directory and NOT inside the plugin's own install directory.
#:
#: This was previously `Path(__file__).resolve().parent.parent /
#: ".aa_config.json"` -- i.e. relative to this script's own location. For
#: an installed plugin that resolves to a path INSIDE the versioned plugin
#: cache (e.g. `~/.claude/plugins/cache/.../aa-code-ce/1.0.0/
#: .aa_config.json`), which is broken two ways: it silently orphans saved
#: credentials on every plugin version bump (a new version = a new cache
#: folder), and it contradicts the actual intent (onboard once, use
#: everywhere) since nothing about that path is really "per project" or
#: "per machine" -- it's "per plugin version," which is neither. A fixed
#: home-directory location has neither problem.
AA_HOME = Path.home() / ".aa-code-ce"
#: The folder's name before the plugin was renamed. It is copied into AA_HOME the first time the new plugin runs and is never
#: deleted, so going back to the old plugin still works.
LEGACY_HOME = Path.home() / ".aa-automation-builder"
_NOT_MIGRATED = ("venv", "token_cache.json")  # the private Python environment holds absolute paths; the token is short-lived
_MIGRATED_MARKER = ".migrated-from-aa-automation-builder"


def migrate_legacy_home(legacy: Path = None, new: Path = None) -> bool:
    """Copy what the old plugin saved (connection, profile, catalog, learnings, Windows secret blobs) into the new folder.

    Files already in the new folder are never overwritten, and nothing is removed from the old one. Runs once: a marker file
    records it. Returns True if it copied anything."""
    legacy, new = Path(legacy or LEGACY_HOME), Path(new or AA_HOME)
    if not legacy.is_dir() or (new / _MIGRATED_MARKER).exists():
        return False
    copied = False
    try:
        new.mkdir(parents=True, exist_ok=True)
        os.chmod(new, 0o700)
        for src in sorted(legacy.rglob("*")):
            rel = src.relative_to(legacy)
            if rel.parts[0] in _NOT_MIGRATED:
                continue
            dest = new / rel
            if src.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
                os.chmod(dest, 0o700)
            elif not dest.exists():
                shutil.copy2(src, dest)
                copied = True
        (new / _MIGRATED_MARKER).write_text("")
    except OSError:
        return copied                       # never block the user over this; the next run tries again
    return copied


migrate_legacy_home()

# ---------------------------------------------------------------- named profiles (several Control Rooms on one machine)
#: Each Control Room connection lives in its own folder, ~/.aa-code-ce/profiles/<nickname>/, holding that tenant's config.json,
#: profile.json (default folder, run-as user id: tenant-specific ids), token_cache.json and catalog/. `active_profile` (a one-line
#: file) names the one every script uses; the environment variable AA_PROFILE overrides it for a single command. Learnings, the
#: private venv and the OS secret store entries stay shared (the secret is keyed by URL + username, so it already supports many).
#: With no active profile the old flat layout (files directly in AA_HOME) is used, so existing installs keep working until migrated.
PROFILES_DIR = AA_HOME / "profiles"
ACTIVE_FILE = AA_HOME / "active_profile"
ENV_PROFILE = "AA_PROFILE"
_NICKNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")
#: What belongs to one Control Room (moved into a profile folder when an old flat setup is migrated).
_PER_PROFILE = ("config.json", "profile.json", "catalog", "reference")


def valid_nickname(name) -> bool:
    return isinstance(name, str) and bool(_NICKNAME_RE.match(name))


def _check_nickname(name) -> str:
    if not valid_nickname(name):
        raise ValueError("A nickname is 1-40 letters, digits, '-' or '_', starting with a letter or digit (e.g. 'dev' or 'acme-prod').")
    return name


def profile_home(name: str | None = None) -> Path:
    """The folder holding one profile's files; with no name, the old flat folder."""
    return PROFILES_DIR / _check_nickname(name) if name else AA_HOME


def list_profiles() -> list:
    try:
        return sorted(p.name for p in PROFILES_DIR.iterdir() if p.is_dir() and valid_nickname(p.name))
    except OSError:
        return []


def active_profile_name() -> str | None:
    """The profile in use: AA_PROFILE if set, else the one saved by `use`, else None (old flat layout)."""
    name = os.environ.get(ENV_PROFILE, "").strip()
    if valid_nickname(name):
        return name
    try:  # an unset or invalid AA_PROFILE is ignored, never used as a path
        name = ACTIVE_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return name if valid_nickname(name) else None


def use_profile(name: str) -> str:
    """Make `name` the profile every later command uses. It must already exist."""
    _check_nickname(name)
    if name not in list_profiles():
        raise ValueError(f"No profile named '{name}'. Saved profiles: {', '.join(list_profiles()) or 'none'}.")
    AA_HOME.mkdir(parents=True, exist_ok=True)
    ACTIVE_FILE.write_text(name, encoding="utf-8")
    return name


def migrate_flat_to_profile(nickname: str) -> list:
    """Move an old single-connection setup (config.json, profile.json, catalog/, reference/ directly in AA_HOME) into
    profiles/<nickname>/ and make it active. The token cache is dropped (it is short-lived). Nothing is overwritten.
    Returns the names moved."""
    _check_nickname(nickname)
    dest = PROFILES_DIR / nickname
    moved = []
    for name in _PER_PROFILE:
        src = AA_HOME / name
        if src.exists() and not (dest / name).exists():
            dest.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest / name))
            moved.append(name)
    (AA_HOME / "token_cache.json").unlink(missing_ok=True)
    if moved:
        raw = _read_raw(str(dest / "config.json"))
        if raw and not raw.get("nickname"):
            _write_config({**raw, "nickname": nickname}, str(dest / "config.json"))
        use_profile(nickname)
    return moved


ACTIVE_NAME = active_profile_name()
#: Where this process reads and writes per-Control-Room files. Resolved once at import: one command, one profile.
ACTIVE_HOME = PROFILES_DIR / ACTIVE_NAME if ACTIVE_NAME else AA_HOME
CATALOG_DIR = ACTIVE_HOME / "catalog"
DEFAULT_CONFIG_PATH = str(ACTIVE_HOME / "config.json")

REQUIRED_KEYS = ("base_url", "username", "api_key")

#: How the user signs in. The stored secret keeps the name `api_key` for every method (so older saved logins keep working); `auth_method`
#: says what it is. A Community Edition Control Room has no API keys, so it signs in with the account password.
AUTH_METHODS = ("api_key", "password")
DEFAULT_AUTH_METHOD = "api_key"
_ENV_BY_METHOD = {"api_key": secret_store.ENV_KEY, "password": secret_store.ENV_PASSWORD}


def _env_name(config: dict) -> str:
    return _ENV_BY_METHOD.get(config.get("auth_method") or DEFAULT_AUTH_METHOD, secret_store.ENV_KEY)


STORAGE_MARKER = "api_key_storage"  # which secure store holds the key; absent means the key is in this file


def _read_raw(path: str | None) -> dict:
    try:
        with open(path or DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def key_storage(path: str | None = None) -> str:
    """Where the API key lives: "env", a secure store's name (e.g. "keychain"), "file" (plaintext, owner-only), or "none"."""
    raw = _read_raw(path)
    if os.environ.get(_env_name(raw), "").strip():
        return "env"
    return raw.get(STORAGE_MARKER) or ("file" if raw.get("api_key") else "none")


def load_config(path: str | None = None, backend="default") -> dict:
    """The saved connection, with `api_key` filled in from wherever it lives (environment, secure store or the file)."""
    config = _read_raw(path)
    if config.get("base_url") and config.get("username"):
        config.setdefault("auth_method", DEFAULT_AUTH_METHOD)
        env = os.environ.get(_env_name(config), "").strip()
        if env:
            config["api_key"] = env
        elif "api_key" not in config and config.get(STORAGE_MARKER) not in (None, "file"):
            key = secret_store.fetch_key(config["base_url"], config["username"], backend=backend, env_name=_env_name(config))
            if key:
                config["api_key"] = key
    return config


def _write_config(config: dict, path: str | None) -> None:
    target = Path(path or DEFAULT_CONFIG_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(config, indent=2))
    os.chmod(target, 0o600)  # owner read/write only, whether or not the key is inside


def save_config(config: dict, path: str | None = None, backend="default") -> str:
    """Save the connection. The API key goes to the OS secret store when one works (verified by reading it back) and
    is then left OUT of the file; otherwise it stays in the 0600 file. Returns where it went: a store name, or "file".

    The OS store is used by default only for the real config location -- an explicit `path` (tests, scratch copies)
    stays file-only unless a `backend` is passed on purpose."""
    missing = [k for k in REQUIRED_KEYS if k not in config]
    if missing:
        raise ValueError(f"Config is missing required key(s): {missing}")
    nickname = config.get("nickname")
    if nickname:
        _check_nickname(nickname)
        if path is None:  # a nicknamed login goes to its own profile folder, and the OS secret store still applies
            path = str(PROFILES_DIR / nickname / "config.json")
            if backend == "default":
                backend = secret_store.default_backend()
    if config.get("auth_method", DEFAULT_AUTH_METHOD) not in AUTH_METHODS:
        raise ValueError("auth_method must be one of: " + ", ".join(AUTH_METHODS))

    if backend == "default":
        backend = secret_store.default_backend() if path is None else None
    stored_in = secret_store.store_key(config["base_url"], config["username"], config["api_key"], backend=backend)
    clean = {k: v for k, v in config.items() if k != STORAGE_MARKER}
    if stored_in:
        clean.pop("api_key")
        clean[STORAGE_MARKER] = stored_in
    _write_config(clean, path)
    if nickname and Path(path) == PROFILES_DIR / nickname / "config.json":
        use_profile(nickname)  # onboarding a profile makes it the one in use
    return stored_in or "file"


def secure_existing_key(path: str | None = None, backend="default") -> str | None:
    """Move a key that is sitting in the config file into the OS secret store. The file is only rewritten after the
    store has proven it can hand the key back. Returns the store's name, or None if nothing was moved."""
    raw = _read_raw(path)
    if not raw.get("api_key") or not raw.get("base_url") or not raw.get("username"):
        return None
    stored_in = secret_store.store_key(raw["base_url"], raw["username"], raw["api_key"], backend=backend)
    if not stored_in:
        return None
    raw.pop("api_key")
    raw[STORAGE_MARKER] = stored_in
    _write_config(raw, path)
    return stored_in


# ---------------------------------------------------------------- per-user profile (preferences, not secrets)
PROFILE_PATH = ACTIVE_HOME / "profile.json"


def load_profile(path: str | None = None) -> dict:
    """Non-secret preferences chosen during onboarding and refined as the user works: default build folder,
    their own connected device + run-as user id (the only machine TaskBots are ever run on), a safe test email
    address, a naming prefix, where new projects are filed (`default_folder_path`, or `project_path_pattern` such as
    "Bots\\{Region}\\{Department}"), etc. Lives next to config.json; survives plugin updates."""
    try:
        with open(path or PROFILE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_profile(profile: dict, path: str | None = None, replace: bool = False) -> None:
    """Save preferences, MERGING into what is already stored (so a later call that sets one field never wipes the others).
    Pass replace=True to overwrite the whole profile; set a key to None to remove it."""
    target = Path(path or PROFILE_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    merged = dict(profile) if replace else {**load_profile(str(target)), **profile}
    merged = {k: v for k, v in merged.items() if v is not None}
    target.write_text(json.dumps(merged, indent=2))
