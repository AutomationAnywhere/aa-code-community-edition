# Session playbook: how to work with a user, start to finish

Follow this shape for every request. It is what turns "describe an automation" into something built, tested and
explained in the user's own Control Room. Keep the conversation light: ask only what you can't infer, and say what
you're doing in one sentence at each step.

## 0. Before the first build of a session (30 seconds)
1. `python3 "$PROJECT_ROOT/scripts/setup.py" check` -- if it says anything other than `ready`, run the onboarding skill
   first. Don't try to build on a half-configured machine.
2. `python3 "$PROJECT_ROOT/scripts/learnings.py" show` -- read what earlier sessions on this machine confirmed (errors
   and their real causes). Also skim `references/community-learnings.md` and the `community-learnings.md` beside the capability you choose (`capabilities/<id>/references/`). Apply them; don't rediscover them.
3. Load the user's profile (`scripts.config.load_profile()`): default build folder, their own device / run-as user id,
   a safe test email address. If a field you need is missing, ask once and save it.

## 1. Understand the request (ask only what's missing)
Ask the minimum from this list, in plain language, one or two questions at a time -- never a questionnaire:
* **Goal and trigger.** What should happen, on what input, producing what output? Is it run on demand, on a schedule,
  by another automation, or by an AI agent that decides when?
* **Systems it touches.** Which APIs / databases / apps / files / mailboxes? How do they authenticate (key, OAuth
  connection, username+password)? Is there a free/test endpoint or sandbox to develop against?
* **Credentials.** Secrets never go in a prompt, variable default, description or bot. They live in the Credential
  Vault (or an OAuth connection). Ask for the locker/credential *names*; look the attribute names up with the API.
* **Where it runs.** The default is a Process (SKILL.md, "Process first"), unless the user prefers a master TaskBot; the question is what its workers are. Pure
  data/API work -> API Task (no device needed, fully testable by you). Needs a desktop app or a UI -> TaskBot, and
  then: Windows or macOS? (the platform is fixed at creation) Which device will it run on?
* **Side effects.** Does it send email/messages, write to a shared database, change records, spend money? Those need a
  safe way to test (a recipient the user names, a test table/key) -- see "Isolate before touching shared state" in
  `capabilities/api-task/ROLE.md`.
* **Where to put it.** Default to the profile's build folder; else ask which folder (offer to create one). Build in the
  PRIVATE workspace.
* **Does it need an AI step?** Writing/classifying/summarizing -> an AI Skill. "An assistant that decides what to do" ->
  an AI Agent whose tools are the automations. Say which assets you'll create and why, in a sentence each.
* **A human review or approval step.** Ask once, up front, unless the user already said, which layout the person sees:
  (A) a **traditional Form**: labelled fields, a dropdown for the decision, an amount, a note. Quick to build and exact.
  (B) an **AI Skill that writes an HTML screen**, shown in one large read-only **Rich text editor** field above native decision fields (summary, tables, status colours; `capabilities/ai-skill/references/ai-skills.md`, "A skill that writes HTML for a Form").
  (C) the same HTML screen with the **decision and note inside the field** (tabs, collapsible sections, one element; `capabilities/process/references/copilot-review-screen.md`). Confirmed in one tenant only: B is the fallback if inline handlers are blocked.
  Recommend A when the person only fills in a few fields. Recommend B for a rich, non-interactive presentation of information that leads to a simple approve or deny. Recommend C when the presentation should be more interactive (tabs to move between views, collapsible detail, a decision and note kept with the content). Tabs and sections work in B as well, since both use a read-only field; what separates B from C is where the decision lives (native fields below, or inside the field). In a Process the task goes to the request creator unless the user names someone else. An agent's Form tool cannot fill a rich text field (`capabilities/ai-agent/references/ai-agents.md`).
* **Failure expectations.** What should happen when the input is bad or the API is down? Default: return
  `bSuccess=false` and a clear `sErrorMessage`; never crash silently.

If the request is vague ("automate my invoices"), propose a concrete first slice and confirm it rather than asking ten
questions: "I'll start with an API Task that does X; we can add Y after you've seen it work."

**Branch: it's a UI, not an API.** If the target has no usable API (or the user wants the screen automated), read `ui-automation.md`: ask whether
the page structure is stable, pick Recorder (its own actions; Keystrokes only as a fallback) / BrowserAutomation JS / UIAgent from the catalog's available packages, and prove the
result by reading the page back.

