# Branch `feat/single-session-workflow` (2.12.0): notes for the CE maintainer

This branch adds a build workflow for multi-asset solutions, such as a Process with Forms, API Tasks and AI Agents. One session plans and builds; two small subagents review the plan and check the runs. Nothing changes for small single-bot builds. It is local only: not pushed, no PR. It is cut from the `v2.11.0` tag; it replaces the older `feat/build-workflow` branch (2.3.0, based on 2.1.0), whose planner and builder split and fresh-session build were dropped after the tests below.

> Drafted with AI assistance and reviewed by the branch author. Check it before using any of it in customer-facing or official material.

## Why one session

We built the same AR reconciliation SOP three ways in Claude Code, one run each (see `build-workflow.md` for the table and caveats):

- Separate planner and builder sessions with two plan reviews and a checker: about $6.32, 9 assets. The reviews fixed about 33 plan defects, and the build still hit 5 (3 of them tool limits the plan assumed).
- One Sonnet high session with no review: $4.14, 14 assets, no build defects, the richest design; Process outputs left unmapped and business values invented without review.
- One Sonnet medium session with no review: $2.74, the thinnest design and a parallel-publish failure.

The planner and builder together cost about the same as the one high session; the difference was orchestration and review overhead. The plan file did not stop build defects, and a builder in a separate session could only record deviations, not fix the design. So the workflow keeps the plan as a file (for the user's approval and the reviewer) but has the same session build it, and keeps the cheap reviewer and checker. The stated priority was a result as close to deployable as possible; cost only decides if the difference is large.

## What changed

| File | What it is |
|---|---|
| `skills/build/references/build-workflow.md` | The workflow: steps, model roles, the rule that reviewers read the plugin they run under, five pinned decisions, the design questions, build rules learned in tests, and the evidence with caveats |
| `skills/build/references/plan-template.md` | The `PLAN.md` template, with source coverage, End statuses, failure cases and a before-production section |
| `skills/build/SKILL.md` | A short pointer to the workflow for multi-asset solutions |
| `agents/aa-plan-reviewer.md` | Haiku medium: checks a plan against this plugin's scripts, tests, references and learnings and against the source document |
| `agents/aa-run-checker.md` | Haiku medium: a read-only report of Process requests (steps, Form button, End outputs, agent tool calls) |
| `agents/aa-diagnoser.md` | Sonnet medium: root-causes a failure, bisecting with private throwaway assets |
| `scripts/build_state.py` + `tests/test_build_state.py` | `state.json` and the saved model choice per role |
| `README.md`, `CHANGELOG.md`, `.claude-plugin/plugin.json` | Layout lines, the 2.12.0 entry, the version bump |

## Design choices you may want to question

1. **Models are described by role, not by name.** Other coding tools exist and model names go stale. The Claude Code mapping is labelled as tested in Claude Code only, and other hosts get a recommendation the user chooses from.
2. **Build is Sonnet at high effort, medium acceptable.** The medium run was the cheapest and the thinnest; one run each, so this is a guide, not a result.
3. **Reviewers read the plugin they run under.** In the tests the reviewers read an older git clone than the builds used, and gave wrong findings (a feature reported missing that the installed version had). The agent files now take a plugin root and begin their reply with its version.
4. **A failure nobody branches on is a silent false success.** The plan must say which failures stop the run; the reviewer flags the rest.
5. **The subagents are optional.** The `agents/` files are the Claude Code route; other hosts follow the same instructions by hand.

## Not verified

- One end-to-end run of the one-session workflow (plan review, approval, build, run check) passed all 10 acceptance runs with no build defects. It is one run, at Sonnet high; a repeat, and a run at medium, have not been done.
- Claude Code does load `agents/` from the plugin root with no `plugin.json` entry (`aa-code-ce:aa-plan-reviewer` and the other two), shown with `claude -p --plugin-dir`. Not shown: the model each subagent actually runs on, and a full build using the named agent types. The end-to-end run used general-purpose agents told to read the agent files, because the plugin was not installed with `agents/`.
- The build rules in the workflow reference come from one tenant. Two of them (the parallel-publish failure and the FAIL End outputs) have unproven causes.
- Nothing has been tried in a host other than Claude Code.

## Suggested review order

1. `skills/build/references/build-workflow.md`
2. `plan-template.md`
3. The three `agents/` files
4. `scripts/build_state.py`
5. The `SKILL.md` pointer
