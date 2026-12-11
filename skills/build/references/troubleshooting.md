# Troubleshooting: symptom -> cause -> fix

Each row was hit for real. Check here before debugging from scratch; add new ones with `scripts/learnings.py add`.

## Setup and connection
| Symptom | Cause | Fix |
|---|---|---|
| `Operation not permitted` / `getcwd: cannot access parent directories` running the installer (Mac) | macOS blocks Terminal from files in Downloads/Desktop/Documents, or the folder was moved under an open window | New Terminal; `cd ~`; move the folder to `~/automation-anywhere`; `xattr -dr com.apple.quarantine`; run `bash ~/automation-anywhere/install.sh` by full path; else enable Terminal under Privacy & Security > Files and Folders / Full Disk Access |
| `claude: command not found` though Claude Code is installed (and the desktop app is) | The CLI lives in `~/.local/bin` (Windows: `~\.local\bin`) which isn't on this terminal's PATH; the desktop app does not provide the command | `echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc`, then a new terminal window. The installers now locate `claude` themselves |
| `python3: command not found` / `No module named requests` / "only finds Python 3.9" | Python missing, wrong interpreter, or a terminal window opened before you installed Python | Install Python 3.9+ (3.9 is fine); open a NEW terminal window; `python3 scripts/setup.py install-deps` (on Windows try `py -3` / `python`) |
| 401 on authenticate | API key wrong/expired/revoked, or username mismatch | Generate a new API key in Control Room (profile menu -> API key; may need the "generate API key" permission -- ask an admin), re-run onboarding step 1-2 |
| 401 mid-session after it worked | Cached bearer token expired | Delete `~/.aa-code-ce/token_cache.json` and retry |
| Connection errors | Wrong URL (no trailing slash; must be the Control Room host) or network/VPN | Fix `base_url`; check VPN |
| 403 on an endpoint | The API user's role lacks permission | Ask the admin for the role/permission; don't work around it |
| Catalog empty / package "not found" | Package not enabled in this tenant, or catalog stale | Re-run `refresh_catalog(client)`; if still missing it isn't enabled |

| `import requests` crashes with `TypeError ... type \| type` though `setup.py check` once passed | The private venv was built by a different Python (e.g. 3.12) than the `python3` you run (3.9) | Run `python3 scripts/setup.py install-deps` with the interpreter you actually use; it detects the mismatch and rebuilds the venv. The doctor now reports it as missing |

## Files and ids
| Symptom | Cause | Fix |
|---|---|---|
| `404` on an id used yesterday | Ids change after every check-in/check-out | Re-resolve by path (`find_file_by_path(path, workspace="private")`) |
| `400 File clone cannot be changed` | Target is a read-only `CLONED` copy | Ask the user to check it out in Control Room, or hand them the content to paste |
| Edited the wrong copy | Same path exists in public and private workspaces | Always pass `workspace=` to `find_file_by_path` |
| `400 ... Validation failed for 'description' ... must match pattern [^<>]*` on create or update | `<` or `>` in a file description | Remove angle brackets from descriptions |
| `400 repository.dependency.invalid.type` from `PUT /v2/repository/files/{id}/dependencies` | Manual dependencies are only for TaskBots and Processes | Skip `set_dependencies` for API Tasks |
| `400 restricted.tags` | Tried to change a TaskBot's platform | Platform is create-time only; delete and recreate with the right target |
| `403 cannot.create.public.file` | Creating files in the public workspace is disabled | Build in the private workspace |
| Bot description or name needs changing | (an old note said there is no API) | `client.update_file_info(id, description=..., name=...)`; 404 "folder wasn't found" means `parentId` was left out |

