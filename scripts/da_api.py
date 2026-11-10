#!/usr/bin/env python3
"""Control Room calls for Document Automation: learning instances, the generated process, and document runs.

All functions take an authenticated `scripts.aa_client.AAClient` (credentials come from onboarding). Nothing here
prompts; the CLI (`scripts/doc_automation.py`) and the build skill confirm with the user before any call that
creates, replaces or starts something.

Confirmed on a live Control Room:
- `POST /cognitive/v3/learninginstances/import/validate` (multipart `upload`) returns `fileKey`, `isNew`, ...; creates nothing.
- `POST /cognitive/v3/learninginstances/import` (multipart fileKey, feedbackOperation, isCloudExtraction) answers 204 and
  **creates the whole Document Workspace Process set** (process, extraction bot, download bot, init form) under
  `Bots\\Document Workspace Processes\\<LI name>\\`. No separate process build is needed.
- `DELETE /cognitive/v3/learninginstances/{id}` answers 204 and removes that folder with it.
- `GET /cognitive/v3/learninginstances/{id}/export` only QUEUES an export; the Control Room notifies the user with a
  download link. The user supplies the .dw file. Needed only for trained fingerprints/corrections, backups and moving
  an instance to another tenant.
- `POST /cognitive/v3/learninginstances` (JSON) creates an instance with no file; `GET` / `PUT
  /cognitive/v3/learninginstances/{id}` read and edit one with no file (the PUT body is not the GET answer: see
  `da_li.li_to_update_body`). Confirmed live with the plugin's own credentials: vendor change, enabling a built-in field,
  adding a custom field; the version number and the generated process set stay as they were.
"""
from __future__ import annotations

import json
import mimetypes
import urllib.parse
from pathlib import Path

TIMEOUT = 60
PROCESS_FOLDER = "Automation Anywhere\\Bots\\Document Workspace Processes"
FEEDBACK_NEW = "NO_OPERATION"   # first-time import
FEEDBACK_EXISTING = "MERGE"     # later versions; never REPLACE (orphans ASQs)


class DAError(Exception):
    pass


def _check(resp, what: str, ok=(200, 201, 204)):
    if resp.status_code not in ok:
        raise DAError(f"{what} failed: HTTP {resp.status_code} - {resp.text[:600]}")
    return resp


# ---------------------------------------------------------------- learning instances

def list_learning_instances_detail(client, page_size: int = 100) -> list:
    """Full records for every LI the user can see (name, id, genaiProvider, modelConnectionId, isCloudExtraction,
    domainName, learningInstanceProcesses, ...), from the paged list the Document Automation UI itself uses
    (POST /cognitive/v3/learninginstances/list, seen in a browser HAR)."""
    found, offset = [], 0
    while True:
        body = {"filter": {"operator": "and", "operands": []}, "sort": [], "page": {"offset": offset, "length": page_size}}
        data = _check(client.request("post", client.base_url + "/cognitive/v3/learninginstances/list", json=body,
                                     timeout=TIMEOUT), "list learning instances").json()
        batch = data.get("list", [])
        found += batch
        offset += page_size
        if not batch or offset >= (data.get("page") or {}).get("totalFilter", len(found)):
            return found


def list_learning_instances(client) -> list:
    """[{label: name, value: id}, ...] for every LI the user can see."""
    return [{"label": li["name"], "value": li["id"]} for li in list_learning_instances_detail(client)]


def find_li(client, name: str) -> dict | None:
    """{label, value, detail} for the LI with exactly this name, or None."""
    for li in list_learning_instances_detail(client):
        if li.get("name") == name:
            return {"label": li["name"], "value": li["id"], "detail": li}
    return None


def list_da_model_connections(client) -> list:
    """Model connections Document Automation can use (GET /cognitive/v3/modelconnection/da/list, what the import
    dialog lists): [{id, name, vendor{id,name}, model{id,name,displayName}, modelConnectionType, status, ...}]."""
    r = _check(client.request("get", client.base_url + "/cognitive/v3/modelconnection/da/list", timeout=TIMEOUT),
               "list model connections")
    return r.json().get("daModelConnections", [])


def list_domains(client) -> list:
    """Domains this tenant offers (Invoices, Bill of Lading, Waybill, Receipts, Utility Bill, User-defined, ...)."""
    r = _check(client.request("get", client.base_url + "/cognitive/v3/domains", timeout=TIMEOUT),
               "list domains")
    return [{"id": d["id"], "name": d["name"], "system": d.get("systemDomain")} for d in r.json()]


def model_connections_from_validate(validate_result: dict | None) -> list:
    """Model connections a learning instance can use, as carried in an import-validate response. Optional: with no
    connection the instance uses the AAI-hosted model for its GenAI vendor. For a live list of the tenant's
    connections use scripts.aa_assets.list_model_connections(client)."""
    return (validate_result or {}).get("daModelConnections", [])


