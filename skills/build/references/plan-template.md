# PLAN.md template

Copy this into the project as `PLAN.md` and fill every section. Delete nothing; write "none" where a section does not apply. The reviewer (`aa-plan-reviewer`) checks that each section exists and that the pinned decisions are real. Mark anything you have not verified as an assumption, not as confirmed. See `build-workflow.md` for the flow.

```markdown
# Plan: <solution name>

Plugin version planned against: <version from .claude-plugin/plugin.json>
Source document: <path to the SOP or spec, or "none">

## 1. Goal
One paragraph: who uses it, what it does, what "done" looks like.

## 2. Pinned decisions
Each: the choice, then the reason.
- Agent granularity and design: how many AI Agents, what each one judges, and the tools each one has. A tool earns its place only if it returns data the agent does not already hold or performs an action. The agent is skipped when there is nothing to judge (for example a clean day). One agent per lane | one agent per box applies only when the process has lanes -- because ...
- Review-gate placement: which Form, before/after which work, what Approve and Reject do -- because ...
- Review decision to the merge: how the decision reaches the step after the join without reading a step inside a branch's If -- because ...
- Clock policy: ids and timestamps derived from inputs; or the one step that supplies a clock and how -- because ...
- Failure handling: which step failures stop the run (an If on that step's bSuccess, then End FAIL) and which are carried on -- because ...
- Questions asked of the user: each question, the options offered, the recommended one and the answer. Mark every decision the user was not asked about as an assumption.

## 3. Model choice per role
| Role | Model | Effort | Source |
|---|---|---|---|
| Build | | | Claude Code mapping / user choice (saved in model_roles) |
| Review | | | |
| Light | | | |
| Diagnosis | | | |
| Escalation | | | only if needed |

## 4. Assets
One row per asset. Build dependencies first (skills and tools before what calls them).
| Asset | Type | Folder | Inputs (name: type, meaning) | Outputs (name: type, meaning) | Calls / called by |
|---|---|---|---|---|---|

Every API Task returns `bSuccess` and `sErrorMessage`. Variable names carry a type prefix (`s`, `n`, `b`, ...). A step's inputs and outputs use different names.

## 5. Process flow
Steps in order with the lane of each, every decision with its exact condition (a Boolean If on a `bSuccess` or other Boolean output; no String condition on a NUMBER), every branch to an End, the End status (SUCCESS, FAIL or CANCEL) and the End outputs. Say where each Form sits and its buttons.

Declare every End output as a Process variable with output true, and map it on every End that returns it. A Process whose End outputs are not declared fails at `requests/create`. Say whether a Go to reads a value from a skipped path (see pinned decision 3). State the request status each End is expected to give; a FAIL End gives ERROR and a CANCEL End gives CANCELLED, and in the tests both returned their mapped outputs. Nothing can follow an If, so write the flow as a tree: every continuation nests inside a branch, and the first step of a branch is not an If (a chain of failure checks needs a step in front of each next If).

## 6. Source coverage
One row per rule or step in the source document: where this plan implements it, or the deviation and why. Anything the source does not state (thresholds, owners, target days) is a plan assumption and goes in section 9 as needing business confirmation.
| Source item | Implemented in (asset, step) or deviation and reason |
|---|---|

## 7. Mock rules and unit cases
For each API Task standing in for an external system: what the mock returns and how the input picks the result (for example a key in the input chooses success, a not-found or a failure), with no side effects on real systems.
| API Task | Input | Expected output | Case |
|---|---|---|---|
At least one success case and one failure case per API Task.

Give exact expected totals for each dataset and show that they reconcile (for example received = cleared + pending + exception). Define each derived amount once, for example "amount at risk = shortfall for a short pay, excess for an overpayment, full receipt otherwise", and use that definition everywhere.

## 8. Acceptance runs
One run per path through the Process, including every Reject path and every error path (a failing step that is branched on, and a failing step that is not). Each run lists the inputs, the answers given to each Form, and the expected status of each step, using the task names a request shows, the expected request status, and the End outputs. Run them one at a time.
| Run | Path | Inputs | Form answers | Expected steps | Expected request status and End outputs |
|---|---|---|---|---|---|

Include a run with nothing to do (a clean day): the review Form does not appear, the agent is skipped or returns nothing, and the End outputs are still set. Check every step's `executionStatus`, not only the request status.

## 9. Assumptions
Every claim not yet proved on this Control Room, each with how it will be checked and what changes if it is wrong. Include every business value the user did not give (thresholds, owners, target days) marked "needs confirmation before production".

## 10. Things the build must not stop for
List every step that might otherwise need a user answer (creating the team an agent runs for, the run-as user id) with the default to use. Read the run-as user id from the profile, never hard-code it.

## 11. Report spec
What the final report states: each run's request ref, each step's executionStatus, whether each Form ran, the End outputs, which tools each agent called, pass or fail against section 8, assets and probe assets left in the folder, and the list of anything not established.

## 12. Before production
What a team must still do to run this for real: replace each mock with the real system, check in the assets, set the device pool and run-as user, assign the Form to the real approver, confirm the business values from section 9, and check the Process in the editor (the build cannot run the editor's own check without a browser).
```
