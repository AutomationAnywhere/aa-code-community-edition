# API Task, and the content of any bot

**Job:** build the workers a Process calls. An API Task is the default worker: headless, fast, and tested entirely
through the API. A TaskBot's content is built the same way, so this file is also the reference for what goes inside a
TaskBot; `capabilities/taskbot/ROLE.md` adds the device and platform rules.

Start from `skills/build/references/api-task-skeleton.md` (a complete worker, run by a test so it cannot rot) and build
through `scripts/build_flow.py`. The exact JSON shapes are in `skills/build/references/confirmed-node-shapes.md`.

## 1. API Task or TaskBot

Decide before looking at packages, and say why in one sentence even when you did not need to ask.

* **API Task** (`target="api_task"`): API and web calls, a database, JSON, text, lists, dictionaries, control flow.
* **TaskBot**: a desktop application (Excel, Outlook, SAP), a web page to click through, a file or folder on a machine.
  Then Windows or macOS (`capabilities/taskbot/ROLE.md`).
* A named package can settle it: `catalog.py actions "<package>"` shows where each action runs. Never ask what the
  description or a named package already answers.
* **Both needs in one request** ("pull data over REST, then paste it into Excel"): two workers in the Process, an API
  Task for the headless part and a TaskBot for the desktop part. Say it as a recommendation; the user may prefer one.
* "An assistant that decides what to do" is an AI Agent. "Write, classify or summarize with an LLM" is an AI Skill
  called from a worker. Build the leaf workers first, then the skill, then the agent, then the Process.

**The user asks, mid-build, for something this type cannot do.** Never block silently and never start over. Look the
action up (`catalog.py show`); if it does not run in the current type, work out which type runs every step already
built plus the new one. One type fits: recommend the switch and name the step that ruled the other out. Both
platforms fit: ask Windows or macOS. None fits (one Windows-only and one macOS-only action): say so and offer two
workers in the Process, or dropping a requirement. Carry every agreed value forward and confirm the switch in one
sentence before rebuilding.

**The outside system turns out to be unusable** (paywalled, retired, a different shape than promised). Say plainly what
broke. Look for an available source of the same data before giving up. Re-check every step that assumed the old
response shape, not only the URL (a flat object and a list of records need different JSON paths). Confirm the
replacement with the user.

## 2. Find the actions

```bash
python3 scripts/catalog.py search "<what you need>" --target api_task
python3 scripts/catalog.py show <Package> "<action>"        # fields, options, defaults, what it returns, a step to copy
python3 scripts/catalog.py conditions [<Package>]           # what an If can test (String has Includes, File has exists ...)
python3 scripts/catalog.py iterators [<Package>]            # what a Loop can walk (rows, files, mails, a list ...)
python3 scripts/catalog.py variables [<Package>]            # package variables such as $System:Date$
```

| Automation type | An action is usable when it is tagged |
|---|---|
| `api_task` | `HEADLESS`, `REALTIME_CLOUD` or `ONDEMAND_CLOUD` |
| `taskbot_windows` | `WINDOWS` or `HEADLESS` (the shared core set runs on Windows too) |
| `taskbot_macos` | `MAC_OS` |

`catalog.py` prints this as "runs in". An action that is not in the catalog is not enabled in this Control Room: tell the
user, do not guess its shape. An action that exists but does not run in the chosen type: say why and suggest the type
that does.

**Built-in first, Python last.** Before a Python step, run `catalog.py search` for what the script would do, and check
`conditions` and `iterators`: a "contains" test is the String condition's Includes operator, a walk over rows is an
iterator. Python is right when the logic is real computation no package has (a checksum, a decoder, a calculation
checked against a reference). The preflight's `script` check holds the build until you waive it with that reason, and
the reason is shown to the user.

## 3. Build the content

A step is `{"package", "command_key", "fields"}` with plain Python values, compiled by
`bot_builder.compile_steps(target, catalog, steps)`. It refuses an unknown field (listing the valid ones), a missing
required field, and an action that does not run in the target, and it follows a choice field into the fields that choice
adds. `catalog.py show` prints a step with the required fields already in it.

Four more keys make everything else buildable through the same checked path:

