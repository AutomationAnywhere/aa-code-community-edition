# Plugin to-do: coverage gaps and open proofs

Kept current as work lands. Move a finished item to "Done" with the commit and what proved it. "Proven" means run for real on a Control Room;
anything else is written but unverified. Started 2026-11-01 from a review of what an enterprise user would hit first.

## Asset types we cannot create yet (in priority order)
- [~] **Processes and forms**: built natively (`scripts/forms.py`, `scripts/process_builder.py`, no aacodemcp), validated with the editor's own rules and run end to end (three business processes, every branch, forms midway). Still missing:
      Approval and Document steps, nested Processes, Dropdown/Date form options and form rules (the hybrid ports `add_richtext_relay`), layout beyond a plain grid or swim lanes (lanes are built, `swimlanes.py`; look at a Split with lanes in the editor), and a skill-level
      workflow (`capabilities/process` still has no guided flow or examples). Checked-in (public) runs need a team and device pool; only private runs are proven.
- [x] **Goto and an AI agent inside a Process**: built (`goto`, `agent_step`), editor-clean and run on the tenant, all three paths (supplier onboarding). Open: an agent assigned to a role, a checked-in (public) run of a process with an agent.
- [ ] **Work queues (Workload Management)**: queues, producer/consumer bots, work items, retries. Nothing built or documented.
- [~] **Document processing**: Document Automation learning instances are built natively (`scripts/doc_automation.py`; `check`/`create` from a name and a spec with no file, `update` in place, `extractor-bot`, `import`/`build-li` for files, `status`, `list-li`, `delete-li`, `process`, `compare`) and smoke-tested live (2.10.0). An extraction run end to end is proven on a Windows PC, and the extractor TaskBot returned the sample invoice's values correctly (2.10.0). Still missing: the `process` and `compare` commands on real documents with truth data, and IQ Bot (the older product).
- [ ] **Event triggers** (file, email, queue item). Time-based scheduling is done.
- [ ] **Promotion between environments**: export/import of existing assets, Git integration, dev to test to prod. Only importable zips of our own builds exist.
- [ ] **Governance and setup**: folder and role permissions, device pools, Credential Vault checks (existence and who may use it; creating secrets stays out by design), code-analysis policies.
- [ ] **Operations after deploy**: "how did last night's runs go?", failed scheduled runs, alerts. The activity list is already used in tests, so this is close.

## Gaps in what we already build
- [ ] **A Catch cannot report the real error text.** No shape is confirmed for "assign the exception message to a variable", so the worker skeleton's `sErrorMessage` is a fixed sentence naming the phase. Capture the shape from a bot saved by the editor, then add it to `try_catch`.
- [ ] **If and Loop from the catalog.** The catalog now holds every If condition (61) and Loop iterator (32) with their fields, but the helpers still build only a few by hand (`string_eq`, `if_number_gt`, `if_bool_eq`, a list iterator). Build a generic, catalog-checked `if_` and `loop` on that data.
- [ ] **The `$$` rule outside bots.** `ui_nodes.py` (Recorder text) and `process_builder.py` (Process conditions and inputs) still decide "any `$` is an expression" on their own. Run a literal dollar through each, then move them onto `bot_builder.text_value` or record why they differ.
- [ ] **A master TaskBot has no helper.** The choice is allowed and documented (`solution_shape` in the profile), but nothing builds the master bot that calls the others; `build_solution(in_process=False)` only builds the workers.
- [ ] **Triggers are in the catalog (25) and nothing builds one.** `catalog.py triggers` lists them; see "Event triggers" above.
- [ ] Agents calling TaskBots: needs the agent-process device pool / run-as admin setting; untested fix.
- [ ] Try `publish_private_process` on a private AI agent (it may remove the check-in-before-run rule and the orphan wrappers).
- [ ] An AI skill cannot be an agent tool directly (needs an API Task wrapper): confirm whether a first-class path exists.
- [ ] Custom connectors: more than one action per path; check that response fields are mapped.
- [ ] Scheduling not yet proven for: bot inputs, device pools / multi-user machines, processes and agents, a developer-licence account such as the user's own.
- [ ] Orphan Co-Pilot wrappers cannot be deleted by API (405); each agent check-in creates a new one.

