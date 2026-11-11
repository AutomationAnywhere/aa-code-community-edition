# Self-testing a built automation

**If the goal is "see what's happening with a run" -- checking whether a
deployment is still running, whether it succeeded, or reading its output
-- that is entirely this file, done through the Activity API
(`POST /v3/activity/list` + `GET /v3/activity/execution/{id}`), never a
browser.** This has been the most common real case of reaching for a
browser tool unnecessarily -- "let me check on this" is not a reason to
watch Control Room's UI; it's a `poll_activity()` call.

Read this before self-testing any automation this skill builds — it's the
difference between "pushed with `hasErrors: false`" (proves the JSON is
well-formed) and "actually ran and produced correct output" (proves it
works). `hasErrors: false` on push is necessary, never sufficient — every
real bug this skill has hit so far (a missing `Step` package, a REST auth
field not resolving at runtime, a WHILE-loop double-processing a page, an
unquoted SQL string) passed push validation cleanly and only showed up on
an actual execution.

## Use the blessed helper, don't hand-roll requests calls

`scripts.aa_client.AAClient.run_and_capture_output(bot_id, bot_input=None,
timeout=180, poll_interval=5)` is the tested, confirmed-correct entry
point — deploys an API Task headlessly (private or public file id), waits for it to reach a
terminal status, and returns its output variables as plain Python values
(already unwrapped from AA's tagged `{"type": ..., ...}` shape via
`bot_builder.unwrap_aa_value`):

```python
import sys
sys.path.insert(0, PROJECT_ROOT)
from scripts.aa_client import AAClient, SelfTestExecutionError

client = AAClient.from_config()
try:
    outputs = client.run_and_capture_output("101523768")
    print(outputs["lCleanListings_output"])  # a plain Python list, not a tagged dict
except SelfTestExecutionError as e:
    print(f"self-test failed: {e}")  # carries the real activity/execution error detail
```

This exists specifically so every future session doesn't re-derive the
deploy/poll/fetch sequence from scratch against a live tenant the way this
one did — including a wasted round-trip from sending `"fileId"` instead of
the correct `"botId"` field, which gets a bare, unhelpful `500
{"message": "An unexpected problem occurred"}` with zero hint at the real
cause. If you ever find yourself about to write a fresh `requests.post` to
`/v4/automations/deploy`, stop and use this helper instead — if it's
missing a capability you need, extend it (with a test) rather than
duplicating the deploy/poll logic ad hoc in a scratch script. Every prior
session that did exactly that lost the knowledge the moment the scratch
script wasn't saved anywhere durable.

**Private or public both work for this path** (the older note here said public only; that was wrong for this tenant -- see "Later findings"). If a run fails, first confirm the id still exists (`AAClient.get_file_info`) before suspecting the workspace; the hotbot mechanism further down really is public-only.

## Later findings (from building a multi-task solution)

* **Inputs are tagged dicts.** `run_and_capture_output(bot_id, {"sDealsJson": {"type": "STRING", "string": text}})`;
  NUMBER is `{"type": "NUMBER", "number": "5"}`, BOOLEAN `{"type": "BOOLEAN", "boolean": True}`. Outputs come back
  unwrapped to plain Python values.
* **Private-workspace API Tasks run headlessly -- pass the PRIVATE file id.** Verified repeatedly: a `CHECKED_OUT`
  private API Task deployed and returned real outputs through `run_and_capture_output`. The PUBLIC-only notes
  elsewhere in this file are wrong for this tenant; don't copy bots to public just to test.
* **A bare `500 generic.server.exception` from `/v4/automations/deploy` usually means the id is wrong, not that
  the workspace is.** Check, in order: (1) the id still exists (`get_file_info` -> 404 means it is gone) -- **ids
  change after every check-in/check-out cycle**, so a script's hard-coded id goes stale silently; (2) the body
  field is `botId`, not `fileId`; (3) the file is saved (`CHECKED_OUT`/current content). A mis-diagnosis here once
  led to wrongly concluding "private bots can't be run".
