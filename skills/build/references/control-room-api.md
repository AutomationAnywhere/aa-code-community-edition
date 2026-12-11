# Control Room API reference

**Read this before ever reaching for a browser tool to look something up in
Control Room.** Every folder ID, file ID, credential locker name, running
job, and execution result this skill needs is reachable through a
documented REST endpoint with your existing API key -- there is no
legitimate reason to click through the Control Room UI or drive a browser
to *find* something. The plugin opens a browser in two places only: the
local sign-in form of onboarding (so the API key is never typed in chat),
and `scripts/editor_check.py` when the user wants the editor's own verdict
on a saved file. Everything else below has a real endpoint.

This file is generated from **this tenant's own live Swagger docs**
(`<base_url>/swagger/`), not from AA's public documentation -- a real
Control Room always publishes its actual current API surface there, and
that's the authoritative source if anything here seems wrong or a package
version has changed the shape. If you need an operation not listed here,
check `<base_url>/swagger/` yourself before guessing: it lists every spec
by version (v1-v4), and `GET <base_url>/swagger/api/<version>/<spec>.yaml`
returns the raw OpenAPI document.

Every call below needs `X-Authorization: <token>` from `AAClient.
authenticate()` (`scripts/aa_client.py`) -- omitted from each example for
brevity. `AAClient` already wraps the calls this skill uses most often;
where noted, prefer the wrapper over hand-rolling `requests` calls.

## How the filter/sort/page request shape works

Almost every `POST .../list` endpoint below (repository, credential
vault, devices, activity, audit) takes the same request body shape --
learn it once:

```json
{
  "filter": {
    "operator": "substring",
    "field": "name",
    "value": "UpsertListings"
  },
  "sort": [{"field": "name", "direction": "asc"}],
  "page": {"offset": 0, "length": 200}
}
```

`filter.operator` is one of `NONE, lt, le, eq, ne, ge, gt, substring, and,
or, not`. Combine conditions with `and`/`or`, each an `operands` array of
nested filter objects:

```json
{"filter": {"operator": "and", "operands": [
  {"operator": "eq", "field": "type", "value": "file"},
  {"operator": "substring", "field": "name", "value": "Upsert"}
]}}
```

Omitting `filter` entirely returns everything (paginated) -- fine for a
small tenant, but always page through large result sets rather than
assuming one page has everything (`page.offset`/`page.length`, response
`page.total`/`page.totalFilter`).

## Repository Management API (v2) -- folders, files, dependencies

