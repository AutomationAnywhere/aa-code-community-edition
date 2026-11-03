## What this changes
<!-- One or two sentences. Which capability does it touch? (api-task, taskbot, ai-skill, ai-agent, ui-automation (part of taskbot), custom-package, a specialist, core) -->

**Type:** <!-- new capability / fix / new learning / docs / core -->

## Proof it works
- [ ] I ran it for real against a Control Room (not just read the JSON). Tenant type / date: 
- [ ] What I ran and what came back (run id, output, or error):

<!-- If you could not test on a live tenant, say so. The change will be marked experimental. -->

## Checklist
- [ ] `python3 scripts/review.py --tests` passes
- [ ] Added or updated a **fixture exported from a real Control Room** and a test that uses it
- [ ] Scrubbed: no API keys, tokens, passwords, tenant URLs, usernames or customer data in code, docs, fixtures or logs
- [ ] Updated the capability's docs/references (and `capability.json` if triggers, requirements or version changed)
- [ ] Added an entry to `CHANGELOG.md` and bumped `version` in `.claude-plugin/plugin.json` (installed copies only update when it increases)
- [ ] If this reaches an outside system: followed the order out-of-the-box package, saved choice, custom connector, REST/Python, custom package

## For a learning contributed from real use
- [ ] Generated with `python3 scripts/learnings.py contribute` (already scrubbed)
- [ ] Stated as: symptom, real cause, fix, and the evidence that proved it
- [ ] Not specific to one customer's data or one tenant's configuration

## Reviewer notes
<!-- Maintainers: verify anything surprising on a live tenant before merging; contributions are other people's claims. -->
