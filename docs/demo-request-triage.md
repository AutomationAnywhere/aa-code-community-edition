# Demo runbook: customer-request triage (skill + API Task + agent + TaskBot)

Rehearsed end to end on the training Control Room on 2026-10-13. Everything below was built by the plugin's own tooling and run for real,
except the agent run (see "Agent run").

## The ask (paste this as the opening prompt)

> I want a small support-triage solution in my Control Room. A customer message can contain one or several requests. I want an AI skill
> that classifies a single request (billing, access, bug, sales, other), rates urgency (low, medium, high) and drafts a two-sentence reply.
> Wrap it in an API Task that also looks up an existing ticket's status from https://jsonplaceholder.typicode.com/todos/{id} (completed =
> Resolved, otherwise Open). Then an AI agent that takes a whole customer message, triages each request with that task and returns a
> prioritised summary. Finally a macOS TaskBot that appends each triage result to a log file in my Downloads folder. Put everything in
> Bots\\Claude\\Demo_RequestTriage and test each piece before moving on. Use a model connection I'm allowed to use.

Expect Claude to ask a few questions first (platform for the TaskBot, which model connection, folder, safe test data). Answer briefly.

## What the rehearsal built and proved

| Piece | Result |
|---|---|
| AI Skill `ClassifyRequest` | Bound to a usable model connection (checked against the user's roles). Inputs `sRequestText`; returns JSON category/urgency/reply. |
| API Task `TriageRequest` | Calls the skill, parses its JSON, looks up the ticket, returns category, urgency, reply, ticket status + bSuccess/sErrorMessage. Ran twice: "invoice wrong, need it before Friday" -> billing / high; "locked out of the portal" -> access / medium; both with a real reply and `bSuccess` true. |
| AI Agent `RequestTriageAgent` | Created from scratch with `TriageRequest` as its tool and a numbered process that names the tool. Saved and read back (tool, prompt, connection and input all present). **Not run through the API**, see below. |
| macOS TaskBot `LogTriageResult` | Ran on the user's own Mac; appended a line to `triage_log.txt` and read the file back (`sLogContents`) to prove it. |

## Agent run (the one manual step)

A new private agent has no auto-created process, so `POST /aari/v2/requests/create` cannot start it, and there is no check-in API. During the demo:
open `RequestTriageAgent` in Control Room (Bots\\Claude\\Demo_RequestTriage), use the editor's Run/Test, and paste this input:

> Our invoice from last month is wrong and we need it corrected before Friday (ticket 7). Also I have been locked out of the customer portal since this morning (ticket 2).

Show the step list: it splits the message into two requests, calls TriageRequest twice, orders high before medium and writes the summary.
If you would rather not risk it live, run it once beforehand and show the saved run.

## Talking points

* It reads the tenant: lists the model connections and only offers the ones the user's roles can use.
* The compiler rejects wrong field names before anything is pushed (it caught a wrong LogToFile field during the rehearsal).
* Every bot has described inputs/outputs plus bSuccess/sErrorMessage, so the agent can use them safely.
* Real runs, real output; failures get fixed on screen.

## Safety

Public demo endpoint, fake data, no emails sent. The TaskBot only runs on the user's own device. Clean up afterwards: delete the
`Demo_RequestTriage` folder contents (and the `Dummy*` assets in `Bots\\Claude`).
