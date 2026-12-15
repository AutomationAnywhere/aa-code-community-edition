# Custom connectors

A Control Room custom connector wraps one REST API as a package: each action is one HTTP call, and once published its actions are ordinary commands in
API Tasks and TaskBots. Use one when an API is called from more than one automation, or by people who should not hand-write REST calls.

**Status: experimental.** Built and run end to end on a real Control Room, twice: a no-authentication REST API (create from an OpenAPI file, test, publish twice, six
actions from an API Task) and eBay (eight actions, its logo, API-key/Bearer authentication, a token from the Credential Vault; built through the API only and called from an API
Task). OAuth client-credentials authentication is generated and accepted by the Control Room but was not run; Windows bots on connector commands were not tested.

* How it works, the document shape, the API, what the editor's own import leaves undone: `skills/build/references/custom-connectors.md`
* Spec to draft to published package: `python3 scripts/connectors.py create [--icon logo.svg] [--auth bearer] | test | publish | update | list | delete`
* Spec to document (no Control Room needed): `scripts/connector_builder.py` (`connector_from_openapi`, `review_connector`, `spec_notes`)
* Calling an action from a bot: `aa_node_helpers.connector_call`
* Evidence: `tests/fixtures/connectors/` (specs incl. a trimmed eBay one, what the editor's import and authentication dialogs produced, the published packages' catalog entries) and
  `tests/fixtures/live_runs/ConnectorCall_APITask.json`, `https://github.com/AutomationAnywhere/aa-code-community-edition/blob/main/tests/fixtures/live_runs/EbayConnector_APITask.json` (the API Tasks that ran)

The router lists an existing custom connector ahead of REST/Python (after an out-of-the-box package and any saved user choice): `scripts/capabilities.py integration`.

## To make it stable
* Run the generated OAuth client-credentials (`CUSTOM`) authentication; generate Basic and an API key in the query string.
* A way to turn app id + secret into the `Basic ...` header inside a bot (no command computes base64) so OAuth client credentials need no REST node.
* Run a connector action from a Windows TaskBot.
* Find (or rule out) an API for removing a published connector version.
