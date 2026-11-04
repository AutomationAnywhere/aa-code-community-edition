"""
entitlements.py -- what this user can actually build in this Control Room, found out rather than assumed.

Four kinds of evidence, strongest first:
  1. a SMOKE TEST: the plugin builds a tiny throw-away asset and removes it; the tenant accepted or refused it.
  2. the user's own WORD (attestation): "yes, I can build agents" / "no, we are not licensed for that".
  3. the LICENCE (License API) plus the user's ROLE (their own permissions): an inference, shown as "likely".
  4. nothing readable: "unknown" -- never assumed either way.

Not every user may read the licence or their own role, so every read here can come back empty without raising.

  python3 scripts/entitlements.py check                     # read the licence + role, save, print the verdicts
  python3 scripts/entitlements.py show                      # print what is saved (no tenant call)
  python3 scripts/entitlements.py attest ai_agent yes|no    # record what the user says
  python3 scripts/entitlements.py smoke ai_agent passed|refused "what happened"
"""

from __future__ import annotations
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.config import load_profile, save_profile  # noqa: E402

CAPABILITIES = ("process", "taskbot", "api_task", "ai_skill", "ai_agent")
_LABELS = {"process": "Processes", "taskbot": "TaskBots", "api_task": "API Tasks", "ai_skill": "AI Skills", "ai_agent": "AI Agents"}
USABLE = ("confirmed", "attested", "likely")
NEEDS_CONFIRMATION = ("likely", "unlikely", "unknown")


def _ev(state: str, basis: str, confidence: str = "stated", note: str = "") -> dict:
    return {"state": state, "basis": basis, "confidence": confidence, "note": note}


# ---------------------------------------------------------------- licence
def _metric(products, product_name: str, metric: str):
    """(purchased, available) for one metric of one product, summed over every entry of that product; None if absent."""
    found = None
    for p in products:
        if p.get("name") != product_name:
            continue
        for m in p.get("productMetrics") or []:
            if m.get("name") == metric:
                bought, left = (found or (0, 0))
                found = (bought + (m.get("purchasedCount") or 0), left + (m.get("availableCount") or 0))
    return found


def licence_evidence(products: list | None, features: list | None) -> dict:
    """Per capability: does the LICENCE allow it? `products` is the License API product list (None = unreadable); `features` is the
    user's own `licenseFeatures` (None = unreadable)."""
    out = {}
    # AI skills and agents run on AI automation credits (the rule stated by the product owner; stated, not inferred).
    if products is None:
        for cap in ("ai_skill", "ai_agent"):
            out[cap] = _ev("unknown", "the licence list could not be read by this account")
    else:
        credits = _metric(products, "AutomationCredits", "AIAutomationCredits")
        for cap in ("ai_skill", "ai_agent"):
            if credits and credits[0] > 0:
                out[cap] = _ev("yes", "the tenant has AI automation credits",
                               note="" if credits[1] > 0 else "none left: the credits are used up")
            else:
                out[cap] = _ev("no", "the tenant has no AI automation credits")
    # Processes (the Process / AARI product) and API Tasks (API-as-a-service): the product names are an inference.
    for cap, product_name, label in (("process", "AutomationAnywhereRoboticInterface", "the process product"),
                                     ("api_task", "APIAsService", "the API task product")):
        if products is None:
            out[cap] = _ev("unknown", "the licence list could not be read by this account", "inferred")
        elif any(p.get("name") == product_name for p in products):
            out[cap] = _ev("yes", f"{label} is licensed ({product_name})", "inferred")
        else:
            out[cap] = _ev("no", f"{label} is not on the licence ({product_name})", "inferred")
    # TaskBots are built by a user holding the DEVELOPMENT licence.
    if features is None:
        out["taskbot"] = _ev("unknown", "this account's own licence features could not be read")
    elif "DEVELOPMENT" in features:
        out["taskbot"] = _ev("yes", "this account holds the DEVELOPMENT licence")
    else:
        out["taskbot"] = _ev("no", "this account has no DEVELOPMENT licence (it has: " + (", ".join(features) or "none") + ")")
    return out


# ---------------------------------------------------------------- role
_PROCESS_PERMS = {("process", "viewandmanageallprocess"), ("process", "viewandmanagemyfoldersprocess")}
_MODEL_PERM = ("modelconnections", "viewmodelconnections")
_AGENT_PERM = ("agentconnections", "viewagentconnections")
_REPO_PERMS = {("repositorymanager", "view"), ("repositorymanager", "createfolders")}