This is the one that eliminates "I need to see the CR to find a folder
ID." Base path `/v2/repository`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/file/list` | Search **every** file/folder in the repository (both workspaces) by filter -- the general-purpose "find something's ID" endpoint. Response's `id`/`parentId` fields are what every other endpoint below needs. Wrapped by `AAClient.find_file_by_path()` for the common "resolve this path string" case -- see below. |
| POST | `/workspaces/{workspaceType}/files/list` | Same search, scoped to one workspace (`public` or `private`). This is what `AAClient` calls today when hunting for a folder to push into -- see `skills/build/SKILL.md`'s folder-creation section. |
| POST | `/folders/{folderid}/list` | List only the direct children of one known folder ID. |
| POST | `/folders/{folderid}` | **Create** a subfolder under `{folderid}`. Body: `{"folderName": "..."}`. Wrapped by `AAClient.create_folder()`. **Not** `POST /files` with a directory content type -- see the "create_bot... never create_folder" warning in `skills/build/SKILL.md` for why that looks like it works but silently doesn't. |
| PUT | `/folders/{folderid}` | Rename/edit a folder. |
| DELETE | `/folders/{folderid}` | Delete a folder. |
| POST | `/files` | Create a bot/file. Wrapped by `AAClient.create_bot()`. **Not found in any spec this file was built from** (checked `v2/repository-management-api.yaml` specifically -- it lists every other `/files*` path below but not a bare `POST /files`). Confirmed working live regardless; either it's documented in one of the specs `/swagger/` lists that hasn't been checked yet (device-pools, license, blm, aari-process/team-management, um-api, botinsight -- none fetched for this reference), or it's genuinely undocumented the way the debugger WebSocket is. Worth checking the unfetched specs before assuming the latter. |
| DELETE | `/files/{id}` | Delete a file. Fails `412` if the file is checked out -- see `references/self-testing.md`'s checkout note; resaving content to the existing ID is usually the right move instead of delete+recreate. |
| GET | `/files/{fileid}/content` | Fetch a bot's current JSON. Wrapped by `AAClient.get_bot_content()`. |
| PUT | `/files/{fileid}/content` | Push new bot JSON (this saves the working copy; see `capabilities/api-task/ROLE.md`, "In the Control Room"). Wrapped by `AAClient.save_bot_content()`. |
| GET | `/files/{fileid}/parents` | Get a file's immediate parent folder(s) -- handy for confirming where something actually lives without a directory listing. |
| GET | `/files/{fileid}/dependencies` | List a bot's declared subtask dependencies. |
| PUT | `/files/{fileid}/dependencies/{workspaceId}` | Set a bot's dependencies. Body: `{"childFileIds": [...]}`. **`AAClient.set_dependencies()` currently calls `PUT /files/{fileid}/dependencies` with no `{workspaceId}` segment -- this doesn't match the documented path and has not been exercised live this session. Verify against a real call (check the response, not just a 2xx) before trusting it; if it's wrong, `workspaceId` is very likely the same numeric id that shows up as `workspaceId` in a bot's own metadata response (private-workspace pushes reported the calling user's own id there in this tenant).** |
| GET | `/role/{roleid}/folder/{folderid}/permissions` | View a role's permissions on a folder. |
| PUT | `/role/{roleid}/permissions` | Set repository role permissions. |
| POST | `/files/packagesVersionUpdate` | Bulk package-version update across bots. |
| POST | `/files/version/assignLabel` | Assign a version label to a bot. |
| POST | `/recover` | Recover deleted bots/files. |

**Resolving a path like `MyProject/Tools/MarketcheckListingsFetch` to a file
ID -- one call, use `AAClient.find_file_by_path()`, never a browser:**
```python
result = client.find_file_by_path("MyProject/Tools/MarketcheckListingsFetch")
print(result["id"], result["path"])
```
This is the fix for a real, repeated failure: given exactly this kind of
path, an agent said "I don't have a reliable API endpoint to search the
repository by folder path" and asked the user to open Control Room and
read a file ID off the URL bar -- despite `POST /file/list` being
documented right above. **The actual gap was a slash-direction trap, not
a missing endpoint**: confirmed live, a `substring` filter on the `"path"`
field matches a real path (`Automation Anywhere\Bots\MyProject\Tools\
MarketcheckListingsFetch`) that's missing the leading `"Automation
Anywhere\Bots\"` segment just fine -- but NOT if the query uses forward
slashes, which is exactly how a path gets typed in chat or in a prompt.
Forward-slash query -> zero matches -> "I don't have a way to do this,"
when a two-character `.replace("/", "\\")` was the entire missing piece.
`find_file_by_path()` does that normalization automatically and raises a
clear `ValueError` (listing every candidate) if the match isn't unique --
never silently guesses. Hand-rolling this call directly:
```python
import requests
resp = requests.post(
    f"{base_url}/v2/repository/file/list",
    headers={"X-Authorization": token},
    json={"filter": {"operator": "substring", "field": "path", "value": "MyProject\\Tools\\MarketcheckListingsFetch"}},  # backslashes -- forward slashes return zero results
)
for f in resp.json()["list"]:
    print(f["id"], f["path"])
```
Prefer `find_file_by_path()` over hand-rolling this -- it's tested and
already handles the slash trap and the ambiguous-match case.

**A relative-folder-path parameter, if a bot-creation body accepts one,
takes a single path segment, not a `/`- or `\`-separated hierarchy.**
Confirmed the hard way -- passing something like `"MyProject/Tools"` in one
call does not create or traverse two levels; it's treated as (or rejected
as) one literal segment name. To create or reach a nested folder, resolve
or create each level individually: search for the parent (`files/list`
above), `create_folder()` under it if missing, then use *that* folder's
own `id` as the next `parentFolderId` -- one level per call, never a
multi-segment path string in one request.

## Credential Vault API (v2) -- lockers and credentials

Base path `/v2/credentialvault`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/lockers/list` | Search lockers by filter (same shape as above). Use this to confirm a locker's exact name before referencing it in `CredentialRef` -- don't guess capitalization/spacing from what the user says out loud. |
| GET | `/lockers/{id}` | Get one locker. |
| GET | `/lockers/{id}/credentials` | List a locker's credentials -- confirms exact credential names. |
| GET | `/lockers/{id}/consumers` | Which roles can consume this locker (relevant to the `apitaskrunner`-style account issue this project hit once -- API Task execution runs under a specific account, which needs a role with access to the locker). |
| GET | `/lockers/{id}/members` | Who can manage this locker. |
| POST | `/credentials/list` | Search credentials by filter. |
| GET | `/credentials/{id}/attributevalues` | List a credential's attribute names -- confirms the exact `attributeName` for `CredentialRef`. |
| POST/PUT/DELETE | `/lockers`, `/credentials`, `/lockers/{id}/credentials/{credentialId}`, etc. | Full CRUD -- rarely needed by this skill (creating vault entries is normally the user's job), but available. |

## Executing and self-testing a bot

Three real mechanisms, already covered in depth in `references/self-testing.md`
-- summarized here for the endpoint index:

| Method | Path | Spec | Notes |
|---|---|---|---|
| POST | `/v4/automations/deploy` | v4 Bot Deployment API | **Documented.** Body: `{"botId": <int>, "headlessRequest": {}}` (or `attendedRequest`/`unattendedRequest`). `botId` is the correct field name -- confirmed directly against this tenant's own schema after `fileId` (every *other* endpoint's field name) produced a bare, unhelpful `500`. Use `AAClient.run_and_capture_output()` rather than hand-rolling this. |
| POST | `/v3/activity/list` | v3 Bot Execution Orchestrator API | **Documented** ("Searches automation executions") -- this was previously (wrongly) described in this skill as an undocumented endpoint found only via UI network capture. It's in the v3 Bot Execution Orchestrator spec; the earlier writeup just hadn't checked that spec. Filter by `deploymentId` to poll a specific run. Max page length 10,000. |
| GET | `/v3/activity/execution/{id}` | v3 Bot Execution Orchestrator API | **Documented** ("Gets job execution") -- the `{id}` is the activity record's own `id` from `/activity/list`, not the `deploymentId`. Carries `botOutVariables.values` and, on failure, `error.message`. |
| POST | `/v1/customautomation/logs` | **Undocumented -- found by watching the Activity > Logs tab** | Lines a run wrote with Log to Server (TaskBots and API Tasks). Body: `{"filter": {"operator": "eq", "field": "executionId", "value": "<activity id>"}, "page": {"offset": 0, "length": 200}}`; each record has `logMessage.logContent`, `logMessage.variableValues`, `logLevel`, `logCreatedTime`. Lags the run by 20-40 s; lines over ~900 characters are never stored. Use `AAClient.wait_for_server_logs`. See `references/debugging-with-logs.md`. |
| POST | `/v3/activity/manage` | v3 Bot Execution Orchestrator API | Documented, unused by this skill so far -- likely covers pause/stop/resume of a running job. Check if a future build needs to cancel a run. |
| POST | `/v3/activity/metrics` | v3 Bot Execution Orchestrator API | Documented, unused so far -- aggregate execution metrics. |
| PUT | `/orchestrator/v1/hotbot/config/create` | v1 API Task Execution Details | **Documented.** Allocates a hotbot config for a `fileId`. Body: `{"fileId": ...}`. Can fail with `license.exceeded.server.exception` if the tenant's API Task allocation limit is hit -- prefer v4 deploy if this happens rather than hunting for a way to free the slot. |
| POST | `/orchestrator/v1/hotbot/config/accessdetails` | v1 API Task Execution Details | **Documented.** Returns a per-fileId execute URL + short-lived token. Public-workspace bots only. |
| POST | `<dynamic per-fileId URL>/execute` | v1 API Task Execution Details | **Documented** (as a dynamic path in the spec, not a fixed one). Runs the bot; response includes `hotBotResult.botOutput` directly. |
| POST | `/v3/automations/deploy` | v3 Bot deploy API | Documented, older sibling of v4 ("Deploy a bot using runAs Users") -- v4 supersedes it for this skill's purposes; listed here in case a runAs-specific need comes up. |

**Genuinely undocumented** -- absent from every spec listed at
`<base_url>/swagger/`, found only via a HAR capture of a real Control Room
debug session the user provided:

| Method | Path | Notes |
|---|---|---|
| PUT | `/v1/debugger/points/files/{fileId}` | Registers `watchVariables`/`breakpoints`. |
| POST | `/v1/debugger/start` | Kicks off a real debug run, returns `debugSessionId`. |
| WS | `wss://<base>/realtimeservice/debuggerservice/{debugSessionId}` | Streams execution stages. **Still unconfirmed**: how to retrieve populated `watchVariables`, and how to resume past a paused breakpoint. See `references/self-testing.md` for the full state of what works and doesn't. |

Given the v4-deploy path now covers output retrieval for everything
hotbot can't (specifically `PythonAPITask`), this debugger gap mostly only
matters for TaskBots or genuine step-by-step debugging.

## Running an AI Agent from outside Control Room (AARI Process API v2) -- CONFIRMED LIVE

**An agent file cannot be started with `POST /v4/automations/deploy`.** Deploying an agent's file id (headless
or unattended) is accepted (200) but the run dies in ~0.3s with `RUN_FAILED` / `Runtime parameter
agent_activity_uuid is not present in the request` -- that parameter is supplied only by the agent launcher.
`AAClient.run_and_capture_output()` therefore cannot run agents (same as TaskBots/UI Agents for headless).

