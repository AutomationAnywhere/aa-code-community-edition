# Community learnings -- Document Automation

Learnings about learning instances that other users confirmed and shared: the .dw format, import, extraction,
tuning, truth data and the generated Document Workspace Process. Maintainers add entries with
`scripts/learnings.py merge` (exports with `- domain: da` land here), then move confirmed ones into `field-notes.md`
or `tuning-playbook.md` and delete them from this file. Learnings about other capabilities live beside them
(`capabilities/<id>/references/community-learnings.md`); those that belong to none are in
`skills/build/references/community-learnings.md`.

Entries are other people's claims: check them against the references before relying on one.

### [import] Importing a .dw also creates the whole Document Workspace Process set
- The import (feedbackOperation NO_OPERATION for a new instance) creates Bots\Document Workspace Processes\<name>\ with the process, the extraction bot, the download bot and the init form. Cloud-extraction instances get a CLOUD_EXTRACTION step with no bot file; task-bot instances get TASKBOT. Deleting the instance removes the folder too. No separate process build is needed.
- evidence: a minimal Invoices .dw built from the domain catalog, validated and imported on a live Control Room.

### [import] Exporting a learning instance only queues an export
- GET /cognitive/v3/learninginstances/{id}/export returns a message that a notification with a download link will follow. There is no direct download, so a tuning loop needs the user to save the exported .dw. Do not call it speculatively: it queues a real export.
- evidence: live call.

### [extraction] An alias match bypasses the GenAI prompt and any ASQ
- Rewrite nothing until you know which alias matches. Built-in defaultAliases cannot be removed: delete the whole built-in field and add a custom one, or add a separate aliasless field for GenAI-only logic. See field-notes.md.
- evidence: tuning runs on real documents.

### [extraction] DA extraction can return empty header fields or an empty CSV; use a fresh output folder per run, score filled header fields, and fall back to PDF/email text in the AI step.
- About 3 of 8 runs empty or partial; stale CSV once taken as result -> timestamped folder, accept CSVs from last 15 min, flag when fewer than 3 header fields filled. Cause unproven.
- evidence: Colleague-reported from POC builds, NOT retested on this tenant.

### [extraction] Quantity fields can pick up pack sizes (10*100 g); add a Line Text column and a precise prompt.
- evidence: Colleague-reported from POC builds, NOT retested on this tenant.

### [import] A private learning instance does not need to be public for API use by the same team.
- evidence: Colleague-reported from POC builds, NOT retested on this tenant.
