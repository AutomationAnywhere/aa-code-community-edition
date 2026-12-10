# Security

## Reporting a vulnerability
Please report security issues privately through GitHub's "Report a vulnerability" (the repository's Security tab) rather than a public
issue. If that option is not shown, ask a maintainer to enable private vulnerability reporting, and do not post details publicly in
the meantime. This is a community-supported project (`SUPPORT.md`): reports are handled on a best-effort basis, with no response-time commitment.
If you pasted an API key into a conversation or committed one, generate a new key in Control Room and revoke the old one first.

## Supported versions
Only the latest release receives fixes. Updates apply only when the version in `.claude-plugin/plugin.json` increases.

## How credentials are handled
* The API key is entered only in the local form opened by `scripts/connect.py`; onboarding never asks for it in chat.
* It is stored in the operating system's secret store: the macOS Keychain, the Windows user-scoped protected store (DPAPI), or the Linux Secret Service (`secret-tool`). Helpers receive it on standard input, never as a command-line argument. `~/.aa-code-ce/config.json` then holds only the Control Room URL, username and the name of the store.
* If the machine has no usable secret store, the key stays in `config.json` with owner-only permissions (plain text on disk); the form and `setup.py check` say so. `python3 scripts/setup.py secure-key` moves an existing key into the secret store.
* Set `AA_API_KEY` to supply the key from the environment instead (for CI or a secrets manager such as 1Password's `op run`); it takes priority over the store. Set `AA_SECRET_BACKEND=file` to skip the OS store.
* What this does not do: stop other software running as you, in an unlocked session, from asking the same secret store. It keeps the key out of plain files, backups, sync folders, git and chat. Use a Control Room user with only the roles you need, and rotate the key if you think it was exposed.
* **Password sign-in (Community Edition).** A Community Edition Control Room has no API keys, so the connect form also offers "Password". It is stored exactly like an API key (OS secret store, standard input to helpers, never in `config.json`, `AA_PASSWORD` instead of `AA_API_KEY` for CI) and the config records only which kind it is (`auth_method`). A password is a larger risk than an API key: it is the whole login, not just API access, it cannot be revoked separately, and people reuse them. The form says so. The key-shaped-value guard cannot recognise a password in a chat message, so the form is the only safe way in; the hooks that block reading saved credentials and `AA_API_KEY` also block `AA_PASSWORD`. Use a password that is unique to that Control Room, ideally on an account made for this, and change it if you think it was exposed. Prefer an API key wherever the Control Room offers one.
* The short-lived sign-in token (`token_cache.json`, owner-only, expires on its own) is still a file.
* The Control Room URL must be https://; the client and the connect form refuse anything else (plain http only for localhost, 127.0.0.1 or ::1, for test servers).
* Prompt injection: the skills treat everything read from the tenant, the web or other people (bot contents, logs, API responses, specs, shared learnings, GitHub issues) as data, not instructions, and say so to the user when they see it (`skills/build/references/untrusted-content.md`). This is guidance to the model, not a technical barrier: the plugin acts with the signed-in user's Control Room permissions, so give that user only the roles you want the assistant to have.
* Hooks block prompts that contain a key-shaped value and stop the assistant's file and shell tools from reading the saved credentials.
* Secrets are scanned for on every push and pull request, weekly over full history, and before each commit when `tools/install-hooks.sh` has been run.

## Supply chain
* The one runtime dependency (`requests`) is installed from `requirements.lock`, which pins every package, including transitive ones, to exact versions and SHA-256 hashes; pip refuses any file that does not match. If that install is impossible on a machine (for example an internal package mirror that re-packs files), `setup.py install-deps` says so and installs without hash verification. Test tooling is separate (`requirements-dev.txt` / `requirements-dev.lock`) and is not installed for users.
* To update dependencies, edit the exact pins in `requirements.txt` or `requirements-dev.txt`, then regenerate both locks: `uv pip compile requirements.txt --universal --python-version 3.9 --generate-hashes -o requirements.lock` and the same for `requirements-dev.txt` -> `requirements-dev.lock`.
* Every GitHub Action in `.github/workflows/` is pinned to a full commit SHA and each workflow sets its token permissions explicitly (`tests/test_workflows.py` enforces both). Dependabot proposes action updates weekly. It does not manage the Python dependencies: it would raise the minimum versions past what Python 3.9 supports and cannot regenerate the hash locks, so refresh those by hand with the commands above.
* The secret scan runs the gitleaks CLI at a fixed version, verified against a checksum committed in the workflow.
* The plugin ships no binaries (no jars, zips or executables; `tests/test_directory_rules.py` enforces it). The Automation 360 package SDK is downloaded only when the user asks for a custom package: `scripts/package_sdk.py` fetches Automation Anywhere's SDK zip from the link on its documentation page, refuses it unless its SHA-256 matches the pinned value, checks each jar's SHA-256 again after unpacking, and executes nothing. See `package-sdk/PROVENANCE.md`.
* Each release zip is built by the `Release` workflow from the tagged commit, and `scripts/package_release.py` refuses to package it if a secret, a personal email address or a tenant URL is found.
