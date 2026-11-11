---
name: switch-profile
description: Switch between saved Control Room profiles (nicknames) in plain language -- "switch to CommunityCR", "use the training control room", "which Control Room am I on?", "list my profiles", or any request that names a profile ("build this on TrainingCR"). Use it whenever the user names or hints at a different Control Room than the one in use, before building, editing or running anything. Invoke as /aa-code-ce:switch-profile.
---

# AA Code CE — Switch profile

Each Control Room the user onboarded is a named profile (nickname). One is in use at a time, and every build, edit and run goes to it.
`PROJECT_ROOT` is two directories up from this skill's folder (the plugin root). Use the same `python3` as the other skills.

**Never read, print or ask for config files, keys or passwords.** Everything below prints only nicknames, URLs and usernames.

## 1. Find out what exists

```bash
python3 "$PROJECT_ROOT/scripts/profiles.py" list
```

The `*` marks the one in use. If the user only asked "which one am I on?", answer from this and stop.

## 2. Match what the user said to a nickname

* Match case-insensitively on the nickname, then on words from the URL ("training" -> `aa-training-sbx...`).
* Exactly one match -> use it. Several, or none -> ask which, showing the nicknames and URLs. Never guess between tenants.
* The nickname is not in the list -> it is a new Control Room: run the onboarding skill (Step 1 asks for the nickname).
* No profiles listed but an old unnamed connection exists -> the onboarding skill's "unnamed connection" step names it first.

## 3. Switch

For a lasting change (the usual case):

```bash
python3 "$PROJECT_ROOT/scripts/profiles.py" use <nickname>
```

For a single command that must not change what is in use, put `AA_PROFILE=<nickname>` in front of that one command
(PowerShell: `$env:AA_PROFILE="<nickname>"; <command>`). A mid-conversation request to "do X on Y" while the user is
otherwise working on another profile is this case: run X with the override, then say the active profile is unchanged.

## 4. Confirm, in one line

```bash
python3 "$PROJECT_ROOT/scripts/setup.py" check
```

Say "Now on <nickname> (<url>)" only if its login line is OK. If it is not, show the real error. If the catalog shows
0 packages, say this profile has no catalog yet; the build skill's Step 0 builds one on the next build, or the user can
run onboarding again with the same nickname.

Before any write to a Control Room (create, save, delete, run) in a conversation that has switched profiles, say which
Control Room it goes to. Preferences (default folder, run-as user, test email) belong to the profile: after a switch, use
the new profile's, never the previous one's.
