# Community learnings

Confirmed discoveries contributed by people using this plugin, merged by the maintainer from exported learnings files
(`scripts/learnings.py export` / `merge`). Each entry was verified by running it against a real Control Room. This file
starts empty and grows with each release; the older findings from the plugin's own development live in the other
references (`confirmed-node-shapes.md`, `live-patching-and-gotchas.md`, `self-testing.md`).


### [onboarding] When setup.py check passes under system Python 3.9 but ~/.aa-code-ce/venv holds Python 3.12 packages, importing scripts.aa_client with python3 fails; run onboarding code with ~/.aa-code-ce/venv/bin/python instead.
- symptom -> 'import requests' falls into the venv's site-packages and urllib3 raises TypeError on 'type | type' under 3.9 -> cause: venv built with Python 3.12 while python3 is 3.9.6 -> fix: invoke scripts with ~/.aa-code-ce/venv/bin/python
- evidence: python3 failed with TypeError in urllib3/_base_connection.py; the venv python (3.12.13) authenticated, built the catalog and passed the self-test

### [control_room_api] find_file_by_path on a folder that does not exist can raise a 'matched N files, expected exactly 1' error because the substring search matches siblings with the same prefix, so that error does not mean the folder exists.
- symptom -> searching 'Bots\Claude' matched ClaudesLearnings and its children -> cause: substring filter on path -> fix: treat an ambiguous result with no exact-path candidate as 'not found' and create the folder with create_folder
- evidence: Live call matched 3 files under Bots\ClaudesLearnings; create_folder under Bots then returned a usable folder id and a bot was created and run inside it

### [json] A Json.StartSession node's returnTo must use the nested session shape {type:SESSION, sessionName:{type:STRING,string:name}, sessionTarget:LOCAL}; a plain-string sessionName is rejected on push.
- symptom -> PUT content returns 400 repository.exception.invalid.bot.content.update 'incompatible content' -> cause: return_to sessionName given as a bare string -> fix: pass the nested dict plus sessionTarget LOCAL (as in tests/fixtures/real_bots)
- evidence: Narrowing pushes: Json start/get/end subset returned 400, every other subset 200; after the fix the full bot pushed and ran

### [api_task] A package used only inside an embedded token method (e.g. $n.Number:toString$) is not added by collect_packages_used, and the run fails with DEPLOY_FAILED "could not find action 'toString' in package 'Number'"; add the package entry manually or use the real command node.
- symptom -> push OK, deployment fails at compile -> cause: packages manifest lacks Number -> fix: append {name, version, settingsAttributes:[]} from the catalog, or use a Number node
- evidence: Run failed with that message; after appending the Number package the error moved on to the next issue

### [rest] Rest.restGet's returnTo variable must be DICTIONARY with subtype STRING; a DICTIONARY with no subtype deploys as DEPLOY_FAILED ('returns DICTIONARY of STRING').
- symptom -> deployment compile error about restGet data type -> cause: variable subtype missing -> fix: set subtype STRING on the dictionary variable
- evidence: Run failed with that message; adding subtype STRING let the same bot run and return real Open-Meteo data

### [api_task] The $n.Number:toString$ token method truncates decimals (40.71 -> 40); use the Number: To string action with numFormatDigits (e.g. 4) to keep precision.
- symptom -> REST URL built with wrong coordinates -> cause: toString token method formats as an integer -> fix: number#tostring node with numFormatDigits, then embed the resulting STRING variable
- evidence: Diagnostic run: inputs 40.71 and 40.5 gave raw=[40.71]/[40.5] but toString=[40]; after switching, the summary showed 40.7100

### [onboarding] ensure_folder can raise PathNotFoundError for an existing top-level folder like 'Bots' on a tenant with hundreds of repository paths, while an exact-match path filter finds it.
- Symptom: client.ensure_folder('Bots\<a>\<b>') raised PathNotFoundError "Top-level folder 'Bots' doesn't exist" although Bots exists. The substring path search for 'Automation Anywhere\Bots' reported totalFilter=444 matches, and the exact-match query did return the folder. Likely cause (not confirmed): find_file_by_path reads only the first page of substring results so the exact folder is not among them. Workaround: POST /v2/repository/workspaces/private/files/list with filter {operator: 'eq', field: 'path', value: 'Automation Anywhere\Bots\<a>\<b>'} to get the folder id directly, then use that id as the parent folder.
- evidence: ensure_folder raised PathNotFoundError; the eq-operator query for 'Automation Anywhere\Bots' returned totalFilter=1 with the Bots directory, and the eq query for the nested target folder returned its directory id; create_bot, save_bot_content and run_and_capture_output then passed in that folder.