## Running and testing
| Symptom | Cause | Fix |
|---|---|---|
| `500 generic.server.exception` on `/v4/automations/deploy` | Stale/wrong id, wrong body field (`botId`, not `fileId`) | Confirm the id exists (`get_file_info`) |
| `DEPLOY_FAILED ... preprocessing error` | Two literal `$` in a field saved as an expression are read as one variable (`$500 and $1,200.50` is the "variable" `500 and `) | In an expression a literal `$` is written `$$`. Build text with `str_assign` / `compile_steps`, which escape a lone `$` for you; a hand-built `{"expression": ...}` must double its own |
| `DEPLOY_FAILED ... preprocessing` on an Excel formula (`=SUM($C$2:$C$4)`), or the editor marks a text field with a `$` in red | `$C$` is read as a variable; a lone `$` typed in the editor is an error there | Wrap text whose `$..$` pair is not a variable in `bot_builder.Literal(text)`: it is saved as an expression with every `$` doubled (`=SUM($$C$$2:$$C$$4)`, run live). For a variable's default value, store `{type STRING, string ...}`. The preflight flags both |
| `DEPLOY_FAILED ... could not find variable Date in package System` | `$System:Date$` used, but `System` missing from `packages[]` | Fixed in `collect_packages_used` (adds the package a `$Package:Variable$` token names); for an older bot add System from the catalog |
| `source expecting String received ZonedDateTime` | `$System:Date$` is a DATETIME, used where a string was expected | Convert it with `Datetime: To string` (or use the `variable` option of a Datetime Assign); see "The current date and time" in `confirmed-node-shapes.md` |
| `DEPLOY_FAILED ... could not find the variable ...` (package already listed) | A `$Package:Variable$` token the package version doesn't provide | Use the package's action (e.g. Get System Variables) instead of the token |
| `RUN_FAILED ... Supported file extensions ... 'txt'` | TextFile "Get text" reads `.txt` only | Download/write to a `.txt` path |
| `DEPLOY_FAILED ... could not find the action 'toString' in package 'Number'` | Package used only inside a `$x.Number:toString$` token was missing from `packages[]` | Fixed in `collect_packages_used`; for fractional numbers use the Number: To string action anyway |
| `DEPLOY_FAILED ... returns DICTIONARY of STRING` | REST response variable has no subtype | Set `subtype: "STRING"` on the DICTIONARY |
| Push `400 invalid.bot.content.update ... incompatible content` after adding Json nodes | Json session `returnTo` not in the nested SESSION shape | Use `session_ref(name)` |
| Coordinates/amounts silently truncated (40.71 -> 40) | `$n.Number:toString$` formats as an integer | Use the Number: To string action with `numFormatDigits` |
| `RUN_FAILED ... There was a problem at line 17` and nothing else | The headline hides the cause; the real reason is in the activity record's `error.details` (self-test errors now include it). The line number counts nodes in run order | Read the whole message; if you wrapped the steps in a try/catch the failure is swallowed (the run says COMPLETED with `bSuccess=false`), so build the debug version WITHOUT the try/catch, then add it back |
| A Log to Server line never appears in the run's Logs tab | (1) Read too soon: logs arrive 20-40 s after the run ends. (2) The line was over ~900 characters (text + variable values), which is silently dropped | `client.wait_for_server_logs(activity_id)`; shorten the text or map fewer variables. See `references/debugging-with-logs.md` |
| `DEPLOY_FAILED ... File not found` right after adding Excel steps | The Excel session was never named: `OpenSpreadsheet` takes its session from `returnTo` and the loop / close nodes must use the same name | See "Excel (Excel_MS)" in confirmed-node-shapes.md |
| Excel row loop fails with "Unable to fetch values for range ..." (macOS) | Workbook opened `READ_ONLY` | Open with `fileAccessMode: EDIT` and close with `isSave: False` |
| "matched N files, expected exactly 1" for a folder you thought existed | Substring search matched siblings; the folder doesn't exist | `PathNotFoundError` now says so; create it with `client.ensure_folder(path)` |
| API Task `RUN_FAILED ... Unable to find any open session` and no outputs after a failed REST call | `Json: End session` in an ErrorHandler `finally`, and the session never started | Do not end the session in `finally`; end it on the path that opened it |
| TextFile Read `RUN_FAILED` "unexpected error null" | `trimLeadingSpace`/`trimTrailingSpace` left out | `compile_steps` now fills both as false; for a hand-built node add them as BOOLEAN false |
| Process step `BOT_FAILED` "Path can't be not be null" at line 0 while the request is `SUCCESS` | A text value (start-form field, STRING output) mapped into an API Task FILE input | Make the input STRING and pass the path; `process_builder.check` flags it |
| Run `COMPLETED` but outputs empty/wrong | A swallowed exception in a try/catch | Build without the try/catch for the first run; surface the real error |
| `sourceString is incorrect` / crash on `toNumber` | `$s.String:toNumber$` on an empty string | Initialize numeric-text variables to `"0"` |
| `Dictionary: Get` throws on a boolean | Boolean in a dictionary | Read it with Json "Get node value" and compare text `true`/`false` |
| Counter never changes | `Number: Increment` doesn't work | Number Assign `$n$ + 1` |
| TaskBot can't be run headlessly | Needs a device | `run_on_device_and_capture_output` on the user's OWN device; `DEPLOY_FAILED` text names the failing line |
| TaskBot shows the wrong platform | Created without the `INTENDED_TARGET` tag | Recreate with `create_bot(target="taskbot_macos"|"taskbot_windows")` |
| Windows build rejects Step/If/Json | Old gate required a `WINDOWS` tag | Fixed: `HEADLESS` commands are valid on Windows too |