def role_evidence(permissions: list | None) -> dict:
    """Per capability: does the user's ROLE look able to build it? `permissions` is the `permissions` list of their own record (None =
    unreadable). A role hint is weaker than a smoke test: some rights are per folder and do not show here."""
    if permissions is None:
        return {cap: _ev("unknown", "this account cannot read its own role", "weak") for cap in CAPABILITIES}
    have = {(p.get("resourceType"), p.get("action")) for p in permissions}
    out = {}

    def judge(cap, ok, yes, no):
        out[cap] = _ev("yes" if ok else "no", yes if ok else no, "weak")

    judge("process", bool(have & _PROCESS_PERMS), "the role can view and manage Processes", "the role has no Process management permission")
    judge("ai_skill", _MODEL_PERM in have, "the role can view model connections", "the role cannot view model connections")
    judge("ai_agent", _MODEL_PERM in have and _AGENT_PERM in have, "the role can view model and agent connections",
          "the role lacks " + ("agent" if _MODEL_PERM in have else "model and agent") + " connections")
    for cap in ("taskbot", "api_task"):
        judge(cap, bool(have & _REPO_PERMS), "the role can use the bot repository", "the role has no bot repository permission")
    return out


# ---------------------------------------------------------------- the verdict
def verdict(licence: dict, role: dict, smoke: dict | None = None, attested: bool | None = None) -> dict:
    """One capability's state: confirmed | attested | likely | unlikely | unavailable | unknown, with the reason in plain words."""
    lic, rol = licence["state"], role["state"]
    base = {"licence": licence, "role": role, "smoke": smoke, "attested": attested}
    if smoke is not None:
        if smoke["ok"]:
            return {**base, "state": "confirmed", "reason": f"built and removed a test asset: {smoke.get('detail', '')}".strip(": ")}
        return {**base, "state": "unavailable", "reason": f"the Control Room refused a test build: {smoke.get('detail', '')}".strip(": ")}
    if attested is True:
        return {**base, "state": "attested", "reason": "you said you can build this (not yet tested)"}
    if attested is False:
        return {**base, "state": "unavailable", "reason": "you said you cannot build this"}
    if "no" in (lic, rol):
        why = [e["basis"] for e in (licence, role) if e["state"] == "no"]
        return {**base, "state": "unlikely", "reason": "; ".join(why)}
    if lic == "yes":
        return {**base, "state": "likely", "reason": licence["basis"] + ("" if rol == "yes" else "; role not checked")}
    return {**base, "state": "unknown", "reason": "nothing readable says either way"}


def usable(state: str) -> bool:
    return state in USABLE


def needs_confirmation(state: str) -> bool:
    """True when the state is only an inference or a gap: the plugin should ask the user and/or smoke-test it."""
    return state in NEEDS_CONFIRMATION


def assess(saved: dict | None) -> dict:
    """Verdicts for every capability from the saved `entitlements` block (missing parts count as unknown)."""
    saved = saved or {}
    unknown = _ev("unknown", "not checked yet")
    return {cap: verdict((saved.get("licence") or {}).get(cap, unknown), (saved.get("role") or {}).get(cap, unknown),
                         (saved.get("smoke") or {}).get(cap), (saved.get("attested") or {}).get(cap)) for cap in CAPABILITIES}


# ---------------------------------------------------------------- gathering and saving
def _try(fn):
    """The value, or None when the call is denied or fails: a read that cannot be made is 'unknown', never a crash."""
    try:
        return fn()
    except Exception:
        return None


def refresh(client, path: str | None = None) -> dict:
    """Read the licence and the user's own record, save the evidence in the profile (keeping any smoke results and attestations
    already there) and return the verdicts."""
    products = _try(client.license_products)
    user = _try(client.my_user_record)
    saved = dict(load_profile(path).get("entitlements") or {})
    saved.update({"checked_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                  "licence": licence_evidence(products, None if user is None else user.get("licenseFeatures")),
                  "role": role_evidence(None if user is None else user.get("permissions"))})
    details = _try(client.license_details)
    if details:
        saved["licence_details"] = {k: details.get(k) for k in ("type", "licenseMode", "expirationDate") if k in details}
    save_profile({"entitlements": saved}, path)
    return assess(saved)


def _check_cap(cap: str) -> None:
    if cap not in CAPABILITIES:
        raise ValueError(f"unknown capability {cap!r}; use one of: " + ", ".join(CAPABILITIES))


def _update(key: str, cap: str, value, path) -> None:
    _check_cap(cap)
    saved = dict(load_profile(path).get("entitlements") or {})
    saved[key] = {**(saved.get(key) or {}), cap: value}
    save_profile({"entitlements": saved}, path)


def record_smoke(cap: str, ok: bool, detail: str = "", path: str | None = None) -> None:
    """Record the outcome of a smoke test: the tenant accepted (ok) or refused the throw-away build."""
    _update("smoke", cap, {"ok": bool(ok), "detail": detail, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}, path)


