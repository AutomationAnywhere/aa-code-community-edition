# Contributing to AA Code CE

Thank you for helping. This page is the short version of how changes get in cleanly when several people work at once.
Only trying the plugin and sending what it learned? You do not need this page: see [`TESTING.md`](TESTING.md) and
`/aa-code-ce:improve`.

## The rules in one place

1. **Never push to `main`.** Every change goes through a pull request (PR), reviewed by a maintainer. (GitHub cannot enforce
   this on our plan, so it is a rule we keep ourselves.)
2. **One change per PR, small, and short-lived.** A PR that is open for weeks collects conflicts.
3. **Check for overlap before you start.** Look at the open PRs and branches. If someone is already building the same thing,
   talk to them. If it is going to take more than a day, open a **draft PR** early so others can see it.
4. **Start from the latest `main`, and update before you ask for review.**
   ```bash
   git fetch origin
   git switch -c my-change origin/main        # a new branch, named for the change
   # ... work, commit ...
   git fetch origin && git merge origin/main  # again, just before you open the PR
   ```
5. **Run the checks, and say honestly what you ran.** `python3 scripts/review.py --tests --base origin/main` must pass, and the
   PR description says whether you ran the change against a real Control Room. A change that was not run on a live tenant is
   marked experimental; that is fine, hiding it is not.
6. **Nothing private goes in.** No API keys, tokens, passwords, tenant URLs, usernames, emails or customer data in code, docs,
   fixtures or logs. CI has a secret scan, but it cannot catch everything: read your own diff.

## Branches or forks?

* **You have write access to this repository:** make a branch here, named for the change (`fix-swimlane-labels`,
  `add-scheduler-capability`). Delete it after it merges.
* **You do not:** fork the repository, make the branch there, and open the PR from your fork.

## What a good PR contains

Follow the PR template. In practice:

* **What and why** in one or two sentences, and which capability it touches.
* **Proof it works:** what you ran, against what kind of tenant, and what came back. Paste the run id or the error.
* **Tests** for anything you can test without a tenant, and a **fixture exported from a real Control Room** when you are
  encoding a shape the editor or API produces (do not write a shape from memory).
* **Docs** for the capability: its `ROLE.md` or skill, and `capability.json` if triggers, requirements or version change.
* **A `CHANGELOG.md` entry** written for the people who install the plugin: what they can now do, what changed, what to
  watch for.

## Versions (this is where PRs collide)

Installed copies only update when `version` in `.claude-plugin/plugin.json` increases, so CI requires every PR to raise it and
to add a matching `## x.y.z` entry in `CHANGELOG.md`. Two PRs that both take the next number will conflict, and a PR that
starts from an old `main` can even **lower** the version, which makes capabilities that need a newer core (`min_core`) stop
working.

So:

* Pick the next version **after** you update from `main`, not when you start.
* **Patch** (x.y.Z) for fixes, **minor** (x.Y.0) for a new capability or behavior, **major** for something existing users must
  change.
* If another PR merges first, update from `main`, renumber your version and changelog entry, and re-run the checks. The first
  PR to merge keeps its number.
* Do not edit the version of a capability or the plugin by hand to "make CI pass" without also adding the changelog entry.

## Who merges, and in what order

A maintainer merges, one PR at a time. After each merge, the other open PRs update from `main` (see rule 4) before they are
merged. Merging uses a merge commit, so the author's commits stay in the history. When a PR is replaced by another (for
example, two PRs build the same capability), the maintainer says which one wins and closes the other with a note.

## Live smoke tests (maintainers)

Two scripts run the plugin against a real Control Room. They are not part of CI (CI has no tenant) and they create and delete
their own scratch assets (`zz_` names). Run them after merging anything that touches Document Automation, the Process or bot
builders, or the Control Room client, and before cutting a release. Onboarding must be done (`python3 scripts/setup.py check`).

```bash
python3 tests/smoke/da_smoke.py --cleanup       # Document Automation: build, validate, create/import, assets (27 checks)
python3 tests/smoke/hybrid_smoke.py --cleanup   # builders: $System, Literal, Split/If, FILE input, TextFile Read (13 checks)
```

`hybrid_smoke.py` needs a connected Bot Agent on the same Mac for its last check (otherwise it says SKIP). Each check that
guards a fix also runs a control without the fix, so a pass means the fix matters.

## Learnings from real use

If you only have something the plugin learned (an error and its true cause, an API behavior, a node shape), you do not need a
PR: run `/aa-code-ce:improve`. It scrubs the text, shows it to you, and opens one issue on your yes. Maintainers fold those
issues into the next release.

The shared `community-learnings.md` files (one per capability under `capabilities/<id>/references/`, plus the general one in
`skills/build/references/`) are **generated** from the `community-learnings.jsonl` beside each. Do not edit the markdown by hand:
add learnings with `python3 scripts/learnings.py contribute` (or `merge`), move one with `refile`, and correct or delete an entry by
editing its record in the `.jsonl` and running `python3 scripts/learnings.py render`. The tests fail when a markdown file differs from
its store, so a hand edit is caught before review.

## Review

Every change is reviewed by the owner of what it touches (`.github/CODEOWNERS`). Expect questions about anything surprising;
contributions are claims that a maintainer checks on a live tenant before relying on them.
