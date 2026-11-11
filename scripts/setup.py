"""
setup.py -- "doctor" for a workstation: tells you (and the onboarding skill) exactly what is and isn't ready.

  python3 scripts/setup.py check            # human-readable report + a final JSON line; exit 0 if ready to build
  python3 scripts/setup.py install-deps     # pip install the one dependency (requests) for THIS python
  python3 scripts/setup.py secure-key       # move an API key out of the config file into the OS secret store
  python3 scripts/setup.py reset [--yes]    # forget the saved connection + key so onboarding starts over (preview without --yes)

It never prints secrets. Safe to run any time (first thing every session is fine). Works even before `requests`
is installed, which is the point.
"""

from __future__ import annotations
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts._deps import VENV, requests_available, venv_python_tag  # noqa: E402
from scripts.config import AA_HOME, ACTIVE_HOME, ACTIVE_NAME, LEGACY_HOME, list_profiles, _read_raw, key_storage, load_config, load_profile, secure_existing_key  # noqa: E402
from scripts.secret_store import default_backend, forget_key  # noqa: E402

MIN_PY = (3, 9)
_STORE_NAMES = {"keychain": "macOS Keychain", "secret-service": "system keyring", "dpapi": "Windows protected store"}


def plugin_version() -> str:
    try:
        return json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
    except Exception:
        return "unknown"


def check(try_auth: bool = True) -> dict:
    r = {"plugin_version": plugin_version(), "python": sys.version.split()[0], "python_ok": sys.version_info >= MIN_PY,
         "python_executable": sys.executable, "requests_installed": requests_available(),
         "home": str(AA_HOME), "active_profile": ACTIVE_NAME, "profiles": list_profiles(),
         "legacy_flat_setup": ACTIVE_NAME is None and (AA_HOME / "config.json").exists()}
    cfg = load_config()
    r["config_present"] = all(k in cfg for k in ("base_url", "username", "api_key"))
    r["control_room"] = cfg.get("base_url")
    r["key_storage"] = key_storage()
    r["auth_method"] = cfg.get("auth_method") or "api_key"
    r["key_advice"] = ("run: python3 scripts/setup.py secure-key  (moves your saved login secret out of a plain file into "
                       "your system's secret store)") if r["key_storage"] == "file" and default_backend() else None
    r["auth_ok"], r["auth_error"] = None, None
    if r["config_present"] and r["requests_installed"] and try_auth:
        try:
            from scripts.aa_client import AAClient
            AAClient.from_config().authenticate()
            r["auth_ok"] = True
        except Exception as e:  # 401 = bad/expired key; connection error = URL/network
            r["auth_ok"], r["auth_error"] = False, f"{type(e).__name__}: {str(e)[:160]}"
    cat = ACTIVE_HOME / "catalog"
    files = list(cat.glob("*.json")) if cat.exists() else []
    r["catalog_packages"] = len(files)
    r["catalog_age_days"] = round((time.time() - max(f.stat().st_mtime for f in files)) / 86400, 1) if files else None
    prof = load_profile()
    r["profile"] = {k: prof.get(k) for k in ("default_folder_path", "run_as_user_id", "test_email") if prof.get(k)}
    log = AA_HOME / "learnings.jsonl"
    r["local_learnings"] = sum(1 for _ in open(log)) if log.exists() else 0
    r["ready_to_build"] = bool(r["python_ok"] and r["requests_installed"] and r["config_present"] and r["auth_ok"] and files)
    r["next_step"] = (
        "install Python 3.9+ (python.org), open a NEW terminal window, and re-run" if not r["python_ok"] else
        "run: python3 scripts/setup.py install-deps" if not r["requests_installed"] else
        f"the saved {'password' if r['auth_method'] == 'password' else 'API key'} is no longer in the {r['key_storage']} -- re-run onboarding step 1 with {'your password' if r['auth_method'] == 'password' else 'a fresh key'}"
        if not r["config_present"] and cfg.get("api_key_storage") not in (None, "file") else
        "run the onboarding skill (/aa-code-ce:onboarding)" if not r["config_present"] else
        ("password rejected (was it changed?) or Control Room unreachable -- re-run onboarding step 1-2" if r["auth_method"] == "password"
         else "API key rejected or Control Room unreachable -- re-run onboarding step 1-2 with a fresh key") if r["auth_ok"] is False else
        "run the onboarding skill to build the catalog" if not files else "ready")
    return r