def record_attestation(cap: str, value: bool, path: str | None = None) -> None:
    """Record what the user says they can build. Never overrides a smoke test."""
    _update("attested", cap, bool(value), path)


_SMOKE_DESCRIPTION = "Throw-away check made by the AA Automation Builder to see whether this account may create this kind of file. Safe to delete."
_REFUSED = (401, 402, 403)       # permission or licence answers; anything else (500, timeouts) says nothing about entitlement


def smoke_test(client, cap: str, folder_id: str, platform: str = "windows", path: str | None = None) -> dict:
    """Create an empty throw-away file of this kind in `folder_id`, remove it, and record whether the Control Room accepted it.

    A refusal (401/402/403) is recorded with the server's own words. A server or network failure is raised and records nothing: it says
    nothing about what the user may build. This proves the account may CREATE the file type; some limits (for example API Task
    allocations) only bite later, at save or run time."""
    import requests
    _check_cap(cap)
    target = "taskbot_macos" if cap == "taskbot" and platform == "macos" else "taskbot_windows" if cap == "taskbot" else cap
    name = f"_aa_smoke_{cap}_{int(time.time())}"
    try:
        file_id = client.create_bot(name, _SMOKE_DESCRIPTION, folder_id, target)
    except requests.HTTPError as e:
        status = getattr(getattr(e, "response", None), "status_code", None)
        if status not in _REFUSED:
            raise
        result = {"ok": False, "detail": str(e)[:300]}
    else:
        try:
            client.delete_file(file_id)
            detail = "created a test file and removed it"
        except Exception as e:
            detail = f"created a test file but could not remove it, so delete {name} by hand ({str(e)[:120]})"
        result = {"ok": True, "detail": detail}
    record_smoke(cap, result["ok"], result["detail"], path)
    return result


def current(path: str | None = None) -> dict:
    """The saved verdicts, without calling the tenant."""
    return assess(load_profile(path).get("entitlements"))


# ---------------------------------------------------------------- Process first
def solution_shape(verdicts: dict) -> dict:
    """How a new solution should be structured. With Processes available, EVERY solution is a Process that calls TaskBots / API Tasks
    (even a simple one), and growing a solution means growing the Process. Without them the plugin builds the workers on their own and
    says what a Process would add; if Process access is merely unproven it asks (and smoke-tests) first."""
    state = verdicts["process"]["state"]
    workers = [c for c in ("taskbot", "api_task") if usable(verdicts[c]["state"])]
    if usable(state):
        return {"wrapper": "process", "workers": workers, "confirm_first": None,
                "note": "Build a Process that calls the " + " / ".join(_LABELS[c] for c in workers or ("TaskBot", "API Task"))
                        + " doing the work; extend the solution by extending the Process."}
    out = {"wrapper": None, "workers": workers, "confirm_first": "process" if needs_confirmation(state) else None,
           "note": "Processes are not available to this user, so build the worker on its own. A Process would add forms, approvals, "
                   "branching and one place to extend the solution; ask an admin about Process access."}
    return out


# ---------------------------------------------------------------- command line
def _print(verdicts: dict) -> None:
    for cap in CAPABILITIES:
        v = verdicts[cap]
        print(f"  {v['state']:<11} {_LABELS[cap]:<10} {v['reason']}" + (f"  [{v['licence']['note']}]" if v["licence"].get("note") else ""))


def main(argv=None) -> int:
    args = list(argv if argv is not None else sys.argv[1:]) or ["show"]
    cmd = args[0]
    if cmd == "check":
        from scripts.aa_client import AAClient
        client = AAClient.from_config()
        client.authenticate()
        verdicts = refresh(client)
    elif cmd == "show":
        verdicts = current()
    elif cmd == "attest" and len(args) == 3 and args[2] in ("yes", "no"):
        record_attestation(args[1], args[2] == "yes")
        verdicts = current()
    elif cmd == "test" and len(args) == 2:
        # Builds and removes a throw-away file in the user's default folder. Only run this after the user said yes.
        from scripts.aa_client import AAClient
        profile = load_profile()
        client = AAClient.from_config()
        folder_id = client.ensure_folder(profile.get("default_folder_path") or "Bots\\Claude")
        platform = "macos" if "MAC" in str(profile.get("device_host_type", "")).upper() else "windows"
        print(smoke_test(client, args[1], folder_id, platform))
        verdicts = current()
    elif cmd == "smoke" and len(args) >= 3 and args[2] in ("passed", "refused"):
        record_smoke(args[1], args[2] == "passed", " ".join(args[3:]))
        verdicts = current()
    else:
        print(__doc__)
        return 2
    _print(verdicts)
    print(json.dumps({c: v["state"] for c, v in verdicts.items()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
