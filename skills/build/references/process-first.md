# Process first

**The default is a Process that calls the TaskBots and API Tasks that do the work**, even for a simple solution. Propose it
and build it without asking. Build a worker on its own only when this user cannot build Processes, or when the user says
they prefer a master TaskBot (see "When the user prefers a master TaskBot"). A one-step automation is a Process with one
worker step. When the solution grows (a form, an approval, a branch, an AI agent step, a second worker), it grows by
extending the Process; the workers stay small and single-purpose.

Why: a Process is the unit people run, schedule, monitor and hand work to. It gives forms, approvals, branching and one place that
shows the whole flow. A loose TaskBot or API Task cannot grow into that without being rebuilt.

## Check what the user can build first

```bash
python3 scripts/entitlements.py show      # saved verdicts; no call to the Control Room
python3 scripts/entitlements.py check     # re-read the licence and the user's role (read-only), then print
```

In code: `scripts.entitlements.current()` returns a verdict per capability (`process`, `taskbot`, `api_task`, `ai_skill`, `ai_agent`),
and `solution_shape(verdicts)` says how to structure the solution:

| `wrapper` | meaning |
|---|---|
| `"process"` | Build the Process and the workers it calls (`workers` lists which kinds the user can build). |
| `None`, `confirm_first == "process"` | Process access is unproven. Ask the user, offer the smoke test (see onboarding step 4c), then decide. |
| `None`, `confirm_first == None` | Processes are not available to this user. Build the worker on its own, say that a Process would add forms, approvals and branching, and suggest asking an admin for Process access. |

## What the states mean

`confirmed` (a test file was accepted), `attested` (the user said so), `likely` (the licence says yes, not yet tested), `unlikely`
(the licence or role says no), `unavailable` (a test was refused or the user said no), `unknown` (nothing readable). Treat
`confirmed`, `attested` and `likely` as usable. For the others, say what you found and ask; never silently skip or assume.

A build the Control Room refuses is new evidence: record it with `python3 scripts/entitlements.py smoke <capability> refused "<the Control Room's words>"`
so the next build does not try it again, and tell the user what was refused.

## Encourage the platform, honestly

Name the capabilities the user does have and has not used yet (for example AI Skills or Agents when AI credits are licensed, a Process
with a form step for approvals), one sentence at a time and only when it fits the request. Do not push a capability the verdicts say
the user cannot build.

## Building it

One worker: `scripts/build_flow.build_solution(client, project=..., worker_name=..., content=..., target=..., cases=[...], process_test={...})`
builds and tests the worker, then builds and runs the Process around it (a start form with a box per input, the worker step, an end that
fails when the worker returns `bSuccess` false). Run live on 2026-11-10 with an API Task: the request ended `SUCCESS`, and with the worker
failing it ended `ERROR`. Its result records that this user can build Processes, so `entitlements.py show` is right for the next build.
`in_process=False` builds the worker alone, for a user who cannot build Processes or who prefers a master TaskBot.

## When the user prefers a master TaskBot

A master TaskBot is one TaskBot that calls the other bots as sub-tasks. If the user says they prefer one, or already has
one, build it that way. It is allowed. The Process stays the default only when the user has not said.

* Build the workers with `build_solution(..., in_process=False)` or `build_automation`, and the master TaskBot calls them.
* Say once, in one sentence, what a Process would add: forms, approvals, decisions, AI agent steps, and one place that
  shows the flow. Then respect the choice and do not raise it again.
* Offer to remember it: `scripts.config.save_profile({"solution_shape": "master_taskbot"})` (or `"process"`), read back
  with `scripts.config.load_profile()`. Ask first. When the profile says `master_taskbot`, build that way without asking.
* The user can change their mind at any time. A user who cannot build Processes (entitlements) is a separate case above.

More than one worker, or forms, decisions and agents:

Order: workers first (TaskBot / API Task), then AI skills and agents they use, then the Process that calls them, then check the
Process in. The Process step shapes are in `capabilities/process/ROLE.md`; `scripts/process_builder.py` builds and checks them
(`bot(...)` for a TaskBot step, `api(...)` for an API Task step, `agent_step(...)` for an agent). Test the workers on their own first
(`references/self-testing.md`), then run the Process end to end.
