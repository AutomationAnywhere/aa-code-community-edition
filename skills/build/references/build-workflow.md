# Build workflow for multi-asset solutions

Use this for a solution made of several assets (a Process with Forms, API Tasks and AI Agents, for example). A single small bot does not need it. One session plans and builds, so the design stays in one head. Small cheap subagents do the mechanical checking that a second pair of eyes is good at: they review the plan before the build and verify the runs after it. The plan is a file the user approves, so it is also the contract.

The goal is a solution that is as close to deployable as possible, with the least rework afterwards. Cost matters less than that unless the difference is very large.

## The flow

1. **Choose models per role** (next section). Once per machine in hosts other than Claude Code.
2. **Ask the user** one round of design questions (below), recommended option first.
3. **Plan to `PLAN.md`.** Fill in `plan-template.md`. Pin the structural decisions below before anything else; do not leave them to the build. Record the plugin version you planned against (`.claude-plugin/plugin.json`).
4. **Plan review.** Run the `aa-plan-reviewer` subagent (Review role) on `PLAN.md`, giving it the plugin root, the source document (an SOP, a spec) and the path. Check every finding against the cited file yourself before acting: fix what is real, leave what is wrong and say why. Run it again only if your fixes were large.
5. **User review.** Show the user the plan, the pinned decisions, the review result and the model choice. Build only after they approve.
6. **Build in the same session.** Initialise `state.json` with `scripts/build_state.py` and update it after every phase. Build dependencies first, test each asset before the one that calls it, then build and publish the Process, then run the acceptance runs. Follow "Build rules learned in tests" below.
7. **Verify.** Run `aa-run-checker` (Light role) on each acceptance run's request ref, and compare its report with the plan's acceptance runs and with what you saw. If a build or acceptance defect traces to something in `PLAN.md` that the plan reviewer passed, record it twice: `python3 scripts/learnings.py add --area testing` with the reviewer's model and effort, the defect and the plan line it passed, and `python3 scripts/build_state.py issue add "<defect; reviewer missed it>"`. A reviewer miss is otherwise silent, and these entries are how the Review role's model choice gets tested over real builds. On a failure nobody can explain, use `aa-diagnoser` (Diagnosis role).
8. **Report.** Give the report the plan specifies, say plainly what was not established, and remind the user that AI-generated plans and reports need review before customer-facing use.

A separate fresh session for the build is optional. Use one when the conversation has grown very large or the user wants to watch a long build on its own: start it from `PLAN.md` and `state.json` only.

## Model roles

Think in roles, not model names. Each role is described by what it needs.

| Role | Used for | What it needs |
|---|---|---|
| **Build** | questions, planning, building, testing | strong tool use and long multi-step work. Recommended at high reasoning effort; medium works but produced a thinner design in the tests |
| **Review** | reviewing `PLAN.md` against the evidence and the source document | careful judgment; a miss is silent. The same tier as Build |
| **Light** | fetching run results, reporting | a small, cheap, fast model |
| **Diagnosis** | root-causing failures, finding how to trace something | the same tier as the Build role |
| **Escalation (rare)** | an unusually ambiguous design the Build role cannot settle | a top-tier model, used only for that |

### Claude Code mapping (tested in Claude Code only)

| Role | Model | Effort |
|---|---|---|
| Build | Sonnet | high recommended, medium acceptable |
| Review | Sonnet | high |
| Light | Haiku | medium |
| Diagnosis | Sonnet | medium |
| Escalation | Opus | as needed |

The three subagents in `agents/` carry the Review, Light and Diagnosis settings in their frontmatter (`model` and `effort`), so in Claude Code those roles take effect without any setup. The Build role is whichever model runs the session. If it is not Sonnet at high or medium effort, tell the user the tested mapping and let them decide.

### Why these models

These are recommendations from small tests and public benchmarks, not guarantees. The reasons, so a maintainer can challenge them:

- **Build: Sonnet at high effort.** In the three-way test, one Sonnet high session gave the richest design and no build defects ($4.14); Sonnet medium cost less ($2.74) but gave the thinnest design and hit a publish failure. Opus at medium cost about four to five times as much per plan as Sonnet and was not clearly better. Artificial Analysis's Terminal-Bench 4.0 (hard shell tasks, 66 tasks, pass@1) points the same way: Sonnet 5.5 scored about 44% at high and about 30% at medium, for about $2.2 against $1.6 per task, so high buys a large gain for a small cost. FrontierCode 2.0 (132 private tasks that change real open-source repositories, scored on whether a maintainer would merge the change) agrees on the effort effect: Sonnet 5.5 scored about 26% at high and about 11% at medium, the lowest of the seven Claude entries. Opus 5.5 at medium scored about 52% at about $4.1 per task, which is why Opus is the escalation role, not the default. On AA-Briefcase (long business deliverables, a rough proxy for design work) Sonnet scored about 1634 Elo at high and about 1742 at xhigh for about twice the cost per task (about $7 against $3.3), so consider xhigh when planning a very large solution.
- **Review: Sonnet at high effort.** The plan reviewer judges: it matches each "confirmed" claim to evidence, compares the plan to the source document and checks the pinned decisions. If it misses a contradiction it reports "No findings" and the build goes ahead on a bad plan, so a miss is silent. The closest benchmark to this job is Artificial Analysis's AA-Briefcase (91 long business tasks; its rubric checks include whether a deliverable resolves planted cross-source conflicts and cites its sources correctly). On it Sonnet 5.5 at high scored a rubric pass rate of about 60% against about 51% at medium, and about 1873 against about 1643 on analytical quality Elo; Haiku scored about 47% at high and about 45% at medium. Sonnet at high also sat on the score-per-cost frontier (about 1634 Elo at about $3.3 per task, while Opus at medium cost about a third more for a lower score). The extra cost of high over medium was about $1.9 per task on that chart, small against a $3 to $6 build. FrontierCode 2.0 and Terminal-Bench 4.0 show Sonnet medium as its weakest setting too (about 11% and 30%). We have not tested Haiku or Sonnet medium against Sonnet high on plan review itself, so step 7 has the session record each reviewer miss; revisit the choice when those records, or a review test on a plan with planted defects, exist. AA-Briefcase measures business deliverables, not plan review, and its judges are other models.
- **Light: Haiku at medium effort.** The run checker fetches and reports, under rules that forbid inventing values, and the user can compare its report with the Control Room. In the side-work test Haiku matched Sonnet's accuracy on the scored questions at $0.27 to $0.30 a run against $0.68, and an independent Haiku checker agreed with each of the three build reports. Haiku cost about the same at medium, high and xhigh in that test, so high is a free upgrade if a checker is ever found to miss detail. Haiku at high scored about 6 to 7 points above medium on both benchmarks (Terminal-Bench 4.0 about 22% against 15%, FrontierCode 2.0 about 23% against 16%).
- **Diagnosis: Sonnet at medium effort.** It reads logs and bisects with throwaway assets, work close to the Build role; it is set to medium because its runs are short and targeted. Raise it to high for a failure it cannot explain; medium is Sonnet's weakest setting on both benchmarks, so a diagnosis that stalls is the first thing to retry at high.

Benchmark numbers were read by eye from Artificial Analysis charts (scores, and costs on a log scale, are approximate), the page is undated, and Terminal-Bench and FrontierCode measure shell and code-change work, not Automation Anywhere work or plan review. Check them against the source before relying on them.

### Any other host

The mapping above was measured in Claude Code. Do not assume it holds elsewhere. In any other host (another coding agent, an IDE assistant), do this once:

1. Check `python3 scripts/build_state.py roles get`. If a choice is saved, use it and skip the rest (mention it in one line so the user can change it).
2. Say that the tested mapping is for Claude Code.
3. Recommend, for each role, the closest equivalent among the models **this host actually offers**, using the role descriptions in the table. Say plainly that it is a recommendation based on the descriptions, not a tested result. Do not rely on a list from this plugin: it names no other vendor's models on purpose.
4. Let the user choose the model and the effort or reasoning setting for each role. Accept "use the same for all roles".
5. Save the choice: `python3 scripts/build_state.py roles set --role build --model "<model>" --effort "<effort>"`, and the same for `review`, `light`, `diagnosis` and (optionally) `escalation`. It is stored under `model_roles` in `~/.aa-code-ce/profile.json`, so it is not asked again. The user can change it at any time: set the role again, or `roles clear`.

The subagent files in `agents/` are the Claude Code path only. In another host, do the same jobs by following each file's instructions yourself (or in whatever sub-task feature the host has) on the model chosen for that role. Everything in this reference works without the agent files.

## Subagent or session

- **Subagent** for a short job whose result the caller needs right now: plan review, run check, a diagnosis. It returns a report; its working output stays out of the main context.
- **Session** for a long build the user may want to watch or steer on its own. It can be stopped, redirected and reviewed separately, and it starts with a clean context.

## Reviewers read the plugin they run under