* **Edit -> save -> re-run reflects the new content every time on this path** (no caching): a probe bot saved as
  `version-1`, `-2`, `-3` returned exactly those three strings from three consecutive runs. A brand-new private
  bot (`botStatus: NEW`) runs too, and a bot you created yourself can be deleted afterwards (`delete_file`).
  Hotbot's caching (below) does not affect `run_and_capture_output`.
* **Table-driven runs**: `client.run_cases(file_id, [{"name", "inputs", "check"}])` -- plain Python inputs are
  tagged by `tag_inputs`, `check(outputs)` returns a problem string or None, each case prints PASS/FAIL, and a run
  that errors is recorded as a failed case instead of crashing the script.
* **Scope path lookups to the workspace**: `find_file_by_path(path, workspace="private")`. Unscoped, it returns
  the public copy only, which is how a test can silently hit the wrong file.
* **TaskBots run on a real device, not headlessly -- and you can do that yourself.** Verified end to end:
  `client.run_on_device_and_capture_output(file_id, run_as_user_id)` deploys with `unattendedRequest` +
  `deviceUsageType: RUN_ONLY_ON_DEFAULT_DEVICE` to that user's default device and returns the TaskBot's output
  variables. Find a connected device with `POST /v2/devices/list` (filter `status = CONNECTED`; each device lists its
  `defaultUsers`). **Only run on a device that belongs to the person you are working for** -- the tenant lists dozens
  of other people's PCs; use a run-as user id the user gives you or confirms, never pick one yourself. A run that
  ends `DEPLOY_FAILED`/`RUN_FAILED` raises `SelfTestExecutionError` whose message is the real compile/runtime error
  (including the failing line), which is the quickest way to debug a TaskBot. While debugging, build WITHOUT the
  try/catch so that error surfaces instead of being swallowed (see "First self-test" below); put it back after.
  A UI Agent still needs the user (it is driven by a browser/desktop session).
* **Test each layer separately and in order**: pure Python offline -> leaf task -> parent that calls it (the
  parent run proves the sub-task wiring and the output bubbling) -> skill (editor) -> agent. Check the
  *content* of outputs (counts, a known row), not just `COMPLETED`.
* **Failure paths are testable**: pass junk (`"not json"`, an empty list, a row with no key) and assert
  `bSuccess == False`/a warning and that nothing destructive happened.
* **Tasks with side effects** (DB writes, sending email): use the isolation rules in `capabilities/api-task/ROLE.md` ("Isolate before touching shared state") -- synthetic
  keys/usernames, a recipient you control, and say what the run will do before running it.

## What actually happens under the hood (for when the helper's behavior needs debugging)

1. `POST /v4/automations/deploy` with `{"botId": ..., "headlessRequest":
   {}}` — the documented, no-device-needed "Bot Deploy API (v4)" mode.
   Confirmed to support `PythonAPITask`/`ONDEMAND_CLOUD`, which neither
   hotbot (below) nor the debugger WebSocket (below) can run. Returns a
   `deploymentId` immediately; the bot runs asynchronously after that.
2. Poll `POST /v3/activity/list` with `{"filter": {"operator": "eq",
   "field": "deploymentId", "value": deployment_id}}` until the returned
   record's `status` leaves the in-progress set. Confirmed live sequence:
   `QUEUED` -> `UPDATE` (the in-progress status while actually running is
   literally the string `"UPDATE"`, not `"RUNNING"`) -> `COMPLETED`. This
   **is** documented — v3 Bot Execution Orchestrator API
   (`swagger/api/v3/bot-execution-orchestrator-api-supported.yaml`) —
   despite an earlier version of this file claiming otherwise; that claim
   came from finding it by capturing the Control Room UI's own Activity
   view traffic before ever checking whether a spec already covered it.
   See `references/control-room-api.md` for the full endpoint index —
   check there before assuming something is undocumented.
3. Fetch the full record via `GET /v3/activity/execution/{activityId}`
   (the `id` from the activity-list record, not the `deploymentId`). This
   is where the real payload lives: `botOutVariables.values` (every output
   variable, same tagged value shape as everywhere else in this codebase)
   and, on failure, an `error.message` with the real cause.

**`/v3/activity/list`'s own description explicitly excludes output
variables and callback info** -- it's a search/status endpoint, not where
you read results from. `run_and_capture_output()` already does the right
thing (poll `/list` for status, then fetch the full payload from
`/execution/{id}`), but if you're ever hand-rolling this, don't stop at
`/list` expecting output there.

