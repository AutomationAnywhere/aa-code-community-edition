# Process specialist

**Job:** design, build, validate, run and explain Control Room processes: multi-step flows that combine API Tasks, TaskBots, AI agents, forms for people (at the start and midway), decisions, parallel branches and Go to.
Everything is native (no AA Code MCP): `scripts/forms.py`, `scripts/process_builder.py`, `scripts/explain.py`, and `AAClient` for saving, running and answering forms.

## Quick start (a process with a form midway, run end to end)
0. **One worker and a start form is one call**: `scripts/build_flow.build_solution(...)` builds and tests the worker, builds the Process around it (a start form with a box per input, the worker step, an end that fails when the worker returns `bSuccess` false) and runs a request through it. Start there, then add to that Process with the steps below (`process_builder.parts(proc)` gives you its start and steps to extend).
1. Build and test the API Tasks the process calls (`capabilities/api-task/ROLE.md`; `build_flow.build_automation` for each further worker); keep them in `<project>\Dependencies`. Build the forms with `forms.new_form(...)` + `forms.create_form(client, name, folder_id, form)`.
2. Assemble: `root(title, start_form_path, start_form)`, then steps -- `api(...)`, `bot(...)`, `form_step(...)`, `agent_step(...)`, `if_(...)`, `split({...})`, `goto("StepName")`, `end("SUCCESS"|"FAIL"|"CANCEL")` -- and `build(root, steps)`. Ask once whether the user wants swim lanes (one per participant); if so pass `lanes=[...]` and `assign={step name: lane}` to `build` (`skills/build/references/swimlanes.md`). Name every step with `task_name=` (the name people see in the request).
3. `problems = process_builder.save_process(client, file_id, proc)` (create the file first with `client.create_bot(name, description, folder_id, "process")`). It runs the plugin's offline version of the editor's rules; `[]` means none found. For the real editor's verdict see "Validation".
4. Run it: `pi = client.publish_private_process(file_id)`, then start the request, answer its forms and wait: `client.run_process_answering_forms(pi, inputs, answers={"<form step name>": {"button": "Approve", "inputs": {"TextArea1": "ok"}}})`.
   For one step at a time use `client.start_request`, `client.pending_form`, `client.submit_form` and `client.request_steps`.
5. Read what the steps produced (`client.step_outputs`) and check every branch ended where you meant.
To change an existing process see "Change an existing process" below. To describe one see `skills/explain/SKILL.md`.