LOCK_FILE = ROOT / "requirements.lock"


def pip_install(python: str) -> int:
    """Install `requests` with `python -m pip`. Uses the hash-locked requirements.lock (pip refuses any file whose hash
    differs); if that cannot be installed here (an internal package mirror that re-packs files, say) it falls back to a
    plain install and says so, rather than leaving the user without the dependency."""
    base = [python, "-m", "pip", "install", "--quiet"]
    if LOCK_FILE.exists():
        rc = subprocess.call([*base, "--require-hashes", "-r", str(LOCK_FILE)])
        if rc == 0:
            return 0
        print("Could not install from the hash-locked requirements.lock; installing requests without hash verification.")
    return subprocess.call([*base, "requests>=2.31"])


def install_deps() -> int:
    """Make `requests` importable. Tries a normal pip install; if the interpreter is 'externally managed' (PEP 668:
    Homebrew/Debian) or pip is blocked, builds a private venv under ~/.aa-code-ce/venv instead -- the scripts
    find it automatically, nothing to activate."""
    if requests_available():
        print("requests is already available")
        return 0
    rc = pip_install(sys.executable)
    if rc == 0 and requests_available():
        print("installed requests")
        return 0
    stale = venv_python_tag()
    if stale and stale != f"python{sys.version_info.major}.{sys.version_info.minor}":
        # A venv built by a different Python (e.g. the installer found 3.12 but `python3` is 3.9) is useless to this one.
        print(f"The private environment was built for {stale}, but this is Python {sys.version_info.major}.{sys.version_info.minor}; rebuilding it.")
        shutil.rmtree(VENV, ignore_errors=True)
    print("Creating a private environment at", VENV)
    subprocess.check_call([sys.executable, "-m", "venv", str(VENV)])
    py = VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    rc = pip_install(str(py))
    if rc != 0 or not requests_available():
        print("Could not install requests. Try:", sys.executable, "-m venv", VENV, "&&", py, "-m pip install requests")
        return 1
    print("installed requests into", VENV)
    return 0


# What `reset` removes from ~/.aa-code-ce/. Learnings (learnings.jsonl, submitted.json) and the private Python
# environment (venv) are deliberately NOT here: they are not secrets, and the venv is slow to rebuild.
_RESET_FILES = ("config.json", "token_cache.json", "hook_state.json", "profile.json")
_RESET_DIRS = ("catalog", "secrets")  # secrets/ holds the Windows protected-store blobs


def reset_connection(home: Path = None, confirmed: bool = False, backend="default") -> dict:
    """Forget the saved Control Room connection and API key so onboarding runs again from scratch.

    Removes the key from the OS secret store, the config file (and any old backup copies of it), the token cache, the
    profile and the command catalog. Keeps the learnings. Without `confirmed` it only reports what it would remove."""
    home = Path(home) if home is not None else ACTIVE_HOME  # only the active profile is forgotten
    remove = [n for n in _RESET_FILES if (home / n).exists()]
    remove += sorted(p.name for p in home.glob("config.json.*")) if home.exists() else []
    remove += sorted(p.name for p in home.glob("*.bak")) if home.exists() else []
    remove += [n for n in _RESET_DIRS if (home / n).exists()]
    remove = list(dict.fromkeys(remove))
    raw = _read_raw(str(home / "config.json"))
    in_store = bool(raw.get("base_url") and raw.get("username"))
    plan = {"remove": remove, "key_store": in_store, "done": False}
    if LEGACY_HOME.exists() and LEGACY_HOME != home:
        plan["legacy_home"] = str(LEGACY_HOME)   # the folder from before the rename is not touched here
    if not confirmed:
        return plan
    if in_store:
        forget_key(raw["base_url"], raw["username"], backend=backend)
    for name in remove:
        target = home / name
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        else:
            target.unlink(missing_ok=True)
    plan["done"] = True
    return plan


