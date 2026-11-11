# Branch `feat/single-session-workflow` (2.12.0): notes for the CE maintainer

This branch adds a build workflow for multi-asset solutions, such as a Process with Forms, API Tasks and AI Agents. One session plans and builds; two small subagents review the plan and check the runs. Nothing changes for small single-bot builds. It is cut from the `v2.11.0` tag; it replaces the older `feat/build-workflow` branch (2.3.0, based on 2.1.0), whose planner and builder split and fresh-session build were dropped after the tests below.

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
| `agents/aa-plan-reviewer.md` | Sonnet high: checks a plan against this plugin's scripts, tests, references and learnings and against the source document |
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

## Why these models

These are recommendations from small tests and public benchmarks, not guarantees. The reasons, so a maintainer can challenge them:

- **Build: Sonnet at high effort.** In the three-way test, one Sonnet high session gave the richest design and no build defects ($4.14); Sonnet medium cost less ($2.74) but gave the thinnest design and hit a publish failure. Opus at medium cost about four to five times as much per plan as Sonnet and was not clearly better. Artificial Analysis's Terminal-Bench 4.0 (hard shell tasks, 66 tasks, pass@1) points the same way: Sonnet 5.5 scored about 44% at high and about 30% at medium, for about $2.2 against $1.6 per task, so high buys a large gain for a small cost. FrontierCode 2.0 (132 private tasks that change real open-source repositories, scored on whether a maintainer would merge the change) agrees on the effort effect: Sonnet 5.5 scored about 26% at high and about 11% at medium, the lowest of the seven Claude entries. Opus 5.5 at medium scored about 52% at about $4.1 per task, which is why Opus is the escalation role, not the default. On AA-Briefcase (long business deliverables, a rough proxy for design work) Sonnet scored about 1634 Elo at high and about 1742 at xhigh for about twice the cost per task (about $7 against $3.3), so consider xhigh when planning a very large solution.
- **Review: Sonnet at high effort.** The plan reviewer judges: it matches each "confirmed" claim to evidence, compares the plan to the source document and checks the pinned decisions. If it misses a contradiction it reports "No findings" and the build goes ahead on a bad plan, so a miss is silent. The closest benchmark to this job is Artificial Analysis's AA-Briefcase (91 long business tasks; its rubric checks include whether a deliverable resolves planted cross-source conflicts and cites its sources correctly). On it Sonnet 5.5 at high scored a rubric pass rate of about 60% against about 51% at medium, and about 1873 against about 1643 on analytical quality Elo; Haiku scored about 47% at high and about 45% at medium. Sonnet at high also sat on the score-per-cost frontier (about 1634 Elo at about $3.3 per task, while Opus at medium cost about a third more for a lower score). The extra cost of high over medium was about $1.9 per task on that chart, small against a $3 to $6 build. FrontierCode 2.0 and Terminal-Bench 4.0 show Sonnet medium as its weakest setting too (about 11% and 30%). We have not tested Haiku or Sonnet medium against Sonnet high on plan review itself, so step 7 has the session record each reviewer miss; revisit the choice when those records, or a review test on a plan with planted defects, exist. AA-Briefcase measures business deliverables, not plan review, and its judges are other models.
- **Light: Haiku at medium effort.** The run checker fetches and reports, under rules that forbid inventing values, and the user can compare its report with the Control Room. In the side-work test Haiku matched Sonnet's accuracy on the scored questions at $0.27 to $0.30 a run against $0.68, and an independent Haiku checker agreed with each of the three build reports. Haiku cost about the same at medium, high and xhigh in that test, so high is a free upgrade if a checker is ever found to miss detail. Haiku at high scored about 6 to 7 points above medium on both benchmarks (Terminal-Bench 4.0 about 22% against 15%, FrontierCode 2.0 about 23% against 16%).
- **Diagnosis: Sonnet at medium effort.** It reads logs and bisects with throwaway assets, work close to the Build role; it is set to medium because its runs are short and targeted. Raise it to high for a failure it cannot explain; medium is Sonnet's weakest setting on both benchmarks, so a diagnosis that stalls is the first thing to retry at high.

Benchmark numbers were read by eye from Artificial Analysis charts (scores, and costs on a log scale, are approximate), the page is undated, and Terminal-Bench and FrontierCode measure shell and code-change work, not Automation Anywhere work or plan review. Check them against the source before relying on them.
