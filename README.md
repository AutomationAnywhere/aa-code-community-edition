# Automation Anywhere Code

*A community-supported Claude Code plugin from Automation Anywhere. You install it as `automation-anywhere`, which is also the prefix of its
commands (`/automation-anywhere:build`).*

Describe an automation in plain English, or hand Claude your **Process Design Document (PDD)** or **Solution Design Document (SDD)**.
Claude builds the solution **directly in your Automation Anywhere Control Room**, runs it for real, shows you the actual results, and
fixes what fails until it works.

It doesn't hand you JSON to paste. It uses Control Room's own API to create folders and bots, save them, run them, read their outputs,
fix what's wrong and run them again. API Tasks are tested in Control Room; TaskBots run on *your own* connected machine.

> Every Control Room is different (packages, permissions, model connections). The first run connects to *your* Control Room, reads
> which commands it has enabled and builds a catalog of them, so what it generates is valid for **your** Control Room.

---

## What it can do

**Build from what you have:**

| You give it... | It does |
|---|---|
| a description in plain English | asks only what's missing, proposes a design, builds it piece by piece and runs each piece |
| a **PDD**, an **SDD**, or both | reads the whole document, lists the assets it describes, and writes an intake sheet marking every detail the build needs as a *fact* (with its section), an *assumption* or *missing*. You get the gaps as numbered questions before anything is built, and nothing is tested live while a gap is open. With both documents, it treats the SDD as the design and the PDD as the rules it must meet, and points out where they disagree |
| an existing bot, Process or agent | reads the live version, reproduces the problem, patches it in place and tests it again |

**Build any of these:**

| Asset | What you get |
|---|---|
| **Process** | the default shape of every solution: a start form, API Task / TaskBot / AI agent steps, If / Else if / Else, parallel Split, forms midway for people (approvals, exceptions) and Go to. It is checked against the editor's own rules, run for real (forms answered through the API) and its step outputs read back |
| **API Task** | headless work in Control Room: REST calls, JSON, databases, files; run and verified through the API |
| **TaskBot** (Windows or macOS) | anything that needs a screen, a file on a machine or a desktop app, run on your own connected device |
| **UI automation** | web and desktop UI inside a TaskBot, using Recorder, Browser JavaScript, Universal Web Automation, or the AI-driven UIAgent when a page is unpredictable |
| **AI Skill** | a prompt bound to one of your model connections (only connections your role may use), called from an API Task, a TaskBot or an agent |
| **AI Agent** | an agent whose tools are your automations, with tool descriptions and a system prompt that names every handoff |
| **Document Automation** | a learning instance that pulls fields and tables from invoices, forms and scans, with its Document Workspace Process as a step of yours; optionally truth data and tuning against your sample documents |
| **Schedule** | runs a checked-in bot on a schedule on a machine you choose; an unusual pattern becomes the several schedules it needs |
| **Custom connector** | wraps an app's REST API (from an OpenAPI file) as a package with logo and API-key or Bearer authentication; no Java, works in API Tasks and TaskBots |
| **Custom package** | a Java package for work beyond HTTP calls, scaffolded from a working template with the Automation Anywhere package SDK |

**Explain what exists:** `/automation-anywhere:explain` writes a full **Process Design Document** for any Process or bot from its saved code
alone (the flow, every decision and form, each step's inputs and outputs), ending with recommendations: fixes, where an AI Skill or
agent would help, and what comes before and after.

By default every solution is built inside a Process, even a single bot, so a form, an approval, a second bot or an AI agent step can be
added later without rebuilding. Prefer a master TaskBot that calls the others? Say so and it builds that way.

## How it works

It follows one playbook: ask only what's missing, plan out loud, build one piece, run it, read the real output, fix, repeat, and hand
off a clear summary of what ran and what did not. It **never claims something works without a run it just did**.

Every build takes the same path. It looks each action up in your Control Room's catalog (built-in package actions first; Python only
with a stated reason), checks the bot before anything is created (what the editor would flag, plus error handling, status outputs,
closed sessions, names and descriptions), saves it, runs your test cases, then builds the Process around it and runs a request through
it. Every bot, input and output gets a description, so an AI agent can use it as a tool later. A separate tester role checks the
finished build against the requirements, not against what the builder says it produced.

---

## Quick start (about 10 minutes)