## What is confirmed
* A process is a file of type `application/vnd.aa.workflow`: `POST /v2/repository/files` with that `contentType`, then `PUT /v2/repository/files/{id}/content`. The server accepts a save without validating it
  (a 200 proves nothing): validate with `process_builder.check` (the editor's rules) and run it.
* Nodes seen in existing processes: `Root`, `Api` (an API Task step), `Bot` (a TaskBot step), `End`. Each step has an anchor name; data flows between steps as `$&<anchor>{output}{variable}$`, e.g. a Bot step's
  text input `$&FetchQuote{output}{sQuote_output}$ - $&FetchQuote{output}{sAuthor_output}$`. Step order is implied by node order and layout handles.
* **Guessed, not verified**: the `queueTimeout` value format on a Bot step and `executionMode=REMOTE`; whether a REMOTE step can target a macOS device.
* **Running one (confirmed live):** `client.check_in([...])` the callees, then the process, then `client.find_process(name)`, a team (`ensure_team`, `attach_process_to_team`), and `client.run_process(process_id, team_id=...)`.
  A process with an `Api` step ran end to end and passed data on. A request ends `SUCCESS` even if a step failed (`executionMode: CONTINUE_ON_FAILURE`): read each step's `stepSubState` (`BOT_FAILED`).
* **An `Agent` step works** (built natively with `process_builder.agent_step`, 2026-11-01). The agent's `variables` are the step's interface: inputs the process passes in, outputs it hands back as `$&Step{output}{name}$`
  (an agent built with `new_ai_agent(..., outputs=[...])`; its prompt must say which output to fill in). The step's `targetUsers` says who the agent task is assigned to and is required: `{"type": "USERGROUP", "userGroup": {"type": "TEAM" | "ROLE", "names": [...]}}`
  (`assign_to={"team": ["Name"]}`). The editor rejects `{"type": "USERGROUP", "expression": "$createdByUser$"}` here ("Invalid expression"), though a Form step accepts it. **A private agent ran inside a private process with no check-in and no extra
  team attach** (publish the process, run it): the agent called its two API Task tools and its three-line result appeared on the next Form step. The Process's own `outputs` stay empty unless the End node maps them (shape not found).
* **Go to (confirmed 2026-11-01).** `process_builder.goto("StepName")` is `Goto` (package `AutomationAnywhereWorkflowEvent`) with one attribute `target` = the step's anchor name as a STRING. It ends its path like an End. Use it so a branch
  that needs a step another branch owns (a review branch that resumes at the database commit) continues there instead of a second copy of the step. The editor accepted a Go to from one branch of an If into a step in the other
  branch (`hasErrors=false`) and a run through it executed the target once. The target must be a step name of the Process, not the start; `check` also flags a target that reads a value only the other path produced,
  because on the Go to path that step would run without it (a runtime failure the editor does not report).
* **Run a PRIVATE process, no check-in (confirmed live, 2026-11-01).** The editor's Run does `POST /aari/v2/processes/publish` with `{"sourceUri": <the file's uri>, "workspace": "PRIVATE"}` and gets `{processId, processInfoId}`;
  `client.publish_private_process(file_id)` returns `processInfoId` (the id to run; `processId` answers 404). Then `client.run_process(processInfoId, inputs={"<form field>": {"type": "STRING", "string": "4"}})`.
  A private process with a Form start, a three-branch Split/SplitMerge (two API Tasks, one TaskBot), a TaskBot after the join and an End ran to SUCCESS, every step `BOT_SUCCESS`, on the user's default device.
  Publishing the same file again returns the same wrapper. The wrapper reads `deploymentType RUN_ON_POOL_DEVICES`; a private run still used the default device. A checked-in process needs the device pool / run-as setup instead.
  This is also why the earlier `Bot` step "never started": it was run from a checked-in process. The `executionMode REMOTE` and `queueTimeout "86400s"` (type `DURATION`) we had guessed are exactly what the editor writes.
* **Shapes read from an editor-saved Process** (`tests/fixtures/process/process_form_split_join_bots.json`, with its start form `start_form_one_textbox.json`):
  `Root` (`startWith: FORM`, `requestTitle`, `taskName`, an `automation` attribute whose `variables` list the form fields and whose `file` is the form's path); `Split` with a `children` list holding its `SplitMerge`
  and a `branches` list of `SplitBranchStart` (`type: ALWAYS_RUN`, an anchor) each with children and a `SplitBranchEnd`; `Bot` and `Api` steps with an anchor, `taskName`, `hideTask` and an `automation` attribute
  (`variables`, `inputVariables` as `{key, value: {type, expression: "$&<anchor>{output}{<var>}$"}}`, and the callee's `file` path); a form field is read as `$&ProcessRequest{input}{<field>}$`; `End` with `status`.
  Packages: AutomationAnywhereWorkflowEvent 1.0.6, AutomationAnywhereWorkflowLogic 1.2.3, AutomationAnywhereWorkflowTask 2.1.0; `properties: {processCodeVersion: "2"}`.
  The editor also writes the dependencies on every save: `PUT /v2/repository/files/{id}/dependencies` with `{childFileIds: [...]}` (the forms and bots the process calls).
* To prove two pieces compose without a process, run the first one, build the handoff text yourself, and pass it to the second.

* **Native building (no aacodemcp), 2026-11-01.** `scripts/forms.py` builds forms and `scripts/process_builder.py` builds Processes (Root, Api, Bot, Form, If/Elseif/Else, Split/Join, End) and
  `save_process` saves them with the editor's own `hasErrors` verdict. Three business processes were built this way, run on the tenant and every path exercised (fixtures in `tests/fixtures/process/`):
  an invoice with an exception form (matched / approved / rejected), employee onboarding (a username conflict form, then mailbox + laptop + badge TaskBot in parallel, then a welcome note) and
  a customer refund (automatic / manager form approve / manager form decline / denied).
* **A Form step in a run (confirmed live).** The request stops with the FORM step `HUMAN_PENDING`, assigned to the creator. The person submits in Co-Pilot (`#/requests/ref/<ref>`) or by API:
  `POST /aari/v2/tasks/humans/submit {"caseId": null, "stepId": "<FORM step id>", "button": "<button label>", "openedOn": "<now, ISO>", "inputs": {"<element id>": {"string": "..."}}}` (200 "OK"; `inputs` may be `{}`).
  `GET /aari/v1/tasks/<taskUuid>` returns the task with its `formContent` and `inputs`/`outputs`. A form's outputs are its elements; the button is not among them.