## Evidence gaps
- [ ] **No eval of the 2.12.0 build skill.** The skill went from 930 lines to about 220 and has not been run in a real build conversation. Add one eval case per capability (Process and AI Agent included) to `evals/models`, recording success, turns and tokens, and compare with 2.11.0. This is the next piece of work.
- [ ] **2.12.0 paths not run live:** a TaskBot through `build_solution` on a device; the `$$` rule beyond String: Assign and Json: Get node value; `tests/smoke/hybrid_smoke.py` as a whole after its dollar check changed; the editor's own verdict (`editor_check.py`) on the escaped-dollar and Finally shapes, beyond the maintainer opening one bot.
- [ ] **Security scan not re-run.** The 2.12.0 fixes answer the 22 findings of the scan of 2.11.0; ask engineering to scan again. The XML parser line carries a suppression comment and may still be reported (the alternative is the `defusedxml` dependency).
- [ ] **Windows is not in CI.** Seven offline tests fail on Windows for platform reasons (POSIX file modes, `HOME`, cp1252 reads) and 23 `read_text()` calls in `scripts/` pass no encoding. Fix them and add a Windows job. The hooks start Python twice per tool call on Windows when `python3` is the Microsoft Store stub.
- [~] **Windows depth**: `FileRoundTrip_Windows` (download, read, parse, write, read back) ran live to COMPLETED on a Windows PC (2.8.1); still one machine, no Excel or desktop application, no scheduled run, no clean machine. **Document Automation on Windows is proven for the run** (2.8.1: create, publish, extract, Download CSV bot COMPLETED on the PC) **when the plugin is connected as a user whose default device is that PC**; a Mac-default requester fails at the download bots. Still open: the folder-loop request, Test Mode, and the device-pool setup (the direct extractor bot in 2.10.0 avoids needing it for getting the data back). Old note: one probe bot on one machine. Needs a real build on Excel, a desktop application and a scheduled run, on a clean machine.
- [ ] Other tenants: on-prem versus cloud, SSO-only users, other package versions, proxies. Everything so far ran on one sandbox tenant.
- [ ] Chris's findings (2.5.0) not covered by the live run: runner-timing guidance (one runner, Process waiting on extraction), the agent variable-name retest, the `returnRequired` validator check (needs a catalog refresh first), `step_outputs` for TaskBot runs, and the `find_file_by_path` private-workspace fallback (only exercised indirectly).
- [ ] `Process.CreateRequestV2` (folder loop over documents): the node shape is not yet in `confirmed-node-shapes.md`; the target process needs "Request creation: by bot" and a device pool or default device.
- [ ] The enterprise example prompts in `capabilities/*/capability.json` are written, not run end to end. Run each, or rewrite to what was run.
- [ ] Learning/sharing for a published plugin: name the destination for shared learnings, keep sharing opt-in, hide the maintainer merge from ordinary users.

## Project housekeeping
- [ ] Automatic sharing (not built, by design): needs Automation Anywhere privacy and legal sign-off (consent basis under GDPR for a free community tool), an intake that is not GitHub issues (a private store with retention and deletion by install id), structured-only fields by default, a second scan on the server, and a company-wide lock. The repository must not go public while `submit` opens issues. The scrub is a pattern denylist and cannot be perfect.
- [ ] Version collisions: CI requires a version bump and changelog heading on every PR, so concurrent PRs collide. Proposed (not built): a `## Unreleased` heading that a maintainer numbers at release time.
- [ ] Releases: tags (`v*`) publish a GitHub release from the changelog, but only that version's section. For a release that skips versions, edit the release notes afterwards to cover every version since the last release. Consider a release-notes step that rolls up the skipped sections.
- [ ] The release workflow runs on a tag only, so `actions/checkout` v7.0.1 and `actions/setup-python` v7.1.0 (2.5.1) have not run there yet; the next release is their first run.
- [ ] Root-level docs could move under `docs/` to tidy the repository root. Python dependency files at the root are deliberate (Dependabot is off for them on purpose).
- [ ] Tighten the loose `spec` and `pdd` triggers on the `requirements` capability (they can steal prompts from other capabilities).