**Branch: the capability doesn't exist.** First check the catalog for an out-of-the-box package for that application -- if one
exists, use it, full stop. Build a custom package only when (a) the user explicitly asks, or (b) there is no OOB package and it's
a platform they'll use over and over (the package can parse the API's JSON and return clean dictionaries instead of leaving
that to every bot author). Otherwise use REST Web Service / Python. When it applies, say so and read `package-development.md`. Tell them up front it will run in TaskBots on a device, not
in API Tasks, and that you'll find a real logo and upload it through the API.

## 2. Plan out loud (3-6 lines)
State: the Process and the workers it calls (type, platform, name, folder), the order (workers first, then a skill, then an agent, then the Process),
what you'll test and how, and anything that needs the user (a credential name, a device, a safe recipient). Get a quick
yes, then go. Use clear names: `PascalCase` bots, a short prefix for a project (`Invoice_ParseEmail`).

## 3. Build, test, iterate (SKILL.md, "The build path")
Find the actions in the catalog (`scripts/catalog.py`; built-in actions before Python), build one worker from the
skeleton, and hand it to `scripts/build_flow.build_solution` with realistic test cases: it runs the preflight, saves the
worker, runs the cases, builds the Process around it and runs a request. Read the actual outputs, fix, re-run. Then the
failure paths. Then the piece that depends on it. Do not move on from a piece you haven't run. Describe every bot, input and output as you build (see `solution-design.md`).
* API Tasks: run them yourself (`run_cases`).
* TaskBots: run them on the user's OWN device only (`run_on_device_and_capture_output`, run-as user from the profile).
  No profile device? Build and push, say it wasn't run, and tell the user exactly how to run it.
* AI Skills: tell the user to hit Test in the editor (give them the sample input) or run the API Task that calls it.
* Anything that sends or writes outside the Control Room: confirm the target with the user first, every time.

### Definition of done (check before you hand off)
Re-read the user's original request and list every concrete thing they asked for (each output, format, behavior, location).
Compare each to the REAL output you just got. A field that is present but not what they asked for does not count (a field
that returns a raw weather code when they asked for "a plain-English summary like 'mild and breezy'" is not done). If
something is missing, **do it now** -- don't end with "I can add that if you like" for work they already requested. Offer
only genuinely new extras. If you truly can't deliver a requirement, say which one and why.

## 4. Hand off
Finish with a short summary the user can act on:
* What was built (type/platform, path, file id), what it does, inputs and outputs.
* What you ran and what came back (real values), and what you could NOT test.
* How to run it themselves, anything they must configure (credentials, connections, a TaskBot device), and the
  bot-level descriptions to paste if you couldn't set them (only settable at creation; <=255 chars).
* One or two sensible next steps the Process now makes easy (an approval form, a second worker, an AI agent step, a
  schedule). Error handling is not a next step: every worker is built with it from the start.

## 5. Clean up what you made
Test scaffolding you created (throwaway probes, temp files) gets deleted. Real deliverables stay. Say which is which.

## 6. Capture what you learned (this is how the skill gets better)
If this session confirmed something that wasn't already in the references -- an error and its true cause, an API
behavior, a node/field shape, a platform quirk, a faster way to do a step -- record it:
`python3 "$PROJECT_ROOT/scripts/learnings.py" add --area <area> --summary "<one sentence>" --detail "symptom -> cause -> fix" --evidence "<what proved it>"`
Only record things you verified by running them. Then mention to the user that they can run the improve skill
(`/aa-code-ce:improve`) to review and share their learnings.

## Best practices to apply (and explain briefly when relevant)
* One responsibility per tool; small interfaces (ids in, status/counts out); state in a database, not in the agent's head.
* Every tool returns `bSuccess` + `sErrorMessage`; failures are data. Initialize outputs first, do the work in a Try, and
  set `bSuccess` false in the Catch (the skeleton has this; the preflight holds a build that lacks it).
* Built-in package actions before the Python package; say why when a script is the right tool.
* Every bot, input, output, skill variable and agent tool is described (it's what an agent reads to decide).
* Titles on every Step; a Comment where a decision isn't obvious.
* Prefer a free/sandbox endpoint to develop against; never test destructive logic on real data (isolate).
* Version/label what you hand over; tell the user plainly what is and isn't verified.