### [taskbot] On a Windows TaskBot, SystemVariablesPackage Get System Variables is rejected by compile_steps when the tenant catalog gives it no agent targets; get the Downloads folder from the System package's Get environment variable action with USERPROFILE instead.
- Symptom: compile_steps('taskbot_windows') raised UnsupportedForTargetError for SystemVariablesPackage:GetSystemVariables (needs HEADLESS or WINDOWS, has []), so tests/e2e/builders.py build_taskbot fails for Windows on this tenant. Fix: use package System, command_key system#systeminformation, fields {variableOption: BY_TEXT, systemNameByText: USERPROFILE}, return_to a STRING variable, then build paths as $sUserProfile$\Downloads\<name>.txt.
- evidence: The rebuilt Windows TaskBot pushed with intended target WINDOWS, ran on the user's own device via run_on_device_and_capture_output and returned bSuccess=true, bUpdateVerified=true, sTitle='delectus aut autem'; both files were present in the user's Downloads folder afterwards.

### [taskbot] Web Automation 'Execute JavaScript' fails with 'Execute JavaScript failed : null' unless the script ends with a return statement.
- Symptom: RUN_FAILED 'Execute JavaScript failed : null' on a script like document.querySelector('button').click(); or a bare expression document.title; -> cause: the script is run as a function body and needs an explicit return -> fix: end every script with 'return true;' (wrap IIFEs as 'return (function(){...return true;})();').
- evidence: Probe bots on the user's own Windows device: 'return 1;' OK, 'document.title;' failed with that message, '...click(); return true;' OK; the full RPA Challenge bot then passed 70 of 70 fields.

### [taskbot] BrowserAutomation 'openurl' selectMethod accepts maximized, dimensions, fullscreen or minimized (not 'current'); Start Session 'headless' compiles by treating the BOOLEAN attribute type like CHECKBOX.
- Symptom: RUN_FAILED "Invalid option selected in 'selectMethod'" with selectMethod=current -> cause: the RADIO only has maximized/dimensions/fullscreen/minimized -> fix: use maximized. Also compile_steps raised UnmappedAttributeTypeError for the BOOLEAN field 'headless' on StartSessionWebAutomation; mapping BOOLEAN to the BOOLEAN data type (the same saved shape as CHECKBOX, {type:BOOLEAN, boolean:false}) pushed and ran.
- evidence: RPAChallenge_Solver on the user's Windows device: start session (CHROME, headless false), openurl maximized, elementloaded, executejs, gettextelement all ran and returned 'Your success rate is 100% ( 70 out of 70 fields)'.

### [taskbot] Recorder 'capture' nodes can be authored without the Recorder UI by cloning a real node from another bot and rewriting its selectors, and they ran on a Windows TaskBot.
- Recipe: fetch an existing bot that uses Recorder on a web page (GET /v2/repository/files/{id}/content), deep-copy one textbox node (textboxAction SETTEXT) and one button node (buttonAction CLICK). In each uiObject value, base64-decode uiObject.blob (JSON), set objNode.uniqueID and the properties DOMXPath, CSS Selector and HTML Tag, clear the stale HTML ID/Class/outerHTML values, re-encode as base64 of compact JSON, and update uiObject.criteria: enable only HTML Tag, DOMXPath, CSS Selector and HTML HasFrame, with the new values. Bind the page through uiObjectWindow {type: WINDOW, expression: $Browser1$} and declare a read-only WINDOW variable Browser1 (windowType BROWSER_CHROME, browserTabUrl set to the page URL). Open the page first with Browser.openbrowser (openOption NEW_WIN, browser CHROME, url, timeoutValue, version 3810). Requires the Automation Anywhere browser extension in Chrome.
- evidence: RPAChallenge_Recorder (Windows TaskBot) ran on the user's own device via run_on_device_and_capture_output and finished with bSuccess=true and no error across 10 Excel rows of Recorder SETTEXT and CLICK nodes; XPath //input[@ng-reflect-name='labelFirstName'] style selectors were used. The visible form result was not read back by the bot.

### [taskbot] EXCEPTION, not the rule (SETTEXT is the default and normally works): On an Angular form, Recorder SETTEXT/APPENDTEXT on HTML textboxes scored 0 of 70 fields on rpachallenge.com; clicking the field with Recorder and then typing with the Keystrokes package scored 100%.
- Symptom: the bot finished with bSuccess true and no error but the site reported 0 of 70 fields -> cause: Recorder text actions set the value without the input events the page's form model listens for (variants SETTEXT, CLICK then SETTEXT, CLICK then APPENDTEXT all scored 0%) -> fix: Recorder CLICK on the textbox, then Keystrokes 'Simulate keystrokes' (windowValue expression $Browser1$, typeOfInputStringToType VALUE, stringToType the variable, delay 1). To read page text back, use a Recorder capture with buttonAction GETPROPERTY, value 'HTML InnerText' and a returnTo STRING variable; this returned the site's result message.
- evidence: Same bot, same Excel data, three Recorder-only variants returned 'Your success rate is 0% ( 0 out of 70 fields)'; the click+Keystrokes variant returned 'Your success rate is 100% ( 70 out of 70 fields) in 33197 milliseconds'.

