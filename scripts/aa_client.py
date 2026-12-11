"""Client for the confirmed live Automation Anywhere Control Room endpoints."""

from __future__ import annotations
import json
import os
import re
import time
from urllib.parse import urlsplit

try:
    import requests
except ImportError:  # e.g. PEP 668 Pythons: setup.py install-deps puts it in a private venv
    from scripts._deps import use_private_site_packages

    use_private_site_packages()
    import requests

from scripts.config import AA_HOME, load_config

#: Same per-machine home as scripts/config.py's AA_HOME -- see that
#: module's comment for why this can't default to a plugin-relative or
#: cwd-relative path.
DEFAULT_TOKEN_CACHE_PATH = str(AA_HOME / "token_cache.json")

#: A TaskBot's platform ("Platform = macOS/Windows" in the Control Room UI) is NOT part of its content: it is the
#: file's INTENDED_TARGET tag, set only when the file is created and a "restricted tag" afterwards (changing it
#: answers 400 repository.exception.restricted.tags). Omitting it silently creates a Windows bot.
_INTENDED_TARGET_BY_TARGET = {
    "taskbot_windows": "WINDOWS",
    "taskbot_macos": "MAC_OS",
}

#: Targets whose content is a bot (nodes, variables, packages): the ones scripts/preflight.py can check before a save.
_BOT_TARGETS = ("api_task", "taskbot_windows", "taskbot_macos")

_CONTENT_TYPE_BY_TARGET = {
    "api_task": "application/vnd.aa.headlessbot",
    "taskbot_windows": "application/vnd.aa.taskbot",
    "taskbot_macos": "application/vnd.aa.taskbot",
    # Non-node-graph assets (see capabilities/ai-skill/references/ai-skills.md and capabilities/ai-agent/references/ai-agents.md)
    "ai_skill": "application/vnd.aa.prompt",
    "ai_agent": "application/vnd.aa.aiagent",
    # Control Room Process Composer files (see capabilities/process/ROLE.md and scripts/forms.py)
    "form": "application/vnd.aa.form",
    "process": "application/vnd.aa.workflow",
}

#: Every Control Room call gets a bounded timeout so a hung connection can
#: never wedge a bot build indefinitely.
_PACKAGE_TIMEOUT_SECONDS = 120
_HTTP_TIMEOUT_SECONDS = 30


def _raise_for_status(resp) -> None:
    """raise_for_status, but keep the server's explanation: the status line alone names only the URL, and the reason
    ("incompatible content", "must match pattern [^<>]*") is in the body."""
    try:
        resp.raise_for_status()
    except requests.HTTPError as e:
        body = resp.text if isinstance(resp.text, str) else ""
        if not body.strip():
            raise
        raise requests.HTTPError(f"{e} -- {body.strip()[:500]}", response=resp) from e

#: Fallback used when the auth response's ttlSeconds is 0, missing, or not a
#: parseable number -- confirmed against a real Control Room response, whose
#: ttlSeconds ("0") doesn't mean "expires immediately."
# The server reports ttlSeconds "0" (no real TTL) and its tokens in fact expire well within an hour (seen: 401s on a token cached
# less than an hour earlier), so assume a short life; re-authenticating is cheap.
_DEFAULT_TOKEN_TTL_SECONDS = 900

#: Activity statuses that mean "still running" for poll_activity -- any
#: other status is treated as terminal (success or failure alike; the
#: caller/run_and_capture_output decides which terminal statuses count as
#: success). Confirmed live (this session's MarketcheckListingsFetch/
#: EbayListingsFetch v4-deploy runs): a fresh deployment starts at
#: "QUEUED", moves through "UPDATE" while running (not "RUNNING" --
#: confirmed the literal string is "UPDATE"), and ends at "COMPLETED".
_ACTIVITY_IN_PROGRESS_STATUSES = {"QUEUED", "PENDING_EXECUTION", "UPDATE", "RUNNING"}


class FileCloneReadOnlyError(Exception):
    """A PUT to /content was refused with `repository.file.clone.edit.failure`
    ("File clone cannot be changed"). The file's `botStatus` is CLONED -- a
    read-only copy -- so the API cannot edit it. Only a CHECKED_OUT file is
    editable via the API; check the file out in Control Room (a manual step,
    no documented API) or paste the new content in by hand."""


class PathNotFoundError(ValueError):
    """find_file_by_path found nothing at exactly that path (similarly named siblings do not count).
    Subclasses ValueError so older callers that caught the 'ambiguous' ValueError keep working."""


class SelfTestExecutionError(Exception):
    """Raised by AAClient.run_and_capture_output when a deployed bot's
    execution ends in a non-success terminal status, or the run never
    reaches a terminal status within the timeout. Carries whatever detail
    the activity record itself reports, so the caller doesn't have to
    re-fetch it to explain the failure."""


class ConnectorApiError(Exception):
    """A custom-connector call was refused. The message is the Control Room's own ("Package version is blank. ...")."""


def content_type_for_target(target: str) -> str:
    try:
        return _CONTENT_TYPE_BY_TARGET[target]
    except KeyError:
        raise ValueError(
            f"Unknown target {target!r}; must be one of {sorted(_CONTENT_TYPE_BY_TARGET)}"
        ) from None


def _error_text(error: dict | None, fallback: str | None = None) -> str:
    """One readable string for a Control Room run error. `message` is only the headline ("There was a problem at
    line 17"); the actual cause ("Unable to fetch values for range ...") is in `details`, so report both."""
    error = error or {}
    parts = [str(error.get(k)).strip() for k in ("message", "details") if error.get(k)]
    text = " -- ".join(" ".join(p.split()) for p in parts)
    return text or (fallback or "no error detail reported")


_LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")


def check_control_room_url(url: str) -> str:
    """Return the URL without a trailing slash, or raise ValueError unless it is https://. The API key and every bot the
    plugin reads would otherwise cross the network unencrypted. Plain http is allowed only for a server on this machine
    (a local test double): the host must be exactly localhost, 127.0.0.1 or ::1."""
    url = (url or "").strip().rstrip("/")
    parts = urlsplit(url)
    if parts.scheme.lower() == "https" and parts.hostname:
        return url
    if parts.scheme.lower() == "http" and (parts.hostname or "").lower() in _LOOPBACK_HOSTS:
        return url
    raise ValueError("The Control Room URL must start with https:// (a key sent over plain http can be read on the network).")


