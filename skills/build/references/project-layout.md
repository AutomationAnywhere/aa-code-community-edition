# Where a project's files go

Every solution gets its own folder. The thing people start (the Process) is at its root and what it needs is underneath.
`scripts/build_flow.build_solution` creates this for you; `scripts/project_layout.py` is the code behind it.

```
<parent>\<Project>\<Process>                    the Process, and its start form beside it
<parent>\<Project>\Dependencies\...             the API Tasks and TaskBots the Process calls
<parent>\<Project>\Dependencies\AI Skills\...   the skills those workers call
<parent>\<Project>\Dependencies\<Agent>\        an agent the Process uses, with its own Tools\ and Tools\AI Skills\
```
A project whose main thing is an agent uses `Tools\` and `Tools\AI Skills\` at the root for the agent's own workers.

## Ask where it goes

Before creating anything, ask which folder the project lives in and offer the saved default. Organisations file things
differently (`HR > Project`, `US > HR > Project`), so `resolve_project_parent(load_profile(), answers, explicit=...)`
takes, in order: what the user says now; the profile's `project_path_pattern` (for example `Bots\{Region}\{Department}`,
which names what still has to be asked); the profile's `default_folder_path`; then `Bots\Claude`. Offer to save a
pattern the user describes (`save_profile`). Pass the result as `parent=` to `build_solution`.

## By hand

`layout = ProjectLayout("process" | "agent" | "automation", "Project Name", parent)`, then `layout.ensure(client)` creates
the folders, `layout.folder("main" | "dependency" | "tool" | "skill" | "agent", agent=...)` says where an asset goes, and
`lint_placement(layout, assets)` checks a finished project.

## Moving things

A private file that was never checked in moves: `client.move_file(id, folder_id)`, then `repoint_references` for what
calls it. A checked-in file can be neither moved nor copied: `rehome_assets(client, layout, items)` creates it again in
the new folder, points the references between the moved files at the new paths and checks the copies in (the called
ones first). The old files stay until the user says to retire them.
