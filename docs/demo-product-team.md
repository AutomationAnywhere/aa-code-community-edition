# Product-team demo: "Release Radar" (API Task + AI Skill + UI Agent TaskBot + TaskBot)

One story, every asset type: *"keep my product team briefed on what competitors and dependencies just shipped."*
Pre-tested on the training Control Room 2026-10-22. Status of each piece is in the table at the end -- read it before presenting.

## The opening prompt (paste this)

> I want a "Release Radar" for my product team, built in my Control Room. Four pieces, in this folder: Bots\Claude\Demo_Live.
>
> 1. An AI skill that turns a software release's name and notes into a product-team brief: a one-sentence headline, a short summary, an impact rating (low, medium, high) and one question for the team to discuss.
> 2. An API Task that takes a GitHub repo like `cli/cli`, gets its latest release from the public GitHub API, runs it through that skill, and returns the brief.
> 3. A macOS TaskBot with a UI agent that opens any web page and answers a plain-English question from it, because the pages I care about change layout all the time. Test it on https://news.ycombinator.com: "list the top 3 stories with their point counts".
> 4. A macOS TaskBot that saves a brief to a file in my Downloads folder and reads it back to prove it was saved.
>
> Use a model connection I'm allowed to use. Test each piece before moving to the next and show me the real output.

Claude should ask a couple of quick questions (which model connection, which Mac, folder). Answer: "the Claude one", "my Mac", "Demo_Live". If it asks about credentials, the answer is none are needed.

## Running it live (about 12-15 minutes)

| Step | What the audience sees | Say |
|---|---|---|
| 1. Questions and plan | Claude restates the four pieces, picks types (API Task, AI Skill, two TaskBots) and says why a TaskBot for the UI agent | "It chose the right automation type for each job and told us why." |
| 2. AI skill | Lists the tenant's model connections and which ones **my role is allowed to use**, then creates the skill | "It won't build on a connection I can't use." |
| 3. API Task | Builds, runs for real: GitHub release in, brief out. Try `pallets/flask` then `cli/cli` | "Real data, real model output, and it handled the model wrapping JSON in a code fence." (it strips the fence) |
| 4. UI agent TaskBot | Chrome opens by itself and an AI reads the page (about a minute) | "No selectors. It reads the page like a person, so it survives layout changes." |
| 5. Save TaskBot | Writes and reads the file back | "It proves its own work instead of claiming success." |
| 6. Wrap-up | Summary of what was built and where; the hand-off notes | "Everything is in Control Room, editable, with described inputs/outputs so an AI agent could use them as tools." |

Optional stretch if time allows: "now wrap those in an AI agent" -- it builds the agent, but a new agent can only be run from the Control Room editor, not the API.

## Expected output (from the rehearsal)

`pallets/flask` -> `bSuccess true`, release `3.1.3`, headline "Flask 3.1.3 fixes session security issue with key-only access operations", impact medium, with a sensible discussion question.
`cli/cli` -> release `v2.103.0`, headline "GitHub CLI adds auto-refreshing OAuth tokens and issue artifact management commands", impact high.

## Pre-flight checklist (do this the morning of)

- [ ] Your Mac's **Bot Agent is connected** and you are its default user. On 2026-10-22 the Mac was *offline* (deploy answered "Device(s) ... are not active"), so the two TaskBot pieces were built but **not run**. Reconnect and run once beforehand.
- [ ] Chrome is installed, closed, and not in use (the UI agent takes over the browser).
- [ ] Your role may use at least one **Chat model connection**; a Claude or GPT-4o one is best. The UI agent also needs a connection (the rehearsal bot uses `Agent-4o`; change it if that is not usable for you).
- [ ] `api.github.com` is reachable from the Control Room (it was), and you have not hit GitHub's anonymous rate limit (60 requests/hour).
- [ ] Use a fresh folder name (`Demo_Live`), not `Demo_ReleaseRadar`, so the live build does not collide with the rehearsal copies.
- [ ] Have the pre-built `Bots\Claude\Demo_ReleaseRadar` folder open in another tab as the fallback to show if something stalls.

## Safety

Public endpoints and a public web page only, fake or public data, nothing is emailed. TaskBots run only on your own device. The UI agent drives your browser, so do not touch the keyboard while it runs.

## Cleanup after the demo

Delete the contents of `Bots\Claude\Demo_Live`, `Bots\Claude\Demo_ReleaseRadar` and `Bots\Claude\Demo_RequestTriage`, and the `Dummy*` assets in `Bots\Claude`. `~/Downloads/release_radar.txt` and `triage_log.txt` are on the device's own user account.

## Pre-test status (2026-10-22, training Control Room)

| Piece | Built | Run | Result |
|---|---|---|---|
| AI skill `SummarizeRelease` | yes | yes (via the API Task) | good briefs for two repos |
| API Task `GetReleaseBrief` | yes | yes, twice | `bSuccess true`, real GitHub data, real model output. Found and fixed during rehearsal: the model wrapped its JSON in a code fence, so the task now strips it; used `tag_name` because Flask leaves the release name blank |
| UI agent TaskBot `ReadPageAnswer` | yes (uses the newer UIAgent package, which takes a model connection, not a Narada key) | **no -- device offline** | untested; first run may need a connection or Chrome-extension tweak |
| TaskBot `SaveBrief` | yes | **no -- device offline** | same shape as the log-to-file bot that ran earlier |

All four live in `Bots\Claude\Demo_ReleaseRadar`.
