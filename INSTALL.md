# Install: Automation Anywhere Code (aa-code-ce)

Build, test and fix Automation Anywhere automations by just describing them. Claude works directly in **your** Control Room.
Setup takes about 10 minutes, once. You do **not** copy files into any Claude folder -- the installer does the wiring.

## First install, or update?

| You are... | Do this | Onboarding again? |
|---|---|---|
| **New** (never installed this) | Follow **Install** below, then run `/aa-code-ce:onboarding` once | Yes, once |
| **Updating** (already installed an earlier version) | Follow **Update** at the bottom -- about a minute | **No.** Your Control Room connection, API key, preferences, catalog and learnings are kept |
| **Starting over** (old version, you want a clean slate and a fresh API key) | Follow **Start over / uninstall** below, then install again | Yes -- that is the point |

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
2. Paste this and press Enter. It shows no progress while it downloads; wait for the prompt to come back:
   ```powershell
   irm https://claude.ai/install.ps1 | iex
   ```
   (In CMD instead of PowerShell? Use `curl -fsSL https://claude.ai/install.cmd -o install.cmd && install.cmd && del install.cmd`.
   Prefer a package manager? `winget install Anthropic.ClaudeCode`.)
3. **Close the window and open a new PowerShell window** (an old window does not see the new command).
4. Check it: `claude --version` prints a version number.
5. Run `claude` once, follow the browser prompts to sign in, then type `/exit`.
6. Optional: install [Git for Windows](https://git-scm.com/downloads/win). Claude Code works without it but uses Git Bash for some commands when it is there.

*Still "not recognized" in a new window?* The install folder is not on your PATH. Press the Windows key, search *"environment variables"* ->
*Edit environment variables for your account* -> select **Path** -> **Edit** -> **New** -> add `C:\Users\<you>\.local\bin` -> OK, then open a new PowerShell.

### Mac

1. Open **Terminal**: press Cmd+Space, type "Terminal", press Enter.
2. Paste this and press Enter:
   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   ```
   (Prefer Homebrew? `brew install --cask claude-code`.)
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
claude plugin install aa-code-ce@aa-code-ce-marketplace
```

Then go to [First run](#first-run-both). The first time a script needs the `requests` library, onboarding installs it for you.
Can't reach GitHub from your machine, or your company blocks it? Use the zip below instead.

## Install from the zip (no GitHub needed)

Download `aa-code-ce-<version>.zip` from the [Releases page](https://github.com/AutomationAnywhere/aa-code-community-edition/releases).

### Where to put the folder (read this first)

The zip contains one folder, `aa-code-ce`. Claude Code **remembers the location of that folder** and reads the plugin from
it, so it must stay where you put it. That's all "permanent" means: *pick a spot now and never move or delete the folder afterwards.*

**Use your home folder** -- the simplest choice, and the commands below do it for you:

| | Put it here | Don't put it here |
|---|---|---|
| Mac | `/Users/<you>/aa-code-ce` (shown as `~/aa-code-ce`) | Downloads, Desktop, or anywhere you tidy up |
| Windows | `C:\Users\<you>\aa-code-ce` (shown as `$HOME\aa-code-ce`) | Downloads, Desktop, or an OneDrive-synced folder |

Never run the installer from *inside* the zip or from Downloads. If you ever move the folder, just run the installer again from the
new location.

### macOS

Open the **Terminal** app (press Cmd+Space, type "Terminal", Enter) and paste these lines **one block at a time**. Replace the zip's
file name if yours differs (check with `ls ~/Downloads | grep aa-code-ce`):

```bash
cd ~
unzip ~/Downloads/aa-code-ce-2.13.0.zip      # creates the folder ~/aa-code-ce
bash ~/aa-code-ce/install.sh
```
(Use the full path on the last line and don't `cd` into the folder first: a Terminal window parked inside a folder that was
moved or replaced stops working with "getcwd ... Operation not permitted".)

* Already double-clicked the zip and have a folder in Downloads? Move it instead of unzipping:
  `mv ~/Downloads/aa-code-ce ~/aa-code-ce`, then run the last line.
* If macOS blocks it as "unverified", run `xattr -dr com.apple.quarantine ~/aa-code-ce` once, then run `bash ~/aa-code-ce/install.sh` again.

When it prints **Done**, **quit Claude Code completely and reopen it**.

### Windows

Open **PowerShell** (press the Windows key, type "PowerShell", Enter) and paste these lines **one block at a time**. Replace the zip's
file name if yours differs:

```powershell
cd $HOME
Unblock-File $HOME\Downloads\aa-code-ce-2.13.0.zip
Expand-Archive $HOME\Downloads\aa-code-ce-2.13.0.zip -DestinationPath $HOME     # creates C:\Users\<you>\aa-code-ce
powershell -ExecutionPolicy Bypass -File $HOME\aa-code-ce\install.ps1
```

* Already unzipped it somewhere else (Downloads, Desktop)? Move it instead:
  `Move-Item $HOME\Downloads\aa-code-ce $HOME\aa-code-ce`, then run the last line.
* The last line only affects this one script (it doesn't change your computer's security settings).

When it prints **Done**, **quit Claude Code completely and reopen it**.

## First run (both)

In Claude Code type:

```
/aa-code-ce:onboarding
```

Claude will check your machine, open a secure form for your Control Room URL, username and API key (the key never goes through the chat), connect, learn what's enabled in your
Control Room, run one tiny test, and ask a few quick questions about how you like to work. Then just ask for something:

> *"Build an API task that gets the current weather for a latitude/longitude from the free Open-Meteo API and summarizes it.
> Test it with two cities."*

More ideas: `skills/build/references/example-prompts.md`.

## Where does everything go?

| What | Where | Notes |
|---|---|---|
| The folder you ran the installer from | `~/aa-code-ce` (Mac) / `C:\Users\<you>\aa-code-ce` (Windows) | **Keep it where it is.** Claude Code remembers this location. If you move or delete it, run the installer again from the new place. |
| The installed plugin | Claude Code's own plugin cache: `~/.claude/plugins/` (Windows: `%USERPROFILE%\.claude\plugins\`) | Managed by Claude Code. Don't edit. |
| Your connection, API key, profile, catalog, learnings | `~/.aa-code-ce/` (Windows: `%USERPROFILE%\.aa-code-ce\`) | Stays on your computer, survives updates. The API key is in there -- never share this folder. |

This is a **plugin** (skills + scripts + hooks together), so it is installed through Claude Code's plugin system -- not by dropping
files into a `skills` folder. Check it installed with `claude plugin list`; you should see `aa-code-ce`.

## If you'd rather not use the script (manual install)

```bash
cd <the unzipped folder>
python3 scripts/setup.py install-deps          # Windows: python scripts\setup.py install-deps
claude plugin marketplace add .
claude plugin install aa-code-ce@aa-code-ce-marketplace
```
Or, inside Claude Code: `/plugin` -> add marketplace -> enter the folder path -> install `aa-code-ce`.

## Start over / uninstall (old version, clean slate, new API key)

Updating keeps your old connection and **skips onboarding**, because the plugin sees a saved connection and calls it ready. To go through
onboarding again -- for example to move an API key that older versions kept in a plain file into your computer's secret store -- remove
the old install and its saved connection first, then install again. **Quit Claude Code first.** Do the section for your computer; the
two do the same things. Lines that report something "does not exist" or "not found" are fine -- it just wasn't there.

### Windows (PowerShell)

Paste the lines one at a time:

```powershell
claude plugin uninstall aa-code-ce@aa-code-ce-marketplace
claude plugin marketplace remove aa-code-ce-marketplace
Remove-Item -Recurse -Force $HOME\aa-code-ce -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force $HOME\.claude\skills\build, $HOME\.claude\skills\onboarding, $HOME\.claude\skills\improve -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force $HOME\.aa-code-ce -ErrorAction SilentlyContinue
```

| Line | What it removes |
|---|---|
| 1-2 | the plugin and its entry in Claude Code |
| 3 | the folder you unzipped (zip installs) |
| 4 | leftovers of very early versions that copied skills into `.claude\skills` |
| 5 | your saved connection, catalog and local learnings. **On Windows the API key lives in a protected file inside this folder, so it goes with it.** |

Want to keep your learnings? Copy `learnings.jsonl` out of `.aa-code-ce` before line 5 and put it back afterwards.
Already on **1.23.1 or newer**? This does the connection part for you instead of line 5 (it shows what it would remove, then needs `--yes`; it keeps your learnings):

```powershell
python $HOME\aa-code-ce\scripts\setup.py reset
python $HOME\aa-code-ce\scripts\setup.py reset --yes
```

### Mac (Terminal)

Paste the lines one at a time:

```bash
claude plugin uninstall aa-code-ce@aa-code-ce-marketplace
claude plugin marketplace remove aa-code-ce-marketplace
rm -rf ~/aa-code-ce
rm -rf ~/.claude/skills/build ~/.claude/skills/onboarding ~/.claude/skills/improve
security delete-generic-password -s aa-code-ce
rm -rf ~/.aa-code-ce
```

| Line | What it removes |
|---|---|
| 1-2 | the plugin and its entry in Claude Code |
| 3 | the folder you unzipped (zip installs) |
| 4 | leftovers of very early versions that copied skills into `.claude/skills` |
| 5 | the API key saved in the macOS Keychain (versions 1.18 and newer). It removes one saved key per run: repeat until it says "not found". |
| 6 | your saved connection, catalog and local learnings (older versions kept the key in a file in here, so it goes too) |

Want to keep your learnings? Copy `learnings.jsonl` out of `.aa-code-ce` before line 6 and put it back afterwards.
Already on **1.23.1 or newer**? This does lines 5-6 for you instead (it shows what it would remove, then needs `--yes`; it keeps your learnings):

```bash
python3 ~/aa-code-ce/scripts/setup.py reset
python3 ~/aa-code-ce/scripts/setup.py reset --yes
```

(Installed from GitHub instead of a zip? The script is inside Claude Code's plugin folder, so use the manual lines above; they work for everyone.)

### Then, on either system

1. **In Control Room, revoke your old API key and generate a new one** (profile menu -> API key). Versions before 1.18 stored the key in a plain file,
   and a folder that was ever copied, synced or backed up may still hold it. Deleting the folder doesn't un-leak a key.
2. Install the newest version (the Windows or Mac section above), restart Claude Code, run `/aa-code-ce:onboarding` and paste the **new** key
   into the secure form.
3. Check where the key went: Windows `python $HOME\aa-code-ce\scripts\setup.py check`, Mac `python3 ~/aa-code-ce/scripts/setup.py check`.
   It should say *"API key kept in: Windows protected store"* (Windows) or *"API key kept in: macOS Keychain"* (Mac).

## Update (you already have it installed)

You do **not** need to onboard again or re-enter your API key.

1. Download the newest zip.
2. **Replace the old folder with the new one in the same place:**
   * Mac: `rm -rf ~/aa-code-ce` then `unzip ~/Downloads/aa-code-ce-<new version>.zip -d ~`
   * Windows: `Remove-Item -Recurse -Force $HOME\aa-code-ce` then
     `Expand-Archive $HOME\Downloads\aa-code-ce-<new version>.zip -DestinationPath $HOME`

   (This only deletes the *plugin folder you unzipped*. Your settings are elsewhere -- see the table at the top.)
3. Run the same installer as before: `bash ~/aa-code-ce/install.sh` (Windows:
   `powershell -ExecutionPolicy Bypass -File $HOME\aa-code-ce\install.ps1`).
   It ends with **"This was an UPDATE ... your connection, settings and learnings were kept."**
4. Quit and reopen Claude Code. Check the version with `claude plugin list`.

Installed from GitHub instead? Two commands, then restart Claude Code:
`claude plugin marketplace update aa-code-ce-marketplace` and
`claude plugin update aa-code-ce@aa-code-ce-marketplace`.

## Using TaskBots on your machine

API Tasks are tested for you automatically. TaskBots need a device: Claude only ever runs them on a machine where **you** are the
default user and the Bot Agent is connected (it checks during setup). No connected device? You can still build TaskBots; Claude
will tell you how to run them yourself.

## "Operation not permitted" / "getcwd: cannot access parent directories" (Mac)

macOS is blocking Terminal from the folder -- usually because it sits in **Downloads, Desktop or Documents** (macOS-protected), or
because the folder was moved or replaced while the Terminal window was still inside it. Fix, in a **new** Terminal window:

```bash
cd ~
mv ~/Downloads/aa-code-ce ~/aa-code-ce      # or Desktop / Documents; if even this is "not permitted", drag the folder to your home folder in Finder
xattr -dr com.apple.quarantine ~/aa-code-ce
bash ~/aa-code-ce/install.sh
```
Still blocked? **System Settings -> Privacy & Security -> Files and Folders** (or **Full Disk Access**) -> turn on **Terminal**, then reopen Terminal.
Company-managed Macs sometimes restrict this; if the toggle is greyed out, ask IT, or unzip straight into your home folder as above.

## "claude: command not found" (Claude Code is installed, but the terminal can't find it)

The installer puts `claude` in a folder that your terminal may not search yet. The installer script now looks in the usual places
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

* Run `python3 ~/aa-code-ce/scripts/setup.py check` (Windows: `python $HOME\aa-code-ce\scripts\setup.py check`) -- it says what's missing.
* `claude: command not found` / `python3: command not found` -> install Claude Code / Python (see the top), reopen the terminal.
* "401 / unauthorized" during setup -> the API key is wrong, expired, or needs the generate-API-key permission.
* More fixes: `skills/build/references/troubleshooting.md` (Claude reads it too -- you can just describe the problem to it).

## Help it get better

After a build session, run `/aa-code-ce:improve`. It lists what Claude learned (errors and their real causes), strips
anything tenant- or person-specific, shows you exactly what would be sent, and on your yes opens one **public** issue on the plugin's GitHub repo (it needs
the GitHub CLI signed in once, `gh auth login`; without it, it saves the text and gives you a link instead). Nothing is sent automatically: about every two weeks the plugin only *asks* whether you want to look at what it learned, and Claude helps you set up `gh` if it is missing. Turn the reminder off with `python3 scripts/learnings.py share --off`.
Your first 30 minutes: [`TESTING.md`](TESTING.md).

*Questions, bugs or ideas: open an issue on the [GitHub repository](https://github.com/AutomationAnywhere/aa-code-community-edition/issues) (see [`SUPPORT.md`](SUPPORT.md)).*

## Coming from `aa-automation-builder`? (the plugin was renamed)

The plugin is now **`aa-code-ce`** and its commands start with `/aa-code-ce:` (for example `/aa-code-ce:build`). Install it as
described below, then remove the old plugin so the two do not both run:

```bash
claude plugin uninstall aa-automation-builder@aa-automation-builder-marketplace
```

You do **not** need to onboard again. The first time the new plugin runs it copies your saved connection, profile, catalog and
learnings from `~/.aa-automation-builder/` to `~/.aa-code-ce/` and finds your Keychain / keyring login under its old name. Nothing
is deleted from the old places, so you can go back. When you are happy, you can delete `~/.aa-automation-builder/` yourself.