* **Branching on the pressed button:** `$&<FormStep>{meta}{status}$` equals the button label (`process_builder.button(anchor)`). `{output}{status}` fails the run with "No 'output' variable named 'status'", and `$Step.status$`
  (the older form the hybrid plugin documents) is refused at start. `{meta}` also holds `assignedTo, createdOn, executionCount, id, openedOn, submittedOn, title, type, updatedOn`.
* **Deciding on a boolean output (confirmed in the editor, 2026-11-06).** An If on a step's `bSuccess`-style output must be a Boolean condition: `if_(ref("Step", "bSuccess"), "EQ", True, ...)` (conditionalName `Boolean`, source and target typed BOOLEAN, no case flag). A text compare against `"true"` is flagged by the editor; `warnings` points it out.
* **A step's name, its If label.** An If's `message` is the note shown in the request; leave `requestTitle` empty as the editor does (a value renames the request).
* **Validation: the editor decides "good standing".** The server accepts any save; the editor computes `hasErrors` from a rule catalog shipped in its JavaScript (condensed in `editor_rules.json`): End status is
  SUCCESS, FAIL or CANCEL; an If needs its Else last; the first step in a branch cannot be an If; nothing may follow an End; every path must end; a Split needs 2 or more branches and a merge; a Form has 1 to 4 unique
  buttons (letters, digits, hyphens, spaces); a Bot's queue timeout is 60s to 86400s; the start needs a request title and every task an automation. `process_builder.check` applies these plus the run-time rules we proved
  (no spaces in step names, conditions hold references as expressions, references only to steps that have already run, parallel branches cannot see each other).
* **Swim lanes (confirmed 2026-11-05).** `build(..., lanes=[...], assign={...})` (`skills/build/references/swimlanes.md`): a four-lane Process with an If and a four-branch Split whose branches sit in three lanes
  published privately and ran to SUCCESS (every branch, the join and the step after it), and the editor drew it as laid out with no red markers. Lanes are layout only: they do not change how a Process runs.
* **A fourth process with a Go to and an agent** (`tests/fixtures/process/supplier_onboarding_goto_agent.json`, example PDD `skills/explain/examples/SupplierOnboarding-PDD.md`): screening; on REVIEW an AI agent (two API Task tools)
  screens and rates the supplier, a Form shows its assessment, Approve goes to the single `CommitSupplier` step that the clean path also reaches, then two steps run in parallel; Reject composes a rejection and ends CANCEL.
  All three paths ran on the tenant (clean SUCCESS, approved SUCCESS with the commit executed once, rejected CANCELLED).
* **Not yet native:** Approval and Document steps, nested Processes (one level only), Dropdown/Date form options, form rules, the Form designer's Styles (CSS; `review_screen.FORM_CSS` is pasted by hand).

The API Tasks, forms and agent a process calls are built the usual way (`skills/build/references/api-task-skeleton.md` for a complete small API Task).

