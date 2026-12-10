# Your first 30 minutes with Automation Anywhere Code

A guided first run. You do not need to read any code. You need Claude Code, Python 3.9+ and an Automation Anywhere Control Room
(an API key, or your password on the free Community Edition). Sharing what you learned at the end is optional and needs the
[GitHub CLI](https://cli.github.com) signed in once (`gh auth login`, a free GitHub account is enough).

## 1. Install and connect (5-10 minutes)
* **No `claude` command in your terminal?** (Only the Claude desktop app is installed.) Install Claude Code first: Windows PowerShell
  `irm https://claude.ai/install.ps1 | iex`, Mac `curl -fsSL https://claude.ai/install.sh | bash`, then open a **new** terminal and check `claude --version`.
  Details: [`INSTALL.md`](INSTALL.md) "Install Claude Code (the terminal command)".
* **Had an older version?** Do the clean uninstall in [`INSTALL.md`](INSTALL.md) ("Start over / uninstall") and revoke your old API key, so onboarding runs again.
  An update alone keeps the old connection and skips it.
* Then follow [`README.md`](README.md) "Quick start" (or [`INSTALL.md`](INSTALL.md)), restart Claude Code, and run `/aa-code-ce:onboarding`.

## 2. Try three things (about 8 minutes each)
Use your **private** workspace. Everything is created under `Bots\Claude`; nothing is checked in, scheduled or sent to anyone.

1. **A small API Task.** *"Build an API task that looks up the current weather for a latitude/longitude from the free Open-Meteo API and says whether it is above 20 degrees. Test it with two cities."*
   Look for: it tells you the plan first, runs it, shows real output, and fixes what fails without you.
2. **A Process with a person in the middle.** *"Build a process for approving a purchase request: a start form (item, amount, requester), an automatic check that flags anything over 1000, a review form for the flagged ones with Approve and Reject, then a step that records an approved request exactly once whether or not it was reviewed. Run it for a small and a large amount and answer the form for me."*
   Look for: a Go to (the record step exists once), the form answered through the API, a run for each path with the real step list and outputs.
3. **Explain it back.** *"/aa-code-ce:explain the process you just built."*
   Look for: a design document that matches what you asked for, ends in recommendations, and flags what it noticed (a failure nobody tests, a form that goes to the requester, mock data).

Stretch (optional): *"Add an AI agent step that writes a one-paragraph risk summary for the reviewer."*, or hand the design document to a fresh Claude session and ask it to rebuild the process from the document alone.

## 3. Share what you learned (optional, 2 minutes)
Run `/aa-code-ce:improve`. It lists what it learned, shows you **exactly** what would be sent (tenant host, usernames, emails and keys are
removed first) and, only when you say yes, opens one **public** issue on this repo, so read the preview for customer or project names too. Add a sentence on what worked and what annoyed you: that is the most useful part.
If `gh` is not set up it saves the text and gives you a link to paste into a browser instead.

## What to tell us even if nothing broke
Open an issue on the [GitHub repository](https://github.com/AutomationAnywhere/aa-code-community-edition/issues) (or add it to your learnings
note above). It is public, so leave out keys, tenant addresses and customer data.

* Where you had to explain something twice, or Claude asked a question it should not have needed.
* Anything that took more than two attempts.
* Anything it claimed worked that you saw was wrong.
