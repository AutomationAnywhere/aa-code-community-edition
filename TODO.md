# Plugin to-do: coverage gaps and open proofs

Kept current as work lands. Move a finished item to "Done" with the commit and what proved it. "Proven" means run for real on a Control Room;
anything else is written but unverified. Started 2026-11-01 from a review of what an enterprise user would hit first.

## Asset types we cannot create yet (in priority order)
- [~] **Processes and forms**: built natively (`scripts/forms.py`, `scripts/process_builder.py`, no aacodemcp), validated with the editor's own rules and run end to end (three business processes, every branch, forms midway). Still missing:
      Approval and Document steps, nested Processes, Dropdown/Date form options and form rules (the hybrid ports `add_richtext_relay`), layout beyond a plain grid or swim lanes (lanes are built, `swimlanes.py`; look at a Split with lanes in the editor), and a skill-level
      workflow (`capabilities/process` still has no guided flow or examples). Checked-in (public) runs need a team and device pool; only private runs are proven.
- [x] **Goto and an AI agent inside a Process**: built (`goto`, `agent_step`), editor-clean and run on the tenant, all three paths (supplier onboarding). Open: an agent assigned to a role, a checked-in (public) run of a process with an agent.
- [ ] **Work queues (Workload Management)**: queues, producer/consumer bots, work items, retries. Nothing built or documented.
- [~] **Document processing**: Document Automation is ported as the experimental `docauto` capability (2.2.0; unit-tested, not yet run end to end on a tenant). Open: native `DocumentExtraction` / `DocumentValidation` Process steps and a nested-Process step (the Process builder has none yet, though the editor and our rules know them); the generated bots are Windows-only, so a run needs a Windows Bot Agent; field rules, document rules and the pattern option are not written by the builder; a nested-Process step so a built Process can call the generated Document Workspace Process; domains other than Invoices need a base export; IQ Bot is not covered.
- [ ] **Event triggers** (file, email, queue item). Time-based scheduling is done.
- [ ] **Promotion between environments**: export/import of existing assets, Git integration, dev to test to prod. Only importable zips of our own builds exist.
- [ ] **Governance and setup**: folder and role permissions, device pools, Credential Vault checks (existence and who may use it; creating secrets stays out by design), code-analysis policies.
- [ ] **Operations after deploy**: "how did last night's runs go?", failed scheduled runs, alerts. The activity list is already used in tests, so this is close.

## Gaps in what we already build
- [ ] Agents calling TaskBots: needs the agent-process device pool / run-as admin setting; untested fix.
- [ ] Try `publish_private_process` on a private AI agent (it may remove the check-in-before-run rule and the orphan wrappers).
- [ ] An AI skill cannot be an agent tool directly (needs an API Task wrapper): confirm whether a first-class path exists.
- [ ] Custom connectors: more than one action per path; check that response fields are mapped.
- [ ] Scheduling not yet proven for: bot inputs, device pools / multi-user machines, processes and agents, a developer-licence account such as the user's own.
- [ ] Orphan Co-Pilot wrappers cannot be deleted by API (405); each agent check-in creates a new one.

## Evidence gaps
- [ ] **Windows depth**: one probe bot on one machine. Needs a real build on Excel, a desktop application and a scheduled run, on a clean machine.
- [ ] Other tenants: on-prem versus cloud, SSO-only users, other package versions, proxies. Everything so far ran on one sandbox tenant.
- [ ] The enterprise example prompts in `capabilities/*/capability.json` are written, not run end to end. Run each, or rewrite to what was run.
- [ ] Learning/sharing for a published plugin: name the destination for shared learnings, keep sharing opt-in, hide the maintainer merge from ordinary users.

## Done
- [x] Run a private process through the API, no check-in: `POST /aari/v2/processes/publish` (recorded from the editor) then `requests/create`; TaskBot steps ran on the default device. Fixtures saved. `AAClient.publish_private_process`.
- [x] Bot description and rename: `PUT /v2/repository/files/{id}` with name, description AND parentId, recorded from the editor and replayed (private and checked-in). `AAClient.update_file_info`.
- [x] Scheduling as a listed capability with licence-and-device eligibility and example-driven "what can you do?" (be6a9c2; eligibility checked live, 7 of 10 licensed accounts eligible).
- [x] Scheduling create/list/pause/delete, odd patterns expanded to several schedules (4e11051; a one-time schedule fired on its minute on a Windows runner).
- [x] Deploy to another machine, found by API alone (fe30dcd).
- [x] One folder per project layout and re-homing (293766a).