## AI assets
| Symptom | Cause | Fix |
|---|---|---|
| AI Skill saves but won't open in the editor ("corrupt") | `metadata.id` isn't the model connection's id, or invented connection details | Build with `pick_model_connection` + `create_ai_skill` (binds the real connection id and its parameters) |
| `User input is missing for temperature` | `customSettings` aren't the connection's own parameters | Same: `connection_details(conn)` copies them from the connection |
| Skill call fails / "not authorized" for the model | The user's roles aren't allowed on that connection | `usable_model_connections(client)`; pick a usable one or ask an admin to add a role to the connection |
| Skill prompt change ignored | Edited only one of the two prompt copies | `set_skill_prompt` writes both |
| Agent uses a tool wrongly / skips it | Stale tool snapshot or prompt never names the tool | Rebuild the tool node from the live bot; name `[ToolName]` and each handoff in the prompt |
| Agent step `ERROR` "Planner responded with error ... Failed to process tool arguments" while the Process request is `SUCCESS` | A tool's large output (about 50,000 characters failed, 520 worked; GPT-4.1) passed into another tool's arguments | Have the consuming tool fetch the data itself; read the agent step's `executionStatus`, not the request status |
| Agent can't be run via `/v4/automations/deploy` | Agents start through AARI | See `control-room-api.md` -> "Running an AI Agent from outside Control Room" |

## Updating the plugin
| Symptom | Cause | Fix |
|---|---|---|
| "Updated" but nothing changed | Only `marketplace update` was run, or `version` wasn't bumped | Run both `claude plugin marketplace update ...` and `claude plugin update ...`, then restart Claude Code |
| Skill call returns an empty reply, no error | Node's `automation.file` still points at the copied task's skill (only FilePath was changed) | Set both `inputData[FilePath]` and `automation.file`; map the node's `error`/`success` returns to see the real message |
| DEPLOY_FAILED "action returns variable key 'result_response' ... not defined in package" | Used the skill's output names as the node's return keys | Node returns are `topChoice`, `topChoiceCitations`, `error`, `success` only |
| DEPLOY_FAILED generic "preprocessing" on a skill-call task | Mapped the skill's `result_*` outputs as inputs, or an undefined/adjacent-`$` token | Map only `input=true` variables; check every `$var$` is defined |
| Web form bot finishes `bSuccess` true but the page shows nothing filled (rare; SETTEXT normally works) | This particular page ignores Recorder SETTEXT (event-driven Angular/React form) | Fall back to Recorder CLICK on the field + Keystrokes; read the result text back with GETPROPERTY |
| `Execute JavaScript failed : null` | The script has no `return` | End every script with `return true;` (or `return (function(){...})();`) |
| RUN_FAILED "Invalid option selected in 'selectMethod'" (BrowserAutomation openurl) | Used `current` | Use `maximized`, `dimensions`, `fullscreen` or `minimized` |
| `UnmappedAttributeTypeError` for a BOOLEAN field (e.g. Start Session `headless`) | Older builds lacked the mapping | Update the plugin (BOOLEAN now maps like CHECKBOX) |
| `UnsupportedForTargetError` for `SystemVariablesPackage:GetSystemVariables` on Windows | That custom package has no Windows targets in this Control Room | Use System `systemInformation` with `USERPROFILE` + `\Downloads` (see ui-automation.md section 5) |
| UIAgent result is empty after unwrapping | Json session source and GetNodeValue target were the same variable | Use separate variables; assign the raw text to the output first |
| `ensure_folder` / `find_file_by_path` says 'Bots' doesn't exist on a big tenant | Substring search returned only its first page | Update the plugin (exact-match fallback added) |