| Key | For |
|---|---|
| `"children"` | nested steps: a Loop's body, a Step's contents |
| `"branches"` | already-built nodes that hang off this one: an If's Else, a Try's Catch |
| `"return_to"` | the variable (a name), or the session, that receives the result |
| `"compound_attributes"` | a whole attribute built by `make_iterator_attribute` (a Loop's iterator) or `make_conditional_attribute` (an If's condition) |

Small nodes come ready-made from `scripts/aa_node_helpers.py`: `step`, `comment`, `str_assign`, `num_assign`,
`bool_assign`, `increment`, `string_eq`, `if_number_gt`, `if_bool_eq`, `try_catch` (Try, Catch and an optional Finally),
`list_size`, `new_variable`, `debug_log`. Do not hand-build a node with `make_node` to get around a check: every field-shape bug this plugin shipped
would have been caught by `compile_steps`.

**Values**
* A reference to a variable is `Var("name")` or the text `$name$` inside a string.
* **Dollar signs.** `$name$` is a variable and a literal dollar is written `$$`. Write text naturally: `str_assign`
  and `compile_steps` escape a lone dollar for you, so "Price: $100" is saved as the expression `Price: $$100` and
  runs as "Price: $100". Wrap text in `Literal(...)` when a pair of dollars looks like a variable and is not
  (`Literal("=SUM($C$2:$C$4)")`). Run live on 2026-11-10: the expression `Hi $sName$, price $$100` returned
  "Hi Ada, price $100", and a plain string `Price: $$100` returned "Price: $$100" (only an expression is unescaped).
  Script source is left as written unless it reads a variable.
* **A number field takes a formula**: `num_assign("nF", "$nCelsius$ * 1.8 + 32")`.
* **A variable of another type needs a conversion** in the token: `$nLatitude.Number:toString$`,
  `$sRaw.String:toNumber$`. `.Number:toString` drops decimals (40.71 became "40"); for a fractional value use the
  Number: To string action and embed its result. There is no bundled list of these methods; confirm a new one by
  running it, then record it.
* A secret is `CredentialRef(locker, credential, attribute)`; an OAuth connection is `OAuthConnectionRef(name)`. Ask for
  the names. A typed-in, non-secret value in a credential field is `PlainValue(text)`.
* A `LIST` or `DICTIONARY` variable needs a `subtype`; a REST response is a DICTIONARY of STRING.
* The `packages` list comes from `collect_packages_used(nodes, catalog)`, never by hand.

## 4. What every worker has

The skeleton has all of this. Keep it when you change the middle.

1. **Described.** A bot description of at most 255 characters that says what it does, what it needs, what it returns
   and when to use it. A description on every input and output: what it is, its format, an example, where it comes from
   or goes. The reader is a person or an LLM choosing a tool; what the description does not say, they do not know.
2. **`bSuccess` and `sErrorMessage` outputs, set first.** Initialize every output in the first step, so a failure
   later still returns defined values.
3. **The work inside a Try.** The Try wraps the call that can fail, not only what comes after it: a REST action's
   "capture failure response" turns a 4xx or 5xx into data, but a timeout or a refused connection still throws at the
   call itself.
4. **The Catch returns the failure as data**: `bSuccess` false and an `sErrorMessage` that says what failed and what was
   not done ("the record was NOT created"). A partial success keeps `bSuccess` true and puts the warning in
   `sErrorMessage`. Never let a destructive step run on an empty or garbage input.
5. **Close what you open, in a Finally**: a workbook, a browser, a JSON or Python session, a connection. A Finally runs
   after the Try when the work succeeded and after the Catch when it failed, so cleanup is written once
   (`try_catch(work, on_failure, cleanup)`). A close in the Finally gets its own Try when what it closes may never have
   opened. A workbook the bot changed is saved before it closes.
6. **Names with a type prefix**: `sName`, `nCount`, `lItems`, `dRow`, `bDone` (or `isDone`, `hasMore`); an output adds
   `_output` only when it mirrors an internal variable. Rename the editor's own suggestions (`ApiResponse` becomes
   `dApiResponse`) and remove leftover placeholders such as `SampleString`.
7. **A title on every Step, and a Step per phase** a person would name ("Call the VIN API", "Parse the answer",
   "Handle a failed lookup"). A title that needs "and" is two steps. Add a Comment where the reason for a step is not
   obvious from its name; do not caption every node.