## Done
- [x] Build spine (2.12.0): `scripts/build_flow.py` (`build_solution`, `build_automation`, `wrap_in_process`), `scripts/preflight.py` (one registry of checks; errors run on every save) and `scripts/catalog.py` (packages, search, actions, show). Run live: a worker and its Process in one call, success (`SUCCESS`) and failure (`ERROR`), and a rule-breaking build refused before anything was created. 220 new tests.
- [x] Process by default, in code (2.12.0): every solution is a Process around its workers unless the user cannot build Processes or prefers a master TaskBot. Process access is recorded from real builds, so `entitlements.py show` is no longer "unknown" after the first one.
- [x] Catalog keeps what explains a package (2.12.0): descriptions, field labels, defaults, conditions, iterators, triggers, package variables; an older catalog refreshes itself. On 1,466 real actions `show` loses no field and every generated step validates.
- [x] Dollar rule (2.12.0): a literal `$` is saved as `$$`; run live, including the two-dollar text that used to fail the deploy.
- [x] Try / Catch / Finally (2.12.0): `try_catch(work, on_failure, cleanup)`; run live on both paths and confirmed in the editor by the maintainer. The worker skeleton has error handling and cleanup from the start.
- [x] Build skill as a router (2.12.0): 930 lines to about 220; ROLE.md for api-task, taskbot, ai-skill and ai-agent; the stale browser-capture text removed; a test holds the size and the links.
- [x] Security scan of 2.11.0 (2.12.0): SHA-256 ids, icons with a DOCTYPE or ENTITY refused before parsing, exact dependency pins, the error-message findings reviewed.
- [x] Sharing learnings, ask mode (2.8.0): a reminder every 14 days (3+ unsent) asks the user whether to look; GitHub setup is checked and explained; `share --off` stops it. Never sends by itself. Not yet exercised with a real GitHub account that lacks repository access.
- [x] Shared learnings filed per capability (2.7.0): `learning_areas` in each manifest, `learnings.py routes`, `submit`/`export` show the destination of each learning, `merge`/`pull`/`contribute` route by area. Not yet run end to end against GitHub (`submit --yes` then `pull`).
- [x] Document Automation moved from its own skill into the build skill as a capability (2.6.0): `capabilities/document-automation/ROLE.md` plus `references/`; routing unchanged on 11 sample requests, offline suite 967 passed, both live smoke tests green (27/27 and 13/13).
- [x] Document Automation, 2.3.0 to 2.5.2: consolidated from two branches; `tests/smoke/da_smoke.py` 27/27 live (create/import, Test Mode only after create, label-clash refusal, cleanup).
- [x] Chris's hybrid learnings (2.5.0): `tests/smoke/hybrid_smoke.py` 13/13 live, each fix with a control that fails without it (`$System:` variables, `Literal`, If at the end of a Split branch, FILE input flag, TextFile Read trim options).
- [x] Contributor guide (`CONTRIBUTING.md`, 2.4.1) and the requirements-intake gate (2.4.0).
- [x] Run a private process through the API, no check-in: `POST /aari/v2/processes/publish` (recorded from the editor) then `requests/create`; TaskBot steps ran on the default device. Fixtures saved. `AAClient.publish_private_process`.
- [x] Bot description and rename: `PUT /v2/repository/files/{id}` with name, description AND parentId, recorded from the editor and replayed (private and checked-in). `AAClient.update_file_info`.
- [x] Scheduling as a listed capability with licence-and-device eligibility and example-driven "what can you do?" (be6a9c2; eligibility checked live, 7 of 10 licensed accounts eligible).
- [x] Scheduling create/list/pause/delete, odd patterns expanded to several schedules (4e11051; a one-time schedule fired on its minute on a Windows runner).
- [x] Deploy to another machine, found by API alone (fe30dcd).
- [x] One folder per project layout and re-homing (293766a).
- [x] Document Automation without `.dw` files (2.10.0): create/check from a spec, `update` in place, direct-extraction TaskBot; live smoke 31/31, bot checked in the editor and run on the Windows PC. Still to verify: `update` on a trained instance (clusters/corrections), `modelConnectionId`, domains other than Invoices, the extractor bot on macOS (Document-Extraction is Windows only), tightening the loose `pdf`/`invoice` manifest triggers.
