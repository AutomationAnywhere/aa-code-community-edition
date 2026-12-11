# Does the Control Room editor accept this bot?

A bot can save through the API, run to COMPLETED, and still open in the editor with red markers. The editor's validation is its own,
and it runs **in the browser**: opening a bot (or editing it) computes a report from the saved content and the package definitions, with
**no request to the server** (checked on a live tenant: loading the editor makes only content/package-metadata reads). Saving through the
API runs none of it, and there is no endpoint to call. So there are two ways to check: an offline reimplementation for every build, and the editor's own answer read from a browser when the two need comparing.

## 1. Offline: `scripts/bot_validator.py` (no browser, no sign-in)

`validate_bot(content, catalog)` (CLI: `python3 scripts/bot_validator.py <file id or bot.json>`) returns what the editor would flag, one line
per field: `line 7 Claude eBay: Authentication -- baseUrl: ... Cannot be empty`. Line numbers count nodes the way the editor's list does
(depth first: a node, its children, then its branches). The rules come from two places:

* **The package definitions (the catalog).** Each attribute declares its type, whether it is required (`NOT_EMPTY`) and rules. Across this
  tenant's 156 packages the rules that matter are a short, static list, and the catalog now keeps them (`build_catalog.CHECKED_RULES`):
  number limits (`GREATER_THAN[_EQUALS]`, `LESS_THAN[_EQUALS]`, `NUMBER_INTEGER`), `REGEX_MATCH`, `FILE_EXTENSION`, `VARIABLE_TYPE`, and the
  text comparisons (`EQUALS`, `CONTAINS`, `BEGINS_WITH` ... and their case-insensitive forms). A catalog built before this change has no rules, so
  only required fields and expressions are checked until it is refreshed (`refresh_catalog`); the CLI says so.
* **The editor's own logic**, mirrored in the module and tagged with the editor file it comes from (`taskbotNodeValidation`,
  `taskbotNodeValues`, `editor/expression/utilities`): which child fields a RADIO/SELECT/CHECKBOX choice makes required, what counts as empty for each
  type, that a literal (not a `$variable$`) is what number/regex/extension rules judge, expression syntax (`$` pairs, `$$`), and that the first name in
  every `$name...$` is a declared variable or session. Also: a `returnTo` variable must exist and have the type the command returns (the catalog keeps each command's `returnType`: `String: Find` returns a NUMBER, so a BOOLEAN variable is flagged; a catalog built before this needs `refresh_catalog`), and a `VARIABLE` field must name an existing variable of the
  rule's type.
* **Credential-typed fields**, the case that started this (a typed-in value, a variable, or a vault pick):

| Saved value | Editor mode | Result |
|---|---|---|
| `{"type":"CREDENTIAL","credential":{lockerName,name,attributeName}}` | Credential (vault) | fine when all three are set |
| `{"type":"CREDENTIAL","expression":"$v$"}` | Variable | fine only if `$v$` is a **CREDENTIAL-typed** variable, else "Invalid expression" |
| `{"type":"STRING","string"/"expression":...}` | Insecure string | fine; this is what `PlainValue` writes |
| `{"type":"CREDENTIAL","string":...}` | none recognised, falls back to an empty picker | "Cannot be empty" (the bot still runs) |

How it was checked: all 13 bots in `tests/fixtures` (hand-built in the editor, and live-built) validate clean against a catalog built with the rules;
the sample task flagged in the editor reproduces exactly the editor's two errors at the same line; a real bot with a required field removed and a
broken expression reports both. Not covered, so a clean result is not a pass: typed property/method chains inside expressions (`$x.String:length$` is
accepted if `x` exists), arithmetic in NUMBER fields, branch structure (a Catch needing its Try), window/UI-object/image/table fields. When the offline
check and the editor disagree, the editor is right: use step 2, and add the case to this module's tests.

`find_credential_field_issues` (in `bot_builder`, part of the self-check) is the credential part on its own, usable while a bot is still being assembled.

## 2. The editor itself: `scripts/editor_check.py` (the ground truth, occasionally)

Needs a browser the user is signed in to (the built-in browser pane, or Chrome); **never type their password**: ask them to sign in.

1. `python3 scripts/editor_check.py url <file id>` prints where the bot opens (`.../index.html#/bots/repository/private/files/task/<id>/edit`;
   the file id is the one `create_bot` returned).
2. Navigate the browser to it (a tab that was on another bot may keep the old page: reload with `location.reload()` and run the snippet after a few seconds) and run `python3 scripts/editor_check.py js`'s output with the browser's JavaScript tool. The result carries `title`: check it names the bot you meant before trusting the report. It finds the
   `automationReport` the editor computed for the open bot (read-only; no request, no storage, no credentials) and returns the flagged steps with the
   editor's own messages.
3. Save that result as JSON and run `python3 scripts/editor_check.py summarize result.json` for one line per flagged step (exit 1 if any), e.g.
   `line 7 Claude eBay: Authentication -- baseUrl: Cannot be empty; token: Invalid expression`.

Where it lives, for reading further: the editor's `taskbotNodeValidation` module (`validate`, per attribute type), applied per node by
`createAutomationReport`; the stored-value to mode mapping is `getCredentialFormValue` in `taskbotNodeValues`. Its published source maps
name them. The report is a React prop (`automationReport`) of the edit page, which is why the snippet reads it from there; a Control Room
release that renames it makes the snippet answer "the editor has not loaded a bot in this tab", and it then needs updating.

Use it after building anything that sets credential fields (custom-connector Authentication steps), or when a user reports red markers you
cannot see in a run.


## Processes are validated the same way

A Process (`application/vnd.aa.workflow`) opens in the editor with the same kind of report: an `automationReport` prop with `hasErrors` and a `nodeReports` entry per step, each carrying `errors` (attribute rules, such as a
Bot's queue timeout over 24 hours) and `treeErrors` (its place in the tree). Open it with `python3 scripts/editor_check.py url <id> process`, run `editor_check.py js` in that tab and `summarize` the result; the
snippet and summary handle both. Confirmed live on a Process saved with several faults: the editor flagged the Bot's queue timeout, a Split with one branch (`SPLIT__CONDITION_COUNT`), an End followed by another
step (`LEAF__INVALID_LEAF` on the End, `LEAF__NOT_LEAF` on the step after it) and left the other steps clear. All three business Processes we built (and the editor-saved TestProcess) report `hasErrors=false`.

An Agent step needs an automation of type `application/vnd.aa.aiagent` and a `targetUsers` assignment: a `$createdByUser$` expression is reported as `targetUsers.expression: Invalid expression`, a team or role (`userGroup`) is accepted.
A Go to needs a target step that is not the start. A Go to from one If branch into a step in the other branch, an Agent step and a Split together reported `hasErrors=false`.

The offline counterpart is `scripts/process_builder.py check` (the rules in `capabilities/process/editor_rules.json`). `save_process` saves with the editor's own `hasErrors` verdict, so a faulty Process is marked as the
editor would mark it. Form button rules (1 to 4, unique, letters/digits/hyphens/spaces) are in the editor's rule catalog but did not show in the report: they apply in the Form step's own panel, so `check` enforces them anyway.