def validate_dw(client, path) -> dict:
    """Upload a .dw for validation. Creates nothing. Returns the parsed metadata incl. fileKey and isNew."""
    path = Path(path)
    with path.open("rb") as fh:
        r = client.request("post", client.base_url + "/cognitive/v3/learninginstances/import/validate",
                          files={"upload": (path.name, fh, "application/octet-stream")}, timeout=120)
    data = _check(r, "validate").json()
    if not data.get("fileKey"):
        raise DAError(f"validate returned no fileKey: {r.text[:400]}")
    return data


def import_dw(client, validated: dict, is_cloud: bool | None = None, feedback: str | None = None,
              genai_provider: str | None = None) -> None:
    """Commit a validated upload. Creates the LI (isNew) or updates it. Always confirm with the user first.
    `genai_provider` is the .dw's genaiProvider; it is sent when the instance uses an AAI-hosted model."""
    if feedback is None:
        feedback = FEEDBACK_NEW if validated.get("isNew") else FEEDBACK_EXISTING
    if is_cloud is None:
        is_cloud = bool(validated.get("isCloudExtraction", False))
    files = {"fileKey": (None, validated["fileKey"]), "feedbackOperation": (None, feedback),
             "isCloudExtraction": (None, str(bool(is_cloud)).lower())}
    # The import form always names the model, exactly as the Control Room UI does (HARs of working UI imports):
    #   model connection -> modelConnectionId=<id>   (without it the import answers 204 but nothing is created)
    #   AAI-hosted model -> genaiProvider=Open_AI|Gemini|Anthropic
    if validated.get("modelConnectionId"):
        files["modelConnectionId"] = (None, validated["modelConnectionId"])
    elif genai_provider and genai_provider != "NA":
        files["genaiProvider"] = (None, genai_provider)
    _check(client.request("post", client.base_url + "/cognitive/v3/learninginstances/import", files=files,
                         timeout=120), "import")


def name_available(client, name: str) -> bool:
    """Whether no learning instance already has this name (what the wizard asks before it creates one)."""
    r = _check(client.request("get", client.base_url + "/cognitive/v3/learninginstances/checkavailability/"
                              + urllib.parse.quote(name, safe=""), timeout=TIMEOUT), "name check")
    return bool(r.json().get("available"))


def create_li(client, body: dict) -> dict:
    """Create a learning instance from JSON, exactly as the Control Room wizard does (`da_li.to_create_body` makes the body).
    This also makes its Document Workspace Process set and the `Test Mode-<name>` set. Always confirm with the user first."""
    r = _check(client.request("post", client.base_url + "/cognitive/v3/learninginstances", json=body, timeout=TIMEOUT),
               "create")
    return r.json()


def get_li(client, li_id: str) -> dict:
    """Read one learning instance: fields, tables, vendor, engine, status. This is the dict `da_li` edits."""
    return _check(client.request("get", f"{client.base_url}/cognitive/v3/learninginstances/{li_id}", timeout=TIMEOUT),
                  "read learning instance").json()


def update_li(client, li_id: str, li: dict) -> dict:
    """Edit a learning instance in place (`PUT`), from the dict `get_li` returned and `da_li.apply_changes` edited. The body
    is adapted here (`da_li.li_to_update_body`). Nothing is uploaded and the generated process set is left alone. A trained
    instance's fingerprints and corrections are not touched by field or vendor edits that have none, but that is only
    confirmed on an untrained instance: export first if the instance has validations. Always confirm with the user first."""
    from scripts import da_li
    r = _check(client.request("put", f"{client.base_url}/cognitive/v3/learninginstances/{li_id}",
                              json=da_li.li_to_update_body(li), timeout=TIMEOUT), "update learning instance")
    try:
        return r.json()
    except ValueError:
        return {}


def delete_li(client, li_id: str) -> None:
    """Delete a learning instance and its generated process folder. Irreversible; confirm first."""
    _check(client.request("delete", f"{client.base_url}/cognitive/v3/learninginstances/{li_id}",
                           timeout=TIMEOUT), "delete learning instance")


def request_export(client, li_id: str) -> str:
    """Queue an export. The user gets a notification with the download link and supplies the .dw."""
    r = _check(client.request("get", f"{client.base_url}/cognitive/v3/learninginstances/{li_id}/export",
                            timeout=TIMEOUT), "request export")
    return r.text


# ---------------------------------------------------------------- the generated process

def process_path(li_name: str) -> str:
    return f"{PROCESS_FOLDER}\\{li_name}\\{li_name}"


