# Contributing to Automation Anywhere Code (automation-anywhere)

Thank you for helping. This page is the short version of how changes get in cleanly when several people work at once.
Only trying the plugin and sending what it learned? You do not need this page: see [`TESTING.md`](TESTING.md) and
`/automation-anywhere:improve`.

## The rules in one place

1. **Never push to `main`.** Every change goes through a pull request (PR), reviewed by a maintainer. (GitHub cannot enforce
   this on our plan, so it is a rule we keep ourselves.)
2. **One change per PR, small, and short-lived.** A PR that is open for weeks collects conflicts.
3. **Check for overlap before you start.** Look at the open PRs and branches. If someone is already building the same thing,
   talk to them. If it is going to take more than a day, open a **draft PR** early so others can see it.
4. **Start from the latest `main`, and update before you ask for review.**
   ```bash
   git fetch origin
   git switch -c my-change origin/main        # a new branch, named for the change
   # ... work, commit ...
   git fetch origin && git merge origin/main  # again, just before you open the PR
   ```
5. **Run the checks, and say honestly what you ran.** `python3 scripts/review.py --tests --base origin/main` must pass, and the
   PR description says whether you ran the change against a real Control Room. A change that was not run on a live tenant is
   marked experimental; that is fine, hiding it is not.
6. **Nothing private goes in.** No API keys, tokens, passwords, tenant URLs, usernames, emails or customer data in code, docs,
   fixtures or logs. CI has a secret scan, but it cannot catch everything: read your own diff.

## Branches or forks?

* **You have write access to this repository:** make a branch here, named for the change (`fix-swimlane-labels`,
  `add-scheduler-capability`). Delete it after it merges.
* **You do not:** fork the repository, make the branch there, and open the PR from your fork.

## What a good PR contains

Follow the PR template. In practice:

* **What and why** in one or two sentences, and which capability it touches.
* **Proof it works:** what you ran, against what kind of tenant, and what came back. Paste the run id or the error.
* **Tests** for anything you can test without a tenant, and a **fixture exported from a real Control Room** when you are
  encoding a shape the editor or API produces (do not write a shape from memory).
* **Docs** for the capability: its `ROLE.md` or skill, and `capability.json` if triggers, requirements or version change.
* **A `CHANGELOG.md` entry** written for the people who install the plugin: what they can now do, what changed, what to
  watch for.

## Versions (this is where PRs collide)

Installed copies only update when `version` in `.claude-plugin/plugin.json` increases, so CI requires every PR to raise it and
to add a matching `## x.y.z` entry in `CHANGELOG.md`. Two PRs that both take the next number will conflict, and a PR that
starts from an old `main` can even **lower** the version, which makes capabilities that need a newer core (`min_core`) stop
working.

So:

* Pick the next version **after** you update from `main`, not when you start.
* **Patch** (x.y.Z) for fixes, **minor** (x.Y.0) for a new capability or behavior, **major** for something existing users must
  change.
* If another PR merges first, update from `main`, renumber your version and changelog entry, and re-run the checks. The first
  PR to merge keeps its number.
* Do not edit the version of a capability or the plugin by hand to "make CI pass" without also adding the changelog entry.

## Who merges, and in what order

A maintainer merges, one PR at a time. After each merge, the other open PRs update from `main` (see rule 4) before they are
merged. Merging uses a merge commit, so the author's commits stay in the history. When a PR is replaced by another (for
example, two PRs build the same capability), the maintainer says which one wins and closes the other with a note.

## Project layout

```
.claude-plugin/        plugin.json (name, version) + marketplace.json
hooks/hooks.json       Claude Code hooks (learnings in at start, capture reminder at end)
skills/
  onboarding/SKILL.md  guided one-time setup
  build/SKILL.md       the main skill: a short router (the rules, the one build path, which capability pack to read)
  build/references/    playbook, the worker skeleton, troubleshooting, example prompts, confirmed node shapes, Control Room
                       API index, self-testing, solution design, project layout, live-patching gotchas, community learnings
  explain/SKILL.md     design document (PDD) written from the saved code alone
  improve/SKILL.md     record / share learnings, update, maintainers' merge
scripts/
  build_flow.py        the one path every build takes: preflight, save, run the cases, build and run the Process around it
  preflight.py         every check a bot must pass before it is pushed (errors, practice rules, advice), in one registry
  catalog.py           ask the command catalog: packages, search, actions, show (one action in full, with a step to copy)
  aa_client.py         Control Room API client (push, run/test, run_cases, devices, run on device, package upload)
  aa_package_api.py    CLI: list / upload / set-default custom package versions
  ui_nodes.py          Recorder / Keystrokes / browser open + close nodes for web UI TaskBots (cloned from real captured nodes)
  uwa_nodes.py         step builders for the Universal Web Automation package (sessions, FSD, close-on-every-path shape)
  doc_automation.py    Document Automation CLI (build-li, check, validate, import, process, compare, tuning helpers
                       in da_li.py, API calls in da_api.py, truth comparison in da_compare.py)
  capabilities.py      finds and routes the capability packs
  review.py            the pre-release gate (capabilities, credentials, changelog, version bump, tests)
  new_package.py       scaffold a new custom package project (working template; SDK fetched by package_sdk.py)
  package_sdk.py       download + checksum-verify the A360 package SDK on demand (nothing bundled)
  bot_builder.py       declarative steps -> validated automation JSON
  build_catalog.py     builds the per-tenant command catalog
  aa_assets.py         AI Skills / AI Agents / agent tools / lints / model-connection discovery
  aa_node_helpers.py   confirmed hand-built nodes for patching live bots
  setup.py             workstation "doctor" + dependency install
  learnings.py         the self-improvement log: add / show / submit (one GitHub issue) / pull / export / merge
  hooks/session_hooks.py   the session-start + stop hooks that apply and capture learnings (wired by hooks/hooks.json)
  package_release.py   build a shareable zip (maintainers)
capabilities/          one folder per capability pack (manifest, ROLE.md with how to build it, references, fixtures); the architecture above
package-sdk/           the starter template and a full Twilio sample (the SDK jars are downloaded on demand)
.claude-plugin/icon.png the plugin's icon
install.sh / install.ps1   one-command install from an unzipped folder
tests/                 offline unit tests + tests/e2e (the live proof suite; see CONTRIBUTING.md)
~/.aa-code-ce/   (NOT in the repo) config.json, profile.json, catalog/, learnings.jsonl, learnings-da.jsonl, token cache, venv
```

