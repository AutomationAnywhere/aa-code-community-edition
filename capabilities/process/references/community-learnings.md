# Community learnings -- Process specialist

Learnings other users confirmed and shared about this capability, folded in by a maintainer (`scripts/learnings.py merge` or `pull`). Entries are other people's claims: check them against the references before relying on one. Maintainers move confirmed ones into the capability's references and delete them from this file. Learnings that belong to no single capability live in `skills/build/references/community-learnings.md`.

### [process] A Document Automation sub-process step in a Process cannot take a file path produced by an earlier step; it fails with an extraction error.
- symptom -> extraction error at the DA step -> the step expects a file chosen when the request is created -> start the learning instance's generated process directly per document (register and upload the file, then requests/create) and read the output CSV it writes
- evidence: Helper-driven runs produced output CSVs that the Process consumed
- status: verified 2026-11-06: a start-form path string mapped to the generated process's FILE input InputFile ended the step ERROR 'Extraction bot failed' (PROCESS_FINISH_ERROR) in about 1 s while the request reported SUCCESS; the same document started directly on the generated process extracted fine; a start-form File field fails the same way. Inside a Process, a Windows TaskBot with the Document-Extraction Extract data action on the local file works instead.

### [process] process-builder output for a multi-step Process with a Document Automation step was unusable (duplicated steps, wrong dependency paths, missing input mappings); generating the Process JSON by script from a working node template was faster and clean.
- symptom -> garbled nodes after builder run -> builder timeouts and repeated attempts -> copy node shapes from a deployed Process and build the tree in code
- evidence: Process rebuilt by script published and ran end to end
- status: single report, not reproduced (checked 2026-11-06)

### [process] In Process JSON an If node keeps its then-branch in children and the else-branch in branches=[Else]; inside an API task a string condition is packageName String, conditionalName stringVariable, operator EQ.
- symptom -> unclear shapes when building nodes by hand -> shapes confirmed by saving and running the bots
- evidence: String If inserted into an API task saved and ran; Process branches routed correctly
- status: verified 2026-11-06 against saved fixtures: Process If uses branches [Else]; TaskBot/API Task if uses lowercase else (and elseIf); String conditions are packageName String, conditionalName stringVariable, operator EQ (aa_node_helpers.string_eq).