## 5. Preflight

`build_flow` runs `scripts/preflight.py` in strict mode before anything is created; `python3 scripts/preflight.py --list`
shows the checks.

| Level | Meaning |
|---|---|
| error | will not deploy or run, or opens broken in the editor (what the editor flags, a wrong-type variable, a package that is missing, an action that does not run in this type, a node used twice). Always blocks. `save_bot_content` runs these on every save. |
| practice | the rules of section 4, plus built-in actions before Python. Blocks a new build unless waived by name with a reason. |
| advice | worth knowing (a number conversion that drops decimals, a log line too long to be kept). Never blocks. |

A waiver is `waive={"<check>": "<a sentence a reviewer can read>"}`. It is for a rule that does not apply here, not for
one that is inconvenient. A clean preflight narrows down what can be wrong; it does not prove the bot works. Only a run
does.

## 6. Test: build, run, read, fix

You run an API Task yourself and read its real outputs; never ask the user to run one for you. `build_solution` and
`build_automation` take the cases:

```python
cases = [{"name": "high risk", "inputs": {"sCountry": "Freedonia"}, "check": lambda o: None if o["sTier"] == "HIGH" else o}]
```
`check` returns nothing when the outputs are right, otherwise what is wrong.

1. Read the actual values, counts and a known row, not only "completed".
2. Cover the failure paths: input that is not what was promised, an empty list, one bad element among good ones, the
   service down. Assert `bSuccess` and `sErrorMessage`, and that nothing destructive happened.
3. A caught error that is silently skipped looks the same as correct logic that found nothing. On the first run of new
   logic, make the Catch write the real reason into `sErrorMessage` and assert on it.
4. Test composition by running the parent: a worker that calls a sub-task proves the wiring in one run.
5. The Process test (`process_test=`) proves the form feeds the worker and the request ends as it should.
6. Editing content and running again returns the new behavior every time; there is no cache on this path.

More in `skills/build/references/self-testing.md` (the activity API, server logs, what a run really received).

## Isolate before touching shared state

A live test that writes to, retires or changes anything outside this one run (a shared database, a system of record, a
mailbox) is isolated first. A real incident: a three-row sample run against a real table triggered the bot's own
"retire what is not in this batch" logic and retired 312 valid rows. The fix under test was fine; the test was the
destructive action.

1. **Replay locally first.** If the logic is a SQL statement or a Python function, run it yourself in a transaction you
   roll back, or against a test database.
2. **Use a synthetic key** when the live call is what is under test: a fake `source` value or an obviously fake id
   cannot collide with a real row.
3. If neither is possible, say so and get the user's yes before the run. Never decide alone that a small batch is safe.

## Changing a worker that exists

Read it, reproduce the problem, patch it in place and test again (`skills/build/references/live-patching-and-gotchas.md`).
* `client.get_file_info(id)["botStatus"]`: only `CHECKED_OUT` (or a new private file) can be saved. A `CLONED` copy is
  read-only; ask the user to check it out. File ids change after every check-in and check-out: resolve by path again.
* Change what you were asked to change. Do not regenerate the bot over someone's edits.
* `save_bot_content` refuses a bot with an error-level finding. When the error was already there and is not yours to
  fix, tell the user what it is and save with `preflight="off"` only if they agree.
* A worker's interface is copied into whatever calls it (a Process step, a run-task node, an agent tool). When inputs or
  outputs change, rebuild those from the saved worker (`make_run_api_task_node`, `process_builder.clone_step`,
  `make_agent_tool_node`).
* `find_outdated_packages` reports package versions older than the Control Room's. Report them; update only when asked.

## In the Control Room

* `client.find_file_by_path(path, workspace="private")` and `client.ensure_folder(path)`. Always pass `workspace`: the
  same path exists in both workspaces with different ids, and an unscoped search returns the public one.
* A new folder is `client.create_folder(name, parent_id)`. Creating a file with a directory content type returns 201
  and leaves a broken stub (`"folder": false`).
* A TaskBot's platform is a tag set at creation and cannot be changed; a wrong one is deleted and created again.
* A description and a name can be changed later with `client.update_file_info`.
* An importable zip instead of a live push: `zip_packager.package_bot(...)`, written into the user's project.
