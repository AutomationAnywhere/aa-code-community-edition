# Changelog

Every release gets an entry here (`scripts/review.py` enforces it). Write for the people who install the plugin: what
they can now do, what changed, what to watch for. Versions follow semantic versioning: patch = fixes, minor = new
capability or behavior, major = something existing users must change.

## 3.0.3
- **The end-of-session learnings reminder no longer fires on sessions that did no Automation Anywhere work.** Two causes. A session with no tool calls (a plain question) made the hook scan the whole transcript as raw text, which includes the learnings injected at session start and the skill wording, so it counted "12 operations, 16 error signals" for a chat. And any command that merely named `save_bot_content`, `run_cases` or `create_bot` (a grep, a test string, a comment) counted as a Control Room operation. The hook now ignores the text of a conversation with no tool calls, and counts an operation only where the function is called (`client.run_cases(`). Plain text that is not a transcript is still scanned, as before.
- **Not changed:** a session that calls those functions is nudged as before, once per session, and only when work and errors (or a lot of work) were seen. Still not counted as work, as before: the one-call wrappers (`build_solution(`, `build_automation(`, `process_builder.save_process(`) and the MCP builder tools, so a session that builds only through them is never nudged. A grep or a docs edit that contains `client.create_bot(` still counts when tools were used.
- **Tested:** 4 new unit tests in `tests/test_hooks.py`; 2 of them fail on the old code (the other two check that real calls inside a script and plain non-transcript text still count). **Not tried:** a live Claude Code session with the new hook; the chat-only cause is reproduced from a simulated transcript. An independent read-only review replayed the old and new hook over 60 real session transcripts: every difference was a lower work count, and the nudge decision changed in one session, correctly.

## 3.0.2
- **Custom packages take the Gradle wrapper from Automation Anywhere's SDK download** (`gradlew` and `gradlew.bat`, each checked against a pinned SHA-256) instead of copies shipped in the plugin. New projects from `scripts/new_package.py` look and build the same. To build the Twilio sample, copy the wrapper from the SDK folder as its README says.
- The `plugin` branch no longer carries five recorded example bots that sign in to eBay, Marketcheck and a demo shop. Nothing loads them when the plugin runs, and the directory's check took their token variables for the user's own credentials. They stay on `main`, and the docs link to them.

## 3.0.1
- **Sharing learnings works on the public repository.** Before, every send failed: the plugin asked GitHub for a `learning` label the repository did not have, and GitHub ignores labels from people outside the repository anyway. Now the issue carries a hidden marker and a workflow labels it, so anyone with a free GitHub account can share.
- **No GitHub CLI needed.** Without `gh`, `/automation-anywhere:improve` gives a link that opens the filled-in issue on github.com: sign in there and click Create. Text too long for a link opens the issue with a line asking you to paste the saved file. Afterwards, `learnings.py submit --posted` remembers those learnings as sent.
- The GitHub check no longer tells people to ask to be added to the repository, and the improve skill asks first whether you have a GitHub account. Without one, it doesn't share; your learnings keep working on your machine.
- Maintainers: `learnings.py pull` also finds approved learnings the labelling workflow missed, and reads issues opened by hand with the *Learning from real use* form.

## 3.0.0
- **The plugin is now called `automation-anywhere`, and its commands start with `/automation-anywhere:`** (for example `/automation-anywhere:build`). Anthropic's plugin directory refuses `aa-code-ce` because it reads as too close to "claude-code". Install it as `automation-anywhere@automation-anywhere-marketplace`; the zip is `automation-anywhere-<version>.zip` and unzips to `~/automation-anywhere`.
  **If you have `aa-code-ce` installed:** uninstall it (`claude plugin uninstall aa-code-ce@aa-code-ce-marketplace`, and `claude plugin marketplace remove aa-code-ce-marketplace` for a GitHub install), then install `automation-anywhere` as the README describes. You do **not** onboard again: your connection, key, catalog and learnings stay where they were (`~/.aa-code-ce/` and the `aa-code-ce` Keychain item). The installer reminds you if the old name is still installed.
- **Hooks run from small shell scripts** in `hooks/` instead of inline commands, the form the plugin directory accepts. Each script uses `python3` when it works and `python` otherwise, as before.
- The plugin's icon moved to `.claude-plugin/icon.png`, where the directory looks for it.
- The docs and installers point to Anthropic's Claude Code setup guide instead of showing a download-and-run command.
- **A `plugin` branch for Anthropic's directory.** Each release now also publishes a branch holding only what the plugin runs (skills, scripts, hooks, capabilities, the package template and the reference fixtures), without the unit tests, installers, CI workflows and contributor docs that the directory flags. Submit that branch. A capability no longer becomes unusable when its unit tests are not installed.
- The builders smoke test passes again (12 checks): its deliberately broken controls skip the pre-save check, and its date step fills in the required pattern.

## 2.13.2
- **Build from an SDD as well as a PDD.** The requirements intake now reads a Solution Design Document (assets, folders, credentials by name, devices, error handling) as well as a Process Design Document. With both, it treats the SDD as the design and the PDD as the rules it must meet, and asks about every place they disagree before building. Saying "SDD" or "solution design document" starts it.
- **The README describes everything the plugin does**, in one place: building from plain English, a PDD or an SDD; every asset it builds (Process, API Task, TaskBot, UI automation, AI Skill, AI Agent, Document Automation, schedules, custom connectors and packages); the design document it writes with `/aa-code-ce:explain`; and its known limits. Notes that only applied to earlier internal versions are gone from the README and `INSTALL.md`, and the start-over steps are shorter. The project layout moved to `CONTRIBUTING.md`.
- Maintainer planning notes are no longer published with the plugin, and the demo scripts and a few reference notes no longer mention internal test systems or tools.

## 2.13.1
- **Shared learnings are now checked by a person before they reach anyone else.** `learnings.py pull` folds in only `learning` issues a maintainer has labelled `approved`, and lists the ones still waiting. Anyone can open an issue on a public repository, and what is folded in ships to every user, so an unread issue can no longer get there.
- **Sharing says plainly that the issue is public.** The `submit` preview and the improve skill now tell you that anyone who can see the repository can read it, and to check for customer or project names the scrub does not remove.
- The docs are written for anyone, not just people a repository was shared with: install from GitHub comes first and needs no GitHub sign-in, the zip comes from the Releases page, bugs and questions go to GitHub issues, and the "you need access to the repository" steps are gone. The README and INSTALL say the plugin runs in Claude Code (not a claude.ai chat or Cowork), and point people without a Control Room to the free Community Edition.
- The README is shorter: the end-to-end test suite and the release steps moved to `CONTRIBUTING.md`, the note about the old `aa-automation-builder` name moved to the end of `INSTALL.md`, and the project-layout listing puts every script under `scripts/`. `TESTING.md` is now a guided first 30 minutes.

## 2.13.0
- **The plugin no longer ships any jar, zip or other binary**, which is what made the plugin directory's security scan say it found something it "couldn't confirm". Creating a custom package now downloads Automation Anywhere's own package SDK 2.13.0 (about 20 MB, from the link on its docs page) the first time, refuses it unless its SHA-256 matches the pinned value, and keeps it in `~/.aa-code-ce/package-sdk/`. Offline or behind a proxy: download the zip yourself and pass `--sdk-zip` (same check). `python3 scripts/package_sdk.py fetch --javadoc` gets the SDK, its samples and the javadoc for reading. The jars are byte-for-byte the ones bundled before, and a new package still builds and passes its tests on JDK 11.
- When it writes a package, the assistant now reads Automation Anywhere's matching sample first (one per input type, plus sessions, dropdowns, conditionals and triggers) instead of writing the annotations from memory: `new_package.py` prints where the samples are, and `package-development.md` section 1c says which one to open for each kind of input.
- **Fixed "Zip file contains path more than 12 folders deep"** when uploading the plugin zip to claude.ai: Automation Anywhere's sample actions (13 folders deep in the zip) are no longer bundled. The deepest path is now 11 folders, and the longest path is 113 characters (was 158), which keeps Windows installs well inside the 260-character path limit.
- The plugin now fits the directory's limits (fewer than 512 files, every non-image file under 256 KiB); `tests/test_directory_rules.py` keeps it that way, along with folder depth, path length and Windows-safe names.
- The icon moved out of the `.claude-plugin` folder (`plugin.json` `icon` updated). It is used by the listing in Anthropic's plugin directory; Claude Code itself does not read it.

## 2.12.3
- The plugin icon is now the Automation Anywhere logo on a black background (1024 x 1024 PNG), and `plugin.json` names it with the `icon` field so the directory listing picks it up.

## 2.12.2
- Added the plugin icon (`.claude-plugin/icon.png`, the Automation Anywhere logo, 1024 x 1024 PNG with a transparent background) so the plugin shows an icon in plugin lists and the directory.

