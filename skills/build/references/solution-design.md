# Designing a complete solution (tasks + skills + agent) so an AI can use it

When the request is a *system* -- fetch tools, an analyzer, an AI skill, an agent that orchestrates them --
the quality bar is: **someone (or some LLM) who has never seen the build can pick the right tool, call it
correctly, and tell whether it worked, from the metadata alone.** This file is the checklist; the mechanics
are in `capabilities/ai-skill/references/ai-skills.md`, `capabilities/ai-agent/references/ai-agents.md` and `live-patching-and-gotchas.md`.

## 0. Need something no action covers? A custom package -- with a constraint

If the catalog has no action for the capability (and REST Web Service / Python can't do it cleanly), read
`package-development.md`. **Custom packages must target WINDOWS/MAC_OS only** (anything else needs an Automation Anywhere
signature), so they can run only in **TaskBots on a device, never in API Tasks** -- design the flow around that (or keep the
API Task on REST/Python and put the package-dependent step in a TaskBot).

## 1. Descriptions are part of the build, not polish

Write them as you build, for every one of these (`scripts/aa_assets.py` has `lint_interface` /
`lint_bot_description`; run them before pushing):

| thing | what to write |
|---|---|
| Bot description (`create_bot(description=...)`, <=255 chars, **settable only at creation**) | WHAT it does, WHAT it needs, WHAT it returns, WHEN to use it. If you forgot, the user must paste a new one in Control Room -- print the final strings for them. |
| Every **input** variable | what it is, exact format, a concrete example, where the value comes from (which upstream tool's output / the user) |
| Every **output** variable | what it contains, the shape (JSON keys, units), how to interpret it, which tool consumes it next, what it holds on failure |
| `bSuccess` / `sErrorMessage` | what true/false mean; that `sErrorMessage` also carries warnings on success |
| Skill variables | same as inputs, plus a representative default value |
| Agent variables, `USER_GOAL`, tool `annotation`s | the agent's inputs and when each tool applies |
| Steps / comments | a titled `Step` per phase; a `Comment` for each non-obvious decision (`capabilities/api-task/ROLE.md`, section 4) |

A good variable description: `"Email address identifying who is running this search (e.g.
\"person@example.com\"). Listings are saved under this username, and only this username's earlier listings
from this source are retired when they drop out of the results."` A bad one: `"user email"` or empty.

When a bot's interface changes, **everything that snapshots it is stale**: calling API Tasks (the embedded
`runApiTask` variables), the agent tool nodes, the skill-call node. Re-fetch and rebuild them (below).

## 2. Interface conventions for every tool

* Outputs: `bSuccess` (BOOLEAN), `sErrorMessage` (STRING), plus counts (`nListingsUpserted`, `nDealsEnriched`)
  and the data output(s). Name data outputs with the `_output` suffix and type prefix.
* **Initialize the outputs at the very top** (`bSuccess=true`, `sErrorMessage=""`, counters 0) and, for a
  transform tool, initialize the data output to the *input* so a failure still hands back usable data.
* **Failure is data, not an exception**: wrap the work in Try/Catch, set `bSuccess=false` and a message that
  says what happened and what was or wasn't saved ("these listings were NOT saved"). Partial success keeps
  `bSuccess=true` and puts a warning in `sErrorMessage` ("3 of 40 listings were skipped").
* Never let a destructive step run on an empty/garbage input (an empty list must not "retire" existing rows).
* Inputs only for things a caller can actually know; hard-set the rest. Don't give a tool an input nothing
  reads.
* If a downstream input has a standard value, expose it as an upstream **output** so the agent maps it
  instead of inventing it.

## 3. Compose with sub-tasks, don't make the agent shuttle data

`make_run_api_task_node(target_variables, target_path, input_mapping, output_mapping)` (scripts/bot_builder.py)
calls another API Task. Pattern used for the fetch tools -> `UpsertListings`:

* The fetch tool collects everything first, then calls the sub-task **once, after the paging loop** (calling it
  inside the loop re-sent a growing list every page, and the sub-task retires anything not in its batch, so
  early pages briefly retired later pages' rows).
* Map the child's outputs back into the parent's own variables (`bSuccess -> bUpsertSuccess`,
  `sErrorMessage -> sUpsertErrorMessage`, counts) and fold them into the parent's `bSuccess`/`sErrorMessage`:
  child failed -> parent `bSuccess=false`, message prefixed "Upsert failed: ..."; child warning -> "Upsert
  warning: ..."; child couldn't run at all (Try/Catch around the node) -> `bSuccess=false`.
* `target_variables` must be the child's *current* `variables` array (re-fetch). Caller and child must be in
  the same workspace. Saving the caller auto-registers the dependency (it shows `SCANNED`).
* An API Task can't be called from a TaskBot/UI Agent. Copy the child's logic into the end of the TaskBot and
  keep its outputs identical to the sibling tools; review the copy line by line (a copied "Initialize outputs"
  step reset `bSuccess` after an earlier failure until the resets were moved to the top).

## 4. The enrichment pattern: Json package owns the document, Python does one item

To add computed fields to each element of a JSON array (VinDecoder), do it the platform-native way:

```
Initialize outputs (output JSON := input)
try {
  Json: Start session (text = $sDealsJson$)      -> session "Deals"
  Json: Get node list "$"                        -> lDeals   (each element as JSON text; types intact)
  List: size                                     -> nDealCount
  Python: Open script  (stdlib-only script as the field text)
  Loop each lDeals -> sCurrentDeal {
     try { Python: Execute function decode_deal(sCurrentDeal) -> sDecodeJson     # ONE item, JSON in/out
           Json: Start session (sDecodeJson) "Decode"; JSON to dictionary -> dDecode
           Json: Get node value "decoded" -> sDecoded; Json: End session "Decode"
           Json: Add node value  path "[$nDealIndex.Number:toString$]"  key "vin_decode"  type Dictionary  value dDecode   # edits the Deals doc in place
           if sDecoded == "true": nDealsEnriched = nDealsEnriched + 1
     } catch { nDealsFailed + 1; best-effort End session "Decode" }
     nDealIndex = nDealIndex + 1 }
  Json: Get node value "$" -> sEnrichedDealsJson; Json: End session; Python: Close script
  if nDealsFailed > 0: sErrorMessage = "N of M deals could not be decoded and were left unchanged."
} catch { bSuccess=false; sErrorMessage=...; best-effort cleanup of sessions }
```

Why this shape: one bad item can't sink the batch; every other field keeps its type; nothing is built by
string concatenation; Python stays a pure function you can unit-test offline (write the decode function as a plain
Python file with a `__main__` self-test, and validate it against a reference source before wiring it in). Confirmed: `"$"` reads the whole array,
Dictionary<->JSON round trips keep booleans/numbers/nulls/lists, Add node value nests a dictionary into one
element. Prefer a deterministic offline decoder over a flaky third-party API when the rules are known and can be
validated against a reference (the VIN decoder was checked against NHTSA vPIC on every VIN in the database).

## 5. Build order for a full solution

1. Data/DB layer (DDL, stored procedures) and the pure-Python logic, tested offline.
2. Leaf API Tasks with the interface conventions + descriptions; self-test each (`self-testing.md`).
3. Sub-task wiring (parents call children; outputs bubble up); re-test the parents.
4. AI Skill(s): create, set variables + sample, test in the editor with real data.
5. API Task that calls the skill and acts on its output; test with a safe recipient.
6. Agent: tools via `make_agent_tool_node`, then the system prompt naming every tool and every handoff.
7. Descriptions pass: run the lints, regenerate stale snapshots, print the bot-level description strings the
   user has to paste by hand.
8. Hardening offer (Try/Catch, validation) only after the happy path is confirmed live.
