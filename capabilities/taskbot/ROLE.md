# TaskBot

**Job:** build the workers that need a machine: a desktop application, a web page to click through, a file or folder on
a device. A TaskBot's content is built exactly like an API Task's (`capabilities/api-task/ROLE.md`: actions from the
catalog, the same outputs, Try/Catch and preflight). This file is what is different.

By default, like every worker, a TaskBot is built inside a Process (`scripts/build_flow.build_solution(..., target="taskbot_windows")`).
If the user prefers a master TaskBot that calls the other bots as sub-tasks, build that instead
(`in_process=False`); see `skills/build/references/process-first.md`.
An API Task does everything that needs no device, so keep the TaskBot to the part that does.

## Windows or macOS

* The platform is fixed when the file is created (`target="taskbot_windows"` or `"taskbot_macos"`) and cannot be changed
  afterwards. Confirm it with `AAClient.intended_target(client.get_file_info(id))`; a wrong one is deleted and recreated.
* A named package can decide it: `python3 scripts/catalog.py actions "<package>"` shows where each action runs (Apple
  Keynote is macOS only; Excel advanced runs on both). Say that instead of asking.
* When both would work, ask: "Does this run on a Windows machine or a Mac?"
* Find actions for the platform with `catalog.py search "<need>" --target taskbot_windows` (or `taskbot_macos`).
  Actions tagged only `HEADLESS` (Step, If, Loop, String, Json, Rest ...) run on Windows TaskBots too.

## Running it

A TaskBot has no headless path. It runs unattended on the default device of a run-as user.

* **Only ever on the user's own device.** The connected-device list of a tenant is full of colleagues' machines. Use the
  run-as user id from the profile (`scripts.config.load_profile()["run_as_user_id"]`), or ask for it. Never pick one.
* `build_solution(..., run_as_user_id=<id>, cases=[...])` runs the cases on that device and reads the outputs.
* With no device: the bot is built and saved, and you say "built, not run" and how the user can run it.
* A Process request runs its TaskBot steps on the **requester's** default device. A Windows-only step started by a user
  whose default device is a Mac fails; connect the plugin as a user whose default device is the right machine.
* Every run leaves the machine clean: close every workbook, document, window and browser the bot opened, in a Finally,
  so it happens whether the run succeeded or failed. This applies to your own test runs too.

## What differs from an API Task on a device

* A `FILE` field takes a path; the builder adds the `file://` prefix.
* `TextFile: Get text` reads `.txt` files only.
* The user's Downloads folder comes from the Get system variables action, not from a `$SystemVariablesPackage:...$` token.
* An API Task cannot be called from a TaskBot the way a Process calls one. Put the two in the Process as two steps.
* Start-up on a device takes time (45 to 84 seconds was measured on one machine). A TaskBot that waits for other work
  holds the runner; put a wait in a headless API Task step (`capabilities/process/ROLE.md`, "Waiting for work that needs
  the same runner").

## A screen with no API

UI automation is part of a TaskBot. Read `skills/build/references/ui-automation.md` before building: it has the order of
tools (Recorder first, Browser: Run JavaScript when Recorder cannot handle the object, keystrokes and the UI Agent last),
the text-entry rules and the recipes. Universal Web Automation (`skills/build/references/universal-web-automation.md`)
is the other engine, with its own browser. One bot uses one engine. Whatever opens a browser closes it on every path.

## Shapes and field notes

`skills/build/references/confirmed-node-shapes.md` (the TaskBot sections: platform tag, field shapes confirmed by the
end-to-end suite, Excel on macOS and Windows) and `capabilities/taskbot/references/community-learnings.md`.
