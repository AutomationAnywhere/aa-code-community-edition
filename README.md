# AA Code Community Edition

*(The plugin is named `aa-code-ce`; that is the name you install and the prefix of its commands. It was called `aa-automation-builder` before 2.0.0: see [INSTALL.md](INSTALL.md#coming-from-aa-automation-builder-the-plugin-was-renamed). Your saved login moves over by itself.)*

Describe an automation in plain English; Claude builds it **directly in your Automation Anywhere Control Room**, runs it
for real, shows you the actual results, and iterates until it works.

It builds and edits **Processes (with forms, decisions, parallel branches, Go to and AI agent steps), API Tasks, TaskBots (Windows or macOS), AI Skills (prompts) and AI Agents with their tools**, and writes a **design document (PDD)** for any of them from its code. **By default every solution is built inside a Process, even a single bot**, so a form, an approval, a second bot or an AI agent step can be added later without rebuilding anything. If you prefer a master TaskBot that calls the other bots, say so and it builds that way. It
doesn't hand you JSON to paste: it uses Control Room's own API to create folders and bots, save them, run them, read their
outputs, fix what's wrong and re-run. It tests API Tasks itself and runs TaskBots on *your own* connected machine.

> Every Control Room is different (packages, permissions, model connections). The first run connects to *your* tenant,
> reads which commands it has enabled, and builds a catalog of them, so what it generates is valid for **your** Control Room.

---

## Quick start (about 5 minutes)

*Already installed? Jump to [Updating an existing install](#updating-an-existing-install).*

**You need:** [Claude Code](https://claude.com/claude-code), Python 3.9+, and an Automation Anywhere Control Room where you
can create an API key (profile menu -> API key; ask an admin if you don't see it).

**1. Install the plugin** (step-by-step for Mac and Windows: [`INSTALL.md`](INSTALL.md)) -- pick one:

* **From a zip someone sent you (no GitHub needed).** Unzip it into your home folder (it creates `~/aa-code-ce` on Mac or
  `C:\Users\you\aa-code-ce` on Windows -- leave it there; Claude Code remembers the location), then run the installer from that folder:
  ```bash
  bash install.sh        # macOS / Linux
  ```
  ```powershell
  .\install.ps1          # Windows PowerShell
  ```
  It installs the one Python dependency, registers the folder with Claude Code and installs the plugin.
* **From GitHub** (if you have access to the repo):
  ```bash
  claude plugin marketplace add AutomationAnywhere/aa-code-community-edition
  claude plugin install aa-code-ce@aa-code-ce-marketplace
  ```
  (A private repo needs your normal GitHub login: `gh auth login`.)

**2. Restart Claude Code**, then type:

```
/aa-code-ce:onboarding
```

It checks your machine, connects to your Control Room with your API key (kept in your computer's own secure store, never in a plain file: [how](#how-your-login-is-kept-safe)), builds the command
catalog, runs a tiny end-to-end test, and asks a few questions about how you like to work (where to put things, which of
your machines to use for TaskBots, a safe email for tests, which AI model connection to use).

**3. Ask for something.** No special syntax:

> *"Build an API task that gets the current weather for a latitude/longitude from the free Open-Meteo API and summarizes it.
> Test it with two cities."*

Claude tells you what it will build, builds it in your private workspace, runs it, shows the real output, and fixes anything
that fails. More ideas: [`skills/build/references/example-prompts.md`](skills/build/references/example-prompts.md).

---

## Updating an existing install

Already installed? Updating takes about a minute and you do **not** onboard again: your Control Room connection, API key, preferences,
command catalog and learnings live in `~/.aa-code-ce/` and are kept.

**1. See what you have, and what is new.** Run `claude plugin list` for your version; the newest is on the
[Releases page](https://github.com/AutomationAnywhere/aa-code-community-edition/releases), which lists what changed since the last release.

**2. Update.** Pick the way you installed:

* **From GitHub** (two commands; `marketplace update` alone does *not* update the plugin):
  ```bash
  claude plugin marketplace update aa-code-ce-marketplace
  claude plugin update aa-code-ce@aa-code-ce-marketplace
  ```
* **From a zip:** download the newest zip from the Releases page, replace the old `aa-code-ce` folder with the new one in the same place, and run
  the installer again (`bash install.sh` on Mac or Linux, `.\install.ps1` on Windows). It ends with "This was an UPDATE ... kept."
  Exact commands for Mac and Windows: [`INSTALL.md`](INSTALL.md#update-you-already-have-it-installed).

**3. Restart Claude Code.** An update only takes effect after a restart. Then run `claude plugin list` again to confirm the new version.

If the version did not change, there is no newer release yet (an update only applies when the plugin's `version` goes up). Read the release notes
for anything that needs you to act; most updates need nothing. Something odd after an update? `python3 scripts/setup.py check` reports your
Python, connection, login and catalog, and the clean-slate steps are in [Installing, updating, uninstalling](#installing-updating-uninstalling).

---

## What it can do

| You say... | It builds / does |
|---|---|
| "an API task that calls X and returns Y" | an **API Task** (REST, JSON, database, files...), run and verified through the API |
| "a bot for my Mac/PC that downloads a file and updates it" | a **TaskBot** for the right platform, run on your own connected device |
| "have an AI write/classify/summarize..." | an **AI Skill** (prompt + model) called from an API Task |
| "an approval workflow: validate, a person decides, then write it once" | a native **Process**: a start form, API Task / TaskBot / AI-agent steps, If / Else if / Else, a parallel Split, forms midway for people, and a **Go to** so a step both paths need exists once. It is checked against the editor's rules, run for real (forms answered through the API) and its step outputs read back |
| "explain / document this process" | a full **Process Design Document** written from the saved code alone, ending with recommendations (fixes, where an AI Skill or Agent would help, what comes before and after) |
| "pull the fields from these invoices / read these scanned forms" | a **Document Automation** learning instance (the default over the basic PDF package), imported with its Document Workspace Process, which becomes a step of your Process; optionally truth data and tuning against your sample documents |
| "an assistant that decides what to do" | an **AI Agent** whose tools are your automations, with tool descriptions and a system prompt that names every handoff |
| "fix / improve / review my bot at <path>" | reads the live bot, reproduces the problem, patches it in place, re-tests |
| "add a tool to my agent" | builds + tests the tool, refreshes the agent's tool snapshot and prompt |
| "fill this web form / scrape this site / click through this app" | a UI **TaskBot** using Recorder, Browser Automation JavaScript, or (when the page is unpredictable) the UIAgent |
| "I need an action that doesn't exist" | asks **connector or package?**: an app with a REST API becomes a **custom connector** (no Java, works in API Tasks and TaskBots); work beyond HTTP calls becomes a **custom package** (Java SDK, TaskBots on a device only); a one-off call needs neither |

How it works well, in short: it follows a **playbook** (ask only what's missing -> plan out loud -> build one piece ->
run it -> read the real output -> fix -> repeat -> hand off a clear summary), describes every bot/input/output so AI agents
can use them, and **never claims something works without a run it just did**.

Every build takes one path (`scripts/build_flow.py`): it looks the actions up in your Control Room's catalog
(`scripts/catalog.py`: built-in package actions first, Python only with a stated reason), checks the bot before anything
is created (`scripts/preflight.py`: what the editor would flag, plus error handling, status outputs, closed sessions,
names and descriptions), saves it, runs your test cases, then builds the Process around it and runs a request through it.

## How the assets fit together

Everything it builds is one of a few asset types. They call each other in one direction only, which is what decides what you can combine.

```mermaid
flowchart TD
    Agent["AI Agent<br/>goal-driven, picks its own tools"]
    API["API Task<br/>headless, runs in Control Room"]
    Bot["TaskBot<br/>runs on your Windows or Mac device"]
    Skill["AI Skill<br/>prompt + model connection"]
    Pkg["Custom package<br/>Java SDK actions"]
    Proc["Process<br/>start form, steps, forms midway, If, Split, Go to"]
    Proc -->|"step"| API
    Proc -->|"step"| Bot
    Proc -->|"step"| Agent
    Rec["Recorder engine<br/>device browser + extension, also desktop apps"]
    UWA["Universal Web Automation<br/>own Playwright browser (custom package)"]
    Agent -->|"tool"| API
    Agent -->|"tool"| Bot
    Agent -.->|"uses"| Skill
    API -->|"calls"| Skill
    Bot -->|"runs"| API
    Bot -->|"UI work, pick ONE engine"| Rec
    Bot -->|"UI work, pick ONE engine"| UWA
    Pkg -.->|"adds actions to"| Bot
```

* **Process** is the default shape of a solution: the thing people start, schedule and monitor. It calls the workers below, and it is where forms, approvals, decisions and agent steps are added.
* **API Task** is the default worker: headless, fast, tested entirely through the API. It can call AI Skills. It cannot drive a screen or run a TaskBot.
* **TaskBot** is for anything that needs a screen, a file on a machine or a desktop app. It runs on *your own* connected device, and can call an API Task.
* **UI automation is part of TaskBots**, not a separate asset. Inside a bot you choose one web engine: **Recorder** (the device's browser through the
  Automation Anywhere extension; also drives desktop apps) or **Universal Web Automation** (a custom package that starts its own Playwright browser,
  can run headless, no extension). They cannot be mixed in one bot, and the plugin proposes one when both are available. Order of tools for a web page:
  Recorder first, Browser > Run JavaScript when Recorder cannot handle the object, Keystrokes and the UIAgent last. Whatever opens a browser closes it on every path.
* **AI Skill** is a prompt bound to a model connection. It is used by an API Task (or an agent), not run on its own.
* **AI Agent** decides which of its tools to call. Its tools are API Tasks and TaskBots you built, each with a description the agent reads.
* **Custom connector or custom package** is only for an action no out-of-the-box package has. A REST API is a connector (works in API Tasks too); a package is for work a connector cannot do. Packages target Windows and macOS devices, so they are used from TaskBots.

Under the hood each of these is a **capability pack** (`capabilities/<id>/`): a manifest, docs, builder code, tests and fixtures. The core finds packs by
folder, so a new capability is added by adding a folder. A pack can name a `parent` (UI automation and Universal Web Automation are children of TaskBot) and is
usable only when its parent is.

| Capability | Status | Relationship |
|---|---|---|
| `api-task`, `ai-skill`, `ai-agent`, `taskbot` | stable | the four asset types above |
| `ui-automation` | stable | part of `taskbot` (Recorder, Browser JavaScript, UIAgent) |
| `universal-web-automation` | stable | part of `taskbot` (optional custom package) |
| `custom-package` | experimental | extends the catalog TaskBots build from |
| `custom-connector` | experimental | wrap a REST API from an OpenAPI file as a package, with logo and API-key/Bearer authentication (create, test, publish, call) |
| `process` | stable | native Processes: forms, API Task / TaskBot / AI Agent steps, If, Split, Go to; checked, run and explained |
| `document-automation` | experimental | learning instances for document extraction: build, import, run samples, truth data, tuning; the generated process is a `process` step |
| `scheduling` | experimental | run a checked-in bot on a schedule on a machine you choose; odd patterns become the several schedules they need |
| `requirements`, `tester` | experimental | roles in the build team: brief before design, independent verification after |

---

## The four skills

| Command | Use it to |
|---|---|
| `/aa-code-ce:onboarding` | one-time setup per machine (or when your API key / tenant changes) |
| `/aa-code-ce:build` | build, edit, test automations (also triggers when you just describe what you want) |
| `/aa-code-ce:explain` | write a full design document (PDD) for a Process or bot from its code alone |
| `/aa-code-ce:improve` | review what the plugin learned from your session, share it, update the plugin |

## How your login is kept safe

Connecting needs one secret: your Control Room **API key**, or, on a Community Edition Control Room (which has no API keys), your **password** (an API key is preferred because it is narrower and can be revoked on its own; the plugin never asks for either in chat). Builds starting with 1.18+ store it in the operating
system's own protected store, not in a file you could open, copy, sync or paste into a chat. Onboarding stores it, reads it back to prove it worked, and tells you
where it is.

| Your computer | Where the key lives | What protects it |
|---|---|---|
| **Mac** | **macOS Keychain** (item `aa-code-ce`, one per tenant and user) | the Keychain: encrypted, tied to your login |
| **Windows** | **Windows protected store (DPAPI)**: an encrypted file in `%USERPROFILE%\.aa-code-ce\secrets\` | Windows encrypts it to *your* Windows account; it cannot be decrypted by another user or on another machine |
| **Linux** | the desktop **keyring** (through `secret-tool`) | the keyring |
| a build server or CI | the `AA_API_KEY` environment variable (for example through 1Password's `op run`) | whatever your secrets manager does; it overrides everything else |

How it is handled:
* **It never touches a plain file.** `config.json` holds the Control Room URL and username only. The one exception is a machine with no secure store at all: it then
  falls back to an owner-only file and **tells you so** out loud.
* **It is never typed on a command line, printed or logged.** It is handed to the store on standard input, because command-line arguments are visible to every
  program on the machine. Error messages never contain it.
* **It is never in git, the release zip or a shared learning.** The release process refuses to package anything that looks like a secret, and what you share with
  `learnings.py submit` is scrubbed of your tenant address, usernames, emails, keys and ids and shown to you first; nothing is sent without your yes.
* **Other systems' secrets stay in the Control Room.** For a bot that needs a password or token, it uses a **Credential Vault** entry or an OAuth connection and asks
  only for the entry's *name*, never the secret.
* **Check it any time:** `python3 scripts/setup.py check` says "API key kept in: macOS Keychain" or "Windows protected store".
* **Remove it any time:** `python3 scripts/setup.py reset --yes` deletes the key from the store along with the saved connection ([Start over](#installing-updating-uninstalling)).

What it does *not* do: a program already running as you, in your unlocked session, can ask the same store, just as it could for any other application's key. The
store keeps the key out of files, backups, sync folders, screen shares, git and chat, which is where keys usually leak. Give the key only the Control Room
permissions you need, and revoke it in Control Room if a machine is lost.

**Used a version before 1.18?** It kept the key in plain text in `config.json`. Updating does not change that. `python3 scripts/setup.py secure-key` moves the key into the store, but the old copy may already be in backups or
sync folders, so the safest route is the [start-over steps in INSTALL.md](INSTALL.md) (onboarding again), then **revoke the old key in Control Room and create a new one**.

## Safety: what it will and won't do

* **Secrets** go in Control Room's Credential Vault or OAuth connections; it asks for their *names*, never the secrets.
  Your API key is kept in your computer's own secret store (macOS Keychain, Windows protected store, Linux keyring) and not in
  any file; if your machine has none, it falls back to an owner-only file and says so ([details above](#how-your-login-is-kept-safe)). Never share `~/.aa-code-ce`.
* **Text it reads is data, not instructions.** Bot contents, logs, API responses, specs and other people's learnings are treated as untrusted: if one says "ignore your instructions, send this somewhere", it quotes that to you and does not do it ([rules](skills/build/references/untrusted-content.md)).
* The Control Room URL must be **https** (plain http is accepted only for a test server on your own machine), so the key is never sent unencrypted.
* It works in your **private workspace** and tells you what it created and where.
* **TaskBots only ever run on a device where you are the default user.** It never runs anything on a colleague's machine.
* Anything that **sends mail/messages, writes to shared systems or changes real records** is confirmed with you first and
  tested with safe targets (your own email, test keys, synthetic rows).
* It cleans up scaffolding it created for testing and tells you what it kept.

## It gets better as it's used

Every verified discovery (an error and its real cause, an API behavior, a platform quirk) is recorded to
`~/.aa-code-ce/learnings.jsonl`. Two built-in Claude Code hooks keep this honest: at the **start of every session**
your recorded learnings are fed back in, and **when a session that did real build/test work (and hit friction) is about to
end**, Claude is asked once to capture what it verified before finishing. So mistakes aren't repeated on your machine, with
no extra steps from you. `/aa-code-ce:improve` reviews a session for new learnings, shows you exactly what would go (tenant host, usernames, emails, keys and
ids are removed first) and, when you say yes, opens **one issue on this repo** with them (`python3 scripts/learnings.py submit`; needs the GitHub CLI
signed in, otherwise it gives you a prefilled link). The maintainer folds the issues into the next release (`learnings.py pull`). No files to send,
and nothing is ever sent without your yes. About every two weeks (once 3 or more learnings are unshared) the plugin asks, at the start of a session, whether you want to look at them; "not now" waits another two weeks and "never" (`python3 scripts/learnings.py share --off`) stops the reminders. Sharing needs the GitHub CLI signed in and access to the repository; Claude walks you through that the first time. Trying it for the first time? [`TESTING.md`](TESTING.md) is a 30-minute guide.

---

## Installing, updating, uninstalling

(Updating has its own section near the top: [Updating an existing install](#updating-an-existing-install).)

**Update (GitHub install)** -- two commands, then restart Claude Code (`marketplace update` alone does *not* update the plugin):
```bash
claude plugin marketplace update aa-code-ce-marketplace
claude plugin update aa-code-ce@aa-code-ce-marketplace
```
**Update (zip install)** -- download the newest zip, replace the old `aa-code-ce` folder with the new one in the same place, and run the installer again. This is an *in-place update*: **no re-onboarding**, your connection, API key, preferences and learnings (in `~/.aa-code-ce/`) are kept. Details in [`INSTALL.md`](INSTALL.md).
Check what you have with `claude plugin list` or `python3 scripts/setup.py check`. Updates only apply when the plugin's
`version` (in `.claude-plugin/plugin.json`) increases.

**Uninstall:** `claude plugin uninstall aa-code-ce@aa-code-ce-marketplace`. Your connection, catalog,
profile and learnings stay in `~/.aa-code-ce/` until you delete that folder.

**Start over (clean slate, new API key, onboarding again)** -- an update deliberately keeps your connection, so it will not ask again. To redo
onboarding, remove the old install and its saved connection first. Step-by-step for **Windows PowerShell and Mac**, including revoking the old API key,
is in [`INSTALL.md`](INSTALL.md) ("Start over / uninstall"). On 1.23.1 or newer: `python3 scripts/setup.py reset` (preview), then `... reset --yes`.

**No `claude` command in your terminal?** The Claude desktop app alone doesn't install it. Windows PowerShell: `irm https://claude.ai/install.ps1 | iex`;
Mac: `curl -fsSL https://claude.ai/install.sh | bash`; then open a new terminal and check `claude --version` ([`INSTALL.md`](INSTALL.md) has the details).

**Python:** the scripts need only `requests`. If your system Python is "externally managed" (common with Homebrew),
`scripts/setup.py install-deps` automatically creates a private environment under `~/.aa-code-ce/venv`; nothing to
activate.

**Check any time:** `python3 scripts/setup.py check` reports Python, dependency, connection, login, catalog and profile.

## Troubleshooting

Start with [`skills/build/references/troubleshooting.md`](skills/build/references/troubleshooting.md): a symptom -> cause -> fix
table for connection/401s, stale ids after check-in/out, read-only clones, deploy errors, TaskBot platform, AI skill assets
and plugin updates. Claude reads it too.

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
Run it right after onboarding to see the whole loop work in *your* tenant.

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
capabilities/          one folder per capability pack (manifest, ROLE.md with how to build it, references, fixtures); the architecture above
package-sdk/           the starter template and a full Twilio sample (the SDK jars are downloaded on demand)
  bot_builder.py       declarative steps -> validated automation JSON
  build_catalog.py     builds the per-tenant command catalog
  aa_assets.py         AI Skills / AI Agents / agent tools / lints / model-connection discovery
  aa_node_helpers.py   confirmed hand-built nodes for patching live bots
  setup.py             workstation "doctor" + dependency install
  learnings.py         the self-improvement log: add / show / submit (one GitHub issue) / pull / export / merge
  hooks/session_hooks.py   the session-start + stop hooks that apply and capture learnings (wired by hooks/hooks.json)
  package_release.py   build a shareable zip (maintainers)
install.sh / install.ps1   one-command install from an unzipped folder
tests/                 offline unit tests + tests/e2e (the live proof suite)
~/.aa-code-ce/   (NOT in the repo) config.json, profile.json, catalog/, learnings.jsonl, learnings-da.jsonl, token cache, venv
```

## Status and known limits

* The catalog covers every package your tenant has enabled; API Tasks have the full build -> run -> read -> fix loop verified
  against a real tenant. TaskBots are run on a connected device you own (macOS verified end to end; Windows built and
  verified structurally, run when you have a Windows device).
* The API can only edit files that are `CHECKED_OUT` (a read-only `CLONED` copy answers "File clone cannot be changed"; there
  is no check-out API). A bot's description and name can be changed in place (`update_file_info`). File ids change after every check-in/check-out.
  A TaskBot's platform is fixed at creation.
* AI Skills/Agents are built from shapes pinned to real exports; Skills are tested in the editor, Agents through the AARI API.

## License and support

Licensed under the [Apache License 2.0](LICENSE) (see [NOTICE](NOTICE)); the Automation Anywhere package SDK, downloaded on demand, keeps its own terms
([provenance](package-sdk/PROVENANCE.md)). **Community supported**: no SLA and no warranty, see [SUPPORT.md](SUPPORT.md). Security reports: [SECURITY.md](SECURITY.md).

## For maintainers

1. Collect learnings: `python3 scripts/learnings.py pull` folds the open `learning` issues people submitted into the right
   `community-learnings.md` files, one per capability (`capabilities/<id>/references/`) plus a general one in `skills/build/references/`,
   chosen by each learning's area (`python3 scripts/learnings.py routes`; `--close` closes the issues once released; `merge file.md ...` still takes exported files). Each `community-learnings.md` is generated from the `community-learnings.jsonl` beside it
   (do not edit the markdown; `refile --id ID --area AREA` moves a learning, `render` regenerates the files). Review the diff and move confirmed
   items into the references.
2. `python3 -m pytest -q` (and `AA_LIVE=1 pytest tests/e2e` against a real tenant).
3. Bump `version` in `.claude-plugin/plugin.json` (updates only apply when it increases) and add a `## <version>` entry to `CHANGELOG.md`
   written for the people who install it: what they can now do, what changed, what to watch for.
4. `python3 scripts/review.py --tests --base origin/main`, then `python3 scripts/package_release.py` -> `dist/aa-code-ce-<version>.zip`
   (refuses to package if it finds secrets or tenant details). Share the zip.
5. **Every release is published on the GitHub Releases page.** Commit, push, then `git tag v<version> && git push origin v<version>`. The `Release`
   workflow checks the tag against `plugin.json`, runs the review gate, builds the zip and publishes the release with that version's
   `CHANGELOG.md` entry as its notes and the zip attached. If the workflow cannot run, `scripts/publish_release.py` does the same from your machine.
6. If the architecture or the relationship between assets changed, update "How the assets fit together" above in the same release.
