# Live patching, file states, and gotchas confirmed on real builds

## Patch live content in place; never regenerate over the user's edits

The user edits bots, skills and agents in Control Room while you work. Always `GET .../content` first, change
only what you need, PUT it back. Build patch scripts that are **idempotent** (detect their own marker/variable
and exit "already patched"), default to a dry run, and take `--push`. Keep them in your project folder. Hand-built node constructors that match real nodes live in
`scripts/aa_node_helpers.py` (`bool_assign`, `str_assign`, `num_assign`, `increment`, `list_size`, `if_*`,
`string_eq`, `try_catch`, `step`, `comment`, `new_variable`, `session`, `var_ref`). Every shape there was
copied from a real node. `compile_steps` is still preferred for anything it can express.

## File states: public vs private, CHECKED_OUT vs CLONED

* A tenant may hold a PUBLIC set and a PRIVATE working set of the "same" bots with different file ids.
  Know which id each caller references (a `runApiTask`/`GenAIPromptCommand` points at a repository path in
  its own workspace). Edits to the private copy don't reach the public one; say so, don't assume.
* **File ids change when the user checks a set in/out or promotes it** (a whole private working set got new ids
  overnight; the old ids returned 404, and the public set had its own). Never hard-code ids across sessions: re-resolve
  by path in the workspace you mean (`POST /v2/repository/workspaces/{public|private}/files/list`, substring on
  `path`) and confirm `botStatus` before editing. A 404 on an id you used yesterday means this, not a deleted bot.
* `client.get_file_info(id)["botStatus"]`: `CHECKED_OUT` -> API-editable. `CLONED` -> read-only; PUT returns
  `400 repository.file.clone.edit.failure` (`FileCloneReadOnlyError`). No API to check out; ask the user, or
  give them the content to paste.
* **Description, rename and move are one call**: `client.update_file_info(id, name=, description=, parent_folder_id=)` = `PUT /v2/repository/files/{id}` with `name`, `description` AND `parentId`
  (found by recording the Control Room editor's own description edit). Leave out `parentId` and the server answers 404 "The folder wasn't found", which is why earlier probes (and an earlier version of this
  note) concluded there was no endpoint. Description is 255 characters at most. Worked on a private bot (description, rename and back) and on a checked-in bot (description, restored); each edit bumps `version`.
  The id stays the same, but anything that points at the file BY PATH (agent tool nodes, a task's skill reference, a process step) must be re-pointed after a rename or move.

## Restricted tags: a TaskBot's platform cannot be edited

`INTENDED_TARGET` (Windows vs macOS) is only settable in the create call (`tags` in the body) and answers
`400 restricted.tags` afterwards. Recreate instead of trying to patch; `tests/e2e/live.py` `deploy()` does this
automatically. Details in `confirmed-node-shapes.md`.

## Auth

`AAClient.authenticate()` caches a token in `~/.aa-code-ce/token_cache.json`. A stale/expired
token shows up as 401s mid-task: delete that file and retry. If authentication itself returns 401 the API key
is dead -- ask the user for a new one and write it to `~/.aa-code-ce/config.json` (`"api_key"`);
never echo keys back into chat or commit them.

## Real bugs and their fixes (each shipped once)

* **Dollar signs.** `$name$` is a variable; a literal dollar in an expression is written `$$` (run live: the expression `Hi $sName$, price $$100` returned "Hi Ada, price $100"). `str_assign` and `compile_steps` escape a lone dollar for you; when you patch a saved `{"expression": ...}` by hand, double every literal dollar yourself, and in script source that reads a variable too.
* **Deleting a variable leaves `logToServer` nodes with dangling `variableMapNames`** -> deploy failure. When
  you remove a variable, search every node for its name.
* **`Number: Increment` left the counter unchanged.** Use Number Assign with `"$n$ + 1"` (`increment()`).
* **`Dictionary: Get` on a boolean value throws.** Read booleans with `Json: Get node value` (returns the text
  "true"/"false") and compare with a string `If`.
* **`$sNum.String:toNumber$` on an empty string crashes the bot** (RUN_FAILED). Initialize numeric-string
  variables to `"0"` before anything that might not set them.
* **One row with no key corrupted a whole batch**: the loop appended a SKIP marker to the SQL clause *before*
  the throw. Probe the row's key into a scratch variable first so a bad row throws before touching any clause.
* **Python sessions must be closed** (`closeScript`) on both paths; Json sessions too (best-effort in catch).
* **STRING fields double-wrap** if you pass an already-wrapped value; pass plain values to `make_attribute`.
* **`collect_packages_used` gaps**: `GenAIPrompt` (skill call) and `ApiTask` (sub-task) packages must be present
  in `packages`; check after every build.
* **Sub-task removal helpers must walk `nodes`**, not `children`, at the root.
* **REST radius/limit caps** surface as 422s (MarketCheck rejects radius > 100); log the response body.
* A failed REST call can leave a "total found" variable empty; initialize it (see toNumber above).
* The `file/list` substring search is unreliable for just-created files; use ids you already have.
* **Postgres**: `ON CONFLICT (pk) DO UPDATE` on a shared primary key can flip row *ownership* between users
  (listings keyed by VIN flipped `search_username`). Decide ownership semantics before building, and scope any
  "retire rows not in this batch" statement by both source and user.

## Verifying data before trusting a tool

Spot-check the real output of each tool against ground truth you can compute independently (the VIN decoder
vs NHTSA on every distinct VIN pattern; deal rankings vs a manual query). Passing push validation and
`COMPLETED` status prove nothing about correctness.

## From the ExampleApp voice-agent build (verified live)
* **UIAgent package** (`UIWebAgentStart` agent narada|nova + browser, `UIWebAgentRun` goalList `[{session,url,userGoal}]`,
  `UIWebAgentEnd`): `UIWebAgentRun` returns a STRING JSON envelope; the text is at `results[0].output`. Reading a listing page
  took 45-60 s. Runs unattended on a macOS device via `/v4/automations/deploy`.
* **Json unwrap**: `StartSession` + `GetNodeValue "results[0].output"` returned empty when the extracted value was written
  back into the SAME variable that fed the session. Use separate variables (and assign the raw text to the output first as a fallback).
* **Database filters from an LLM**: use the Database package's `store` (stored procedure) command with one Input per
  parameter plus an Output (LONGVARCHAR), not `$var$` interpolation into SQL (injection; a "35k" cast error failed a run).
  Parse defensively inside the procedure (ignore unparseable numbers; invalid pattern returns no rows, not all rows).
* **Stale 401 mid-poll** even after `authenticate()`: delete `token_cache.json`; a new API key is needed only if auth itself 401s.
* Tools referenced by repository path survive file-id changes on check-in/out; tool snapshots embedded in an agent file do not
  refresh -- re-patch them after changing a tool's interface.