A reviewer or checker that reads a different copy of the plugin than the build uses gives wrong answers: it calls a feature that exists "not found", or approves one that was removed. Always give the subagent the plugin root, which is the folder holding `agents/` and `.claude-plugin/plugin.json`, and have it begin its reply with that plugin's version. If the version differs from the one in the plan, say so before using the review. Before you act on a finding that says something does not exist, look for it yourself in the plugin root, the plugin's tests and `CHANGELOG.md`.

## Context rules

- Scripts print a one-line summary and write the full JSON to a file. Read the file only for the part you need. Never paste a full request or catalog into the conversation.
- Keep `state.json` current after each phase: asset ids, `processInfoId`, renamed variables, open issues, and the phase. A fresh session or a compacted one rebuilds its picture from it and `PLAN.md`, not from memory.
- Compact only at phase boundaries (plan done, each asset family built, before verify), never in the middle of building one asset, where the half-written shape is lost.

## Structural decisions every plan must pin

Each is a stated choice with a reason. A plan missing one is not ready to build, because the build will make the choice silently and plans then differ from builds.

1. **Agent granularity.** One AI Agent per lane (a team or role) or one per box (each task on the diagram). Per lane means fewer agents and more tools per agent; per box means narrow agents and a longer Process. An agent has at most 10 tools. A tool earns its place only if it returns data the agent does not already hold or performs an action; the agent is skipped when there is nothing to judge.
2. **Review-gate placement.** Where the human approves (a Form step) and what happens on Approve and on Reject, including whether a gate sits before or after the work it gates.
3. **How a review decision reaches the merge.** Community Edition forbids reading a step that sits inside a branch's If after the join (`check` returns it as a problem). Pin how the decision travels: pass it as an output of a step that runs on every path, or put the decision in each branch's own store step, and read it after the join. A Go to into a shared step that reads a value only the other path produced is allowed, but the value is empty text on the other path: if the plan uses one, say so, name the step, and state what it does with an empty value. Run `process_builder.warnings` and list what it reports in the plan.
4. **Clock policy.** Where the process needs the current time (audit entries, SLA starts, record dates), name the one step that reads `$System:Date$` (a DATETIME: System package in `packages[]`, converted with `Datetime: To string`; see "The current date and time" in `confirmed-node-shapes.md`) and pass the value on to later steps, or derive dates from an input date. Tests check a time value's format, not its exact value.
5. **Failure handling.** Which step failures stop the run (branch on that step's `bSuccess`, then End FAIL) and which are carried on. A request can end SUCCESS with a failed step, so a failure no one branches on becomes a silent false success.

## Questions to put to the user before planning

Ask one round of at most four questions. Each has at least three options with the trade-offs in business terms (no unexplained product names), the recommended option first, and covers one decision. Ask about:

1. Where the AI Agent works, and what stays rules.
2. Where a person decides, and what each button does afterwards.
3. What counts as material or aged (amounts and days), if the process escalates by size or age.
4. What the run hands back. State the limit: an API Task cannot write real files to a shared drive; outputs come back as text on a Form or as Process outputs, and a file needs a TaskBot on a device.

Add a question about the run mode or trigger when the source describes several (daily and period-end). Do not ask about things the plugin settles (the model connection, the folder, mocking) or low-stakes defaults (the size of the mock data, whether a mocked system posts a made-up document number). Do not put two decisions in one question. Record each question, the options and the answer in the plan.

## Build rules learned in tests

Observed on one Control Room tenant with Claude Code, in the AR reconciliation tests. Each is a guide, not a guarantee.

- **Branch on a step's `bSuccess`.** A request ends SUCCESS even when a step failed, and a FAIL End ends the request with status ERROR (not FAILED). In the end-to-end test the FAIL Ends and the CANCEL End (a Reject) still returned their mapped outputs.
- **Do not branch on a NUMBER output with a String condition.** The Then path was never taken in tests. Return a Boolean (`process_builder.if_(ref("Step", "bFlag"), "EQ", True, ...)` in 2.8.0 and later) or carry counts as STRING.
- **Give each step output and input a different name.** A variable that is both an input and an output of one step shows only as an input on the Process step interface, so later steps cannot read it as an output.
- **Declare and map the Process outputs.** Declare each End output as a Process variable with output true and map it on every End that returns it. A Process built without outputs returns an empty `outputs`, and results then have to be read from the last API Task's output. `process_builder.end(status)` has no output mapping, so add the attribute to the End node by hand: `n = P.end("SUCCESS")`, then `n["attributes"].append({"name": "outputVariables", "value": {"type": "DICTIONARY", "dictionary": [{"key": "sOut", "value": {"type": "STRING", "expression": "$&StepAnchor{output}{sOut}$"}}]}})`. The name is `outputVariables` (`startOutputVariables` maps nothing). Each key must also be declared in `build(variables=[{"name": "sOut", "type": "STRING", "output": True, ...}])` or `requests/create` fails with a generic 400. A literal text is mapped as `{"type": "STRING", "string": "..."}`. In a test a NUMBER output mapped with a STRING-typed expression also failed, so keep outputs STRING or match the type. Where a step is an agent, the agent step must list the output too. See recorded learnings 177cd2494e, a316e44af7 and 8ba96375f4.
- **Nothing can follow an If.** `process_builder.if_` must be the last step of its list and the first step of a branch cannot be another If, so every continuation nests inside a branch. A chain of failure checks (bank, then SAP, then match) therefore needs a step between the checks, and each branch ends in its own End or Go to. Write the plan's flow as a tree and run `check` early.
- **A Python API Task can return one JSON object.** One `PythonAPITask` script can do a task's whole logic: `openScript` needs `returnTo` a Python session (without it the task fails "Unable to find any open session"), inputs go in as one separator-joined string, and a single `executeFunction` returns one JSON string that `Json: getnodevalue` steps read key by key. The script's error path must return every key the parser reads, with empty or zero defaults, or the task fails at the first missing key instead of returning `bSuccess` false. The alternative is one `executeFunction` per output (learning 79d4c885f3). State which one the plan uses. See learning b2d2782fbf.
- **Publish a new Process once, then run it through the saved `processInfoId`.** In one test two parallel first publishes of the same new Process were followed by publish failures (HTTP 400, then 500) for every later publish of it, and only a new Process and agent file worked. The cause was not proven. Start the first two runs one after the other.
- **Run acceptance runs one at a time when you attribute agent tool calls.** Concurrent runs overlap in the activity list, and the link from an agent step to its agent run is by start time only.
- **Keep probe assets few and named `zz_diag_...`.** List what is left in the report. Delete only with the user's OK.

## Evidence (measured in Claude Code, small samples)

These are the results behind the Claude Code mapping. Samples are small; treat them as a guide.

- **Planning, same build brief, three runs each.** Opus at medium effort cost about $2.5 to $3 per plan; Sonnet at medium cost about $0.5 to $0.8. Each model was consistent with itself on the design. The number of agents varied from 2 to 7 between runs for both, which is why agent granularity is pinned. Opus was not clearly better.
- **Planning, an AR reconciliation SOP, questions to the user allowed, seven runs.** Sonnet medium x4, Sonnet high x2, Opus medium x1. Sonnet medium cost $0.92 to $1.64, Sonnet high $1.40 to $1.70, Opus medium $3.01. Every plan used one AI Agent once the user could be asked.
- **Side work (fetching run results, reporting, tracing agent-to-tool calls), four runs.** Haiku at medium, high and xhigh effort cost about $0.27 to $0.30 per run; Sonnet at medium cost $0.68, with equal accuracy on the scored questions.
- **The same AR reconciliation SOP built three ways, one run each.** An independent Haiku run-checker agreed with each build report.

| Build | Cost | Final assets | Notes |
|---|---|---|---|
| Separate planner (Sonnet medium), two plan reviews, separate builder (Sonnet medium), checker, orchestrating session | about $6.32 in total | 9 | the reviews fixed about 33 plan defects before the build; the build still hit 5 defects, 3 of them tool limits the plan had assumed; Process outputs mapped |
| One session, Sonnet high, no review | $4.14 | 14 | richest design and no build defects; Process outputs not mapped; thresholds and sensitive customers invented by the session and not reviewed |
| One session, Sonnet medium, no review | $2.74 | 9, plus about 13 probe and superseded assets | thinnest design (fixed mock matching, escalation decided by the agent's prompt); one parallel-publish failure; Process outputs mapped |

Caveats. Each cell is one run. The one-session runs started after the separate-session runs had left learnings the later sessions could read, so they had help the first did not. Effort differed. The reviewers in the first runs read an older copy of the plugin than the builds used, which is why this workflow tells reviewers to read the plugin they run under. These runs led to merging the planner and builder. They do not show that a one-session build with a plan review is better; that variant is the one to measure.

## Claude Desktop only: side-session effort

This applies only when Claude Code runs inside the Claude Desktop app and you start a side session. A side session is silently capped at the effort of the session that starts it, so asking for a higher effort in the start call has no effect. Workaround: start the session with a no-tool holding turn (a brief that only says to wait), then set the session's effort, then send the real brief. Check with `get_session` that the effort is what you asked for. Outside Claude Desktop, ignore this.