## Change an existing process (recipe; confirmed by a fresh agent, 2026-11-01)
Never edit the original: copy it, change the copy, run the copy.
1. `new_id = client.copy_file(old_id, "NameV2", private_folder_id)["id"]` (it returns a dict; private file into a private folder; the copy keeps its dependencies and still calls the same API Tasks, forms and agents by path).
2. `proc = client.get_bot_content(new_id)`, then `root, steps = process_builder.parts(proc)`.
3. Find, clone and change steps: `find_step(steps, "Name")`, `clone_step(step, "NewName", inputs={...}, task_name="...")` (a clone keeps the callee, replaces the inputs and gets a new name).
4. **Put a new test in front of an existing If with `elifs`, not by nesting.** An If cannot be the first step in another If's branch (the editor rejects it), so turn the first If into `if_(new_source, new_operator, new_target, new_then, old_else_steps, elifs=[(old_source, old_operator, old_target, old_then_steps)])`: the old test becomes an Elseif and the old Else stays the Else.
5. **A text test the If cannot make (ends with, contains, starts with):** do it in a small API Task, not in the process. Add a `String: Find` with `isRegularExpression` true (`@blocked\.example\s*\z` is "ends with", add `(?i)` or `isCaseSensitive` false to ignore case), then `If nPos GT 0` sets an output such as `sBlocked` to `"YES"` (else `"NO"`); the process calls it with `pb.api(anchor, path, interface)` and branches on `sBlocked` EQ `"YES"`. Take `path` from `client.find_file_by_path(...)["path"]` and `interface` (the variables) from `client.get_bot_content(id)["variables"]`. Test the task alone first (`run_api_task`) with a few values, including upper case and trailing spaces.
6. `process_builder.build(root, steps)`, `check(...)`, `save_process(client, new_id, proc)`, `client.publish_private_process(new_id)`, run it (Quick start step 4). The editor's own verdict needs a browser signed in to Control Room (`scripts/editor_check.py`); with none, `check`, `warnings`, `save_process` (hasErrors) and `validate_bot` are the only evidence, so say so and give the user the `editor_check.py url <id> process` command to run later. The original's file content and modified date stay as they were.

## A rich review screen in one field (decision, note, tabs, sections)
When a Form step needs more than text boxes, make the screen one read-only RichTextEditor holding an HTML fragment and read the reviewer's dropdown choice and note back from the returned HTML.
The Form returns the field's HTML as written, so every control writes its state into the markup with an inline `oninput` handler; tabs and collapsible sections are CSS-only and `<details>`, and work only while the field is read-only.
`scripts/review_screen.py` builds the markup (`screen`, `decision_block`, `tabs`, `card`, `pill`, `section`, `review_form`) and reads it back (`parse_decision`, `parse_note`, `lint_fragment`).
Full recipe, the findings, sizing the field and the safety rules: `capabilities/process/references/copilot-review-screen.md`.
* Optional, demo use: the screen can start an API Task from the reviewer's browser and show its answer (`review_screen.live_lookup_block`), at the cost of a Control Room token in the page; read the security notes in the guide first.
* Ask the user once for a human review step. Recommend: a traditional Form (labelled fields, a dropdown, a note) when the person only fills in a few fields; an HTML screen above native decision fields (B) for a rich, non-interactive presentation that leads to a simple approve or deny; the decision inside the field (this recipe, C) when the presentation should be more interactive. B also survives a tenant that blocks inline handlers.
* **Confirmed in one tenant (2026-11-11, by hand), not yet through the CE builders.** Test with a person pressing Submit once per decision; API-submitted values do not run the handlers.
* The safe choice must be the dropdown default, the decision comes from the parsed HTML (the only button is Submit), and the AI-written body must be checked for script, handlers and form controls before it is shown.

## Split branch names are anchors
A `split({"Name": [...]})` branch name is a step anchor like any other: it must not equal a step's name (a branch `Welcome` holding a step `Welcome` fails with `step name 'Welcome' is used twice`). Name branches `WelcomeBranch`.

## A decision at the end of a Split branch (a review gate inside one branch)
To send one branch's result to a person while the other branches carry on, end that branch with an If; do not move the gate after the join, because
then it waits for every branch. Each path of the If needs its own Branch exit (`SplitBranchEnd`), and the Then path needs a step before its exit.
Confirmed in the Process editor on 2026-11-05 (shapes inside a Split branch; a Process with the valid shape published privately and ran to SUCCESS with and without the Form):