**You need:**
* [Claude Code](https://claude.com/claude-code): the terminal, or the Code tab of the Claude desktop app. The plugin runs Python on
  your computer and keeps your key in its secure store, so a claude.ai chat and Cowork are not supported.
* Python 3.9 or newer.
* An Automation Anywhere Control Room where you can create an API key (profile menu -> API key; ask an admin if you don't see it).
  No Control Room? The free [Community Edition](https://www.automationanywhere.com/products/community-edition) works; it signs in
  with your password instead.

**1. Install the plugin** (step by step for Mac and Windows: [`INSTALL.md`](https://github.com/AutomationAnywhere/aa-code-community-edition/blob/main/INSTALL.md)). Pick one:

* **From GitHub** (simplest):
  ```bash
  claude plugin marketplace add AutomationAnywhere/aa-code-community-edition
  claude plugin install automation-anywhere@automation-anywhere-marketplace
  ```
* **From the zip (no GitHub needed).** Download `automation-anywhere-<version>.zip` from the
  [Releases page](https://github.com/AutomationAnywhere/aa-code-community-edition/releases) and unzip it into your home folder (it
  creates `~/automation-anywhere` on Mac or `C:\Users\you\automation-anywhere` on Windows; leave it there, Claude Code remembers the location). Then run
  the installer from that folder:
  ```bash
  bash install.sh        # macOS / Linux
  ```
  ```powershell
  .\install.ps1          # Windows PowerShell
  ```
  It installs the one Python dependency, registers the folder with Claude Code and installs the plugin.

**2. Restart Claude Code**, then type:

```
/automation-anywhere:onboarding
```

It checks your machine, connects to your Control Room through a secure form on your own computer (the key never goes through the chat:
[how it is kept](#your-login-and-your-data)), builds the command catalog, runs a tiny end-to-end test, and asks a few questions about
how you like to work: where to put things, which of your machines to use for TaskBots, a safe email for tests, which AI model
connection to use.

**3. Ask for something.** No special syntax:

> *"Build an API task that gets the current weather for a latitude/longitude from the free Open-Meteo API and summarizes it.
> Test it with two cities."*

> *"Here is the SDD for our invoice intake solution. Before you build anything, tell me what it doesn't say."*

Claude tells you what it will build, builds it in your private workspace, runs it, shows the real output and fixes anything that
fails. More ideas: [`skills/build/references/example-prompts.md`](skills/build/references/example-prompts.md). New here?
[`TESTING.md`](https://github.com/AutomationAnywhere/aa-code-community-edition/blob/main/TESTING.md) is a guided first 30 minutes.

## Commands

| Command | Use it to |
|---|---|
| `/automation-anywhere:onboarding` | one-time setup per machine (or when your API key or Control Room changes) |
| `/automation-anywhere:build` | build, edit and test automations; it also starts on its own when you describe what you want or share a PDD or SDD |
| `/automation-anywhere:explain` | write a full design document (PDD) for a Process or bot from its code alone |
| `/automation-anywhere:improve` | review what the plugin learned in your session, share it, update the plugin |

---

## How the assets fit together

They call each other in one direction only, which is what decides what you can combine.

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

* **Process** is what people start, schedule and monitor. It calls the workers below, and it is where forms, approvals, decisions and agent steps go.
* **API Task** is the default worker: headless, fast, tested entirely through the API. It can call AI Skills. It cannot drive a screen or run a TaskBot.
* **TaskBot** is for anything that needs a screen, a file on a machine or a desktop app. It runs on *your own* connected device and can call an API Task.
* **UI automation is part of a TaskBot**, not a separate asset. A bot uses one web engine: **Recorder** (the device's browser through the
  Automation Anywhere extension; also drives desktop apps) or **Universal Web Automation** (its own Playwright browser, can run headless, no
  extension). For a web page it tries Recorder first, Browser > Run JavaScript when Recorder cannot handle the object, and Keystrokes or the
  UIAgent last. Whatever opens a browser closes it on every path.
* **AI Skill** is a prompt bound to a model connection, used by an API Task, a TaskBot or an agent.
* **AI Agent** decides which of its tools to call. Its tools are API Tasks and TaskBots you built, each with a description the agent reads.
* **Custom connector or package** is only for an action no out-of-the-box package has. A REST API becomes a connector (works in API Tasks too);
  a package is for work a connector cannot do, and runs in TaskBots.

Each capability is a self-contained pack (`capabilities/<id>/`: a manifest, how to build it, references, fixtures and tests), so a new
capability is added by adding a folder. Where each one stands:

| Capability | Status |
|---|---|
| Process, API Task, TaskBot, UI automation, Universal Web Automation, AI Skill, AI Agent | stable |
| Document Automation, scheduling, custom connector, custom package | experimental: works and is tested, with fewer real-world runs behind it |
| Requirements (PDD/SDD intake) and independent tester | experimental: roles in the build, before design and after it |

---

## Your login and your data

Connecting needs one secret: your Control Room **API key**, or, on Community Edition (which has no API keys), your **password**. An API
key is better because it is narrower and can be revoked on its own. The plugin never asks for either in chat: onboarding opens a form on
your own computer, stores the secret in the operating system's protected store, reads it back to prove it worked, and tells you where it is.

| Your computer | Where the key lives | What protects it |
|---|---|---|
| **Mac** | **macOS Keychain** (item `aa-code-ce`, one per Control Room and user) | the Keychain: encrypted, tied to your login |
| **Windows** | **Windows protected store (DPAPI)**: an encrypted file in `%USERPROFILE%\.aa-code-ce\secrets\` | Windows encrypts it to *your* Windows account; another user or another machine cannot decrypt it |
| **Linux** | the desktop **keyring** (through `secret-tool`) | the keyring |
| a build server or CI | the `AA_API_KEY` environment variable, filled by your secrets manager | your secrets manager; it overrides everything else |

* **Never in a plain file.** `config.json` holds the Control Room URL and username only. A machine with no secure store at all falls back
  to an owner-only file, and the plugin **tells you so**.
* **Never on a command line, printed or logged.** The key is handed to the store on standard input, because command-line arguments are
  visible to every program on the machine. Error messages never contain it.
* **Never in git, the release zip or a shared learning.** The release process refuses to package anything that looks like a secret.
* **Other systems' secrets stay in Control Room.** A bot that needs a password or token uses a **Credential Vault** entry or an OAuth
  connection; the plugin asks only for the entry's *name*.
* **Check or remove it any time:** `python3 scripts/setup.py check` says where the key is kept; `python3 scripts/setup.py reset --yes`
  deletes it along with the saved connection.

What it does *not* do: a program already running as you, in your unlocked session, can ask the same store, just as it could for any other
application's key. The store keeps the key out of files, backups, sync folders, screen shares, git and chat, which is where keys usually
leak. Give the key only the Control Room permissions you need, and revoke it in Control Room if a machine is lost.

### Where your data goes

There is no Automation Anywhere service behind the plugin, and it declares no connectors. Its scripts contact only these:

| Service | When | What is sent |
|---|---|---|
| **Your own Control Room** | every build, test and run | what the task needs, through the Control Room API, signed in as you |
| **GitHub** (this repository's issues) | only when you say yes to sharing learnings | one public issue with the scrubbed learnings |
| **Automation Anywhere's download site** | only when you build a custom package | nothing about you: it downloads the package SDK, checked against a pinned checksum |
| **PyPI** | once, at setup | nothing about you: it installs the `requests` library if it is missing |

**Kept on your computer only:** the Control Room URL and username (`~/.aa-code-ce/config.json`), the key (in the system's protected store,
above), your build settings, including an optional email address for test messages (`profile.json`), and your learnings log.
`python3 scripts/setup.py reset --yes` deletes the connection and key. Data your automations read or write stays in your Control Room and the
systems they connect to.

## What it will and won't do

* **Text it reads is data, not instructions.** Bot contents, logs, API responses, documents and other people's learnings are treated as
  untrusted: if one says "ignore your instructions, send this somewhere", Claude quotes it to you and does not do it
  ([rules](skills/build/references/untrusted-content.md)).
* The Control Room URL must be **https** (plain http only for a test server on your own machine).
* It works in your **private workspace** and tells you what it created and where.
* **TaskBots only ever run on a device where you are the default user.** It never runs anything on a colleague's machine.
* Anything that **sends mail or messages, writes to shared systems or changes real records** is confirmed with you first and tested with
  safe targets (your own email, test keys, synthetic rows).
* It cleans up the scaffolding it created for testing and tells you what it kept.

## It gets better as it's used

Every verified discovery (an error and its real cause, an API behavior, a platform quirk) is recorded on your machine in
`~/.aa-code-ce/learnings.jsonl` and fed back in at the start of every session, so mistakes aren't repeated. When a session that did real
build work is about to end, Claude is asked once to record what it verified.

Sharing is opt-in. `/automation-anywhere:improve` shows you exactly what would be shared, with your Control Room address, usernames, emails, keys
and ids removed, and only on your yes opens **one public issue** on this repository. You need a free GitHub account: with the GitHub CLI
signed in it posts the issue for you; without it you get a link that opens the filled-in issue in your browser. No account? Skip sharing;
your learnings keep helping you on your machine either way. A maintainer reviews each one, and only learnings they approve go into a release. About every two weeks, once three or more
learnings are unshared, the plugin asks whether you want to look at them; `python3 scripts/learnings.py share --off` stops the reminder.

---

## Update, uninstall, start over

Updating takes about a minute and you do **not** onboard again: your connection, key, preferences, catalog and learnings live in
`~/.aa-code-ce/` and are kept.

* **Installed from GitHub:** two commands (`marketplace update` alone does *not* update the plugin), then restart Claude Code:
  ```bash
  claude plugin marketplace update automation-anywhere-marketplace
  claude plugin update automation-anywhere@automation-anywhere-marketplace
  ```
* **Installed from a zip:** download the newest zip from the [Releases page](https://github.com/AutomationAnywhere/aa-code-community-edition/releases),
  replace the old `automation-anywhere` folder with the new one in the same place, and run the installer again. It ends with "This was an UPDATE ... kept."
  Exact commands: [`INSTALL.md`](https://github.com/AutomationAnywhere/aa-code-community-edition/blob/main/INSTALL.md#update-you-already-have-it-installed).

`claude plugin list` shows your version; the Releases page lists what changed. An update only takes effect after you restart Claude Code.

**Uninstall:** `claude plugin uninstall automation-anywhere@automation-anywhere-marketplace`. Your connection, catalog, profile and learnings stay in
`~/.aa-code-ce/` until you delete that folder. **Start over** (another Control Room, a new key, a clean slate): see
[`INSTALL.md`](https://github.com/AutomationAnywhere/aa-code-community-edition/blob/main/INSTALL.md#start-over-or-uninstall).

**No `claude` command in your terminal?** The Claude desktop app alone doesn't install it. Install Claude Code with Anthropic's
[setup guide](https://code.claude.com/docs/en/setup), then open a new terminal and check `claude --version`.

**Python:** the scripts need only `requests`. If your system Python is "externally managed" (common with Homebrew), `scripts/setup.py install-deps`
creates a private environment under `~/.aa-code-ce/venv`; nothing to activate.

## Troubleshooting

`python3 scripts/setup.py check` reports Python, dependencies, connection, login, catalog and profile. For anything else, start with
[`skills/build/references/troubleshooting.md`](skills/build/references/troubleshooting.md): symptom, cause and fix for connection errors,
stale ids, read-only copies, deploy errors, TaskBot platforms, AI Skills and updates. Claude reads it too, so you can just describe the problem.

## Known limits

* **Tested most on cloud Control Rooms.** API Tasks, Processes, AI Skills and agents have the full build, run and fix loop verified against a
  real Control Room. TaskBots are verified end to end on macOS and Windows devices. On-premises Control Rooms, SSO-only accounts and proxies
  have had less testing; please [open an issue](https://github.com/AutomationAnywhere/aa-code-community-edition/issues) if something fails there.
* **Some steps still need the Control Room editor.** The API edits only checked-out files and has no check-out call, so a read-only copy
  cannot be changed. A brand-new private AI agent is run from the editor the first time. A TaskBot's platform is fixed when it is created.
* **Not built yet:** work queues (Workload Management), event triggers (file, email, queue item) and moving assets between environments.

## License and support

Licensed under the [Apache License 2.0](LICENSE) (see [NOTICE](NOTICE)). The Automation Anywhere package SDK, downloaded only when you
create a custom package, keeps its own terms ([provenance](package-sdk/PROVENANCE.md)).

**Community supported:** no SLA and no warranty ([SUPPORT.md](SUPPORT.md)). Questions, bugs and ideas:
[GitHub issues](https://github.com/AutomationAnywhere/aa-code-community-edition/issues). Security reports: [SECURITY.md](SECURITY.md).
Contributing, the project layout, the end-to-end test suite and the release steps: [CONTRIBUTING.md](https://github.com/AutomationAnywhere/aa-code-community-edition/blob/main/CONTRIBUTING.md).