class AAClient:
    def __init__(self, base_url: str, username: str, api_key: str, token_cache_path: str = DEFAULT_TOKEN_CACHE_PATH,
                 auth_method: str = "api_key"):
        """`api_key` is the stored secret: an API key, or the account password when `auth_method` is "password" (Community Edition
        Control Rooms have no API keys)."""
        if auth_method not in ("api_key", "password"):
            raise ValueError("auth_method must be one of: api_key, password")
        self.auth_method = auth_method
        self.base_url = check_control_room_url(base_url)
        self.username = username
        self.api_key = api_key
        self.token_cache_path = token_cache_path
        self._token = None
        self._expires_at = 0.0
        self._load_cached_token()

    @classmethod
    def from_config(cls, path: str | None = None, token_cache_path: str = DEFAULT_TOKEN_CACHE_PATH) -> "AAClient":
        """Build a client from the onboarding-saved per-machine config
        (scripts.config.AA_HOME / "config.json") instead of hardcoding
        credentials at each call site. Raises a clear error (not a bare
        KeyError) if onboarding hasn't been run yet."""
        config = load_config(path)
        missing = [k for k in ("base_url", "username", "api_key") if k not in config]
        if missing:
            raise ValueError(
                f"Config at {path or 'the default per-machine config location'} is missing "
                f"{missing} -- run the automation-anywhere onboarding skill first."
            )
        return cls(
            base_url=config["base_url"],
            username=config["username"],
            api_key=config["api_key"],
            token_cache_path=token_cache_path,
            auth_method=config.get("auth_method", "api_key"),
        )

    def _identity(self) -> str:
        """Who a cached token belongs to. A token is only reused for the same Control Room, user and sign-in method, so switching the
        saved connection to another user never keeps acting as the previous one until the old token expires."""
        return f"{self.base_url}|{self.username}|{self.auth_method}"

    def _load_cached_token(self) -> None:
        try:
            with open(self.token_cache_path) as f:
                cached = json.load(f)
            if cached.get("identity") != self._identity():
                return                      # another user's token, or an old cache that does not say whose it is
            if cached.get("expires_at", 0) > time.time():
                self._token = cached["token"]
                self._expires_at = cached["expires_at"]
        except (FileNotFoundError, json.JSONDecodeError, KeyError):
            pass

    def authenticate(self) -> str:
        if not (self._token and self._expires_at > time.time()):
            self._load_cached_token()
        if self._token and self._expires_at > time.time():
            return self._token

        resp = requests.post(
            f"{self.base_url}/v2/authentication",
            json={"username": self.username, ("password" if self.auth_method == "password" else "apiKey"): self.api_key},
            timeout=_HTTP_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()      # plain on purpose: this is the call that carries the API key or password
        data = resp.json()
        self._token = data["token"]
        # Confirmed against a real /v2/authentication response: ttlSeconds
        # comes back as a STRING (e.g. "0"), not an int -- and "0" doesn't
        # mean "expires immediately", it means this tenant/key combination
        # doesn't hand back a real TTL. Cast defensively and fall back to a
        # sane default for any falsy/unparseable value, rather than treating
        # "0" as "re-authenticate on every single call".
        try:
            ttl_seconds = int(data.get("ttlSeconds") or 0)
        except (TypeError, ValueError):
            ttl_seconds = 0
        self._expires_at = time.time() + (ttl_seconds or _DEFAULT_TOKEN_TTL_SECONDS)

        os.makedirs(os.path.dirname(self.token_cache_path) or ".", exist_ok=True)
        with open(self.token_cache_path, "w") as f:
            json.dump({"token": self._token, "expires_at": self._expires_at, "identity": self._identity()}, f)
        # The cache holds a live bearer token -- owner read/write only.
        os.chmod(self.token_cache_path, 0o600)

        return self._token

    def _headers(self) -> dict:
        return {"X-Authorization": self.authenticate()}

    def request(self, method: str, url: str, **kwargs):
        """One call to the Control Room for scripts that have no named method: adds the auth header and a bounded
        timeout, expands a path ("/v2/...") to the full URL, and on a 401 signs in again once and retries (an expired
        or revoked token in the cache). Returns the response; the caller checks the status. An upload (`files=`) is not
        retried, because its file handle has already been read."""
        if url.startswith("/"):
            url = self.base_url + url
        kwargs.setdefault("timeout", _HTTP_TIMEOUT_SECONDS)
        headers = dict(kwargs.pop("headers", None) or {})
        headers.setdefault("X-Authorization", self.authenticate())
        send = getattr(requests, method.lower())
        resp = send(url, headers=headers, **kwargs)
        if getattr(resp, "status_code", None) == 401 and kwargs.get("files") is None:
            self._token, self._expires_at = None, 0
            try:
                os.remove(self.token_cache_path)          # or authenticate() would read the same stale token back
            except OSError:
                pass
            headers["X-Authorization"] = self.authenticate()
            resp = send(url, headers=headers, **kwargs)
        return resp

    def create_folder(self, folder_name: str, parent_folder_id: str) -> str:
        """POST /v2/repository/folders/{parentFolderId} -- creates a real,
        immediately-usable folder (confirmed live: the response's "folder"
        field comes back true, and a bot can be created inside it right
        away). Found via this Control Room's published Swagger docs
        (<base_url>/swagger/ -> "Repository Management API" ->
        repository-management-api.yaml's `/folders/{folderid}` POST
        operation, `CreateFolderRequest` schema: {"folderName": str}) after
        every plausible guess against /v2/repository/files with a
        "directory" contentType silently produced a broken, uncommitted
        stub instead (folder: false, botStatus: NEW, and any file created
        inside it 404s with "directory.notfound"). If a future endpoint
        guess here starts silently failing the same way, re-check the live
        Swagger docs before guessing further -- every Control Room exposes
        its real, current API shapes there, not just this one endpoint."""
        resp = requests.post(
            f"{self.base_url}/v2/repository/folders/{parent_folder_id}",
            headers=self._headers(),
            json={"folderName": folder_name},
            timeout=_HTTP_TIMEOUT_SECONDS,
        )
        _raise_for_status(resp)
        return resp.json()["id"]

    def create_bot(self, name: str, description: str, parent_folder_id: str, target: str) -> str:
        content_type = content_type_for_target(target)
        body = {
            "contentType": content_type,
            "name": name,
            "description": description,
            "parentFolderId": parent_folder_id,
        }
        if target in _INTENDED_TARGET_BY_TARGET:
            # Must be set here, at creation -- it cannot be changed later (see _INTENDED_TARGET_BY_TARGET).
            body["tags"] = [{"namespace": "INTENDED_TARGET", "value": _INTENDED_TARGET_BY_TARGET[target]}]
        resp = requests.post(
            f"{self.base_url}/v2/repository/files",
            headers=self._headers(),
            json=body,
            timeout=_HTTP_TIMEOUT_SECONDS,
        )
        _raise_for_status(resp)
        return resp.json()["id"]

    def save_bot_content(self, file_id: str, bot_json: dict, target: str = "api_task", has_errors: bool = False,
                         preflight: str = "errors") -> dict:
        """Save an asset's content. For an API Task or TaskBot the content first goes through `scripts.preflight` and a bot
        that would not deploy, would not run or would open broken in the editor is NOT saved: PreflightError lists every
        finding. `preflight="off"` skips the check, for the rare save that must go through as it is (a customer's bot that
        already has an editor error you were not asked to fix); say so when you use it. New builds go through
        `build_flow.build_automation`, which also applies the best-practice checks."""
        if preflight != "off" and target in _BOT_TARGETS and isinstance(bot_json, dict) and isinstance(bot_json.get("nodes"), list):
            self._require_preflight(bot_json, target)
        headers = self._headers()
        headers["Content-Type"] = content_type_for_target(target)
        resp = requests.put(
            f"{self.base_url}/v2/repository/files/{file_id}/content",
            headers=headers,
            params={"hasErrors": "true" if has_errors else "false"},
            data=json.dumps(bot_json),
            timeout=_HTTP_TIMEOUT_SECONDS,
        )
        if resp.status_code == 400 and "clone.edit.failure" in resp.text:
            raise FileCloneReadOnlyError(
                f"File {file_id} is a read-only CLONED copy; check it out in Control Room (or paste the content by hand)."
            )
        _raise_for_status(resp)
        return resp.json()

    @staticmethod
    def _require_preflight(bot_json: dict, target: str) -> None:
        """Raise PreflightError when `bot_json` has an error-level finding. A machine with no catalog cannot check, so it does not block."""
        from scripts.preflight import PreflightError, preflight as run_preflight
        try:
            from scripts.build_catalog import load_catalog
            catalog = load_catalog() or None
        except OSError:
            catalog = None
        if catalog is None:
            return
        report = run_preflight(bot_json, catalog, target=target, only=("error",))
        if report.errors:
            raise PreflightError(report)

    @staticmethod
    def intended_target(file_info: dict) -> str | None:
        """The platform a file was created for ("WINDOWS"/"MAC_OS"), from its INTENDED_TARGET tag; None for
        files that have none (API Tasks, folders). COMPATIBLE_TARGET tags are separate and computed by Control
        Room from the content, so a bot can be compatible with both while intended for one."""
        for t in file_info.get("tags") or []:
            if t.get("namespace") == "INTENDED_TARGET":
                return t.get("value")
        return None

    def get_file_info(self, file_id: str) -> dict:
        """GET /v2/repository/files/{id} -- metadata only (name, path, description,
        botStatus, version, type). `botStatus` tells you whether the API can edit
        the file: CHECKED_OUT is editable, CLONED is read-only."""
        resp = requests.get(
            f"{self.base_url}/v2/repository/files/{file_id}",
            headers=self._headers(),
            timeout=_HTTP_TIMEOUT_SECONDS,
        )
        _raise_for_status(resp)
        return resp.json()

    def set_dependencies(self, file_id: str, child_file_ids: list) -> dict:
        resp = requests.put(
            f"{self.base_url}/v2/repository/files/{file_id}/dependencies",
            headers=self._headers(),
            json={"childFileIds": child_file_ids},
            timeout=_HTTP_TIMEOUT_SECONDS,
        )
        _raise_for_status(resp)
        return resp.json()

    def update_file_info(self, file_id, name: str | None = None, description: str | None = None, parent_folder_id=None) -> dict:
        """Rename a file, change its description (255 characters at most) or move it, keeping its id: `PUT /v2/repository/files/{id}` with the name,
        the description AND the parentId, recorded from the Control Room editor's own description edit. parentId is required even when it
        does not change: without it the server answers 404 "The folder wasn't found", which is why earlier probes concluded there was no endpoint.
        Works on private and on checked-in files (a description edit on a public bot was confirmed and restored; each edit bumps `version`).
        Anything that points at the file BY PATH (an agent's tool nodes, a task's skill reference, a process step) must be re-pointed after a
        rename or move. Arguments left as None keep their current value."""
        if description is not None and len(description) > 255:
            raise ValueError(f"a file description is 255 characters at most (got {len(description)})")
        file_id = str(file_id)
        info = self.get_file_info(file_id)
        body = {"name": name if name is not None else info["name"],
                "description": description if description is not None else info.get("description") or "",
                "parentId": str(parent_folder_id) if parent_folder_id is not None else str(info["parentId"])}
        resp = requests.put(f"{self.base_url}/v2/repository/files/{file_id}", headers=self._headers(), json=body, timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)
        return resp.json()

    def move_file(self, file_id, parent_folder_id) -> dict:
        """Move a file to another folder (keeps its id): `update_file_info` with a new parent, keeping its name and description. Private
        files only in practice (a checked-in file answers 404 to a move). Anything that points at the file BY PATH must be re-pointed afterwards."""
        file_id = str(file_id)
        info = self.get_file_info(file_id)
        body = {"name": info["name"], "parentId": str(parent_folder_id)}
        if "description" in info:
            body["description"] = info["description"] or ""
        resp = requests.put(f"{self.base_url}/v2/repository/files/{file_id}", headers=self._headers(), json=body, timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)
        return resp.json()

    # ---- Schedules: the published Automation Scheduler API (<control room>/swagger/ -> v2 Automation Scheduler API). See scripts/schedules.py.
    def create_schedule(self, request: dict) -> dict:
        """`POST /v2/schedule/automations` with {schedule, deployment} (build it with schedules.build_schedule_request). Returns the schedule
        (its `id`, and `schedulerResponse.zonedNextRunDateTime` -- when it will next run)."""
        resp = requests.post(f"{self.base_url}/v2/schedule/automations", headers=self._headers(), json=request, timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)
        return resp.json()

    def update_schedule(self, schedule_id, request: dict) -> dict:
        resp = requests.put(f"{self.base_url}/v2/schedule/automations/{schedule_id}", headers=self._headers(), json=request, timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)
        return resp.json()

    def delete_schedule(self, schedule_id) -> None:
        resp = requests.delete(f"{self.base_url}/v2/schedule/automations/{schedule_id}", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)

    def list_schedules(self, filter: dict | None = None, page_size: int = 100) -> list:
        """Every schedule the API user can see (optionally filtered, e.g. {"operator": "substring", "field": "name", "value": "Probe"})."""
        out, offset = [], 0
        while True:
            body = {"page": {"offset": offset, "length": page_size}}
            if filter:
                body["filter"] = filter
            resp = requests.post(f"{self.base_url}/v2/schedule/automations/list", headers=self._headers(), json=body, timeout=_HTTP_TIMEOUT_SECONDS)
            _raise_for_status(resp)
            data = resp.json()
            batch = data.get("list", [])
            out += batch
            offset += page_size
            if not batch or offset >= (data.get("page") or {}).get("totalFilter", (data.get("page") or {}).get("total", 0)):
                return out

    def set_schedules_active(self, schedule_ids: list, active: bool) -> None:
        """Resume (`active=True`) or pause schedules in one call (`PUT /v2/schedule/automations/activate|deactivate`, body = list of ids)."""
        resp = requests.put(f"{self.base_url}/v2/schedule/automations/{'activate' if active else 'deactivate'}", headers=self._headers(),
                            json=[int(i) for i in schedule_ids], timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)

    def cancel_check_out(self, private_file_id) -> None:
        """Give a checked-out file back unchanged (`PUT /v2/repository/checkoutCancel` {ids: [private copy id]}). Needed before the file
        can be moved or checked out again."""
        resp = requests.put(f"{self.base_url}/v2/repository/checkoutCancel", headers=self._headers(),
                            json={"ids": [str(private_file_id)]}, timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)

    def copy_file(self, file_id, name: str, parent_folder_id) -> dict:
        """Copy a PRIVATE file into a private folder under a name (`POST /v2/repository/files/{id}/copy`); returns the new file's
        metadata. A checked-in file cannot be copied ("User can copy only files from private workspace") and cannot be moved either, so
        re-homing one is: create a file in the new folder and save the old one's content into it (see project_layout.rehome_assets)."""
        resp = requests.post(f"{self.base_url}/v2/repository/files/{file_id}/copy", headers=self._headers(),
                             json={"name": name, "parentId": str(parent_folder_id)}, timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)
        return resp.json()

    def check_in(self, file_ids: list, comment: str, excluded_ids: list | None = None, timeout: int = 120, poll_interval: int = 2) -> dict:
        """Check private files in to the PUBLIC workspace (what the UI's "Check in" does) and return
        {private id: public id}. This is what gives an AI Agent or a Process the wrapper that
        `POST /aari/v2/requests/create` can start, and it makes the files visible to everyone who can open that
        public folder -- so do it only for files the user said to publish. Check callees before their callers. The
        private file becomes a read-only CLONED copy and the public one has a NEW id.
        Found in the Control Room UI's own script: `PUT /v3/repository/checkin` {ids, excludedIds, comment} answers at
        once (with a request id, or in some cases asks to be repeated with `X-Request: <requestId>`); the public files
        appear a moment later, so this waits until each one can be found."""
        ids = [str(i) for i in file_ids]
        paths = {i: self.get_file_info(i)["path"] for i in ids}
        body = {"ids": ids, "excludedIds": [str(i) for i in (excluded_ids or [])], "comment": comment}
        deadline = time.time() + timeout
        request_id = None
        while True:
            headers = self._headers()
            if request_id:
                headers["X-Request"] = request_id
            resp = requests.put(f"{self.base_url}/v3/repository/checkin", headers=headers, json=body, timeout=_HTTP_TIMEOUT_SECONDS)
            _raise_for_status(resp)
            data = resp.json()
            if data.get("result") is not None:
                break
            request_id = (data.get("status") or {}).get("requestId") or request_id
            if time.time() >= deadline:
                raise TimeoutError(f"check-in of {ids} had no result after {timeout}s (request {request_id})")
            time.sleep(poll_interval)
        public = {}
        for i in ids:
            while True:
                try:
                    public[i] = self.find_file_by_path(paths[i], workspace="public")["id"]
                    break
                except PathNotFoundError:
                    if time.time() >= deadline:
                        raise TimeoutError(f"{paths[i]} was checked in but is not in the public workspace after {timeout}s")
                    time.sleep(poll_interval)
        return public

    def check_out(self, public_file_id, timeout: int = 120, poll_interval: int = 2) -> str:
        """Check a PUBLIC file out so it can be edited again (what the UI's "Check out" does) and return the id of the editable
        private copy (botStatus CHECKED_OUT). Edit that copy, then `check_in` it again. Found in the Control Room UI's own script:
        `PUT /v3/repository/checkout/{public id}` {files, versionNumber}; like check-in it answers at once and the private copy
        appears a moment later."""
        public_file_id = str(public_file_id)
        path = self.get_file_info(public_file_id)["path"]
        deadline = time.time() + timeout
        resp = requests.put(f"{self.base_url}/v3/repository/checkout/{public_file_id}", headers=self._headers(),
                            json={"files": [], "versionNumber": 0}, timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)      # 202 {"requestId"}: accepted; sending it again would only start a second check-out
        while True:
            try:
                found = self.find_file_by_path(path, workspace="private")
                if found.get("botStatus") == "CHECKED_OUT":
                    return found["id"]
            except PathNotFoundError:
                pass
            if time.time() >= deadline:
                raise TimeoutError(f"{path} was checked out but no editable private copy appeared after {timeout}s")
            time.sleep(poll_interval)

    # ---- Automation Co-Pilot (AARI): the part that runs AI Agents and Processes -------------------------------
    # An agent or process only gets a runnable wrapper once it is checked in (see check_in). A request must also name a
    # team the wrapper belongs to ("Team id: does not have a team admin" otherwise).

    def find_process(self, name: str) -> dict | None:
        """The AARI wrapper (id, processType AGENT or PROCESS) of a checked-in agent or process, by name."""
        resp = requests.post(f"{self.base_url}/aari/v2/processes/list", headers=self._headers(),
                             json={"page": {"length": 200}}, timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)
        return next((p for p in resp.json().get("list", []) if p.get("name") == name), None)

    def publish_private_process(self, file_id) -> int:
        """Make a PRIVATE process or agent startable without checking it in: the Control Room editor's Run does `POST /aari/v2/processes/publish`
        with the file's own `uri` (workspace PRIVATE) and gets back {processId, processInfoId}. Returns `processInfoId`, the id `run_process` takes
        (`GET /aari/v2/processes/{id}` reads the wrapper; `processId` is something else and answers 404). Recorded from the editor and replayed:
        a private process with two API Task and two TaskBot steps ran to SUCCESS on the user's default device. Publishing the same file again returns
        the same wrapper (no orphans), even after the file was edited: processId changes, processInfoId does not (verified 2026-11-06). For a private file only; a checked-in one is started through `find_process` / `check_in`. Works with an AI Agent step in the process (confirmed 2026-11-01: no check-in, the agent is assigned to a team in the step)."""
        info = self.get_file_info(str(file_id))
        if info.get("workspaceType") != "PRIVATE":
            raise ValueError("publish_private_process is for a private file; a checked-in one already has a wrapper (find_process)")
        resp = requests.post(f"{self.base_url}/aari/v2/processes/publish", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS,
                             json={"sourceUri": info["uri"], "workspace": "PRIVATE"})
        _raise_for_status(resp)
        return int(resp.json()["processInfoId"])

    def ensure_team(self, name: str, user_id: int, visibility: str = "PRIVATE") -> int:
        """The id of the Co-Pilot team called `name`, created with `user_id` as its only member (admin) if it does not
        exist. This changes the tenant's configuration the first time, so do it only when the user agreed."""
        resp = requests.post(f"{self.base_url}/aari/v2/teams/list", headers=self._headers(),
                             json={"page": {"length": 200}}, timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)
        for t in resp.json().get("list", []):
            if t.get("name") == name:
                return int(t["id"])
        resp = requests.post(f"{self.base_url}/aari/v2/teams", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS,
                             json={"name": name, "description": "Created by the Automation Anywhere Code plugin for test runs; safe to delete.",
                                   "requestVisibility": visibility, "users": [{"userId": int(user_id), "teamRole": "ADMIN"}]})
        _raise_for_status(resp)
        return int(resp.json()["id"])

    def attach_process_to_team(self, process_id: int, team_id: int) -> None:
        """Let a team start this agent or process (`PUT`, not POST; found in the Co-Pilot UI's script)."""
        resp = requests.put(f"{self.base_url}/aari/v2/processes/{int(process_id)}/teams/add", headers=self._headers(),
                            json={"ids": [int(team_id)]}, timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)

    def run_process(self, process_id: int, inputs: dict | None = None, team_id: int | None = None,
                    timeout: int = 600, poll_interval: int = 6) -> dict:
        """Start an agent or process request and wait for a final status; returns the whole request (status, info,
        steps[] with one entry per planner turn and tool call). `inputs` are tagged values keyed by the agent's input
        names. Final statuses seen: SUCCESS, FAILED; OPENED means still running. A process request can end SUCCESS even
        when one step failed (executionMode CONTINUE_ON_FAILURE): check each step's `stepSubState` (BOT_FAILED)."""
        body = {"processId": int(process_id), "initiatorType": "USER", "inputs": inputs or {}}
        if team_id:
            body["teamId"] = int(team_id)
        resp = requests.post(f"{self.base_url}/aari/v2/requests/create", headers=self._headers(), json=body,
                             timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)
        ref = resp.json()["ref"]
        deadline = time.time() + timeout
        while True:
            got = requests.get(f"{self.base_url}/aari/v2/requests/ref/{ref}", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS)
            _raise_for_status(got)
            data = got.json()
            if data.get("status") not in (None, "OPENED", "RUNNING", "PENDING", "NEW", "QUEUED", "CREATED", "PROCESSING", "IN_PROGRESS"):
                data["ref"] = ref
                return data
            if time.time() >= deadline:
                raise TimeoutError(f"request {ref} was still {data.get('status')} after {timeout}s")
            time.sleep(poll_interval)

    # -- running a process that stops for a person ------------------------------------------------------------------------
    # run_process waits for a final status, which a request waiting at a Form step never reaches. These steps are what the Co-Pilot screen does.
    def start_request(self, process_id: int, inputs: dict | None = None, team_id: int | None = None) -> str:
        """Start a process request without waiting; returns its ref (e.g. "1773-2"). `inputs` are tagged values keyed by start-form element id."""
        body = {"processId": int(process_id), "initiatorType": "USER", "inputs": inputs or {}}
        if team_id:
            body["teamId"] = int(team_id)
        resp = requests.post(f"{self.base_url}/aari/v2/requests/create", headers=self._headers(), json=body, timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)
        return resp.json()["ref"]

    def get_request(self, ref: str) -> dict:
        """The request: `status` (OPENED while running; SUCCESS, FAILED, CANCELLED when done) and `steps[]` (id, type, name = the step's task name,
        stepSubState such as BOT_SUCCESS, HUMAN_PENDING, HUMAN_SUBMITTED, PROCESS_FINISH_SUCCESS, taskUuid)."""
        resp = requests.get(f"{self.base_url}/aari/v2/requests/ref/{ref}", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)
        data = resp.json()
        data["ref"] = ref
        return data

    def request_steps(self, ref: str) -> list:
        """One line per step of a request: [{name, type, state, id}], in run order."""
        return [{"name": s.get("name"), "type": s.get("type"), "state": s.get("stepSubState"), "id": s.get("id")} for s in self.get_request(ref).get("steps", [])]

    def pending_form(self, ref: str) -> dict | None:
        """The Form step of this request that is waiting for a person (HUMAN_PENDING), or None. Its `id` is what `submit_form` needs."""
        return next((s for s in self.get_request(ref).get("steps", []) if s.get("type") == "FORM" and s.get("stepSubState") == "HUMAN_PENDING"), None)

    def submit_form(self, step_id, button: str, inputs: dict | None = None) -> None:
        """Answer a waiting Form step as the person would: press `button` (its label) with `inputs` (form element id -> text). Unknown element ids make
        the submit fail silently, so take ids from the form. Confirmed live (200 "OK")."""
        import datetime
        typed = {k: (v if isinstance(v, dict) else {"string": str(v)}) for k, v in (inputs or {}).items()}
        body = {"caseId": None, "stepId": str(step_id), "button": button, "inputs": typed,
                "openedOn": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")}
        resp = requests.post(f"{self.base_url}/aari/v2/tasks/humans/submit", headers=self._headers(), json=body, timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)

    def run_process_answering_forms(self, process_id: int, inputs: dict | None = None, answers: dict | None = None, team_id: int | None = None,
                                    timeout: int = 600, poll_interval: int = 5) -> dict:
        """Start a process, answer each Form step that stops it, and return the finished request (like run_process).

        `answers` maps a form step's name (its task name, as shown in the request) to {"button": "<label>", "inputs": {"<element id>": "text"}}; the key
        "*" answers any form without its own entry. A form that stops the request with no answer raises LookupError naming it (nothing is guessed)."""
        answers = answers or {}
        ref = self.start_request(process_id, inputs, team_id)
        done, deadline = set(), time.time() + timeout
        while True:
            data = self.get_request(ref)
            form = next((s for s in data.get("steps", []) if s.get("type") == "FORM" and s.get("stepSubState") == "HUMAN_PENDING" and s.get("id") not in done), None)
            if form:
                answer = answers.get(form.get("name")) or answers.get("*")
                if not answer:
                    raise LookupError(f"request {ref} is waiting at the form {form.get('name')!r} and no answer was given for it (answers has: {sorted(answers)})")
                self.submit_form(form["id"], answer["button"], answer.get("inputs"))
                done.add(form["id"])
            elif data.get("status") not in (None, "OPENED", "RUNNING", "PENDING", "NEW", "QUEUED", "CREATED", "PROCESSING", "IN_PROGRESS"):
                return data
            if time.time() >= deadline:
                raise TimeoutError(f"request {ref} was still {data.get('status')} after {timeout}s")
            time.sleep(poll_interval)

    def step_outputs(self, ref: str, file_id) -> list:
        """What each run of one API Task or TaskBot produced inside this request: [{id, automationName, status, outputs: {name: value}}]. The request's own
        steps carry no outputs; this reads the activity feed, filtered to ONE file (a filter on the request alone would touch other people's runs) and matched
        to the request by `ref-<ref>` in the activity name, then reads each run's output variables. `len()` of the result is how many times the step ran.
        An API Task's activity name has text after the ref (`..., ref-2321-1, deployOwnerId-4500`); a TaskBot's ends with it (`AARI private requestId-..., ref-2336-1`),
        so the ref must be followed by a comma or the end of the name (`ref-17-1` must not match `ref-17-10`). An AI Agent's tool runs carry the agent's own
        request ref, not the Process request's (seen: tool runs under ref-2323-1 for Process request 2324-1), so they are not found here."""
        resp = requests.post(f"{self.base_url}/v3/activity/list", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS,
                             json={"filter": {"operator": "eq", "field": "fileId", "value": str(file_id)}, "page": {"length": 200}})
        _raise_for_status(resp)
        needle = re.compile(rf"ref-{re.escape(str(ref))}(,|$)")
        runs = []
        for a in resp.json().get("list", []):
            if not needle.search((a.get("automationName") or "").strip()):
                continue
            values = (self.get_execution_detail(a["id"]).get("botOutVariables") or {}).get("values", {})
            outputs = {k: next((v[f] for f in ("string", "number", "boolean") if v.get(f) not in (None, "")), "") for k, v in values.items()}
            runs.append({"id": a["id"], "automationName": a.get("automationName"), "status": a.get("status"), "outputs": outputs})
        return runs

    def find_file_by_path(self, path: str, workspace: str | None = None) -> dict:
        """Resolves a repository path (a folder or a bot/file) to its full
        metadata -- most usefully its "id" -- with ONE call, no browser and
        no need to walk folder levels one at a time. This is the fix for a
        real, repeated failure mode: an agent asked to reference an
        existing bot by a path like "EVScout/Tools/MarketcheckListingsFetch"
        had no documented way to resolve it and asked the user to open
        Control Room and read a file ID off the URL bar.

        Confirmed live: `POST /v2/repository/file/list` with a `substring`
        filter on the `"path"` field matches regardless of whether the
        query includes the leading `"Automation Anywhere\\Bots\\"` every
        real path actually has -- but it is NOT forgiving about slash
        direction. A forward-slash path (as a user is likely to type one,
        "EVScout/Tools/MarketcheckListingsFetch") matches ZERO results
        against a real backslash-separated path; the same query with
        backslashes matches correctly. This method normalizes "/" to "\\"
        before querying so either slash direction works from the caller's
        side.

        Raises ValueError with the full candidate list if the match isn't
        unique (zero or more than one hit) -- never silently picks one."""
        normalized = path.replace("/", "\\")
        # The same path usually exists in BOTH the public and private workspaces (different ids), which makes an
        # unscoped search ambiguous. Pass workspace="private" or "public" to scope it.
        url = (f"{self.base_url}/v2/repository/workspaces/{workspace}/files/list" if workspace
               else f"{self.base_url}/v2/repository/file/list")
        resp = requests.post(
            url,
            headers=self._headers(),
            json={"filter": {"operator": "substring", "field": "path", "value": normalized}},
            timeout=_HTTP_TIMEOUT_SECONDS,
        )
        _raise_for_status(resp)
        matches = resp.json().get("list", [])
        # The API does a SUBSTRING search, so "Bots\\Claude" also matches "Bots\\ClaudesLearnings\\...". Only a candidate whose path
        # IS the requested path (optionally under the "Automation Anywhere" root) or ENDS with it as whole segments counts.
        want = normalized.lower().strip("\\")
        def is_match(m):
            mp = m.get("path", "").lower()
            return mp == want or mp == "automation anywhere\\" + want or mp.endswith("\\" + want)
        exact = [m for m in matches if m.get("path", "").lower() in (want, "automation anywhere\\" + want)]
        good = exact if len(exact) == 1 else [m for m in matches if is_match(m)]
        if not good:
            # On a tenant with many paths the substring search returns only its first page, so the real item can be missing from
            # it (seen: 'Automation Anywhere\\Bots' with 444 substring matches). An exact-match query finds it directly.
            for variant in dict.fromkeys([normalized.strip("\\"), "Automation Anywhere\\" + normalized.strip("\\")]):
                er = requests.post(url, headers=self._headers(), json={"filter": {"operator": "eq", "field": "path", "value": variant}},
                                   timeout=_HTTP_TIMEOUT_SECONDS)
                _raise_for_status(er)
                hits = [m for m in er.json().get("list", []) if m.get("path", "").lower() == variant.lower()]
                if len(hits) == 1:
                    return hits[0]
        if len(good) == 1:
            return good[0]
        candidates = ", ".join(f"{m['id']} ({m['path']})" for m in (good or matches)[:8]) or "none"
        if not good:
            if workspace is None:
                # The unscoped list can miss files that only exist in the private workspace (seen: a freshly built
                # task invisible to it while workspaces/private/files/list found it at once); look there before giving up.
                try:
                    return self.find_file_by_path(path, workspace="private")
                except PathNotFoundError:
                    pass
            raise PathNotFoundError(
                f"No file at path {path!r} (workspace={workspace or 'any'}). {len(matches)} other path(s) merely contain that text"
                + (f": {candidates}" if matches else "") + ". Create it (ensure_folder) or fix the path."
            )
        raise ValueError(
            f"find_file_by_path({path!r}) matched {len(good)} files, expected exactly 1. Candidates: {candidates}. "
            "Add more path segments or pass workspace=."
        )

    def ensure_folder(self, path: str, workspace: str = "private") -> str:
        """Return the id of the folder at `path` (e.g. "Bots\\Claude" or the full "Automation Anywhere\\Bots\\Claude"),
        creating any missing folders along the way. This is the safe way to say "put it in folder X": a missing folder
        is NOT an error, and a similarly-named sibling ("ClaudesLearnings") is never mistaken for it."""
        parts = [p for p in path.replace("/", "\\").split("\\") if p]
        if parts[:1] == ["Automation Anywhere"]:
            parts = parts[1:]
        if not parts:
            raise ValueError("ensure_folder needs a path like 'Bots\\\\MyFolder'")
        current, folder_id = "Automation Anywhere", None      # the root itself is not a searchable item
        for part in parts:
            current += "\\" + part
            try:
                folder_id = self.find_file_by_path(current, workspace=workspace)["id"]
            except PathNotFoundError:
                if folder_id is None:
                    raise PathNotFoundError(f"Top-level folder {part!r} doesn't exist and top-level folders can't be created via the API; "
                                            "start the path with an existing one such as 'Bots'.") from None
                folder_id = self.create_folder(part, folder_id)
        return folder_id

    def get_bot_content(self, file_id: str) -> dict:
        resp = requests.get(
            f"{self.base_url}/v2/repository/files/{file_id}/content",
            headers=self._headers(),
            timeout=_HTTP_TIMEOUT_SECONDS,
        )
        _raise_for_status(resp)
        return resp.json()

    def fetch_package_metainfo(self) -> dict:
        """GET /v3/packages/versions/metainfo -- package-level metadata
        (name, version, status) for every package this tenant has. Used by
        onboarding to write reference/aa_package_metainfo.json, and by
        build_catalog.py's load_package_metainfo() to resolve name/version
        for packages commandGroups[] doesn't cover. Returns the raw
        {"list": [...]} shape AA's API returns -- callers write it to disk
        as-is."""
        resp = requests.get(
            f"{self.base_url}/v3/packages/versions/metainfo",
            headers=self._headers(),
            timeout=_HTTP_TIMEOUT_SECONDS,
        )
        _raise_for_status(resp)
        return resp.json()

    def fetch_package_details(self, packages: list) -> dict:
        """POST /v3/packages/versions/details -- the full command/attribute
        schema (types, rules, nested options, allowedAgentTargets,
        returnType/returnSubtype -- everything build_catalog.py needs) for
        the given `packages` (a list of {"name": ..., "version": ...}
        dicts, e.g. straight from fetch_package_metainfo()'s DEFAULT-status
        entries). Batches: confirmed live requesting all ~150 active
        packages for a real tenant in one call and getting all of them
        back, matching in scope/completeness what the browser-only schema
        extraction (scripts/extract_schema.js) produces.

        This was found from real Control Room network traffic (a user
        noticed it in devtools), not AA's public API docs or this
        tenant's /swagger/ listing -- undocumented the same way the
        debugger WebSocket is, but confirmed working and stable enough to
        build the primary schema-capture path on. If it ever 404s or
        changes shape, fall back to the browser-based capture
        (references/self-testing.md-style "browser was the last resort"
        framing now applies in reverse: this is the resort BEFORE the
        browser, not after)."""
        resp = requests.post(
            f"{self.base_url}/v3/packages/versions/details",
            headers=self._headers(),
            json={"packages": packages},
            timeout=120,
        )
        _raise_for_status(resp)
        return resp.json()

    def deploy_headless(self, bot_id: str, bot_input: dict | None = None) -> str:
        """POST /v4/automations/deploy in HeadlessRequest mode -- runs a bot
        with no device/Bot Agent needed, the only execution path confirmed to
        support PythonAPITask/ONDEMAND_CLOUD (hotbot's REALTIME_CLOUD does
        not). Works on private-workspace (CHECKED_OUT) files too -- verified; only hotbot
        needs the public workspace. A bare 500 usually means a stale/wrong id (ids change on
        every check-in/out) -- see references/self-testing.md.

        The request body's bot-identifying field is "botId", NOT "fileId" --
        confirmed the hard way live: sending "fileId" (the field name every
        other endpoint in this file uses) gets a bare, unhelpful
        `500 {"code": "generic.server.exception", "message": "An unexpected
        problem occurred"}` with no hint of the real cause. Only "botId"
        works. If this starts 500ing again, re-check this field name first
        before assuming something else broke."""
        resp = requests.post(
            f"{self.base_url}/v4/automations/deploy",
            headers=self._headers(),
            json={"botId": str(bot_id), "headlessRequest": {}, **({"botInput": bot_input} if bot_input else {})},
            timeout=_HTTP_TIMEOUT_SECONDS,
        )
        _raise_for_status(resp)
        return resp.json()["deploymentId"]

    def poll_activity(self, deployment_id: str, timeout: int = 180, poll_interval: int = 5) -> dict:
        """Polls POST /v3/activity/list (filtered by deploymentId) until the
        run reaches a terminal status, returning that activity record.
        Raises TimeoutError if it's still in progress once `timeout` seconds
        have elapsed. Found live -- no documented Swagger spec covers
        deployment-status polling for /v4/automations/deploy; this is the
        same activity feed the Control Room UI's own Activity view reads."""
        deadline = time.time() + timeout
        body = {"filter": {"operator": "eq", "field": "deploymentId", "value": deployment_id}}
        while True:
            resp = requests.post(
                f"{self.base_url}/v3/activity/list",
                headers=self._headers(),
                json=body,
                timeout=_HTTP_TIMEOUT_SECONDS,
            )
            _raise_for_status(resp)
            items = resp.json().get("list", [])
            if items and items[0].get("status") not in _ACTIVITY_IN_PROGRESS_STATUSES:
                return items[0]
            if time.time() >= deadline:
                raise TimeoutError(
                    f"deployment {deployment_id} did not reach a terminal status within {timeout}s "
                    f"(last seen: {items[0].get('status') if items else 'no activity record yet'})"
                )
            time.sleep(poll_interval)

    def get_execution_detail(self, activity_id: str) -> dict:
        """GET /v3/activity/execution/{activityId} -- the full record for one
        completed run, including `botOutVariables.values` (every output
        variable, in the same {"type": ..., ...} tagged shape used
        throughout this codebase -- see bot_builder.unwrap_aa_value) and, on
        a failed run, an `error` object with the real failure message."""
        resp = requests.get(
            f"{self.base_url}/v3/activity/execution/{activity_id}",
            headers=self._headers(),
            timeout=_HTTP_TIMEOUT_SECONDS,
        )
        _raise_for_status(resp)
        return resp.json()

    def get_server_logs(self, execution_id: str) -> list:
        """The lines a run wrote with the Log to Server action (TaskBots and API Tasks), earliest first, as
        [{time, level, text, variables, bot}]. `execution_id` is the activity id (the poll_activity record's `id`; the
        UI's Activity > Logs tab calls this same endpoint). Found live: POST /v1/customautomation/logs filtered on
        `executionId` -- other field names silently match nothing. Logs can lag the run by a moment."""
        out, offset = [], 0
        while True:
            resp = requests.post(
                f"{self.base_url}/v1/customautomation/logs", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS,
                json={"filter": {"operator": "eq", "field": "executionId", "value": execution_id},
                      "page": {"offset": offset, "length": 200}})
            _raise_for_status(resp)
            batch = resp.json().get("list", [])
            out += batch
            if len(batch) < 200:
                break
            offset += 200
        out.sort(key=lambda r: r.get("logCreatedTime", ""))
        return [{"time": r.get("logCreatedTime"), "level": r.get("logLevel"),
                 "text": (r.get("logMessage") or {}).get("logContent", ""),
                 "variables": (r.get("logMessage") or {}).get("variableValues") or {}, "bot": r.get("botName")}
                for r in out]

    def wait_for_server_logs(self, execution_id: str, expected: int | None = None, timeout: int = 90,
                             settle: int = 20, poll_interval: int = 5) -> list:
        """get_server_logs, but patient: logs reach Control Room's search index 20-40 s after a run ends, so an immediate
        read misses lines. Returns once `expected` lines have arrived, or the count has been unchanged for `settle`
        seconds (and is not zero), or `timeout` seconds have passed -- whichever comes first."""
        deadline = time.time() + timeout
        logs, count, changed_at = [], -1, time.time()
        while True:
            logs = self.get_server_logs(execution_id)
            now = time.time()
            if expected is not None and len(logs) >= expected:
                return logs
            if len(logs) != count:
                count, changed_at = len(logs), now
            elif logs and now - changed_at >= settle:
                return logs
            if now >= deadline:
                return logs
            time.sleep(poll_interval)

    def delete_folder(self, folder_id: str) -> None:
        """DELETE /v2/repository/folders/{id} (a folder is not a file: /files/{id} answers 404 for it). Must be empty."""
        resp = requests.delete(f"{self.base_url}/v2/repository/folders/{folder_id}", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)

    def delete_file(self, file_id: str) -> None:
        """DELETE /v2/repository/files/{id}. 412 if the file is checked out by someone."""
        resp = requests.delete(f"{self.base_url}/v2/repository/files/{file_id}", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)

    # ------------------------------------------------------------------ custom packages (undocumented endpoints,
    # read from a browser HAR of a manual upload and then run live). See skills/build/references/package-development.md.
    def list_package_versions(self, name: str) -> list:
        """POST /v2/packages/package/version/list -- every uploaded version of package `name`:
        [{"id", "packageVersion", "status" (DISABLED/DEFAULT/ENABLED), "commandCount", ...}]."""
        resp = requests.post(f"{self.base_url}/v2/packages/package/version/list", headers=self._headers(),
                             json={"fields": [], "filter": {"operator": "eq", "field": "name", "value": name},
                                   "page": {"offset": 0, "length": 1000}, "sort": [{"field": "label", "direction": "asc"}]},
                             timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)
        return resp.json().get("list", [])

    def upload_package(self, jar_path: str) -> dict:
        """POST /v2/packages/package/version (multipart field "upload") -- uploads a package JAR; the new version is
        DISABLED until set_default_package_version(). Returns the response's metaInfo {id, status, commandCount, ...}.
        Control Room rejects a JAR targeting HEADLESS/cloud agents with 'invalid signature' (needs an AA signature);
        build custom packages for WINDOWS and MAC_OS only."""
        with open(jar_path, "rb") as fh:
            resp = requests.post(f"{self.base_url}/v2/packages/package/version", headers=self._headers(),
                                 files={"upload": (os.path.basename(jar_path), fh, "application/java-archive")},
                                 timeout=_PACKAGE_TIMEOUT_SECONDS)
        if resp.status_code >= 400:
            raise RuntimeError(f"package upload failed: HTTP {resp.status_code} {resp.text[:600]}")
        return resp.json()["metaInfo"]

    def set_default_package_version(self, name: str, version_id: str) -> None:
        """PUT /v2/packages/package/{name}/default/version/{id} (empty body, 204) -- makes that uploaded version the
        DEFAULT one new bots use; the previous default becomes ENABLED."""
        resp = requests.put(f"{self.base_url}/v2/packages/package/{name}/default/version/{version_id}",
                            headers={**self._headers(), "Content-Type": "application/json"},
                            timeout=_PACKAGE_TIMEOUT_SECONDS)
        if resp.status_code != 204:
            raise RuntimeError(f"set default package version failed: HTTP {resp.status_code} {resp.text[:600]}")

    def copies_match(self, file_id_a: str, file_id_b: str) -> bool:
        """True if two files have identical content ignoring node uids (e.g. to confirm a public and a
        private copy of the same bot are in sync)."""
        norm = lambda f: re.sub(r'"uid": "[^"]*"', '"uid": ""', json.dumps(self.get_bot_content(f), sort_keys=True))
        return norm(file_id_a) == norm(file_id_b)

    @staticmethod
    def tag_inputs(inputs: dict) -> dict:
        """Plain Python values -> AA's tagged botInput shape: str -> STRING, bool -> BOOLEAN, int/float ->
        NUMBER (value sent as a string). Lists/dicts are not supported here: pass JSON text in a STRING
        input, or hand-tag them."""
        out = {}
        for k, v in inputs.items():
            if isinstance(v, bool):
                out[k] = {"type": "BOOLEAN", "boolean": v}
            elif isinstance(v, (int, float)):
                out[k] = {"type": "NUMBER", "number": str(v)}
            elif isinstance(v, str):
                out[k] = {"type": "STRING", "string": v}
            else:
                raise TypeError(f"input {k!r}: pass a str/bool/number (JSON text for structured data), got {type(v).__name__}")
        return out

    def run_cases(self, file_id: str, cases: list, timeout: int = 180) -> list:
        """Run a table of test cases against ONE bot (private or public file id) and report each.

        cases: [{"name": str, "inputs": {plain python values}, "check": callable(outputs) -> None|str}]
        `check` returns None/"" when the outputs are right, otherwise a message; raise/return a message
        to fail. A run that errors out (SelfTestExecutionError/HTTP) is recorded as a failure with its
        message. Prints a PASS/FAIL line per case and returns [{name, passed, outputs, problem}].

        Before running anything the saved bot goes through the offline editor check (`bot_validator`): a command whose return value goes to a
        variable of the wrong type (a `String: Find` into a BOOLEAN) fails every case at once with the line and the types, instead of a run that
        fails with a vague message. Other findings are printed as CHECK lines and the cases still run. Without a saved catalog there is no check."""
        wrong_type = self._precheck(file_id)
        if wrong_type:
            message = "not run: " + "; ".join(wrong_type)
            print("FAIL " + message)
            return [{"name": c["name"], "passed": False, "outputs": None, "problem": message} for c in cases]
        results = []
        for case in cases:
            outputs, problem = None, None
            try:
                outputs = self.run_and_capture_output(file_id, self.tag_inputs(case.get("inputs", {})), timeout=timeout)
                check = case.get("check")
                problem = check(outputs) if check else None
            except Exception as e:  # a failed run is a test result, not a crash
                problem = f"{type(e).__name__}: {str(e)[:300]}"
            results.append({"name": case["name"], "passed": not problem, "outputs": outputs, "problem": problem or ""})
            print(("PASS " if not problem else "FAIL ") + case["name"] + (f" -- {problem}" if problem else ""))
        return results

    def _precheck(self, file_id: str) -> list:
        """Run `bot_validator` on the saved bot; print what it finds and return the findings that must stop a run (return-type mismatches)."""
        try:
            from scripts.bot_validator import validate_bot
            from scripts.build_catalog import load_catalog
            catalog = load_catalog()
            issues = validate_bot(self.get_bot_content(file_id), catalog) if catalog else []
        except Exception:  # a check that cannot run must not stop the run it guards
            return []
        for issue in issues:
            print("CHECK " + issue)
        return [i for i in issues if "returnTo:" in i and "the command returns" in i]

    def run_and_capture_output(self, bot_id: str, bot_input: dict | None = None, timeout: int = 180, poll_interval: int = 5) -> dict:
        """The blessed, tested self-test entry point -- deploys an API Task (private or
        public file id) headlessly, waits for it to finish, and returns its
        output variables as plain Python values (unwrapped via
        bot_builder.unwrap_aa_value), keyed by variable name.

        This exists so every future session doesn't have to re-derive the
        deploy/poll/fetch sequence from scratch against a live tenant the
        way this one did (the "botId" vs "fileId" field-name bug above cost
        a full failed round-trip before being found). Use this instead of
        hand-rolling requests calls to /v4/automations/deploy.

        Raises SelfTestExecutionError if the run ends in a failure status or
        times out -- the exception message includes the activity record's
        own error detail when present, so the caller can surface a real
        cause rather than a bare "it failed"."""
        from scripts.bot_builder import unwrap_aa_value  # local import: avoids a hard import-cycle risk between these two shared modules

        deployment_id = self.deploy_headless(bot_id, bot_input=bot_input)
        return self._await_outputs(deployment_id, bot_id, timeout, poll_interval)

    def current_user_id(self) -> str:
        """The numeric id of the API user (the JWT's `sub` claim). Used as the run-as user for TaskBot runs on
        the user's OWN devices. (`/v1/usermanagement/users/list` answers 403 for non-admin API users, so the token
        is the reliable source.)"""
        import base64
        token = self.authenticate()
        part = token.split(".")[1]
        return str(json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))["sub"])

    def my_devices(self, connected_only: bool = True) -> list:
        """Bot Agent devices whose DEFAULT user is the API user -- the user's own machines, the only ones it is safe to
        run a TaskBot on. Each: {id, hostName, hostType (CUSTOMER_MACOS/CUSTOMER_WINDOWS), nickname, status}.
        (The tenant also lists everyone else's devices; never run on those.) Pass connected_only=False to also see
        the user's machines whose Bot Agent is not running -- hostnames are not unique (two Macs can both be
        "Mac.localdomain"), so identify a device by id or nickname."""
        me = self.current_user_id()
        out, offset = [], 0
        while True:
            body = {"page": {"offset": offset, "length": 200}}
            if connected_only:
                body["filter"] = {"operator": "eq", "field": "status", "value": "CONNECTED"}
            resp = requests.post(f"{self.base_url}/v2/devices/list", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS, json=body)
            _raise_for_status(resp)
            batch = resp.json().get("list", [])
            out += [d for d in batch if any(str(u.get("id")) == me for u in d.get("defaultUsers", []))
                    and (not connected_only or d.get("status") == "CONNECTED")]
            if len(batch) < 200:
                return [{"id": d["id"], "hostName": d.get("hostName"), "hostType": d.get("hostType"),
                         "nickname": d.get("nickname"), "status": d.get("status")} for d in out]
            offset += 200

    def devices_for_user(self, username: str) -> list:
        """The device(s) whose DEFAULT user is `username` (case-insensitive), from API calls only: each row of `POST /v2/devices/list`
        carries its `defaultUsers`. Each: {id, hostName, nickname, hostType, status, userId, username}. A run is aimed at a device through its
        run-as user (`run_on_device_and_capture_output(bot, userId)` + RUN_ONLY_ON_DEFAULT_DEVICE); there is no per-device field. Only deploy to a
        machine the user told you to use."""
        want, out, offset = username.lower(), [], 0
        while True:
            resp = requests.post(f"{self.base_url}/v2/devices/list", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS,
                                 json={"page": {"offset": offset, "length": 200}})
            _raise_for_status(resp)
            batch = resp.json().get("list", [])
            for d in batch:
                for u in d.get("defaultUsers", []):
                    if str(u.get("username", "")).lower() == want:
                        out.append({"id": d["id"], "hostName": d.get("hostName"), "nickname": d.get("nickname"), "hostType": d.get("hostType"),
                                    "status": d.get("status"), "userId": str(u.get("id")), "username": u.get("username")})
            if len(batch) < 200:
                return out
            offset += 200

    def schedulable_targets(self) -> list:
        """Who a run or a schedule can be aimed at. An account needs BOTH a bot runner (`RUNTIME`) licence and a device, so each row says
        whether it is eligible and, if not, why. Starts from the Control Room's own run-as picker (`POST /v1/devices/runasusers/list`; on the
        test tenant exactly the enabled RUNTIME accounts), checks each account's licence in the user list, and joins its default device and
        whether that device is connected. Each: {userId, username, deviceId, hostName, nickname, hostType, status, pool, licenses, eligible,
        note}. `licenses` is None when the user list is denied (then the licence is reported as unchecked, not assumed). A `pool` account has no
        default device ("Picked at run time"): it is listed but not eligible, because it needs a device pool or a multi-user machine and the
        device list does not show who else may use a machine. The tenant-wide `/v2/devices/list` holds every device and is not this list.
        Only offer, never choose, a target: the user names the machine."""
        users, offset = [], 0
        while True:
            resp = requests.post(f"{self.base_url}/v1/devices/runasusers/list", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS,
                                 json={"page": {"offset": offset, "length": 200}})
            _raise_for_status(resp)
            batch = resp.json().get("list", [])
            users += [u for u in batch if not u.get("disabled") and not u.get("deleted")]
            if len(batch) < 200:
                break
            offset += 200
        licences = self._licences_by_user()
        wanted = {str(u.get("deviceId")) for u in users if str(u.get("deviceId")) not in ("-1", "None", "")}
        devices, offset = {}, 0
        while wanted and not wanted <= set(devices):
            resp = requests.post(f"{self.base_url}/v2/devices/list", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS,
                                 json={"page": {"offset": offset, "length": 200}})
            _raise_for_status(resp)
            batch = resp.json().get("list", [])
            devices.update({str(d["id"]): d for d in batch if str(d["id"]) in wanted})
            if len(batch) < 200:
                break
            offset += 200
        out = []
        for u in users:
            uid = str(u["id"])
            pooled = str(u.get("deviceId")) in ("-1", "None", "")
            d = {} if pooled else devices.get(str(u.get("deviceId")), {})
            have = None if licences is None else licences.get(uid, [])
            notes = []
            if have is None:
                notes.append("licence not checked (the user list is not visible to this account)")
            elif "RUNTIME" not in have:
                notes.append("no bot runner (RUNTIME) licence")
            if pooled:
                notes.append("no default device: needs a device pool or a multi-user machine (not confirmed)")
            out.append({"userId": uid, "username": u.get("username"),
                        "deviceId": None if pooled else str(u.get("deviceId")),
                        "hostName": None if pooled else d.get("hostName", u.get("device")),
                        "nickname": None if pooled else d.get("nickname"),
                        "hostType": None if pooled else (d.get("hostType") or u.get("hostType")),
                        "status": None if pooled else d.get("status"), "pool": pooled, "licenses": have,
                        "eligible": not pooled and (have is None or "RUNTIME" in have), "note": "; ".join(notes)})
        return out

    def _licences_by_user(self) -> dict | None:
        """{user id: licence features} from `POST /v2/usermanagement/users/list`, or None when this account may not read the user list."""
        out, offset = {}, 0
        while True:
            resp = requests.post(f"{self.base_url}/v2/usermanagement/users/list", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS,
                                 json={"page": {"offset": offset, "length": 200}})
            if resp.status_code in (401, 403):
                return None
            _raise_for_status(resp)
            batch = resp.json().get("list", [])
            out.update({str(u["id"]): u.get("licenseFeatures", []) for u in batch})
            if len(batch) < 200:
                return out
            offset += 200

    def license_details(self) -> dict | None:
        """`GET /v2/license/details` (License API): type, expiry and mode of the Control Room licence. None when this account may not read
        it (401/403/404), which is normal for a non-admin user -- never an error."""
        resp = requests.get(f"{self.base_url}/v2/license/details", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS)
        if resp.status_code in (401, 403, 404):
            return None
        _raise_for_status(resp)
        details = resp.json()
        details.pop("tenantLicenseToken", None)       # a tenant identifier nobody needs to keep
        return details

    def license_products(self) -> list | None:
        """`POST /v2/license/product/list`: every licensed product with its metrics (purchased / used / available counts). Read-only; the
        licence API's `PUT /sync` is deliberately not wrapped. None when this account may not read it (401/403/404)."""
        out, offset = [], 0
        while True:
            resp = requests.post(f"{self.base_url}/v2/license/product/list", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS,
                                 json={"page": {"offset": offset, "length": 200}})
            if resp.status_code in (401, 403, 404):
                return None
            _raise_for_status(resp)
            batch = resp.json().get("list", [])
            out.extend(batch)
            if len(batch) < 200:
                return out
            offset += 200

    def my_user_record(self) -> dict | None:
        """The API user's own record (licence features, roles, permissions). None when it cannot be read."""
        resp = requests.get(f"{self.base_url}/v2/usermanagement/users/{self.current_user_id()}", headers=self._headers(),
                            timeout=_HTTP_TIMEOUT_SECONDS)
        if resp.status_code in (401, 403, 404):
            return None
        _raise_for_status(resp)
        return resp.json()

    def can_create_schedules(self) -> bool | None:
        """Whether the API user's own role lets them create schedules (a `taskscheduling` permission such as `addschedule`), from their user
        record. None when the record cannot be read. The server still has the last word; this only avoids offering what will be refused."""
        resp = requests.get(f"{self.base_url}/v2/usermanagement/users/{self.current_user_id()}", headers=self._headers(), timeout=_HTTP_TIMEOUT_SECONDS)
        if resp.status_code in (401, 403, 404):
            return None
        _raise_for_status(resp)
        have = {p.get("action") for p in resp.json().get("permissions", []) if p.get("resourceType") == "taskscheduling"}
        return bool(have & {"addschedule", "managemyschedule", "manageallschedules"})

    def my_connected_devices(self) -> list:
        """The user's own devices that are connected right now (see my_devices)."""
        return self.my_devices(connected_only=True)

    def run_on_device_and_capture_output(self, bot_id: str, run_as_user_id: str, bot_input: dict | None = None,
                                         timeout: int = 300, poll_interval: int = 5,
                                         device_usage_type: str = "RUN_ONLY_ON_DEFAULT_DEVICE") -> dict:
        """Run a TaskBot (or API Task) UNATTENDED as `run_as_user_id` on that user's DEFAULT device and return
        its output variables. TaskBots have no headless path, so this is how to execute one for real.
        The device is chosen by the runAs user (swagger: deploy-api-supported.yaml, `unattendedRequest`
        requires runAsUserIds + deviceUsageType; there is no per-device id field). Find a connected device
        and its default users with `POST /v2/devices/list` (filter status CONNECTED; see `defaultUsers`).
        Only run on a device that belongs to the user you are working for."""
        body = {"botId": str(bot_id), "unattendedRequest": {
            "runAsUserIds": [int(run_as_user_id)], "numOfRunAsUsersToUse": 1, "deviceUsageType": device_usage_type}}
        if bot_input:
            body["botInput"] = bot_input
        resp = requests.post(f"{self.base_url}/v4/automations/deploy", headers=self._headers(), json=body, timeout=_HTTP_TIMEOUT_SECONDS)
        _raise_for_status(resp)
        return self._await_outputs(resp.json()["deploymentId"], bot_id, timeout, poll_interval)

    def _await_outputs(self, deployment_id: str, bot_id: str, timeout: int, poll_interval: int) -> dict:
        from scripts.bot_builder import unwrap_aa_value

        activity = self.poll_activity(deployment_id, timeout=timeout, poll_interval=poll_interval)

        if activity.get("status") != "COMPLETED":
            raise SelfTestExecutionError(
                f"deployment {deployment_id} for bot {bot_id} ended with status "
                f"{activity.get('status')!r}: {_error_text(activity.get('error'), activity.get('message'))}"
            )

        detail = self.get_execution_detail(activity["id"])
        error = detail.get("error") or {}
        if error.get("message"):
            raise SelfTestExecutionError(
                f"deployment {deployment_id} for bot {bot_id} completed but reported an error: {_error_text(error)}"
            )

        values = detail.get("botOutVariables", {}).get("values", {})
        return {name: unwrap_aa_value(value) for name, value in values.items()}

    # ------------------------------------------------------------------ custom connectors. The editor's own API
    # ("ACF", /acf/v1/connector/...), found by watching the Control Room UI and replayed against a real tenant.
    # A connector is a draft you build and test; publishing turns it into a package. See
    # skills/build/references/custom-connectors.md for the full flow and what each call needs.
    def _acf(self, method: str, path: str, body=None, files=None):
        resp = requests.request(method, f"{self.base_url}/acf/v1/connector{path}", headers=self._headers(),
                                json=body, files=files, timeout=_HTTP_TIMEOUT_SECONDS)
        if resp.status_code >= 400:
            try:
                message = resp.json().get("message") or resp.text
            except ValueError:
                message = resp.text
            raise ConnectorApiError(f"{method} /acf/v1/connector{path} -> {resp.status_code}: {message}")
        return resp.json() if resp.text else {}

    def list_connectors(self) -> list:
        """POST /acf/v1/connector/list -- the drafts on the Packages > Connectors tab: [{id, name, status (DRAFT),
        baseUrl, actions, ...}]. A connector leaves this list when it is published (it becomes a package)."""
        return self._acf("POST", "/list", {}).get("list", [])

    def create_connector(self, name: str, description: str, base_url: str) -> dict:
        """POST /acf/v1/connector/create -- an empty REST connector (draft, no authentication). Returns its row."""
        return self._acf("POST", "/create", {"name": name, "description": description, "type": "REST", "baseUrl": base_url})

    def get_connector_definition(self, connector_id) -> dict:
        """GET /acf/v1/connector/definition/{id} -- the whole document the editor opens (see connector_builder.py)."""
        return self._acf("GET", f"/definition/{connector_id}")

    def save_connector(self, connector_id, definition: dict) -> None:
        """PUT /acf/v1/connector/update/{id} -- what the editor's Save button sends: the whole document, replacing the draft's."""
        if not self._acf("PUT", f"/update/{connector_id}", definition).get("success"):
            raise ConnectorApiError(f"Control Room did not save connector {connector_id}.")

    def set_connector_icon(self, connector_id, file_name: str, svg: str) -> None:
        """PUT /acf/v1/connector/icon/{id} -- the editor's Edit icon > Save: a multipart upload with the fields isSystemDefault=false and pkg_icon (the file; found by hooking FormData in the editor). Saving the
        document with PUT /update/{id} silently keeps the default icon, so the logo has to go through this call. SVG only, under 100 KB."""
        self._acf("PUT", f"/icon/{connector_id}", files={"isSystemDefault": (None, "false"),
                                                          "pkg_icon": (file_name, svg.encode("utf-8"), "image/svg+xml")})

    def test_connector_action(self, connector_id, method: str, url: str, headers: dict | None = None, body: str | None = None) -> dict:
        """POST /acf/v1/connector/test/{id} -- the editor's Test tab. Control Room makes the call for you with the URL
        already filled in (base URL + endpoint + query). Returns {apiResponse (text), apiResponseCode, apiHeaders}."""
        payload = {"method": method, "url": url, "headers": [{"key": k, "value": v, "type": "STRING"} for k, v in (headers or {}).items()]}
        if body is not None:
            payload["request"] = {"type": "RAW", "raw": body}
        return self._acf("POST", f"/test/{connector_id}", payload)

    def publish_connector(self, connector_id, version: str) -> None:
        """POST /acf/v1/connector/publish/{id} {"version"} -- turns the draft into a package (it can take a minute; see
        wait_for_connector_package). The UI computes the version for you; the API wants it spelled out, and a blank one is a 400."""
        if not version:
            raise ValueError("publish_connector needs a version, e.g. '1.0.0' (see next_connector_version).")
        self._acf("POST", f"/publish/{connector_id}", {"version": version})

    def edit_published_connector(self, package: dict) -> dict:
        """POST /acf/v1/connector/package/edit -- Packages > (a published connector) > Edit...: makes a new DRAFT copy
        to change and publish as the next version. `package` is a list_package_versions() row. Returns the draft's row."""
        return self._acf("POST", "/package/edit", {"id": package["id"], "version": package["packageVersion"],
                                                    "artifactName": package["artifactName"], "packageName": package["name"]})

    def delete_connectors(self, ids: list) -> None:
        """DELETE /acf/v1/connector {"ids": [...]} -- drafts only; a published connector is a package."""
        self._acf("DELETE", "", {"ids": list(ids)})

    @staticmethod
    def next_connector_version(existing: list) -> str:
        """'1.0.0' for a first publish, else the newest existing version with its patch number raised by one."""
        parsed = []
        for v in existing:
            parts = str(v).split(".")
            if len(parts) == 3 and all(p.isdigit() for p in parts):
                parsed.append(tuple(int(p) for p in parts))
        if not parsed:
            return "1.0.0"
        major, minor, patch = max(parsed)
        return f"{major}.{minor}.{patch + 1}"

    def wait_for_connector_package(self, name: str, version: str, timeout: int = 120, poll_interval: int = 3) -> dict:
        """Publishing is asynchronous: wait until package `name` lists `version`, and return that row."""
        deadline = time.time() + timeout
        while True:
            for row in self.list_package_versions(name):
                if row.get("packageVersion") == version:
                    return row
            if time.time() >= deadline:
                raise TimeoutError(f"package {name!r} {version} did not appear within {timeout}s of publishing "
                    "(Control Room answers success:true even when nothing is published; a connector name with a hyphen or other "
                    "punctuation is a confirmed cause. Use letters, digits and spaces only.)")
            time.sleep(poll_interval)