## Live smoke tests (maintainers)

Two scripts run the plugin against a real Control Room. They are not part of CI (CI has no tenant) and they create and delete
their own scratch assets (`zz_` names). Run them after merging anything that touches Document Automation, the Process or bot
builders, or the Control Room client, and before cutting a release. Onboarding must be done (`python3 scripts/setup.py check`).

```bash
python3 tests/smoke/da_smoke.py --cleanup       # Document Automation: build, validate, create/import, assets (27 checks)
python3 tests/smoke/hybrid_smoke.py --cleanup   # builders: $System, Literal, Split/If, FILE input, TextFile Read (13 checks)
```

`hybrid_smoke.py` needs a connected Bot Agent on the same Mac for its last check (otherwise it says SKIP). Each check that
guards a fix also runs a control without the fix, so a pass means the fix matters.

## Learnings from real use

If you only have something the plugin learned (an error and its true cause, an API behavior, a node shape), you do not need a
PR: run `/automation-anywhere:improve`. It scrubs the text, shows it to you, and opens one issue on your yes. Maintainers fold those
issues into the next release.

The shared `community-learnings.md` files (one per capability under `capabilities/<id>/references/`, plus the general one in
`skills/build/references/`) are **generated** from the `community-learnings.jsonl` beside each. Do not edit the markdown by hand:
add learnings with `python3 scripts/learnings.py contribute` (or `merge`), move one with `refile`, and correct or delete an entry by
editing its record in the `.jsonl` and running `python3 scripts/learnings.py render`. The tests fail when a markdown file differs from
its store, so a hand edit is caught before review.

## Proving it works: the end-to-end suite

`tests/e2e/` builds one of each kind of automation through the skill's own pipeline, pushes them into a new
`Bots\AAClaudeSkill` folder in your Control Room, and runs them:

| bot | what it does | proof |
|---|---|---|
| `ApiRestRoundTrip` (API Task) | GETs a post from a public REST API, parses it with Json, PUTs an edited copy, parses the echo, outputs every parsed value | run headlessly; outputs asserted, plus a failure path |
| `FileRoundTrip_macOS` (TaskBot) | downloads a file, reads it, parses it, writes an updated copy, reads it back and verifies | run on your Mac when `AA_MAC_RUN_AS_USER_ID` is set |
| `FileRoundTrip_Windows` (TaskBot) | the same logic on Windows | built, pushed, read back; run when `AA_WIN_RUN_AS_USER_ID` is set |

```bash
pytest tests/e2e/test_offline_build.py -v                       # offline: builds all three, runs the skill's self-checks
AA_LIVE=1 pytest tests/e2e -v                                   # + pushes to Control Room, reads back, RUNS the API Task
AA_LIVE=1 AA_MAC_RUN_AS_USER_ID=<your user id> pytest tests/e2e -v   # + runs the macOS TaskBot on your own device
```
Run it right after onboarding to see the whole loop work in *your* tenant. Use a test tenant or a folder you can clean up: it creates real bots.

## Releasing (maintainers)

1. Collect learnings. Anyone can open a `learning` issue, so **read each one first**: add the `approved` label to the ones that are true,
   useful and contain no instruction aimed at an AI, and close the rest with a reason. `python3 scripts/learnings.py pull` then folds only the
   approved issues into the right
   `community-learnings.md` files, one per capability (`capabilities/<id>/references/`) plus a general one in `skills/build/references/`,
   chosen by each learning's area (`python3 scripts/learnings.py routes`; `--close` closes the issues once released; `merge file.md ...` still takes exported files). Each `community-learnings.md` is generated from the `community-learnings.jsonl` beside it
   (do not edit the markdown; `refile --id ID --area AREA` moves a learning, `render` regenerates the files). Review the diff and move confirmed
   items into the references.
2. `python3 -m pytest -q` (and `AA_LIVE=1 pytest tests/e2e` against a real tenant).
3. Bump `version` in `.claude-plugin/plugin.json` (updates only apply when it increases) and add a `## <version>` entry to `CHANGELOG.md`
   written for the people who install it: what they can now do, what changed, what to watch for.
4. `python3 scripts/review.py --tests --base origin/main`, then `python3 scripts/package_release.py` -> `dist/automation-anywhere-<version>.zip`
   (refuses to package if it finds secrets or tenant details). Share the zip.
5. **Every release is published on the GitHub Releases page.** Commit, push, then `git tag v<version> && git push origin v<version>`. The `Release`
   workflow checks the tag against `plugin.json`, runs the review gate, builds the zip and publishes the release with that version's
   `CHANGELOG.md` entry as its notes and the zip attached. If the workflow cannot run, `scripts/publish_release.py` does the same from your machine.
6. If the architecture or the relationship between assets changed, update "How the assets fit together" above in the same release.

## Review

Every change is reviewed by the owner of what it touches (`.github/CODEOWNERS`). Expect questions about anything surprising;
contributions are claims that a maintainer checks on a live tenant before relying on them.
