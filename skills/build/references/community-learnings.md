# Community learnings

Confirmed discoveries contributed by people using this plugin, merged by the maintainer from exported learnings files
(`scripts/learnings.py export` / `merge`). Each entry was verified by running it against a real Control Room. This file
starts empty and grows with each release; the older findings from the plugin's own development live in the other
references (`confirmed-node-shapes.md`, `live-patching-and-gotchas.md`, `self-testing.md`).

This file holds the learnings that belong to no single capability (areas `rest`, `json`, `database`, `testing`, `platform`, `control_room_api`, `onboarding`, `prompting`, `other`). Learnings about a capability live beside it: `capabilities/<id>/references/community-learnings.md` (`python3 scripts/learnings.py routes` lists which area goes where).

### [onboarding] When setup.py check passes under system Python 3.9 but ~/.aa-code-ce/venv holds Python 3.12 packages, importing scripts.aa_client with python3 fails; run onboarding code with ~/.aa-code-ce/venv/bin/python instead.
- symptom -> 'import requests' falls into the venv's site-packages and urllib3 raises TypeError on 'type | type' under 3.9 -> cause: venv built with Python 3.12 while python3 is 3.9.6 -> fix: invoke scripts with ~/.aa-code-ce/venv/bin/python
- evidence: python3 failed with TypeError in urllib3/_base_connection.py; the venv python (3.12.13) authenticated, built the catalog and passed the self-test

### [control_room_api] find_file_by_path on a folder that does not exist can raise a 'matched N files, expected exactly 1' error because the substring search matches siblings with the same prefix, so that error does not mean the folder exists.
- symptom -> searching 'Bots\Claude' matched ClaudesLearnings and its children -> cause: substring filter on path -> fix: treat an ambiguous result with no exact-path candidate as 'not found' and create the folder with create_folder
- evidence: Live call matched 3 files under Bots\ClaudesLearnings; create_folder under Bots then returned a usable folder id and a bot was created and run inside it

### [json] A Json.StartSession node's returnTo must use the nested session shape {type:SESSION, sessionName:{type:STRING,string:name}, sessionTarget:LOCAL}; a plain-string sessionName is rejected on push.
- symptom -> PUT content returns 400 repository.exception.invalid.bot.content.update 'incompatible content' -> cause: return_to sessionName given as a bare string -> fix: pass the nested dict plus sessionTarget LOCAL (as in tests/fixtures/real_bots)
- evidence: Narrowing pushes: Json start/get/end subset returned 400, every other subset 200; after the fix the full bot pushed and ran

### [rest] Rest.restGet's returnTo variable must be DICTIONARY with subtype STRING; a DICTIONARY with no subtype deploys as DEPLOY_FAILED ('returns DICTIONARY of STRING').
- symptom -> deployment compile error about restGet data type -> cause: variable subtype missing -> fix: set subtype STRING on the dictionary variable
- evidence: Run failed with that message; adding subtype STRING let the same bot run and return real Open-Meteo data

### [onboarding] ensure_folder can raise PathNotFoundError for an existing top-level folder like 'Bots' on a tenant with hundreds of repository paths, while an exact-match path filter finds it.
- Symptom: client.ensure_folder('Bots\<a>\<b>') raised PathNotFoundError "Top-level folder 'Bots' doesn't exist" although Bots exists. The substring path search for 'Automation Anywhere\Bots' reported totalFilter=444 matches, and the exact-match query did return the folder. Likely cause (not confirmed): find_file_by_path reads only the first page of substring results so the exact folder is not among them. Workaround: POST /v2/repository/workspaces/private/files/list with filter {operator: 'eq', field: 'path', value: 'Automation Anywhere\Bots\<a>\<b>'} to get the folder id directly, then use that id as the parent folder.
- evidence: ensure_folder raised PathNotFoundError; the eq-operator query for 'Automation Anywhere\Bots' returned totalFilter=1 with the Bots directory, and the eq query for the nested target folder returned its directory id; create_bot, save_bot_content and run_and_capture_output then passed in that folder.

### [control_room_api] Republishing a private Process keeps its processInfoId; only processId changes, and only when the content changed, so a front end (Appsmith or other) can store processInfoId and start runs with it.
- symptom -> unclear whether stored ids break after republish -> processId is new after an edit and requests/create rejects it (404 Invalid Process id) -> store and start with processInfoId; republish after edits so runs pick them up
- evidence: verified 2026-11-06: publish twice unchanged gave identical ids; after an edit processId changed and processInfoId did not; runs on the old and new processInfoId both SUCCESS; the new processId answered 404. Replaces a shared report that said to publish before each batch.

### [testing] Appsmith REST queries default to a 10 second timeout and an awaited Query.run() can return an error object without throwing, so a failed start looked like a running job.
- symptom -> UI showed Running but no request existed in Control Room -> timeout and unchecked response -> raise the query timeout (Appsmith documents a 10000 ms default and a 60000 ms maximum, so about 90 s is not settable; poll instead of one long call) and throw when token, processInfoId or ref are missing from the responses
- evidence: No new activity in Control Room after the click; checks added to the page script
- status: 10 s default verified in Appsmith's query-settings docs (2026-11-06); whether an awaited run() rejects or resolves on failure is not documented, so check the response either way

### [testing] Document Automation output files are named <guid>_<input name>.csv and the GUID can contain the input id text, so a loose glob picks the wrong file.
- symptom -> wrong CSV read for one input -> glob matched the GUID part -> match on *_<input id>*.csv and take the newest
- evidence: Wrong data returned for one input until the glob was anchored
- status: verified 2026-11-06 against real outputs: <guid>_<input name without its extension>.csv in Success; a re-run of the same document leaves a second file, so take the newest. The TaskBot Extract data action writes <name>.csv with no guid.

### [prompting] A prompt rule such as 'return MATCHED only when payments is non-empty' was ignored twice by GPT-4.1; enforce such rules with a deterministic check after the skill, not wording alone.
- symptom -> skill still returned MATCHED against a wrong source line -> model does not honour the guard reliably -> add a downstream validation (here the posting system's total check) and a post-check in the API task
- evidence: Same wrong match returned after two prompt tightenings
- status: single report, not reproduced (checked 2026-11-06)

### [testing] Starting several Process runs at once that call Document Automation and API tasks caused connection resets; staggering starts by about 6 seconds avoided it.
- symptom -> connection reset errors on parallel starts -> burst load on the device and API tasks -> start runs with a few seconds between them
- evidence: Batch of staggered runs completed
- status: single report, not reproduced (checked 2026-11-06)

### [platform] python3 on Windows can be the Microsoft Store alias stub when no real Python is installed; if python3 prints a Store prompt, call python.exe by its full path.
- symptom -> python3 prints a Store prompt or fails -> alias stub -> use the real interpreter path
- evidence: Scripts ran with full path
- status: on a machine with Python installed the WindowsApps python3 alias ran the real interpreter (checked 2026-11-06), so this only bites where Python is missing