## 2.12.1
- Fixed: the plugin showed as "Automation Anywhere Builder" in plugin lists. Its display name is now "Automation Anywhere Code". The plugin name (`aa-code-ce`), the commands (`/aa-code-ce:build`, `:explain`, `:improve`, `:onboarding`) and the `~/.aa-code-ce/` folder are unchanged, so nothing needs to be reinstalled or re-onboarded.
- Fixed: the root plugin entry in `.claude-plugin/marketplace.json` now uses `"./"` as its source, the form Claude Code documents for a plugin at the marketplace root.

## 2.12.0
- **By default every solution is now built inside a Process, even a single bot.** A user who prefers a master TaskBot (one TaskBot that calls the others) gets that instead: the plugin says once what a Process would add, builds it their way, and can remember the choice in the profile (`solution_shape`). `scripts/build_flow.py` is the one path a build takes: `build_solution(...)` checks the worker, saves it under `<project>\Dependencies`, runs your test cases and reads the real outputs, then builds the Process at the project root (a start form with one box per input, the worker step, and an end that fails when the worker returns `bSuccess` false) and runs a request through it. `build_automation` builds one more worker; `wrap_in_process` wraps an existing one. Run live on a sandbox Control Room: the request ended `SUCCESS`, and with the worker failing it ended `ERROR` (a Process that reaches an End with status FAIL finishes as `ERROR`, which was not known before). A worker is still built on its own when the user cannot build Processes (`in_process=False`), and what the Control Room accepts or refuses is recorded, so `entitlements.py show` is no longer "unknown" after a first build.
- **One preflight replaces the nine checks a build had to remember.** `scripts/preflight.py` registers every check once, with a level. *Errors* (what the editor flags, a variable of the wrong type, a package this Control Room does not have, an action that does not run in this automation type, one node placed twice) always block, and `AAClient.save_bot_content` now runs them on every save: a bot that would not deploy is not pushed (`preflight="off"` for the rare save that must go through as it is). *Practice* rules block a new build unless waived by name with a reason that is shown to you: work that can fail outside a Try/Catch, `bSuccess` never set to false, missing descriptions or status outputs, something opened and not closed, names without a type prefix, an untitled Step, and Python used where a built-in action might do. *Advice* never blocks. A capability adds a check with one decorator. **What to watch for:** a saved bot that already has an editor error is now refused by `save_bot_content` until the error is fixed or the check is switched off for that save.
- **Error handling is built in from the first version, not offered afterwards.** The worker skeleton (`skills/build/references/api-task-skeleton.md`) now has its work inside a Try, a Catch that returns the failure as data, and a **Finally** that closes what was opened, and passes the strict preflight as it stands. `try_catch(work, on_failure, cleanup)` builds the Finally. Run live: a Finally runs after the Try when it succeeds and after the Catch when it fails, so cleanup is written once; and an action in a Finally that itself fails (closing a session that never opened) fails the run, so such a close gets its own Try.
- **Ask the catalog instead of reading it.** `python3 scripts/catalog.py` answers at four depths: `packages` (every package, one line each), `search "read rows from a spreadsheet" --target taskbot_windows` (actions, If conditions, Loop iterators and triggers, best first), `actions <Package>`, and `show <Package> <action>` (every field with its label, type, options and default, what the action returns, and a step with the required fields filled in). One action now costs about 4 KB to read; the Rest package file is 165 KB. Nothing is lost: on a real catalog of 1,466 actions, `show` prints every field of every action and every generated step passes the builder's own validation.
- **The catalog now keeps what explains a package**, which it used to throw away: package and action descriptions, field labels and help text, default values, documentation links, deprecated actions, and what a package offers besides actions: 61 If conditions, 32 Loop iterators, 25 triggers and 54 package variables on the test Control Room. Your catalog refreshes itself on the next build (one request, about five seconds).
- **Built-in actions before Python.** With the catalog explainable and searchable, the build skill looks for a package action first, and the preflight holds a build that uses the Python package until it is given the reason no built-in action fits.
- **Dollar signs follow the editor's rule.** A literal `$` is written `$$`. Text built with `str_assign` or `compile_steps` is escaped for you: "Price: $100" is saved as the expression `Price: $$100` and runs as "Price: $100" (run live, also mixed with variables and in a JSON path). Two literal dollars in one field no longer read as a variable, which was the cause of the "preprocessing error" deploy failure: "Pay $500 and $1,200.50" now deploys and comes back exactly, while the same text saved the old way still fails to deploy (both run live). `Literal("=SUM($C$2:$C$4)")` now saves an expression with every dollar doubled, not a plain string, so the editor shows it without an error. Script source that reads no variable is left exactly as written.
- **The build skill is a short router; the capability packs hold the detail.** `skills/build/SKILL.md` went from 930 lines to under 200: the rules that always hold, the build path, and which pack to read. What it used to hold is in `capabilities/api-task/ROLE.md` (the content of any bot), `capabilities/taskbot/ROLE.md`, `capabilities/ai-skill/ROLE.md`, `capabilities/ai-agent/ROLE.md` (new), with `ai-skills.md` and `ai-agents.md` moved into their packs, and `references/project-layout.md` (new). The stale text about a browser being used to capture the command catalog is gone: the plugin opens a browser only for the local sign-in form and, on request, the editor's own check.
- Fixed: `num_assign` saved a formula as a literal number (the run failed with "Unexpected: $"). Fixed: `find_type_mismatches` and `find_credential_field_issues` did not look inside Else and Catch branches (one walker, `bot_builder.iter_nodes`, now covers both). Fixed: `lint_interface` passed a bot with no outputs at all. A variable token whose quoted key has a space (`$dRow{"First Name"}$`) is recognized everywhere.
- **Security scan findings addressed** (22 findings from the engineering team's scan of 2.11.0). The id of a shared learning is now a SHA-256 digest, not SHA-1 (it was never a security use; the 28 stored ids were migrated, and a local log with older ids is matched by its text so nothing is recorded twice). A connector icon with a DOCTYPE, an ENTITY declaration or a processing instruction is refused before anything parses it, which removes the entity-expansion and external-entity risk without a new dependency. `requirements.txt` and `requirements-dev.txt` pin exact versions, one per supported Python range, matching the hashed lock files; `setup.py install-deps` installs from them. The 17 "error message" findings were reviewed line by line: they are command-line tools printing an error to the person who ran them, none prints a key, token or header, and the sign-in form's URL error cannot echo credentials (now tested). No code change was needed for those.
- Capabilities: `api-task` 1.1.0, `taskbot` 1.1.0, `ai-skill` 1.1.0, `ai-agent` 1.1.0, `process` 1.4.0. 220 new tests (the catalog lookup, the preflight and its hook in save, the build flow against a recorded fake Control Room, the single-worker Process, the dollar rule, the router's size and links).
- **Not verified:** the editor's own verdict on the new shapes was not read (no signed-in browser); the `$$` rule was run in String: Assign and Json: Get node value only; a TaskBot through `build_solution` was not run on a device in this release; `tests/smoke/hybrid_smoke.py` has a new dollar check (its three statements were run live on their own) and the suite as a whole was not re-run.

## 2.11.0
- **The shared learnings files are now generated from a record store.** Each `community-learnings.md` (one per capability, plus the general one) has a `community-learnings.jsonl` beside it holding one record per entry (`id`, `area`, `summary`, `detail`, `evidence`, `status`). The markdown is rendered from that store, and a test fails if the two differ, so nobody edits the markdown by hand. The 28 existing entries were converted with no change to any markdown text.
- `learnings.py merge`, `pull` and `contribute` now add records to the store and regenerate the markdown, and refuse a file that was edited by hand (the edit would be lost). New maintainer commands: `render` (regenerate every file; `--check` only reports) and `refile --id ID --area AREA` (give a learning another area and move it to that area's file, replacing the manual cut-and-paste).
- Entry ids are now stored, and checked for uniqueness across all the shared files; this is the base for retiring and correcting entries later. Nothing changes for people who only record and share learnings, and for a request the build skill reads the same markdown as before.
- `scripts/review.py` now scans `.jsonl` files for secrets too. `CONTRIBUTING.md`, the README and the improve skill say the markdown is generated.

## 2.10.0
- **Document Automation no longer needs a `.dw` file to create or change a learning instance.** `doc_automation.py create --name NAME --genai Open_AI|Gemini|Anthropic [--domain ... --fields ... --spec spec.json] --yes` builds the instance in memory and calls the Control Room's own create API (the learning instance, its process, bots, form and Test Mode copy). `check` takes the same options. `build-li` no longer requires `--out`. A `.dw` is now only for export/import: a trained instance's fingerprints and corrections, backups, another tenant, and domains the bundled catalog does not cover.
- **New: `doc_automation.py update NAME [--genai V] [--enable a,b] [--disable c] [--spec changes.json] --yes` edits an existing instance in place** (vendor, switching built-in fields on or off, custom fields and columns, prompts), with no export to download. It reads the instance, changes it, lints it, and sends it back with `PUT /cognitive/v3/learninginstances/{id}`. That call's body is not what `GET` returns (nested objects against five flat ids, one of which `GET` omits), which `da_li.li_to_update_body` handles; `da_api.get_li` / `update_li` are the library calls. Confirmed live on an untrained Invoice instance: the version number and the generated process stay as they were. **Not confirmed:** an instance that already has validations (trained clusters), `modelConnectionId`, and any domain other than Invoices; the command says so before it writes.
- **New: a Windows TaskBot that returns a document's extracted data as JSON** (`doc_automation.py extractor-bot --folder "Bots\X" --yes`, builder in `scripts/da_extract_bot.py`). It calls `Document-Extraction: Extract data` and `Get document data` directly, so there is no generated process, request, device pool, output folder or CSV to wait for. Inputs: the learning instance NAME and a local file; outputs: `sExtractedDataJson` (`{"fields": ..., "tables": {"table": [...]}}`) and `sExtractStatus`. Run live on a Windows PC against the sample invoice: vendor, invoice number, date, total and both line items came back correct, and the editor shows no errors. Pick the instance with the **Variable** option (`FROM_TEXT`, the name): the Server instance option with an expression runs through the API but the editor flags it. A missing or empty file is a hard `RUN_FAILED` before the extraction starts, not a status. The three ways to get the data (this bot, the generated process, the folder loop) are now laid out in `ROLE.md`. Extraction runs on Windows Bot Agents only.
- `ROLE.md` and `field-notes.md` rewritten where they told people to download an export for simple edits; custom-field-versus-built-in guidance (Invoices' `vendor_name` and `payment_terms` start switched off; enable them instead of adding a custom field with the same label). The session hook now files `create`, `update` and `extractor-bot` work under the Document Automation learnings. Capability `document-automation` is 1.2.0. 25 new tests; live smoke test `da_smoke.py` gained the no-file flow (31/31).
- Credit: the live findings behind this (the update call and its body, the extraction record shape, the `FROM_TEXT` mode) came from a Windows test session.

## 2.8.1
- **Fixed: switching the saved connection to another user kept acting as the previous user.** The cached login token was not tied to a user, so after `connect.py` saved a different user, calls kept using the old user's token until it expired (found when a connection changed to `micah_bc` still reported `micah_macmini`'s id and devices). A cached token is now reused only for the same Control Room, user and sign-in method; an older cache that does not say whose it is gets ignored. Two new tests.
- Fixed the live end-to-end suite (`AA_LIVE=1 pytest tests/e2e`): its "find the bot in the folder" helper treated only the old "matched 0" wording as "not found", so on a fresh tenant 12 live tests errored at setup instead of creating the bots. It now catches `PathNotFoundError` by type. No change to the plugin itself.
- Windows proof: on a Control Room whose profile run-as user's default device is a Windows PC, the suite (`AA_WIN_RUN_AS_USER_ID=<that user's id>`) ran `FileRoundTrip_Windows` unattended on that PC to COMPLETED (21 passed, 1 skipped: the macOS run, which needs a Mac user). **Document Automation on Windows, proven live**: with the plugin connected as that user, a sample invoice went through a new learning instance (create, publish, run): the cloud extraction step succeeded and the Download CSV bot COMPLETED on the Windows PC (`DW_DOWNLOAD_SUCCESS`). The same run from a connection whose own default device is a Mac extracted fine but its Windows-only download bots failed (`DW_DOWNLOAD_FAILED`): a Process request runs on the *requester's* default device, so connect the plugin as a user whose default device is the Windows PC. The field values in the output CSV were not read back, so extraction accuracy is still unmeasured. Both live smoke tests (27/27, 13/13) and the end-to-end suite (21 passed, 1 skipped) were re-run as that user; the macOS TextFile smoke check skips when the connected device is not this Mac.

## 2.8.0
- **The plugin now asks, about every two weeks, whether you want to share what it learned.** At the start of a session, when 3 or more learnings are unshared and 14 days have passed since the last ask or send, a session-start reminder tells Claude to ask you once, after it has answered your first request: yes (look at exactly what would be shared), not now (ask again in two weeks) or never. **It only asks. Nothing is sent without your yes**, and there is deliberately no automatic mode. `python3 scripts/learnings.py share` shows the status, `share --off` stops the reminders, `share --on` restores them. A resumed or cleared session does not ask again.
- **Claude walks you through the GitHub setup.** Sharing opens an issue with the GitHub CLI, so `learnings.py share --github` checks, in order, that `gh` is installed, that you are signed in, and that your account can see the repository, and prints the next step for your system (`brew install gh` or `winget install --id GitHub.cli`, `gh auth login`, and asking whoever shared the plugin to add your GitHub username). The improve skill follows it one step at a time and never asks for a token or password in the chat. Without GitHub you can still export the same scrubbed text to a file.
- A successful `submit` now records when it sent, which also resets the two-week clock. A preview does not. The reminder state is in `~/.aa-code-ce/share.json`.
- The session-start hook reads the learnings log from its configured path (it was bound at import time), which also makes it testable. 14 new tests cover the schedule, off/on, the hook (asks once, silent when off, never breaks a session) and each GitHub setup stage.
- Docs: README, INSTALL, the onboarding wrap-up and the improve skill describe the ask and how to turn it off.

## 2.7.0
- **Shared learnings are filed per capability.** What other users confirm used to pile into one `skills/build/references/community-learnings.md`. Now each capability keeps its own, beside it: `capabilities/taskbot/references/community-learnings.md`, `api-task`, `process`, `ai-skill`, `ai-agent`, and (as before) `document-automation`. A request only reads the lessons for the capability it chose, plus the short general file for what belongs to no single capability (`rest`, `json`, `database`, `testing`, `platform`, `control_room_api`, `onboarding`, `prompting`, `other`). The 22 existing entries were moved by area (taskbot 6, process 3, api-task 2; 11 stay general).
- **The area decides where a learning goes.** A capability lists its areas as `learning_areas` in its `capability.json`; an area belongs to at most one capability. `learnings.py routes` prints the map. Adding a capability with its own learnings is adding a folder and a line.
- **`/aa-code-ce:improve` shows where each learning will land.** `submit` and `export` group the learnings by destination ("Where these go when a maintainer folds them in", and a `goes to:` line on each) so you can check that a lesson is filed where it belongs before you send it. `merge`, `pull` and `contribute` file each learning in its capability's file (creating it the first time), de-duplicate against every community file, and say which files they touched; `pull --close` names them in its comment. Old exports and open issues still work, since the area is in every entry.
- The build skill reads the chosen capability's `community-learnings.md` when it picks the capability. Nothing about your local logs or the session-start hook changes.
- Checked: all 977 offline tests pass, routing of 11 sample requests is unchanged, and both live smoke tests are green (Document Automation 27/27, hybrid 13/13).

## 2.6.1
- Docs only: the README now has a section near the top, **Updating an existing install**, with the steps for a GitHub install (two commands) and a zip install, how to check your version and what changed (`claude plugin list`, the Releases page), that you restart Claude Code afterwards, and that no re-onboarding is needed. It is also linked from Quick start. The older update paragraph further down points to it.
- README: "The five skills" is now "The four skills" (`doc-automation` became a capability of `build` in 2.6.0).

## 2.6.0
- **Document Automation is a capability of the build skill, not its own skill.** The separate `doc-automation` skill and its `/aa-code-ce:doc-automation` command are gone (the skill was never in a release, so nobody loses a command that shipped). Ask for what you want as before ("read the PDF invoices and post the totals", "improve my invoice learning instance") and `build` routes to Document Automation and reads `capabilities/document-automation/ROLE.md`, like every other capability. The plugin now has one skill fewer for Claude to choose between.
- Moved with `git mv`, so history is kept: the guide is `capabilities/document-automation/ROLE.md`, and its references (the .dw format, domain catalog, tuning playbook, field notes, truth data guide, generated process template and the Document Automation community learnings) are in `capabilities/document-automation/references/`. The manifest is now `kind: asset` (it builds Control Room assets), version 1.1.0.
- Routing is unchanged: the same 11 sample requests route to the same capabilities before and after. The build skill's description keeps the document-extraction wording so a plain "read the PDF" still reaches it.
- Nothing about the learnings changes except the path: `learnings.py ... --domain da` still keeps its own log, and a maintainer's merge folds shared Document Automation learnings into the new `references/community-learnings.md`.

## 2.5.3
- Docs only: `TODO.md` brought up to date (Document Automation and the hybrid learnings moved to Done with their live proof; open proofs from the live runs added; a housekeeping section covering version collisions, releases and the untested release workflow). `ARCHITECTURE.md` no longer calls Document Automation "not yet run end to end" (build, validate, create and import are smoke-tested live; extraction is not). `CONTRIBUTING.md` explains how maintainers run the two live smoke tests.

## 2.5.2
- Maintenance: the live smoke test `tests/smoke/hybrid_smoke.py` now finds your own machine by its macOS local host name as well as the network host name (a network can rename a Mac, e.g. to "Mac"), so the TextFile Read check no longer skips when the connected Bot Agent is on the same Mac. Smoke run on the final 2.5.1 build: Document Automation 27/27 and hybrid learnings 13/13 on a live Control Room, all scratch assets deleted. No change to the plugin itself.

## 2.5.1
- Maintenance: the GitHub workflows (checks, secret scan, release) now use `actions/checkout` v7.0.1 and `actions/setup-python` v7.1.0 (were v4.3.1 and v5.6.0), still pinned to full commit SHAs. This combines the two Dependabot pull requests (#1, #2) into one. No change to the plugin itself.

## 2.5.0
- **A decision at the end of a Split branch.** `split({...})` now puts the Branch exit (`SplitBranchEnd`) inside each path of an If that ends a branch, instead of after the If, which the Process editor rejects. This is how you put a review gate inside one branch while the other branches carry on (moving the gate after the join would make it wait for every branch).
- `check` says how to fix a Branch exit placed after an If ("needs a SplitBranchEnd inside each of its paths (Then and Else), not after the If"), and newly flags an If whose Then path is only the Branch exit ("swap the condition so the step is on Then, or add a step"). An Else path that is only the exit is fine. Both shapes were confirmed in the Process editor; Elseif paths and End/Go to paths were not tested, so the rule is not applied there. Problems now name the If by its note instead of an empty title.
- **A text value into a FILE input.** `process_builder.check` flags a start-form field or a STRING output mapped into an API Task's FILE input. Verified live: the task fails with "Path can't be not be null" while the request still shows SUCCESS.
- **Required outputs.** The catalog now keeps whether a command's output must be assigned (`returnRequired`), and `validate_bot` flags a node that leaves it unset (type ANY is exempt; Recorder Capture uses it). Refresh your catalog (`build_catalog.refresh_catalog`) to turn this on; an older catalog simply skips the check.
- **`$` signs meant literally.** New `bot_builder.Literal(text)` saves a STRING field as plain text, for an Excel formula like `=SUM($C$2:$C$4)` or a price list, which as an expression fails the deploy. `validate_bot` adds that hint to an invalid expression that names no variable, and flags a variable default with such text.
- **`$System:Date$` deploys.** `collect_packages_used` adds the package a `$Package:Variable$` token names (it left out System, so the deploy failed with "could not find variable Date in package System"). `$System:Date$` is a DATETIME (convert it with `Datetime: To string` before using it as text), and `System:Day`, `Hour`, `Minute`, `Month` and `Year` are NUMBERs; `confirmed-node-shapes.md` has the working shapes. The older workarounds (Python, an uninitialised DATETIME, LogToFile timestamps) are not needed.
- **TextFile Read.** `compile_steps` fills `trimLeadingSpace` and `trimTrailingSpace` as false when a step leaves them out; without them the run fails with "unexpected error null".
- Fixes: `repository_file_url` no longer encodes an already-encoded path, a `repository:///` URL or a `?fileId=` suffix a second time. `find_file_by_path` with no workspace looks in the private workspace before giving up. `step_outputs` now finds TaskBot runs (their activity name ends with the ref).
- Docs: troubleshooting rows (angle brackets in descriptions, the dependencies call for API Tasks, `Json: End session` in a `finally`, large agent tool outputs), testing Processes (`GET /aari/v2/tasks/ref/<ref>-<n>`, fixture first steps, what belongs in a component test), Recorder window variables and Run JavaScript on a NATIVE window, and that agent and tool variable names may match (retested; the earlier advice to keep them apart was not confirmed).
- Docs: when a Process waits for work that needs the same TaskBot runner (e.g. Document Automation extraction) and there is one runner, wait in a headless API Task step, not a TaskBot (`capabilities/process/ROLE.md`; user-reported, partly retested).
- Learnings can be recorded under a new `process` area.

## 2.4.1
- **Contributing guide.** New `CONTRIBUTING.md`: never push to `main`, one small PR at a time, check for overlap first, update from `main` before review, how to pick a version when PRs collide, and who merges in what order. Documentation only; no behavior change.

## 2.4.0
- **Build from a PDD without hidden assumptions.** The requirements capability now starts from a PDD, spec or described process (the common case): it lists the assets the document describes, walks each against a checklist (endpoint, method and how the id is passed, authentication, request body, response fields with an example, fixed-width layouts, an AI Skill's output format, who a form goes to, a decision's rule and data type, what is safe to test), and records every needed detail as a fact with its source, an assumption or missing. The sheet is written to `requirements/<slug>-intake.md` in your project.
- **Gaps become action items for you, before any live test.** The assistant asks about gaps one question at a time with no suggested answer, parks what you cannot answer with an owner, and gives you a numbered list instead of filling a gap with a guess.
- **A build gate.** The build skill may design once nothing is blocked and nothing the design depends on is missing. A live test (one that calls a real system, assigns, writes or sends) waits until its items are resolved or you accept named gaps in writing; tests with a fake key or fake data may run earlier.
- **Processes can decide on a boolean.** `process_builder.if_(ref("GetNextAlert", "bSuccess"), "EQ", True, ...)` now builds the Boolean condition the editor expects (a Python `True`/`False` target; operators `EQ` and `NEQ`). Comparing a boolean output with the text `"true"` made a String condition that the editor flags; `warnings` now says so when it sees a reference compared with `"true"` or `"false"` as text. Found when a built Process had to be fixed by hand in the editor.

## 2.3.0
- **Document Automation is the default for extracting data from documents.** When an automation has to read, extract or classify fields or tables from PDFs, scans, images, paper or scanned forms, invoices or referrals, the build skill now plans a Document Automation learning instance instead of the basic PDF package and says so in one sentence. If you prefer the PDF package after seeing the plan (a fixed-layout text PDF with one or two fields is a fair reason), it switches without arguing.
- **New `doc-automation` skill** (ported from the hybrid builder). It asks once for sample documents, the fields and table columns, the domain, the model (an AAI-hosted model, or one of your own model connections, which needs task bot extraction) and the OCR engine. It then builds the learning instance (`.dw`) from the bundled domain catalog, lints and validates it, and imports it after you confirm. The import also creates the Document Workspace Process, its extraction and download bots and the init form, so nothing is built by hand. Optionally it builds truth data with you, runs the sample documents on your device, compares the results and tunes prompts and ASQs from a fresh export each round. Commands: `python3 scripts/doc_automation.py --help` (`domains`, `check-docs`, `flatten`, `build-li`, `check`, `validate`, `import`, `status`, `model-connection`, `process`, `compare`, `request-export`, `list-li`, `delete-li`).
- **Call the generated process from your own Process.** `process_builder.process_step(anchor, path, interface, inputs)` adds a step that calls another Process, shaped like the step the editor saves. Use it to make the Document Workspace Process one step of the main Process, followed by the steps that read the CSV and act on it.
- **Document Automation learnings are kept separately.** `learnings.py add/show/export/submit --domain da` (areas `li_format`, `import`, `extraction`, `tuning`, `truth_data`, `generated_process`, `other`) uses `~/.aa-code-ce/learnings-da.jsonl` and `skills/doc-automation/references/community-learnings.md`. The DA scrub also hides document file names and quoted values containing digits. `merge`, `pull` and `contribute` route each entry to its domain, and `move --id ID --to da|build` fixes an entry recorded in the wrong one. The stop hook points Document Automation sessions at `--domain da`.
- **Create a learning instance the way the Control Room's own wizard does.** `doc_automation.py create FILE.dw --yes` makes the name check and one JSON call (no file upload, no waiting on an import) and also makes the `Test Mode-<name>` process set that an import never made. It refuses a name already in use. `import` stays for updating an existing instance and for domains the bundled catalog does not cover.
- **Unstructured document type** (contracts, leases, anything with no built-in fields): `build-li --domain unstructured` with your own fields and questions. A custom field whose label matches a built-in field of the domain is now refused with an explanation (the server rejects it, `IQLI114`).
- **Looping over a folder of documents**: a TaskBot can start one request per file with `Process.CreateRequestV2` inside a native folder `Loop`, confirmed live. It needs two one-time Control Room settings (the process's "Request creation: by bot" toggle and a device pool for the role that creates requests); see the `doc-automation` skill.
- Fixed: `status`/`find_process` reported a generated process as missing once someone checked it in to the public workspace; it now falls back to public. `AAClient.request()` is new (one authenticated, time-limited call that signs in again once after a 401); the Document Automation API client needs it.
- New capability pack `document-automation` (experimental). Truth data workbooks need `openpyxl` (`pip install openpyxl`), only for `compare`.
- Not yet exercised end to end on a Control Room from this plugin: a main Process that calls the generated process with a real document. The learning instance build, import and model-connection paths were verified live in the hybrid builder.

## 2.1.0
- **Swim lanes in Processes.** `process_builder.build(root, steps, lanes=[...], assign={...})` lays the Process out in lanes, one per participant (a team, an AI Agent, an automation), and `check` verifies them. You list only the steps that change participant; the rest join the lane of the step before them. The build skill now asks once whether you want lanes.
- **Layout is checked.** `process_builder.warnings` lists connections that run through a step or along the same line, and crossings, which lanes can make unavoidable (each prefixed `Layout: `). They are worked out from coordinates, so they never make `check` fail or mark the Process as having errors. `swimlanes.auto_layout` moves steps (never between lanes, never outside a lane) to clear them, and stays fast on large Processes (72 steps in under a second).
- **Splits in lanes.** Each parallel branch sits in the lane of its first step, gets a row of its own and leaves the Split sideways, so its line runs in the gap between columns instead of through other steps. The join goes after the widest branch.
- **Lanes on an existing Process.** `swimlanes.add_swimlanes(proc, lanes, assign)` adds or replaces the lanes of a loaded Process and keeps the lane ids on a re-run.
- Lane titles must be distinct and not blank (a blank title now raises a clear error instead of making an unnamed lane that `assign` cannot target). New integration tests (`tests/test_swimlanes_integration.py`, part of the Process capability's test set) check that lanes change layout only, that every saved Process stays clean with them, that the editing helpers keep working on a Process with lanes, and that the lane module stays pure computation.
- Confirmed on a Control Room: a Process with four lanes and a four-branch Split (two branches in other lanes) was built, published and run to SUCCESS, and the editor drew it as laid out. Lanes do not change how a Process runs.

## 2.0.0
- **Renamed to `aa-code-ce`.** The plugin used to be called `aa-automation-builder`, which no longer matched the project. Commands now start with `/aa-code-ce:` (`/aa-code-ce:onboarding`, `/aa-code-ce:build`, `/aa-code-ce:explain`, `/aa-code-ce:improve`), the install folder and release zip are `aa-code-ce` / `aa-code-ce-<version>.zip`, and the marketplace is `aa-code-ce-marketplace`. Because Claude Code treats a new name as a new plugin, **install it, then uninstall the old one** (`claude plugin uninstall aa-automation-builder@aa-automation-builder-marketplace`); the installers now remind you if it is still there.
- **Your login and settings move with you.** The data folder is now `~/.aa-code-ce/`. The first time the new plugin runs it copies your connection, profile, catalog, learnings and (Windows) protected-store files over from `~/.aa-automation-builder/`, never overwriting anything and never deleting the old folder. The private Python environment and the short-lived token are not copied; they are rebuilt. The Keychain / Secret Service item is now stored as `aa-code-ce`; a login saved under the old name is found and re-saved under the new one, and the old item is left in place. No need to onboard again.
- The hooks that stop the assistant reading saved credentials protect **both** the old and the new folder and item names.

## 1.27.0
- **Works with Community Edition Control Rooms.** They have no API keys, so the connect form now asks how you sign in: **API key** (still preferred) or **Password**. The password goes the same safe way as a key: typed only into the local form, stored in the Keychain, Windows protected store or Linux keyring, never in `config.json`, never printed. The saved connection records which kind it is (`auth_method`); logins saved by earlier versions keep working as API-key logins. CI can supply it with `AA_PASSWORD`.
- **The risk is stated, not hidden.** A password is your whole login, not just API access, and it cannot be revoked on its own. The form, `SECURITY.md` and the README say so and ask for a password used nowhere else, ideally on an account made for this. The hooks that stop the assistant reading saved credentials now also block reading `AA_PASSWORD`. A password has no recognisable shape, so the chat guard cannot spot one: entering it in the form is the only safe way.
- `setup.py check` and the "start over" message name which kind of secret you use.

## 1.26.0
- **The plugin now finds out what you can build.** `python3 scripts/entitlements.py check` reads the Control Room's licence (read-only: the licence list and details) and your own role, and reports Processes, TaskBots, API Tasks, AI Skills and AI Agents as `confirmed`, `attested`, `likely`, `unlikely`, `unavailable` or `unknown`, each with its reason. AI Skills and Agents follow AI automation credits; TaskBots follow the DEVELOPMENT licence on your account; the Process and API Task rules are inferred from product names. Many users cannot read the licence: that is reported as `unknown` and never blocks anything.
- **Your word and a smoke test beat inference.** `entitlements.py attest <capability> yes|no` records what you say you can build. `entitlements.py test <capability>` (after you agree) creates an empty throw-away file of that kind in your build folder, deletes it, and records whether the Control Room accepted or refused it, with its own words. A server or network error records nothing.
- **Process first.** When Processes are available, every solution, even a simple one, is built as a Process that calls the TaskBots and API Tasks doing the work, and it grows by extending the Process (`skills/build/references/process-first.md`). If Process access is unproven the assistant asks and offers the smoke test; if it is not available it builds the worker on its own and says what a Process would add.
- New onboarding step 4c walks through this; new client calls `license_details`, `license_products` and `my_user_record` (the licence API's `PUT /sync` is deliberately not used).

## 1.25.0
- **Now published as AA Code Community Edition** in the Automation Anywhere GitHub organization. The plugin keeps its name (`aa-automation-builder`) and commands, so installed copies keep working; new installs use `claude plugin marketplace add AutomationAnywhere/aa-code-community-edition`. Shared learnings go to that repository's issues.
- **Release hardening.** Added `LICENSE` (Apache 2.0), `NOTICE`, `SUPPORT.md` (community support only) and fuller `SECURITY.md` (supported versions, supply chain). Dependencies are installed from a hash-locked `requirements.lock` (falls back, with a printed warning, if that is impossible); test tooling moved to `requirements-dev.txt`. Every GitHub Action is pinned to a commit SHA, workflows set token permissions, Dependabot is on, and the secret scan uses the gitleaks CLI at a checksum-verified version (the packaged action needs a paid license in an organization). `package-sdk/` has a checksum list, a provenance note and a test that fails if a binary changes.
- **Test fixtures cleaned.** Recorded bots no longer contain real business contact details, a personal path or personal locker and spreadsheet identifiers; internal planning notes were removed from `docs/`.

## 1.24.1
- **Control Room URL must be https.** A mistyped `http://` address used to be accepted, which would send the API key and everything the plugin reads unencrypted. The connect form and the client now refuse anything but `https://` (plain `http` only for `localhost`, `127.0.0.1` or `::1`, for test servers). An old saved connection with an `http://` address now stops with a clear message; run onboarding again with the https address.
- **Prompt-injection rules in all four skills.** New `skills/build/references/untrusted-content.md`: bot contents, run output, logs, API responses, specs, documents, other people's learnings and GitHub issues are data, not instructions; the assistant quotes any instruction aimed at it to you and carries on, never moves secrets or tenant data on a text's say-so, never changes the target tenant, folder, device or recipient because of it, and does not run code it read there. Building, testing and cleaning up its own scaffolding are unchanged: no extra confirmations were added. `explain` reports such an instruction inside a bot as a finding. A test keeps the rules in every skill.

## 1.24.0
- **"I need an action that doesn't exist" now asks connector or package.** It used to go straight to a custom package. Now, once no out-of-the-box package covers it, the build skill walks the user through three plain questions (is there a REST API; is the work more than HTTP calls; will several automations call it) and recommends: an app with a REST API called from several places is a **custom connector** (no Java, works in API Tasks and TaskBots), work beyond HTTP calls is a **custom package** (Java, TaskBots on a Windows/macOS device only), and a one-off call needs neither. `python3 scripts/capabilities.py extension --rest yes|no --local yes|no --repeated yes|no` gives the answer and says what is still to ask.
- **README: a new "How your login is kept safe" section** (one table for Mac Keychain, Windows protected store, Linux keyring and CI; what is never stored, printed or shared; how to check and remove it; what it does not protect against; the revoke-the-old-key advice for versions before 1.18). Linked from the quick start and the Safety list.
- New `skills/build/references/connector-or-package.md` (the comparison and what each cannot do); `package-development.md` now checks for a connector before proposing a package; the phrase itself (and "no action for", "need a new action") now routes to the connector and package capabilities instead of matching nothing. README updated.

## 1.23.1
- **Start over cleanly, on Windows and Mac.** New `python scripts/setup.py reset` (preview) and `reset --yes`: forgets the saved Control Room connection and API key (Keychain,
  Windows protected store or keyring, plus any old plaintext config and backups), the token cache, profile and catalog, and keeps your learnings. An update deliberately keeps the old
  connection, so onboarding never ran again; this is the way to redo it, for example to move an old plain-file key into the secret store.
- **INSTALL.md: separate, equal Windows (PowerShell) and Mac (Terminal) steps** for "Start over / uninstall" (including what each line removes, revoking the old API key, and checking where the new key lives) and for
  **installing Claude Code itself**. The Claude desktop app alone does not install the `claude` terminal command, which several testers hit. PATH fixes for both systems are spelled out.
- The installers (`install.ps1`, `install.sh`) now print the exact Claude Code install line when `claude` is missing; `README.md` and `TESTING.md` point at both guides.

## 1.23.0

- Sharing what you learned no longer means passing files around: `learnings.py submit` shows exactly what would be sent (scrubbed of tenant host, usernames, emails, keys and ids), and with `--yes` opens ONE issue labelled `learning` on the plugin's GitHub repo through the GitHub CLI (without it: a saved file and a prefilled link). It never sends the same learning twice. `/aa-automation-builder:improve` walks through it. Maintainers run `learnings.py pull` to fold the open issues into `community-learnings.md` (`--close` once released).
- `TESTING.md`: a 30-minute guide for new testers (an API Task, a Process with a Go to and a form, explain it back, send feedback). README brought up to date: Processes, forms, Go to, agent steps and the explain skill are described, there are four skills, and the `process` capability is stable.

## 1.22.4

- explain: from a fresh agent writing a PDD and another rebuilding the whole process from it (all three runs matched the original step for step, and the rule-bearing API Tasks matched on 23 probe inputs): a Go to says where its target sits (which branch of which If, or the main path); an agent's tools list the inputs the agent must supply and what comes back; the model connection is given by its exact name apart from vendor and model (a PDD had run them together and the rebuild failed on it); a human-in-the-loop tool against a prompt that says never to ask a person is a serious observation.
- build: `references/api-task-skeleton.md`, a complete tested small API Task (three fresh agents asked for one), a pointer to it from the build skill and the process role, and the `stringVariable` condition marked confirmed (the doc called it a guess).

## 1.22.3

- bot_validator: a command's return value must go to a variable of the type the command returns (`String: Find` returns a NUMBER, so a BOOLEAN variable is flagged with the line and both types). The catalog now keeps each command's `returnType`/`returnSubtype` (the package API has them; they were dropped), and a catalog built before this is reported stale so `refresh_catalog` rebuilds it. Checked against the 331 return values in the real editor-saved bots in the test fixtures: no false positives.
- `run_cases` runs the offline editor check first, prints what it finds as CHECK lines, and refuses to run a bot with a return-type mismatch instead of failing later with a vague message.

## 1.22.2

- process: `check` no longer fails a shared step on the direct path that reads a value only the review path (before the Go to) produced; it is the same empty text, listed by `warnings`. Docs say a Go to works both ways and that Split branch names are anchors (from fresh-agent run F).

## 1.22.1

- explain: observations come most serious first and are grouped (one line per unused output name, one per asset for unread inputs); new computed observations for mock-data assets, assets from another project folder and macOS/Windows-specific assets; the pack header shows version, status and last-modified; a private run is noted as using the user's default device; skill text gains a worked [code]/[assumption] example. process docs (from fresh-agent run G): `copy_file` returns a dict, a recipe for text tests the If cannot make (regex Find in a small API Task), and what to say when no signed-in browser can run the editor check.

## 1.22.0
Changes from five fresh assistants (new to the plugin) who each built or explained a process from the released 1.21.2: they all succeeded, and what slowed them is fixed here.
- **The entry point now says processes are native.** `skills/build/SKILL.md` no longer tells a model that the process wrapper is a manual step; it has a Process and Form row, and `capabilities/process` is a stable capability with a Quick start (it still read "placeholder, stub").
- **Run a process that stops at a form in one call.** `client.run_process_answering_forms(process_id, inputs, answers={"<form step name>": {"button": "Approve", "inputs": {...}}})`, plus the pieces: `start_request`, `get_request`, `request_steps`, `pending_form`, `submit_form`. `client.step_outputs(ref, file_id)` reads what an API Task or TaskBot produced in a request and how many times it ran.
- **Change an existing process.** `process_builder.parts`, `find_step` and `clone_step`, and a recipe in `capabilities/process/ROLE.md` (copy, edit, put a new test in front of an If with an Else if, check, run).
- **A Go to into a shared step is no longer rejected for data only one path has.** The editor and the run accept it (the missing value is an empty text), so `check` passes it and `process_builder.warnings` lists it; the documented pattern is "corrected value if not empty, else the original".
- **Steps get a name people can read**: `task_name` defaults to the step's name instead of blank.
- **Explain: recommendations and computed observations.** Every design document now ends with Recommendations (fixes, sturdier error handling, where an AI Skill or AI Agent would help, what likely comes before and after). The evidence pack labels each asset by its real type (API Task, TaskBot, AI Agent, form) and ends with possible observations computed from the code: unused start-form fields and bot inputs and outputs, `bSuccess` never tested, forms that go to the requester, no End that can fail, an agent with a human-in-the-loop tool.
- Smaller: `editor_check` returns the page title so a stale tab is noticed; `ProjectLayout.ensure(skills=False)` skips the empty AI Skills folders; `String: Find` returns a 1-based NUMBER (0 = not found) and the docs say so; stale notes on agents in private processes corrected.

## 1.21.2
- Fixes Python 3.9: three modules (`process_builder`, `schedules`, `project_layout`) used `X | None` annotations that Python 3.9 cannot evaluate, so the plugin failed to load there. A test now guards every script. 1.21.1 was published; this is the first release that passes on 3.9.

## 1.21.1
- Fixes the release build: one test needed the package catalog that onboarding creates on a user's machine and failed on a clean runner; it now skips without one. 1.21.0 was tagged but never published, so this release carries everything below.

## 1.21.0
This release also carries 1.17.0 to 1.20.0 below, which were never published on GitHub on their own (latest published release before this was 1.16.2).

- **Build Processes and forms without aacodemcp.** `scripts/forms.py` builds forms and `scripts/process_builder.py` builds Processes: API Task, TaskBot and Form steps, If/Else if/Else, parallel Split and join, End.
  Three business processes were built this way and run on a real Control Room with every branch exercised: an invoice with an exception form (matched, approved, rejected), employee onboarding (username conflict form,
  then mailbox, laptop and badge in parallel) and a customer refund (automatic, manager form approve or decline, denied).
- **Checks what the editor checks.** `process_builder.check` applies the Control Room editor's own rules (read from its rule catalog, `capabilities/process/editor_rules.json`) and saves with the honest `hasErrors`.
- **A form's button decides the branch with `$&Step{meta}{status}$`.** The older `$Step.status$` form is refused and `{output}{status}` fails the run; both are documented in `capabilities/process/ROLE.md`, with how to
  answer a waiting form through the API.
- **Explain skill: a full design document from the code.** `/aa-automation-builder:explain` gathers a Process and every API Task, TaskBot and form it calls (`scripts/explain.py`) and writes a Process Design Document in markdown
  from that code alone: the flow, each decision with its exact condition, every form and button, each asset step by step, the outcomes and the gaps the code shows. Example written from a real invoice process:
  `skills/explain/examples/InvoiceIntake-PDD.md`.

- **Processes can use a Go to and an AI agent.** `process_builder.goto` sends a branch to a step another branch owns, so a commit step exists once; `agent_step` adds an AI agent step whose output feeds the next step
  (`new_ai_agent(..., outputs=[...])` builds the agent). `check` also catches a Go to whose target needs a value only the other path produced. A supplier-onboarding process with both ran on a real Control Room
  (clean, approved through the Go to, rejected). A private agent ran inside a private process with no check-in. `explain` now describes agent steps, an agent's prompt and tools, and Go to jumps
  (`skills/explain/examples/SupplierOnboarding-PDD.md`).

## 1.20.0
- **Custom connectors.** Give the plugin an OpenAPI 3 file (YAML or JSON) and it builds a Control Room custom connector: `scripts/connectors.py create` makes a draft,
  `test` tries an action against the real API (the editor's Test tab, from the command line), `publish` turns it into a package with the next version, and `update`
  changes a published one. Then API Tasks and TaskBots call its actions by the API's own field names (`aa_node_helpers.connector_call`). Run end to end on a real
  Control Room: published twice, all six actions of a sample connector ran from an API Task. Guide: `skills/build/references/custom-connectors.md`.
- **Tidier than the editor's own OpenAPI import**, which was run side by side: no `//` in URLs (trailing slash removed), `Accept`/`Content-Type` fixed instead of inputs
  every user must fill in, spec-required fields mandatory, every input described, and the response fields mapped so later steps can pick them out.
  `review_connector` checks any connector (generated, imported or hand-edited) for the same things.
- **Authentication and a logo** (found building an eBay connector through the API only, then calling it from an API Task with the user's Credential Vault credentials):
  `securitySchemes` become the connector's authentication (API key in a header, Bearer, and OAuth client credentials as a Custom token request; `--auth bearer` makes the bot bring
  the token), `--icon logo.svg` uploads the logo (the editor's save silently keeps the default icon; the logo has its own call), and long HTML descriptions are cut to the
  editor's limits. `connector_call` handles the changed commands of an authenticated connector, and a token a REST step fetched can go into its credential field (as the editor's "Insecure string", so the task opens without warnings).
  Pitfalls recorded and checked by `review_connector`: a `Bearer ` prefix with a trailing space is sent with two spaces and rejected; an `error` block inside the token request is a 400.
- **Editor validation, offline**: the editor validates in the browser from the saved content (no server call; the API runs none of it), so a bot can run and still open with red markers.
  `scripts/bot_validator.py` (`validate_bot`, also a CLI) reimplements the checks that matter without a browser: required fields and the per-attribute rules the packages declare (the catalog now keeps them),
  what counts as empty for each field type, expression syntax and unknown variables, and credential fields saved in a shape the editor shows empty. Checked against every real and live bot in the fixtures
  (clean) and the flagged sample (the same two errors on the same line as the editor). `scripts/editor_check.py` reads the editor's real report from a signed-in browser for comparison
  (`references/editor-validation.md`). Refresh the catalog once to pick up the rules.
- **Agents and processes can now be run.** The API has no documented check-in, but the Control Room's own scripts show it: `AAClient.check_in` (callees first), `find_process`, `ensure_team`, `attach_process_to_team` and `run_process`
  take a built agent or process from private to a finished, observed run (confirmed: an agent called two tools; a process ran its API step). Needs the user's OK because check-in is visible in the public folder and a team is tenant configuration.
  `check_in` waits for the public copies and returns their new ids. Confirmed end to end by first-build tests: an earthquake agent over a connector built from the USGS API (three tools, answers a real question), and a travel-budget Process (API Task step, then an Agent step) run twice with different inputs.
  An AI Skill cannot be an agent's tool directly (it returns nothing): wrap it in an API Task. A process's macOS `Bot` step did not start in the test tenant (reason not exposed by the API).
- **More field types build**: `FILE2` (File: Copy/Rename/Delete) and `CODE` (Python script) now compile instead of raising.
- **AI Skills now open in the editor.** Skills the plugin built ran but could not be opened in the Control Room editor. Compared against a skill the editor created, two fields were
  missing (`customSettings.data_filter`, and GenAIPrompt 13.2.5; the editor's `sampleValue` per input is only an optional placeholder). `new_ai_skill` emits them; `lint_skill_shape` finds the gap in any skill and `repair_ai_skill` fixes one in place.
- **Close what you open.** A bot must close every workbook, document, browser, JSON/Python session or connection it opens, on every path, so the next bot on the runner starts with a clean slate
  (only a session deliberately handed to a sub-task is excepted). `find_unclosed_sessions` is part of the self-check and flags a session never closed, or closed only inside the Try body so a failed step skips the close, and a workbook that was written to but closed without saving.
- **Three showpiece first builds** in `references/example-prompts.md`: a USGS earthquake agent over a generated connector, a refundable-booking price watcher, and a Mac feedback-triage TaskBot that calls an AI skill. All three were run end to end.
- **One folder per project.** New solutions are filed as `<parent>\<Project>\<main thing>` with `Tools` (an agent's TaskBots and API Tasks), `Dependencies` (a process's or automation's) and an `AI Skills` folder below those; an agent inside a process gets its own folder under `Dependencies` with its own `Tools`. The build skill asks where the project goes (`profile.json`: `project_path_pattern` or `default_folder_path`, so organisations can file by region and department). `scripts/project_layout.py`: `ProjectLayout`, `resolve_project_parent`, `lint_placement`, `repoint_references`, `rehome_assets`. Checked-in files cannot be moved or copied, so re-homing re-creates them; `AAClient.move_file` (private files), `copy_file` (private) and `cancel_check_out` are new. The three showpiece builds were re-homed into this layout and re-run.
- **Another machine, found by API alone**: `AAClient.devices_for_user(username)` returns the device whose default user is that person (id, host name, nickname, status, run-as user id), from `POST /v2/devices/list`. A Windows TaskBot deployed through the API to that machine (checked in first, run as that user) ran unattended and returned its output, and its Log to Server lines and a self-closing message box appeared. An earlier `DEPLOY_FAILED ... username or password is incorrect` was a wrong device password for the run-as user, fixed in Control Room.
- **Scheduling.** Control Room's published Automation Scheduler API (`/v2/schedule/automations`) is now a capability: `scripts/schedules.py` turns a plain description into the schedules it needs, because Control Room schedules are one pattern at one time (weekdays at 08:00 and 16:00 is two, the first and third Monday is two, the 1st and 15th is two, plus optional "every 90 minutes until 18:00"). `AAClient.create_schedule`, `update_schedule`, `delete_schedule`, `list_schedules` and `set_schedules_active` do the rest; every schedule reports its next run time. Proven live: a one-time schedule for DeviceProbe_Windows fired on its minute on micah_runner's Windows machine and completed; weekly, monthly-by-weekday, monthly-by-date, every-N-days and repeating schedules were created, read back with the right recurrence and next-run time, and deleted.
- **Scheduling is now a listed capability, and it guides you to a machine.** A schedule needs an account AND a device, so `AAClient.schedulable_targets()` starts from the Control Room's run-as picker
  (`/v1/devices/runasusers/list`), checks each account's licence (a bot runner, `RUNTIME`, licence is required) and default device, and returns each row with whether it is eligible, the machine's connected state and the
  reason when it is not. An account with no default device (picked at run time) is listed as not confirmed: the device list does not show who else may use a machine, and device pools are not proven. On the shared test
  tenant the picker and the enabled RUNTIME accounts are the same 10 users (7 with a default device), where the device list holds 443 devices. `AAClient.can_create_schedules()` reads the user's own role permissions first.
- **"What can you do?" is answered from examples, not categories.** Each capability manifest has `examples` (things a person could say, written for enterprise work: invoices, tickets, reconciliations, onboarding);
  `scripts/capabilities.py examples` prints what is installed and working, with experimental ones marked. Scheduling is one of them. Learning is deliberately not listed: it is background behaviour and sharing is opt-in.
- **Change a bot's description or name in place.** `AAClient.update_file_info(id, name=, description=, parent_folder_id=)` is `PUT /v2/repository/files/{id}` with name, description AND parentId, found by recording the Control Room editor's own description edit and replaying it (private bot: description, rename and back; checked-in bot: description, restored). Earlier notes said no such API exists; the probes had left out `parentId`, which the server reports as "folder wasn't found". Descriptions are 255 characters at most; anything that points at the file by path must be re-pointed after a rename. `move_file` now keeps the description.
- **Run a private Process through the API.** A Process no longer has to be checked in to run. `AAClient.publish_private_process(file_id)` is the editor's own Run call (`POST /aari/v2/processes/publish`, workspace PRIVATE), returns the wrapper id, and `run_process` starts it. Proven live on a recorded Process with a Form start, a Split into three branches and a join: two API Tasks and two TaskBot steps all succeeded on the default device. That also explains the old "`Bot` step never starts": it was run from a checked-in Process, which needs a device pool. The saved Process and its start form are fixtures, and the node shapes are written up in `capabilities/process/ROLE.md`. Building these nodes natively is still to do.
- **Checking a file out**: `AAClient.check_out(public id)` makes a checked-in file editable again (`PUT /v3/repository/checkout/{id}`) and returns the private copy; with `check_in` it lets you fix a published asset in place (used to repair four published skills that would not open).
- **Connector names**: only letters, digits and spaces publish. A hyphen makes Control Room answer "success" and create no package; `review_connector` now flags it and the timeout message says so.
- **Clearer failures**: every failed Control Room call now carries the server's reason ("incompatible content", "must match pattern [^<>]*") in the error instead of just the URL, and a bot description with < or > is flagged before creating the bot; a SESSION field given a `session_ref` is stored as the plain name the server accepts,
  and `validate_bot` flags a session name that is not text. The Process notes record the workflow-file recipe and that a private process cannot be started through the API.
- **Not covered yet**: running the generated OAuth (`CUSTOM`) authentication (it needs a `Basic ...` header that no bot command can compute), Basic and query-string API keys,
  Windows TaskBots on connector actions, form/file bodies. The guide lists what was and was not run.
- Publishing a connector is visible to everyone who can see packages: the plugin only does it on request, and `publish` refuses a draft with open problems unless `--force`.
- YAML specs need PyYAML (optional; JSON specs and everything else work without it).

## 1.19.0
- **Debug with logs instead of guessing.** New guide `skills/build/references/debugging-with-logs.md` and helpers: a `bLogging` on/off input, `debug_log(...)`
  (Log to Server in TaskBots and API Tasks, plus Log text to file in TaskBots), and `client.wait_for_server_logs(activity_id)` to read a run's server log back
  (Control Room's own Logs tab endpoint, found by watching the UI). Proven on a real API Task and a macOS TaskBot.
- **Found while testing:** Log to Server silently drops any line over roughly 900 characters (text plus variable values), and logs arrive 20-40 seconds after a
  run ends, so a read right after the run looks like "nothing was logged". A new check flags over-long log text.
- **Fixed: a bot whose only condition was a Boolean check (an `If` on a true/false value) failed to deploy** because the Boolean package was missing from its package list.
  Packages named inside conditions and loop iterators are now included.
- Housekeeping: the old plaintext backups of your settings were removed, and `.env`/capture files in the project folder were locked down or moved out.

## 1.18.0
- **Your API key now lives in your computer's own secret store, not in a file.** macOS Keychain, the Windows user-scoped protected store, or the Linux
  keyring (`secret-tool`). The form tells you where it went; if your machine has none, it says the key is in an owner-only file instead. Already onboarded?
  `python3 scripts/setup.py secure-key` moves your key into the store (it never prints it), and `setup.py check` now shows "API key kept in: ...".
  Set `AA_API_KEY` to supply a key from the environment (CI, or a secrets manager). The assistant is also blocked from reading the key back out of the
  Keychain, the environment or the Windows blob. The Windows and Linux paths are covered by unit tests only; the macOS path was also run against the real Keychain.
- **Fixed: failed runs now say why.** A failed self-test reported only "There was a problem at line 17"; the real cause (for example "Unable to fetch values for
  range") was in a field we dropped. Both are now shown, so a failure no longer needs several rounds of guessing.
- **Excel loops on macOS/Windows**: a tested helper for the "for each row" iterator (`excel_row_iterator`), the confirmed way to name the Excel session, why to
  open the workbook for editing, and a real working bot kept as evidence.
- **Device lookup**: `my_devices(connected_only=False)` also lists your machines whose Bot Agent is stopped, and onboarding uses it to explain a missing
  machine instead of guessing. Devices are identified by id or nickname because two machines can share a hostname.

## 1.17.0
- **Your API key no longer goes through the chat.** Onboarding now opens a private form on your own computer (`scripts/connect.py`) for the Control Room URL,
  username and API key. It signs in to prove they work, saves them with owner-only permissions, and tells the assistant only "connected" -- never the key.
  If you paste a key into chat anyway, a safety check stops the message and tells you to run the form and replace the key.
- **The assistant can no longer read your saved credentials** (config and token cache) through its file and shell tools.
- **Secret scanning:** a new CI workflow scans every push, pull request and the full history weekly; `tools/install-hooks.sh` adds a pre-commit check;
  `python3 scripts/secret_patterns.py scan` runs the same check by hand.
- **Fixed: required settings under a checked checkbox were not validated.** A Message Box with "close after N seconds" ticked but no seconds value passed
  validation and then failed in Control Room (and supplying the seconds was rejected as an unknown field). The checker now follows checked-checkbox children,
  and a new test walks every command in the catalog (89 such checkboxes in a current tenant). Other nested types (window, entry list, form) are still unchecked.
- **The connection form looks like Control Room:** Automation Anywhere logo, the same light-gray page, white card and steel-blue button as the Control Room login page.
- **Fixed in testing:** the credentials guard judged a whole shell line by its first word, so a harmless `ls -l` of the config inside a longer command was blocked.
  It now checks each command in the line separately and still blocks any real read of the config or token cache.
- Removed a duplicate copy of the SDK javadoc (2.7 MB); added repository metadata to the plugin manifest.

## 1.16.2
- **First release published on the GitHub Releases page** (1.16.1 was tagged but its automated checks failed, so it was never published; it contains the same changes as below).
- Fixed the CI/Release checks: a setup test depended on a real config file on the machine, and the Python 3.9 job needs `ubuntu-24.04`.

## 1.16.1
- **Every release now appears on the GitHub Releases page**, with that version's changelog entry as the notes and the zip attached. Pushing a `v<version>` tag
  publishes it (the `Release` workflow); `scripts/publish_release.py` does the same from a maintainer's machine.
- **README: new "How the assets fit together" section** with a diagram of how API Tasks, TaskBots, AI Skills, AI Agents and custom packages relate, where
  UI automation (Recorder or Universal Web Automation, one per bot) sits, and how capability packs map to it. Project layout and maintainer steps updated.

## 1.16.0
- **Universal Web Automation support** (the Playwright-based custom package). New capability `universal-web-automation` (part of TaskBots) with step
  builders in `scripts/uwa_nodes.py`, including the verified Try/Catch shape that closes the browser on every path and Full Self-Driving steps with
  Credential Vault keys. A builder-generated bot ran on a real Mac, success and failure paths. Reference: `skills/build/references/universal-web-automation.md`;
  fixtures from two real bots plus the package schema.
- **Pick the web engine with the user.** Recorder (device browser + extension) and Universal Web Automation (own Playwright browser) cannot be mixed in one bot;
  when the package is in the catalog and the user has not chosen, the builder proposes one.
- **Tool hierarchy for web pages:** Recorder first; Browser > Run JavaScript when Recorder cannot handle the object type; Keystrokes and UIAgent last.
  Verified object-type results (color picker, React fields, iframes) and the leftover-window warning are in the docs.
- `close_browser_node` now defaults to a 30 s timeout (Close waits out its whole timeout when the window is already gone).
- Docs: repository files cannot be renamed through the API (PATCH 501, PUT 404); create a copy and delete the old one.

## 1.15.0
- **Rules for choosing how a Recorder bot enters text**, backed by a five-site test on a real Mac (`docs/ui-text-entry-evidence.md`): check the page type,
  probe client-rendered pages against the app's response, never trust a field read-back, do not decide by framework name, click + Keystrokes as the
  universal fallback.
- New `ui_nodes.classify_page(html)`: server-rendered vs. client-rendered hint from a page's served HTML (matches the evidence on all five sites).

## 1.14.2
- Docs: reading a field back does not prove SETTEXT worked on a React page; check the app's response. Reconfirmed on saucedemo.com that SETTEXT is
  rejected there ("Username is required") and click + Keystrokes works.

## 1.14.1
- Verified a full saucedemo.com checkout (login, add to cart, checkout) on a Mac; fixture `SauceDemoCheckout_macOS.json`. Documented that SETTEXT can
  silently do nothing on React pages and the click + Keystrokes fallback that works.

## 1.14.0
- **UI automation is now part of TaskBots** in the capability registry (`ui-automation`, `parent: taskbot`), because Recorder only exists in
  TaskBots. Manifests may declare an optional `parent`; a child is usable only when its parent is. `capabilities.py list` shows the tree.
  Renamed from `web-ui` (trigger phrases unchanged).
- **Recorder nodes now anchor on the element id.** `recorder_node` turns on the `HTML ID` criterion (read from `@id='x'` / `tag#x`
  selectors, or pass `html_id=` / `html_name=`), matching what a hand-recorded bot does. Before, it blanked and disabled the id.
- New builders: `close_browser_node` (every opened browser must be closed), `wildcard_title` and `window_variable(..., wildcard=True)`.
- New fixture `ShirtShack_Recorder_Training.json` (a hand-recorded 20-step Recorder bot) and tests comparing generated nodes to it.
- Verified on a real Mac: a generated id-anchored SETTEXT + GETPROPERTY bot with a wildcard window and close-on-both-paths ran and read the value back.
- Docs: Recorder rules (anchors, wildcard windows, open/close discipline, fallback approaches).

## 1.13.0
* **Capability packs.** Asset types and specialist roles are now discovered from `capabilities/<id>/capability.json`
  manifests instead of being hard-coded. Includes api-task, taskbot, ai-skill, ai-agent, web-ui, custom-package,
  plus specialist slots for requirements, process and tester, and a custom-connector placeholder. See `capabilities/README.md`.
* **Compatibility checks.** Each capability declares the oldest core it works with (`min_core`); an incompatible one is
  reported as unusable instead of failing mid-build.
* **Integration preference order.** `scripts/capabilities.py integration`: out-of-the-box package, saved choice, existing
  custom connector, REST/Python, then custom package (only when asked or repeatedly needed). Asks the user when several remain.
* **Review gate.** `scripts/review.py` checks manifests, credentials in every tracked file, forbidden file types and the
  changelog; CI runs it on every pull request.
* **Contribution flow.** PR template, CODEOWNERS, issue form for learnings, `learnings.py contribute` to turn verified
  learnings into a PR-ready file, and a tagged-release workflow that builds the zip.

## 1.12.5
* Redacted a credential that had been committed in a UI-agent test fixture; packaging now refuses bot files holding literal credentials.
  If you received an earlier zip, rotate any Narada API key you used.

## 1.12.4
* Onboarding no longer triggers the end-of-session learnings prompt unless it hit real errors; a 403 reading model
  connections is reported as a permission gap; saving the profile merges instead of overwriting.

## 1.12.3
* Create AI agents from scratch; shorter assumed token lifetime (fewer 401s); notes on why a private agent cannot be started through the API.

## 1.12.0 - 1.12.2
* Web and desktop UI automation guide and builders (Recorder SETTEXT first, Keystrokes as fallback, UIAgent for unknown layouts).
* AI skills bind to a real model connection and check the user's permission on it (fixes "corrupt" skills).

## 1.11.0
* Bundled package SDK, samples and a starter template; `new_package.py`; decision rules for when to build a custom package.

## 1.10.0
* Custom package development support and package upload through the API.

## 1.9.x and earlier
* Onboarding, build playbook, learnings log and hooks, zip distribution, API Task / TaskBot / AI skill / AI agent builders.
  See the git history for detail.