**Always poll by `deploymentId`, never by `automationName` or bot name.**
A deployment that fails *before* an execution even starts (e.g. malformed
bot JSON) does not produce a normal execution record searchable by name
-- it only shows up in `/activity/list` when filtered by the
`deploymentId` you got back from the deploy call, with `status:
"DEPLOY_FAILED"` and a `message` explaining why. Confirmed live: a bad
deploy's activity record simply doesn't turn up when searching by
`automationName`, which looks exactly like the deployment vanished rather
than failed -- always keep and poll by the `deploymentId` from the deploy
response, never reconstruct a search by name after the fact.

## Two other mechanisms exist — when you'd reach for them instead

**API Task execution ("hotbot")** — `swagger/api/v1/api-task-execution-
details.yaml`. Confirmed working end-to-end for bots that don't use
`PythonAPITask`. Three calls: `PUT /orchestrator/v1/hotbot/config/create`
(`{"fileId": ...}`) to allocate, `POST /orchestrator/v1/hotbot/config/
accessdetails` (`{"botRepositoryPath": [...]}`) to get a dynamic per-fileId
execute URL + a short-lived bearer token, then `POST {"botInput": {}}` to
that URL to run the bot and get its outputs back directly in the response.
No device, no Bot Agent, no browser — pure REST, and (unlike the v4-deploy
path) synchronous, so it's the faster choice when the bot genuinely has no
`PythonAPITask` step. Two real gotchas:
- **(Hotbot only -- not `run_and_capture_output`) works only for a bot in the PUBLIC workspace** — a private-workspace
  bot's `accessdetails` call fails with `repository.exception.file.notfound`
  even for an exactly-matching path.
- **Appears to cache compiled content per fileId** — pushing new content to
  an already-allocated fileId and re-executing can return the PREVIOUS
  run's output, not the new content's (confirmed: changed a debug string,
  re-pushed, re-executed, got the old string back even after a 30s wait).
  No refresh/invalidate endpoint is documented. The reliable fix: delete
  the file and recreate it with `create_bot` (a fresh fileId gets a fresh,
  uncached hotbot URL), then push again. A brand new allocation's
  `execute` call also needs a warmup retry loop (a few `404`s over the
  first ~20-40s are normal before the underlying Knative service is
  routable — retry rather than treating the first `404` as failure).
- **This tenant's hotbot allocation is licensed and can run out** —
  `config/create` can fail with `{"code":
  "license.exceeded.server.exception", "message": "API Task Allocations
  limit exceeded."}` if too many configs are already allocated. If this
  happens, prefer the v4-deploy path above (no per-bot allocation limit
  observed) rather than hunting for a way to free the slot.

**Debugger WebSocket** — undocumented, found via a HAR capture of a real
debug run, not in any published Swagger spec. Confirmed this genuinely
executes a bot; output retrieval still unconfirmed. `PUT /v1/debugger/
points/files/{fileId}` registers `watchVariables`/`breakpoints`. `POST
/v1/debugger/start` (`{"fileId", "deviceId", "deviceUsername", "botInput":
{}, "debug": true, ...}`) kicks off a real run and returns a
`debugSessionId`. Read results from `wss://<base>/realtimeservice/
debuggerservice/{debugSessionId}?lang=en-US`. Reports real
deployment/execution stages and surfaces real compile errors as
`preProcessingError` before `started` — useful as a fast pre-flight check
even without output retrieval. **Still unconfirmed**: how to retrieve
populated `watchVariables` values, and how to resume past a paused
breakpoint (every guessed "continue" request, REST and WebSocket alike,
failed). Given the v4-deploy path now covers output retrieval for
everything hotbot can't (specifically `PythonAPITask`), this gap mostly
only matters for TaskBots or step-by-step debugging.

## First self-test of a new bot: strip the try/catch, don't trust it yet