### [control_room_api] Republishing a private Process keeps its processInfoId; only processId changes, and only when the content changed, so a front end (Appsmith or other) can store processInfoId and start runs with it.
- symptom -> unclear whether stored ids break after republish -> processId is new after an edit and requests/create rejects it (404 Invalid Process id) -> store and start with processInfoId; republish after edits so runs pick them up
- evidence: verified 2026-11-06: publish twice unchanged gave identical ids; after an edit processId changed and processInfoId did not; runs on the old and new processInfoId both SUCCESS; the new processId answered 404. Replaces a shared report that said to publish before each batch.

### [testing] Appsmith REST queries default to a 10 second timeout and an awaited Query.run() can return an error object without throwing, so a failed start looked like a running job.
- symptom -> UI showed Running but no request existed in Control Room -> timeout and unchecked response -> raise the query timeout (Appsmith documents a 10000 ms default and a 60000 ms maximum, so about 90 s is not settable; poll instead of one long call) and throw when token, processInfoId or ref are missing from the responses
- evidence: No new activity in Control Room after the click; checks added to the page script
- status: 10 s default verified in Appsmith's query-settings docs (2026-11-06); whether an awaited run() rejects or resolves on failure is not documented, so check the response either way

### [process] A Document Automation sub-process step in a Process cannot take a file path produced by an earlier step; it fails with an extraction error.
- symptom -> extraction error at the DA step -> the step expects a file chosen when the request is created -> start the learning instance's generated process directly per document (register and upload the file, then requests/create) and read the output CSV it writes
- evidence: Helper-driven runs produced output CSVs that the Process consumed
- status: verified 2026-11-06: a start-form path string mapped to the generated process's FILE input InputFile ended the step ERROR 'Extraction bot failed' (PROCESS_FINISH_ERROR) in about 1 s while the request reported SUCCESS; the same document started directly on the generated process extracted fine; a start-form File field fails the same way. Inside a Process, a Windows TaskBot with the Document-Extraction Extract data action on the local file works instead.

### [testing] Document Automation output files are named <guid>_<input name>.csv and the GUID can contain the input id text, so a loose glob picks the wrong file.
- symptom -> wrong CSV read for one input -> glob matched the GUID part -> match on *_<input id>*.csv and take the newest
- evidence: Wrong data returned for one input until the glob was anchored
- status: verified 2026-11-06 against real outputs: <guid>_<input name without its extension>.csv in Success; a re-run of the same document leaves a second file, so take the newest. The TaskBot Extract data action writes <name>.csv with no guid.

### [process] process-builder output for a multi-step Process with a Document Automation step was unusable (duplicated steps, wrong dependency paths, missing input mappings); generating the Process JSON by script from a working node template was faster and clean.
- symptom -> garbled nodes after builder run -> builder timeouts and repeated attempts -> copy node shapes from a deployed Process and build the tree in code
- evidence: Process rebuilt by script published and ran end to end
- status: single report, not reproduced (checked 2026-11-06)

### [process] In Process JSON an If node keeps its then-branch in children and the else-branch in branches=[Else]; inside an API task a string condition is packageName String, conditionalName stringVariable, operator EQ.
- symptom -> unclear shapes when building nodes by hand -> shapes confirmed by saving and running the bots
- evidence: String If inserted into an API task saved and ran; Process branches routed correctly
- status: verified 2026-11-06 against saved fixtures: Process If uses branches [Else]; TaskBot/API Task if uses lowercase else (and elseIf); String conditions are packageName String, conditionalName stringVariable, operator EQ (aa_node_helpers.string_eq).

### [prompting] A prompt rule such as 'return MATCHED only when payments is non-empty' was ignored twice by GPT-4.1; enforce such rules with a deterministic check after the skill, not wording alone.
- symptom -> skill still returned MATCHED against a wrong source line -> model does not honour the guard reliably -> add a downstream validation (here the posting system's total check) and a post-check in the API task
- evidence: Same wrong match returned after two prompt tightenings
- status: single report, not reproduced (checked 2026-11-06)

### [testing] Starting several Process runs at once that call Document Automation and API tasks caused connection resets; staggering starts by about 6 seconds avoided it.
- symptom -> connection reset errors on parallel starts -> burst load on the device and API tasks -> start runs with a few seconds between them
- evidence: Batch of staggered runs completed
- status: single report, not reproduced (checked 2026-11-06)

### [taskbot] A TaskBot REST GET to a long-running local helper needs timeOut above the helper's runtime (295000 ms worked for a call of about 5 minutes).
- symptom -> step ended before the helper returned -> default timeout -> set timeOut explicitly on the Rest node
- evidence: Long call completed once timeOut was raised
- status: Rest package timeOut is a required NUMBER attribute (catalog, 2026-11-06); the 295000 ms figure is from one report

### [platform] python3 on Windows can be the Microsoft Store alias stub when no real Python is installed; if python3 prints a Store prompt, call python.exe by its full path.
- symptom -> python3 prints a Store prompt or fails -> alias stub -> use the real interpreter path
- evidence: Scripts ran with full path
- status: on a machine with Python installed the WindowsApps python3 alias ran the real interpreter (checked 2026-11-06), so this only bites where Python is missing