def _reset(argv: list) -> int:
    plan = reset_connection(confirmed="--yes" in argv, backend=default_backend())
    if not plan["done"]:
        print("This would forget your saved Control Room connection so onboarding can run again:")
        for name in plan["remove"] or ["(nothing saved here)"]:
            print(f"  - {name}")
        if plan["key_store"]:
            print("  - the API key in your computer's secret store (if there is one)")
        print(f"Kept: your local learnings and the private Python environment, in {AA_HOME}.")
        if plan.get("legacy_home"):
            print(f"Not touched: the folder from before the rename, {plan['legacy_home']}. Delete it yourself if you want a clean slate.")
        print("Run it for real with:  python3 scripts/setup.py reset --yes")
        return 0
    print("Done: the saved connection and API key are gone.")
    print("Next: generate a new API key in Control Room (profile menu -> API key) and revoke the old one (if you signed in with a password, change it),")
    print("then run /aa-code-ce:onboarding in Claude Code.")
    return 0


def main(argv=None) -> int:
    cmd = (argv or sys.argv[1:] or ["check"])[0]
    if cmd == "reset":
        return _reset(list(argv or sys.argv[1:]))
    if cmd == "install-deps":
        return install_deps()
    if cmd == "secure-key":
        where = secure_existing_key()
        if where:
            print(f"Done: your API key is now in the {_STORE_NAMES.get(where, where)} and has been removed from the config file.")
            print("If that file was ever copied, synced or backed up, generate a new key in Control Room and re-run onboarding.")
            return 0
        print("Nothing changed: either the key is already in a secure store, or this machine has no usable one "
              "(the key then stays in the owner-only config file).")
        return 1
    r = check()
    mark = lambda ok: "OK  " if ok else ("--  " if ok is None else "FAIL")
    print(f"AA Code CE v{r['plugin_version']}")
    print(f"  {mark(r['python_ok'])} Python {r['python']} (need {MIN_PY[0]}.{MIN_PY[1]}+)  [{r['python_executable']}]")
    print(f"  {mark(r['requests_installed'])} 'requests' installed")
    if r["active_profile"] or r["profiles"]:
        print(f"  --   profile in use: {r['active_profile'] or 'none'}   (saved: {', '.join(r['profiles']) or 'none'};  switch with: python3 scripts/profiles.py use <nickname>)")
    elif r["legacy_flat_setup"]:
        print("  --   one unnamed connection. To add more Control Rooms, name it first: python3 scripts/profiles.py migrate <nickname>")
    print(f"  {mark(r['config_present'])} Control Room connection saved ({r['control_room'] or 'none'})")
    print(f"  {mark(None if r['key_storage'] == 'none' else r['key_storage'] in _STORE_NAMES or r['key_storage'] == 'env')} {'Password' if r['auth_method'] == 'password' else 'API key'} kept in: "
          f"{_STORE_NAMES.get(r['key_storage'], r['key_storage'])}" + (f"  -- {r['key_advice']}" if r['key_advice'] else ""))
    print(f"  {mark(r['auth_ok'])} Control Room login works" + (f"  -- {r['auth_error']}" if r['auth_error'] else ""))
    print(f"  {mark(bool(r['catalog_packages']))} command catalog: {r['catalog_packages']} packages"
          + (f", {r['catalog_age_days']} days old" if r['catalog_age_days'] is not None else ""))
    print(f"  --   profile: {r['profile'] or 'not set'};  local learnings: {r['local_learnings']}")
    print(f"NEXT: {r['next_step']}")
    print(json.dumps(r))
    return 0 if r["ready_to_build"] else 1


if __name__ == "__main__":
    sys.exit(main())