The per-session try/catch discipline documented in
`references/confirmed-node-shapes.md` is correct for a *production* bot --
but it actively hides bugs during a first self-test, because a caught
exception that's silently skipped (`loop_continue()`) produces exactly the
same `COMPLETED`-with-real-looking-but-wrong-output result as genuinely
correct logic that happened to find nothing. Confirmed live: a JsonPath
filter-predicate bug (see `references/confirmed-node-shapes.md`) made
*every single loop iteration* fall into its catch block, and the run
still reported `COMPLETED`, no `error` field set, zero exceptions visible
anywhere -- indistinguishable from "ran correctly, found no matches"
without deliberately looking closer.

**When self-testing a bot for the first time (or after a change to logic
inside a try block), deploy a version with the try/catch either removed
or changed to write the real exception into an output variable instead of
swallowing it** -- e.g. `catch` writes `$sErrorMessage$` from whatever
error-detail expression is available, and that variable is checked in the
self-test assertion. Only put the real try/catch back (silent skip, or
whatever recovery the production bot needs) once the happy path is
confirmed against real data. A run reporting `COMPLETED` with an empty or
suspicious-looking output is not evidence of correctness by itself --
check the actual values, and if anything looks off, this is the first
thing to try before assuming the bug is somewhere else.

## Finding an endpoint you need

**Check `references/control-room-api.md` first** — it's a curated index of
every endpoint this skill has confirmed working (repository/folders,
credential vault, execution, devices, packages, auth, scheduling), built
directly from this tenant's own Swagger specs. Most things you'd reach for
a browser to look up (a folder's ID, a locker's exact credential names, a
running job's status) already have a documented endpoint listed there —
check it before concluding something needs manual lookup.

If it's genuinely not there, check this Control Room tenant's own live
Swagger docs directly — every real Control Room publishes them, and they
reflect that tenant's actual API surface:

```
GET <base_url>/swagger/          # lists every published API spec by version (v1-v4)
GET <base_url>/swagger/api/v2/repository-management-api.yaml   # or whichever spec covers the operation
```

Fetch the relevant `.yaml` and grep it for the resource name to find the
exact path, method, and request/response schema. This is authoritative,
not a guess, and much faster than binary-searching request bodies against
a live error. **Check every version's spec list, not just the ones that
seem obviously relevant** — the v3/activity endpoints were once wrongly
documented in this file as "undocumented, found via UI network capture,"
when they were actually sitting in the v3 Bot Execution Orchestrator
spec the whole time; nobody had checked it. Only the debugger WebSocket in
this file is confirmed genuinely absent from every spec `/swagger/` lists.


## Testing Processes: what a step really received, fixtures, and test scope

* **What each step received.** The request record's `inputs` shows the values sent, even when no step could read them.
  `GET /aari/v2/tasks/ref/<request ref>-<step n>` (e.g. `2243-1-2`) lists in `inputs` only the mappings that resolved, plus `outputs`; an
  unresolved mapping is missing, not empty. It answered for Form, Bot and Agent steps. Check it first when a Process returns default-looking values.
* **A fixture first step.** Test the Process logic apart from its inputs with a test copy whose first step is an API Task that returns
  constant values (a request text, a forced status such as `unavailable`, a bad model reply); downstream `$&Step{output}{x}$` references
  bind to it. Use the same pattern to force failure branches. Keep fixtures and test copies in a test folder; never promote them.
* **Component tests hold only what the component can run.** A forced timeout, a mocked HTTP 500 or a fake model reply cannot run
  against an AI Skill or API Task through its own inputs, and a Form cannot run on its own. Mark such cases as Process-level (fixture or
  stub step) instead of failing the component, or the build loop keeps rebuilding a component that is not broken.
* **Timing TaskBot steps.** A private TaskBot step took 45-84 s from request to start on one device even with nothing else running, so a
  short Delay cannot show whether one bot is queued behind another. Two headless API Task waits ran side by side (2026-11-05).

## Not runnable with `run_and_capture_output`

AI Agents (`aiagent`) and TaskBots/UI Agents cannot be run headlessly with the helper above. Agents: use the AARI
`requests/create` API (see `control-room-api.md`). TaskBots: deploy with `unattendedRequest` +
`deviceUsageType: RUN_ONLY_ON_DEFAULT_DEVICE` to a connected device (also in `control-room-api.md`) and poll by
`deploymentId`.