def process_uri(li_name: str) -> str:
    q = urllib.parse.quote
    return ("repository:///Automation%20Anywhere/Bots/Document%20Workspace%20Processes/"
            f"{q(li_name)}/{q(li_name)}")


def find_process(client, li_name: str) -> dict | None:
    """The generated Process file info (id, path, uri) or None if the LI has no process yet. Checks the private
    workspace first (where import/create leaves it, and where the rest of this module's publish/run flow expects
    it); a process a person has since checked in to the public workspace themselves (needed, for example, for a
    Process.CreateRequestV2 call from another bot to reference it -- see the doc_automation learnings) is still
    found, just reported from the other workspace."""
    try:
        return client.find_file_by_path(process_path(li_name), workspace="private")
    except Exception:  # find_file_by_path raises when nothing matches
        pass
    try:
        return client.find_file_by_path(process_path(li_name), workspace="public")
    except Exception:
        return None


def lookup_process(client, li_name: str) -> dict:
    body = {"repositoryReference": {"uri": process_uri(li_name), "workspace": "PRIVATE"}}
    r = _check(client.request("post", client.base_url + "/aari/v2/processes/lookup", json=body,
                             timeout=TIMEOUT), "process lookup")
    return r.json()


def publish_process(client, li_name: str) -> dict:
    body = {"sourceUri": process_uri(li_name), "workspace": "PRIVATE"}
    r = _check(client.request("post", client.base_url + "/aari/v2/processes/publish", json=body,
                             timeout=TIMEOUT), "process publish")
    return r.json()


def ensure_published(client, li_name: str, force: bool = False) -> str:
    """Make the LI's generated process runnable. Import creates it but does not publish it, and requests/create
    answers 404 until it is. Publishing is once per process version, not per run or per LI version, so look it up
    and publish only when the lookup says 404 (or when `force`, after the process or its bots were edited).
    Returns "published" or "already published"."""
    if not force:
        body = {"repositoryReference": {"uri": process_uri(li_name), "workspace": "PRIVATE"}}
        r = client.request("post", client.base_url + "/aari/v2/processes/lookup", json=body, timeout=TIMEOUT)
        if r.status_code == 200:
            return "already published"
        if r.status_code != 404:
            raise DAError(f"process lookup failed: HTTP {r.status_code} - {r.text[:600]}")
    publish_process(client, li_name)
    return "published"


# ---------------------------------------------------------------- running documents

def start_run(client, li_name: str, doc_path, output_folder: str) -> dict:
    """Run one document through the LI's process: register -> upload -> create request. One call per document.
    `output_folder` is a path on the device that executes the run (the user's own Bot Agent). The process writes
    Success\\ and Invalid\\ subfolders there. Starts a live automation run: confirm first."""
    doc_path = Path(doc_path)
    uri = process_uri(li_name)
    repo_ref = {"uri": uri, "workspace": "PRIVATE"}
    reg = _check(client.request("put", client.base_url + "/cognitive/v3/files",
                              json={"filename": doc_path.name, "repositoryReference": repo_ref}, timeout=TIMEOUT),
                 f"register {doc_path.name}").json()
    ref = reg.get("fileReference", {}).get("string")
    token = reg.get("fileAccessToken")
    if not ref or not token:
        raise DAError(f"file registration returned no reference/token: {json.dumps(reg)[:300]}")
    ctype = mimetypes.guess_type(doc_path.name)[0] or "application/octet-stream"
    with doc_path.open("rb") as fh:
        _check(client.request("post", f"{client.base_url}/storage/v1/file/{token}",
                             files={"upload": (doc_path.name, fh, ctype)}, timeout=120), f"upload {doc_path.name}")
    body = {"teamId": None, "repositoryReference": repo_ref,
            "inputs": {"LearningInstanceName": {"string": li_name}, "InputFile": {"type": "FILE", "string": ref},
                       "InputFileName": {"string": doc_path.name}, "OutputFolder": {"string": output_folder}}}
    return _check(client.request("post", client.base_url + "/aari/v2/requests/create", json=body,
                                timeout=TIMEOUT), f"create request for {doc_path.name}").json()


DOC_EXTENSIONS = {".pdf", ".tif", ".tiff", ".jpg", ".jpeg", ".png"}


def discover_documents(folder, explicit: list | None = None) -> list:
    if explicit:
        paths = [Path(p) for p in explicit]
        missing = [str(p) for p in paths if not p.is_file()]
        if missing:
            raise DAError(f"file(s) not found: {missing}")
        return paths
    folder = Path(folder)
    if not folder.is_dir():
        raise DAError(f"documents folder not found: {folder}")
    docs = sorted(p for p in folder.iterdir() if p.suffix.lower() in DOC_EXTENSIONS)
    if not docs:
        raise DAError(f"no documents ({sorted(DOC_EXTENSIONS)}) in {folder}")
    return docs
