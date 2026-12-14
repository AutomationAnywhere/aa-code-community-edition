# Install: Automation Anywhere Code (automation-anywhere)

Build, test and fix Automation Anywhere automations by just describing them. Claude works directly in **your** Control Room.
Setup takes about 10 minutes, once. You do **not** copy files into any Claude folder -- the installer does the wiring.

## First install, or update?

| You are... | Do this | Onboarding again? |
|---|---|---|
| **New** (never installed this) | Follow **Install** below, then run `/automation-anywhere:onboarding` once | Yes, once |
| **Updating** (already installed an earlier version) | Follow **Update** at the bottom -- about a minute | **No.** Your Control Room connection, API key, preferences, catalog and learnings are kept |
| **Starting over** (a clean slate, another Control Room or a new API key) | Follow **Start over or uninstall** below, then install again | Yes -- that is the point |

Your settings live in `~/.aa-code-ce/` (Windows: `%USERPROFILE%\.aa-code-ce\`), *outside* the plugin, and the
installer never touches them. Updating replaces only the plugin itself.

## Before you start (both Mac and Windows)

1. **Claude Code in a terminal.** Test it: open a *new* Terminal (Mac) or PowerShell (Windows) window and type `claude --version`. It should
   print a version number. If it doesn't, follow **Install Claude Code (the terminal command)** right below -- it takes two minutes.
2. **Python 3.9 or newer.** Check: `python3 --version` (Mac) or `python --version` (Windows). Macs come with 3.9, which is fine.
   If missing: <https://www.python.org/downloads/> (Windows: tick **"Add python.exe to PATH"** in the installer). If you just
   installed Python, **open a new Terminal / PowerShell window** -- old windows keep using the old one. The installer searches
   for the newest Python on your machine, so it will find it either way.
3. **An Automation Anywhere Control Room** and your sign-in for it. No Control Room? The free
   [Community Edition](https://www.automationanywhere.com/products/community-edition) works: sign up there and use its URL, your username and your password.
4. **A Control Room API key** (any other Control Room). In Control Room: your profile menu (top right) -> API key / "Generate API key". Don't see it?
   Ask a Control Room admin to grant "generate API key" or to create one for you. Keep it private; you'll enter it once in a secure
   form that opens on your own computer (never in the chat), and it's stored only there.
5. Your **Control Room URL** (like `https://yourcompany.cloud.automationanywhere.digital`) and **username**.

It is built for **Claude Code** (the terminal, or the Code tab of the Claude desktop app): it runs Python on your computer and keeps the key
in your computer's own secure store. A claude.ai chat and Cowork are not supported.

## Install Claude Code (the terminal command)

**The Claude desktop app is not enough.** It has a Code tab, but installing the desktop app does **not** give you the `claude` command in
Terminal/PowerShell, and the installer below needs that command. If `claude --version` says "not recognized" or "command not found",
install Claude Code itself. You need a paid Claude plan (Pro, Max, Team or Enterprise) or a Console account to sign in.
Do the section for your computer; the two are equivalent.

### Windows

1. Open **PowerShell**: press the Windows key, type "PowerShell", press Enter. The prompt starts with `PS C:\`. No Administrator needed.
2. Follow the Windows steps in Anthropic's [Claude Code setup guide](https://code.claude.com/docs/en/setup). It gives the one command to paste, and other ways to
   install if you prefer them.
3. **Close the window and open a new PowerShell window** (an old window does not see the new command).
4. Check it: `claude --version` prints a version number.
5. Run `claude` once, follow the browser prompts to sign in, then type `/exit`.
6. Optional: install [Git for Windows](https://git-scm.com/downloads/win). Claude Code works without it but uses Git Bash for some commands when it is there.

*Still "not recognized" in a new window?* The install folder is not on your PATH. Press the Windows key, search *"environment variables"* ->
*Edit environment variables for your account* -> select **Path** -> **Edit** -> **New** -> add `C:\Users\<you>\.local\bin` -> OK, then open a new PowerShell.

### Mac

1. Open **Terminal**: press Cmd+Space, type "Terminal", press Enter.
2. Follow the macOS steps in Anthropic's [Claude Code setup guide](https://code.claude.com/docs/en/setup). It gives the one command to paste, and other ways to
   install if you prefer them.
3. **Close the window and open a new Terminal window** (an old window does not see the new command).
4. Check it: `claude --version` prints a version number.
5. Run `claude` once, follow the browser prompts to sign in, then type `/exit`.

*Still "command not found" in a new window?* The install folder is not on your PATH. Run these, then open a new Terminal window and check again:
```bash
ls ~/.local/bin/claude                                        # should print a path
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc
claude --version
```
(If your Mac uses bash instead of zsh, use `~/.bash_profile` instead of `~/.zshrc`.)

Anything else, on either system: <https://code.claude.com/docs/en/troubleshoot-install>.

## Install from GitHub (simplest)

With Claude Code installed, run these two commands in any terminal (Mac Terminal or Windows PowerShell), then **quit Claude Code
completely and reopen it**:

```bash
claude plugin marketplace add AutomationAnywhere/aa-code-community-edition
claude plugin install automation-anywhere@automation-anywhere-marketplace
```

Then go to [First run](#first-run-both). The first time a script needs the `requests` library, onboarding installs it for you.
Can't reach GitHub from your machine, or your company blocks it? Use the zip below instead.

## Install from the zip (no GitHub needed)

Download `automation-anywhere-<version>.zip` from the [Releases page](https://github.com/AutomationAnywhere/aa-code-community-edition/releases).

### Where to put the folder (read this first)

The zip contains one folder, `automation-anywhere`. Claude Code **remembers the location of that folder** and reads the plugin from
it, so it must stay where you put it. That's all "permanent" means: *pick a spot now and never move or delete the folder afterwards.*

**Use your home folder** -- the simplest choice, and the commands below do it for you:

| | Put it here | Don't put it here |
|---|---|---|
| Mac | `/Users/<you>/automation-anywhere` (shown as `~/automation-anywhere`) | Downloads, Desktop, or anywhere you tidy up |
| Windows | `C:\Users\<you>\automation-anywhere` (shown as `$HOME\automation-anywhere`) | Downloads, Desktop, or an OneDrive-synced folder |

Never run the installer from *inside* the zip or from Downloads. If you ever move the folder, just run the installer again from the
new location.

### macOS

Open the **Terminal** app (press Cmd+Space, type "Terminal", Enter) and paste these lines **one block at a time**. Replace the zip's
file name if yours differs (check with `ls ~/Downloads | grep automation-anywhere`):

```bash
cd ~
unzip ~/Downloads/automation-anywhere-3.0.0.zip      # creates the folder ~/automation-anywhere
bash ~/automation-anywhere/install.sh
```
(Use the full path on the last line and don't `cd` into the folder first: a Terminal window parked inside a folder that was
moved or replaced stops working with "getcwd ... Operation not permitted".)

* Already double-clicked the zip and have a folder in Downloads? Move it instead of unzipping:
  `mv ~/Downloads/automation-anywhere ~/automation-anywhere`, then run the last line.
* If macOS blocks it as "unverified", run `xattr -dr com.apple.quarantine ~/automation-anywhere` once, then run `bash ~/automation-anywhere/install.sh` again.

When it prints **Done**, **quit Claude Code completely and reopen it**.

### Windows

Open **PowerShell** (press the Windows key, type "PowerShell", Enter) and paste these lines **one block at a time**. Replace the zip's
file name if yours differs:

```powershell
cd $HOME
Unblock-File $HOME\Downloads\automation-anywhere-3.0.0.zip
Expand-Archive $HOME\Downloads\automation-anywhere-3.0.0.zip -DestinationPath $HOME     # creates C:\Users\<you>\automation-anywhere
powershell -ExecutionPolicy Bypass -File $HOME\automation-anywhere\install.ps1
```

* Already unzipped it somewhere else (Downloads, Desktop)? Move it instead:
  `Move-Item $HOME\Downloads\automation-anywhere $HOME\automation-anywhere`, then run the last line.
* The last line only affects this one script (it doesn't change your computer's security settings).

When it prints **Done**, **quit Claude Code completely and reopen it**.

## First run (both)

In Claude Code type:

```
/automation-anywhere:onboarding
```

Claude will check your machine, open a secure form for your Control Room URL, username and API key (the key never goes through the chat), connect, learn what's enabled in your
Control Room, run one tiny test, and ask a few quick questions about how you like to work. Then just ask for something:

> *"Build an API task that gets the current weather for a latitude/longitude from the free Open-Meteo API and summarizes it.
> Test it with two cities."*

More ideas: `skills/build/references/example-prompts.md`.

## Where does everything go?

| What | Where | Notes |
|---|---|---|
| The folder you ran the installer from | `~/automation-anywhere` (Mac) / `C:\Users\<you>\automation-anywhere` (Windows) | **Keep it where it is.** Claude Code remembers this location. If you move or delete it, run the installer again from the new place. |
| The installed plugin | Claude Code's own plugin cache: `~/.claude/plugins/` (Windows: `%USERPROFILE%\.claude\plugins\`) | Managed by Claude Code. Don't edit. |
| Your connection, API key, profile, catalog, learnings | `~/.aa-code-ce/` (Windows: `%USERPROFILE%\.aa-code-ce\`) | Stays on your computer, survives updates. The API key is in there -- never share this folder. |

This is a **plugin** (skills + scripts + hooks together), so it is installed through Claude Code's plugin system -- not by dropping
files into a `skills` folder. Check it installed with `claude plugin list`; you should see `automation-anywhere`.

## If you'd rather not use the script (manual install)

```bash
cd <the unzipped folder>
python3 scripts/setup.py install-deps          # Windows: python scripts\setup.py install-deps
claude plugin marketplace add .
claude plugin install automation-anywhere@automation-anywhere-marketplace
```
Or, inside Claude Code: `/plugin` -> add marketplace -> enter the folder path -> install `automation-anywhere`.

## Start over or uninstall

Updating keeps your connection and **skips onboarding**. To go through onboarding again (a different Control Room, a new API key,
or a clean slate), remove the plugin and its saved connection first, then install again. **Quit Claude Code first.** Lines that
report something "does not exist" or "not found" are fine: it just wasn't there.

**The quick way** (keeps your learnings): this shows what it would remove, then removes it when you add `--yes`.

```bash
python3 ~/automation-anywhere/scripts/setup.py reset          # Windows: python $HOME\automation-anywhere\scripts\setup.py reset
python3 ~/automation-anywhere/scripts/setup.py reset --yes
```

(Installed from GitHub instead of a zip? The script is inside Claude Code's plugin folder, so use the lines below; they work for everyone.)

### Windows (PowerShell)

Paste the lines one at a time:

```powershell
claude plugin uninstall automation-anywhere@automation-anywhere-marketplace
claude plugin marketplace remove automation-anywhere-marketplace
Remove-Item -Recurse -Force $HOME\automation-anywhere -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force $HOME\.aa-code-ce -ErrorAction SilentlyContinue
```

| Line | What it removes |
|---|---|
| 1-2 | the plugin and its entry in Claude Code |
| 3 | the folder you unzipped (zip installs) |
| 4 | your saved connection, catalog and local learnings. **On Windows the API key lives in a protected file inside this folder, so it goes with it.** |

### Mac (Terminal)

Paste the lines one at a time:

```bash
claude plugin uninstall automation-anywhere@automation-anywhere-marketplace
claude plugin marketplace remove automation-anywhere-marketplace
rm -rf ~/automation-anywhere
security delete-generic-password -s aa-code-ce
rm -rf ~/.aa-code-ce
```

| Line | What it removes |
|---|---|
| 1-2 | the plugin and its entry in Claude Code |
| 3 | the folder you unzipped (zip installs) |
| 4 | the API key saved in the macOS Keychain. It removes one saved key per run: repeat until it says "not found". |
| 5 | your saved connection, catalog and local learnings |

Want to keep your learnings? Copy `learnings.jsonl` out of `.aa-code-ce` before the last line and put it back afterwards.

### Then, on either system

1. **If the key may have been exposed** (a lost laptop, a shared folder), revoke it in Control Room and generate a new one (profile menu -> API key).
2. Install again (the sections above), restart Claude Code, run `/automation-anywhere:onboarding` and paste the key into the secure form.
3. Check where the key went: Windows `python $HOME\automation-anywhere\scripts\setup.py check`, Mac `python3 ~/automation-anywhere/scripts/setup.py check`.
   It should say *"API key kept in: Windows protected store"* (Windows) or *"API key kept in: macOS Keychain"* (Mac).

## Update (you already have it installed)

You do **not** need to onboard again or re-enter your API key.

1. Download the newest zip.
2. **Replace the old folder with the new one in the same place:**
   * Mac: `rm -rf ~/automation-anywhere` then `unzip ~/Downloads/automation-anywhere-<new version>.zip -d ~`
   * Windows: `Remove-Item -Recurse -Force $HOME\automation-anywhere` then
     `Expand-Archive $HOME\Downloads\automation-anywhere-<new version>.zip -DestinationPath $HOME`

   (This only deletes the *plugin folder you unzipped*. Your settings are elsewhere -- see the table at the top.)
3. Run the same installer as before: `bash ~/automation-anywhere/install.sh` (Windows:
   `powershell -ExecutionPolicy Bypass -File $HOME\automation-anywhere\install.ps1`).
   It ends with **"This was an UPDATE ... your connection, settings and learnings were kept."**
4. Quit and reopen Claude Code. Check the version with `claude plugin list`.

Installed from GitHub instead? Two commands, then restart Claude Code:
`claude plugin marketplace update automation-anywhere-marketplace` and
`claude plugin update automation-anywhere@automation-anywhere-marketplace`.

## Using TaskBots on your machine

API Tasks are tested for you automatically. TaskBots need a device: Claude only ever runs them on a machine where **you** are the
default user and the Bot Agent is connected (it checks during setup). No connected device? You can still build TaskBots; Claude
will tell you how to run them yourself.

## "Operation not permitted" / "getcwd: cannot access parent directories" (Mac)

macOS is blocking Terminal from the folder -- usually because it sits in **Downloads, Desktop or Documents** (macOS-protected), or
because the folder was moved or replaced while the Terminal window was still inside it. Fix, in a **new** Terminal window:

```bash
cd ~
mv ~/Downloads/automation-anywhere ~/automation-anywhere      # or Desktop / Documents; if even this is "not permitted", drag the folder to your home folder in Finder
xattr -dr com.apple.quarantine ~/automation-anywhere
bash ~/automation-anywhere/install.sh
```
Still blocked? **System Settings -> Privacy & Security -> Files and Folders** (or **Full Disk Access**) -> turn on **Terminal**, then reopen Terminal.
Company-managed Macs sometimes restrict this; if the toggle is greyed out, ask IT, or unzip straight into your home folder as above.

## "claude: command not found" (Claude Code is installed, but the terminal can't find it)

The installer puts `claude` in a folder that your terminal may not search yet. The installer looks in the usual places
itself and tells you what to do, but to fix it for good:

**Mac** -- check it's there, add the folder to your PATH, and reload:
```bash
ls ~/.local/bin/claude                                             # should print a path; if "No such file", install Claude Code first
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc
claude --version                                                   # should now print a version
```
(Then open a *new* Terminal window if it still isn't found. If your Mac uses bash instead of zsh, use `~/.bash_profile` instead of `~/.zshrc`.)

**Windows** -- open a *new* PowerShell window and run `claude --version`. If it's "not recognized": press the Windows key, search
"environment variables" -> *Edit environment variables for your account* -> select **Path** -> **Edit** -> **New** -> add
`C:\Users\<you>\.local\bin` (or wherever `claude.exe` is; find it with `Get-ChildItem $HOME -Recurse -Filter claude.exe -ErrorAction SilentlyContinue | Select -First 3`) -> OK, then open a new PowerShell window.

## Something not working?

* Run `python3 ~/automation-anywhere/scripts/setup.py check` (Windows: `python $HOME\automation-anywhere\scripts\setup.py check`) -- it says what's missing.
* `claude: command not found` / `python3: command not found` -> install Claude Code / Python (see the top), reopen the terminal.
* "401 / unauthorized" during setup -> the API key is wrong, expired, or needs the generate-API-key permission.
* More fixes: `skills/build/references/troubleshooting.md` (Claude reads it too -- you can just describe the problem to it).

## Help it get better

After a build session, run `/automation-anywhere:improve`. It lists what Claude learned (errors and their real causes), strips
anything tenant- or person-specific, shows you exactly what would be sent, and on your yes opens one **public** issue on the plugin's GitHub repo (you need a free
GitHub account: with the GitHub CLI signed in, `gh auth login`, it posts the issue for you; without it, it saves the text and gives you a link
that opens the filled-in issue in your browser). Nothing is sent automatically: about every two weeks the plugin only *asks* whether you want to look at what it learned, and Claude helps you set up `gh` if it is missing. Turn the reminder off with `python3 scripts/learnings.py share --off`.
Your first 30 minutes: [`TESTING.md`](TESTING.md).

*Questions, bugs or ideas: open an issue on the [GitHub repository](https://github.com/AutomationAnywhere/aa-code-community-edition/issues) (see [`SUPPORT.md`](SUPPORT.md)).*