**The supported path** is the Process Composer / AARI API (`<base_url>/swagger/api/v2/aari-process.yaml`,
`basePath: /aari/v2`, header `X-Authorization`). Every agent has an auto-created process wrapper
(`processType: AGENT`, title = the agent's name); starting a request against that process runs the agent exactly
like launching it from the AI Governance page.

| Method | Path | Notes |
|---|---|---|
| POST | `/aari/v2/requests/create` | Body: `{"processId": <int>, "initiatorType": "USER", "inputs": {"<agent input name>": {"type":"STRING","string":"..."}}, "callbackInfo": {"url": "...", "headers": {...}}}`. Returns **201** `{"id", "ref": "1756-3", "activityUuid"}`. Provide one of processId / processPath / repositoryReference. For a private Process the `processId` field takes the **processInfoId** that `processes/publish` returns; the publish response's own `processId` answers 404 "Invalid Process id". The processInfoId stays the same when the Process is republished, even after an edit (verified 2026-11-06), so a front end may store it. `inputs` is a ValueMap keyed by the agent's input variable names. `callbackInfo` makes Control Room call your URL when the request completes (no polling needed). |
| GET | `/aari/v2/requests/ref/{ref}` | `ref` is the `"1756-3"` form (NOT `ref-1756-3`; the `ref-1756-1` that appears in activity-list `automationName`s is a decoration). Returns the whole run: `status`, `title`, **`info` (the agent's own final summary)**, `inputs`, `processType`, and `steps[]` -- one per planner turn (`subType: AGENT_PLANNER`) and per tool call (`name` = the agent's human-readable label such as "Checking freshness of saved listings for 28031", `progressStatus`, `executionStatus`, `stepState`). This is the only API view of the agent's tool-call trace; the AI Governance page itself is not reachable by API. |
| GET | `/aari/v2/processes/{id}/form` | The initial form for a process. |

* **Check-in and teams (found in the Control Room UI's own scripts; confirmed live):** `PUT /v3/repository/checkin` `{ids, excludedIds, comment}` publishes private files to the public workspace
  (`AAClient.check_in`); `POST /aari/v2/teams/list`, `POST /aari/v2/teams` (create), `PUT /aari/v2/processes/{id}/teams/add` `{ids:[teamId]}`; a request names `teamId`. `AAClient.run_process` wraps start and wait.
* **Finding the agent's process id:** `POST /aari/v2/processes/list` (page it; each item has `id`, `name`,
  `repositoryReference.uri`, `processType`) or fetch an existing request (`GET /requests/ref/{ref}` -> `process.id`). Only agents in the PUBLIC
  workspace have a process; a private working copy has none. Process ids are not file ids (agent file `101567357` ->
  process `100023814`).
* **Human-in-the-loop:** if the agent has HITL enabled and it is missing/invalid data, it opens a human task
  ("Requesting missing email address and ZIP code from user") and the request sits at `status: OPENED` with the HITL
  step `IN_PROGRESS` indefinitely. Nothing in this spec can cancel or answer it -- a person must close it in
  Control Room. **Validate inputs yourself before calling create** so automation never leaves orphan tasks.
* Prerequisites (from the spec): the calling user needs the system `AAE_Robotic_Interface` role and an Automation
  Co-Pilot business license.
* `status` values seen: `OPENED` (running or waiting on a human), `SUCCESS`. Treat anything else as "check `steps`".

**Web triggers are not a generic inbound URL.** The documented Event triggers are subscriptions to specific SaaS
apps (GitHub, Google Calendar, Jira, Outlook, ServiceNow; cloud-only, Enterprise license). The *Universal web
trigger* adds a generic **Listener** URL (and a beta Poller) for any webhook-capable app, but the public docs do
not say how its payload maps to automation inputs or whether it can start an agent. For "an outside system starts
an agent", use `requests/create` above.

**Other useful specs listed at `/swagger/`** (not all fetched): `v1/ai-agent-studio-api.yaml` (only custom-model
CRUD), `v1/trigger-api-supported.yaml` (create/delete event triggers), `v2/aari-team-management.yaml`.

**Deploying a TaskBot / UI Agent to a real device** (`POST /v4/automations/deploy`): body must be
`{"botId": "...", "unattendedRequest": {"runAsUserIds": [<default user id of the device>], "deviceUsageType":
"RUN_ONLY_ON_DEFAULT_DEVICE"}, "botInput": {...}}`. Sending `deviceIds` instead (no `deviceUsageType`) is rejected with
`DeviceUsageType.UNKNOWN_DEPLOYMENT_TYPE`. Find a connected device and its default user with `POST /v2/devices/list`
(`defaultUsers[]`).

## Audit API (v1)

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/audit/messages/list` | Documented, but **confirmed flaky in this tenant** -- returned `{"message": "Failed to connect to Elasticsearch server."}` most attempts this session, worked exactly once. Don't rely on it as a primary diagnostic path; prefer `/v3/activity/execution/{id}`'s own `error` field, or a bot's own `LogToFile.logToServer` output if you've added logging. |

## Devices (v2 Bot Execution Orchestrator API)

| Method | Path | Purpose |
|---|---|---|
| POST | `/v2/devices/list` | List devices/Bot Agents -- filter-by-name useful for finding a real `deviceId`/`deviceUsername` pair for the debugger path above, without asking the user to look one up. |

## Packages (v2 / v3)

| Method | Path | Purpose |
|---|---|---|
| POST | `/v2/packages/{name}/versions/usage` | Which bots use a given package -- useful before a package-version bump to see blast radius. |
| GET | `/v3/packages/versions/metainfo` | Not in the v2 list above (a v3 endpoint) -- name/version/status for every package this tenant has. Wrapped by `AAClient.fetch_package_metainfo()`. |
| POST | `/v3/packages/versions/details` | **Genuinely undocumented** -- absent from every spec `/swagger/` lists, found from real Control Room network traffic (a user noticed it in devtools), not AA's public docs. Body: `{"packages": [{"name": ..., "version": ...}, ...]}`. Returns the FULL command/attribute schema (types, rules, nested options, `allowedAgentTargets`, `returnType`/`returnSubtype`) for every package requested, batched -- confirmed live: 151 packages/1,345 commands for a real tenant in one call, cross-checked with zero gaps against every command/attribute used in `tests/fixtures/real_bots/*.json`. This is the actual answer to "AA doesn't expose the full schema through any API, only client-side in an authenticated editor session" -- that assumption, stated in this skill's own earlier design docs, was wrong; nobody had checked this endpoint. Wrapped by `AAClient.fetch_package_details()`, orchestrated end-to-end by `scripts.build_catalog.refresh_catalog()`. A sibling `/v4/packages/versions/metainfo` (also POST, also batched by name+version, seen in the same network capture) looks like it may overlap with this or with `/v3/packages/versions/metainfo` -- not independently tested; `/v3/packages/versions/details` is the one confirmed to carry the full schema. |

## Custom connectors (the editor's own "ACF" API, `/acf/v1/connector/...`)

Undocumented; found by recording the Control Room UI and replayed live. Create / read / save / test / publish / delete drafts and make a draft from a published connector: full table, bodies and gotchas in `custom-connectors.md`. Wrapped by `AAClient.list_connectors` ... `wait_for_connector_package`.

## Authentication (v1/v2)

| Method | Path | Purpose |
|---|---|---|
| POST | `/v2/authentication` | Get a bearer token. Wrapped by `AAClient.authenticate()`. |
| GET | `/v1/authentication/token` | Verify a token is still valid -- useful before a long-running operation instead of just letting a call fail with 401. |
| POST | `/v1/authentication/logout` | Invalidate a token. |

**Getting the authenticated user's own numeric ID** (needed for e.g. the
v3/v4 deploy APIs' `runAsUserIds`/`sharedRunAsUserId` fields): no endpoint
in any spec fetched for this reference returns "who am I" directly for an
API-key-authenticated session, and the obvious guesses don't work for a
typical API-key user -- `/v1/usermanagement/users?filter=` returned only
the `admin` user in this tenant, and `/v1/usermanagement/users/list` was a
`403` at this API key's permission level (the User Management API,
`v2/um-api-supported.yaml`, wasn't fetched for this reference -- check it
directly if a proper endpoint is needed; it may cover user lookup by
username at a permission level that isn't `403`). Confirmed working
fallback: the bearer token itself is a JWT, and its `sub` claim is the
calling user's numeric ID -- decode the token's middle segment (standard
base64url, no verification needed since you already trust the token you
just got back from `/v2/authentication`):
```python
import base64, json
payload_b64 = token.split(".")[1]
payload_b64 += "=" * (-len(payload_b64) % 4)  # restore stripped padding
user_id = json.loads(base64.urlsafe_b64decode(payload_b64))["sub"]
```
This is a real workaround, not a documented pattern -- prefer a proper
`um-api-supported.yaml` endpoint if one turns out to cover this at the
API key's permission level.

## Scheduling (v1/v2 Automations API)

Not used by this skill today, but documented and available if a future
build needs to schedule a bot rather than just deploy it once: `POST
/schedule/automations` (create), `PUT /schedule/automations/{id}`
(update), `DELETE /schedule/automations/{id}`, `POST
/schedule/automations/list` (search), plus v2-only
activate/deactivate/changeOwner variants.

## Late additions (confirmed live)

| What | How |
|---|---|
| Set a TaskBot's **platform** | `POST /v2/repository/files` with `"tags": [{"namespace": "INTENDED_TARGET", "value": "MAC_OS"|"WINDOWS"}]`; restricted afterwards (`400 restricted.tags`). `AAClient.create_bot` does it. Read with `AAClient.intended_target(info)`. |
| The API user's numeric id | The bearer token's JWT `sub` claim (`AAClient.current_user_id()`); `/v1/usermanagement/users/list` answers 403 for non-admin API users. |
| **Another named user's** default device | `AAClient.devices_for_user("micah_runner")` -> `{id, hostName, nickname, status, userId}` (from the same device list). Deploy with `run_on_device_and_capture_output(bot, userId)`: the device is chosen by the run-as user's default device. Only when the user names that machine. `DEPLOY_FAILED ... username or password is incorrect` means the run-as user's Windows login (device credentials / auto-login) is not set up or is wrong on that machine: the user fixes it in Control Room, never via the plugin. |
| The user's **own** connected devices | `POST /v2/devices/list` filtered `status = CONNECTED`, keep devices whose `defaultUsers` contain that id (`AAClient.my_connected_devices()`; `my_devices(connected_only=False)` also shows your machines whose Bot Agent is stopped). Two devices can share a hostname: identify by id/nickname. The tenant lists everyone's devices; only ever run on these. |
| Run a TaskBot for real | `POST /v4/automations/deploy` with `unattendedRequest {runAsUserIds, numOfRunAsUsersToUse, deviceUsageType: "RUN_ONLY_ON_DEFAULT_DEVICE"}` -> `AAClient.run_on_device_and_capture_output`. |
| List model connections | `POST /gai/prompttools/v1/modelconnection/list` (filter `tags.name=model_category`, `tags.value=Chat`; paged) -> `aa_assets.list_model_connections`. Detail incl. `modelParameters` and `selectedRoles`: `GET /gai/prompttools/v1/modelconnection/{id}`. |
| Can this user use a connection? | The user's roles (`GET /v2/usermanagement/users/{id}` -> `roles`; ids are strings) must include one of the connection's `selectedRoles` (ints) -> `aa_assets.usable_model_connections`. |
| Create an AI Skill like the editor | Create file -> `PUT .../content {"nodes":[]}` -> `PUT .../dependencies` -> `PUT /gai/prompttools/v1/prompt-templates/{fileId}` -> `aa_assets.create_ai_skill`. `metadata.id` must be the connection's id. |
| Exact-path lookup | `AAClient.find_file_by_path(path, workspace="private"|"public")` -- exact path wins over substring matches. |
