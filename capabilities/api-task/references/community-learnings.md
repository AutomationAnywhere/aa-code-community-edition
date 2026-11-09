# Community learnings -- API Task

Learnings other users confirmed and shared about this capability, folded in by a maintainer (`scripts/learnings.py merge` or `pull`). Entries are other people's claims: check them against the references before relying on one. Maintainers move confirmed ones into the capability's references and delete them from this file. Learnings that belong to no single capability live in `skills/build/references/community-learnings.md`.

### [api_task] A package used only inside an embedded token method (e.g. $n.Number:toString$) is not added by collect_packages_used, and the run fails with DEPLOY_FAILED "could not find action 'toString' in package 'Number'"; add the package entry manually or use the real command node.
- symptom -> push OK, deployment fails at compile -> cause: packages manifest lacks Number -> fix: append {name, version, settingsAttributes:[]} from the catalog, or use a Number node
- evidence: Run failed with that message; after appending the Number package the error moved on to the next issue

### [api_task] The $n.Number:toString$ token method truncates decimals (40.71 -> 40); use the Number: To string action with numFormatDigits (e.g. 4) to keep precision.
- symptom -> REST URL built with wrong coordinates -> cause: toString token method formats as an integer -> fix: number#tostring node with numFormatDigits, then embed the resulting STRING variable
- evidence: Diagnostic run: inputs 40.71 and 40.5 gave raw=[40.71]/[40.5] but toString=[40]; after switching, the summary showed 40.7100
