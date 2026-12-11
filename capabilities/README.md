# Capabilities

Each folder here is one capability pack. The core (`scripts/aa_client.py`, config, catalog, release tooling) never
hard-codes what exists. It discovers `capability.json` manifests, checks they fit this core version, and routes requests
to them. **Adding a capability means adding a folder.**

```
capabilities/<id>/
  capability.json   the manifest (required)
  README.md or ROLE.md   when to use it and how (required if not covered by docs[])
```

## Manifest fields

| Field | Meaning |
|---|---|
| `id` | lowercase, digits, hyphens; must equal the folder name |
| `name`, `summary` | what a person reads |
| `version` | this capability's own semantic version |
| `min_core` | the oldest plugin core it works with. Older cores report it as unusable instead of failing mid-build |
| `parent` | optional. The id of the capability this one is part of (e.g. `ui-automation` lives inside `taskbot`, because Recorder only exists in TaskBots). A child is usable only when its parent is, extends the parent's builder rather than replacing it, and nests one level only |
| `kind` | `asset` (builds a Control Room asset), `integration` (a way to reach an outside system), `specialist` (a role in the build team) |
| `status` | `stable` (has tests) or `experimental` (works as far as verified; flagged to users) |
| `triggers` | phrases the router matches against a request |
| `examples` | things a person could say, written for real enterprise work. "What can you do?" is answered from these (`scripts/capabilities.py examples`), so a capability with none is not mentioned. Required for asset and integration capabilities and for scheduling |
| `learning_areas` | optional. The learning areas whose shared learnings ship with this capability, in `capabilities/<id>/references/community-learnings.md` (an area belongs to at most one capability; the rest go to the general file in `skills/build/references/`). `scripts/learnings.py routes` prints the map |
| `docs` | reference files the build skill reads when this capability is chosen. Must exist |
| `entrypoints` | `module` and `functions` the build skill calls |
| `requires` | `features` / `packages` the tenant must have; the router degrades gracefully when missing |
| `alternatives` | other capability ids to fall back to |
| `tests`, `fixtures` | proof it works. Stable asset capabilities must list tests |
| `maintainers` | who reviews changes (mirrored in `.github/CODEOWNERS`) |

## Contributing a capability or a fix
1. Copy a folder, change the manifest, add docs.
2. Add a **fixture exported from a real Control Room** (scrubbed) and tests that use it.
3. Run `python3 scripts/review.py`. It must pass: manifests valid, tests green, credential audit clean, changelog updated.
4. Open a PR; the template walks through the same checklist. Mark what you verified on a live tenant.

## Order of preference for reaching an outside system
`python3 scripts/capabilities.py integration --need <name>`:
1. an out-of-the-box package already in the Control Room (always wins),
2. the choice the user already saved for this need,
3. an existing custom connector,
4. REST / Python from the build,
5. a new custom package, only if the user asked or the platform is used repeatedly.

When no action exists, `python3 scripts/capabilities.py extension --rest yes|no --local yes|no --repeated yes|no` says connector, package or neither, and what is still to ask.

If more than one option below #1 is viable and nothing is saved, the plugin asks the user.