| Shape inside the branch | Editor |
|---|---|
| `If [Form, SplitBranchEnd]  Else [SplitBranchEnd]` | valid (an Else path that is only the exit is fine) |
| `If [SplitBranchEnd]  Else [Form, SplitBranchEnd]` | invalid: "End node not allowed" and "Invalid end node" on the If. Swap the condition so the step is on Then |
| `If [Form]  Else []`, then `SplitBranchEnd` after the If | invalid: the exit must be inside each path, not after the If |

`split({...})` places the exits for you when a branch's last step is an If: `split({"RouteBranch": [api(...), if_(cond, [form_step(...)], [])], ...})`.
`check` flags both invalid shapes. Not tested: Elseif paths, and whether an empty Then path is also rejected when the path ends in an End or a Go to
outside a Split, so the rule is not applied there.

## Waiting for work that needs the same runner
When a Process must wait for work that itself runs on a TaskBot runner (e.g. Document Automation extraction bots) and you have one runner, put
the wait in its own headless API Task step, not in a TaskBot. A waiting TaskBot holds the runner, so the bots it waits for queue behind it and the
two deadlock until timeouts break it. Split it into a TaskBot that starts the job and returns, an API Task that waits (Delay or polling), and a
TaskBot that reads the result. If the work can run inside the same bot instead, do that; no separate wait step is needed. A TaskBot waiting on
a cloud service (REST, an AI Skill) blocks nothing; it only occupies the runner.
* Evidence: user-reported POC with Document Automation and one runner. A waiting bot made it take 10-23 min; after the split it took about
  2 min. Retest 2026-11-05: headless API Task waits ran side by side without the device. Whether one TaskBot blocks another was not settled,
  because start-up delay on the device was 45-84 s (see `skills/build/references/self-testing.md`).

## A step both paths reach (Go to), and data only one path has
`goto("CommitStep")` jumps to a step another branch owns, so the step exists once. When the review branch has values the clean branch does not (a corrected employer, a manager's comment), let the shared step read them from the review step:
a reference to a step that did not run on the way in is an **empty text at run time** (confirmed live; the editor accepts it). So the shared step should take "the corrected value if it is not empty, otherwise the original" (do this in the bot: `if sEmployerCorrected` is empty, use `sEmployer`).
It works in both directions (confirmed live by two fresh agents): the shared step may sit in the clean branch with the review branch jumping to it (`[review_form, goto("Commit")]` against `[commit, end]`), or in the review branch with the clean branch jumping to it. Either way the value is empty on the path that did not run the review step. `process_builder.check` does not fail this; `process_builder.warnings(proc)` lists each case ("a step that a Go to jumps into reads a value from a step the Go to's path never ran"). Read the warnings and make sure the empty text is intended.

## After a run: what the steps produced, and how it ends
* The request's own steps carry no outputs. `client.step_outputs(ref, file_id)` reads the activity feed for one API Task or TaskBot in that request: each item is one execution with `outputs` ({name: value}); `len(...)` is how many times the step ran (use it to prove a shared step ran once).
* A request whose last step is `End` with status CANCEL finishes as **`CANCELLED`**; SUCCESS finishes as `SUCCESS`; FAIL finishes as **`ERROR`** (run live 2026-11-10: a worker returned `bSuccess` false, the Boolean If took its Else to `end("FAIL")`, the request ended `ERROR` with the worker step `BOT_SUCCESS`).
* In a request, a step's `name` is its **task name** (`task_name=`, default the step's name), not the anchor used in references.
* **A text value into a FILE input fails.** An API Task FILE input mapped from a start-form field fails the task with "Path can't be not be null"
  (line 0) while the request still ends SUCCESS; a STRING input with the same path ran (2026-11-05). `check` flags a start-form field or STRING
  output mapped into a FILE input of an Api step. Bot steps, and a FILE output passed on from an earlier step, were not tested.
* Start-form fields are all STRING. To use one as a number, take it as text into the API Task and convert there (`$sAmount.String:toNumber$`); feeding a text field to a NUMBER input was not tested.
* The editor reads the process's dependencies; a private run works without them, but `client.set_dependencies(file_id, [child ids])` is what the editor writes on save if you want them recorded.
