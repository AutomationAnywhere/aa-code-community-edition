# Confirmed node shapes

Reference material for `capabilities/api-task/ROLE.md` — read this when actually
building a step that uses one of these patterns. Everything here is
confirmed against real fixtures or real live builds, not guessed; each
section says where the confirmation came from.

## Control-flow patterns with `compile_steps`

`scripts.bot_builder.compile_steps()`/`compile_bot()` support
`"children"`, `"branches"`, `"return_to"`, and `"compound_attributes"` on
any step dict (see `capabilities/api-task/ROLE.md`, section 3). This is a full worked
example combining all four -- a `for-each` loop over a list, with a
per-item REST call inside a Try/Catch -- **run against this repo's own
real schema and confirmed to compile correctly, not hand-typed and
untested**:

```python
from scripts.bot_builder import compile_steps, make_attribute, make_iterator_attribute, make_node

# ErrorHandler's "catch" branch is a full sibling node with its own
# command, not another instance of the Loop step's own command -- build
# it (and its own children) separately via compile_steps, then pass the
# whole thing as a pre-built node through "branches" below.
catch_children = compile_steps("api_task", catalog, [
    {"package": "Loop", "command_key": "loop#loop.commands.continue", "fields": {}},
])
catch_node = make_node(
    "catch", "ErrorHandler",
    [make_attribute("exceptionType", "EXCEPTION", "BotException")],
    children=catch_children,
)

loop_step = {
    "package": "Loop",
    "command_key": "loop#loop.commands.start",
    "fields": {"loopType": "ITERATOR"},
    # "iterator" is a compound ITERATOR-typed field -- it can't go through
    # normal field construction (make_attribute would reject it), so it's
    # pre-built with make_iterator_attribute() and passed via
    # "compound_attributes" instead of "fields". The field NAME still
    # satisfies validate_step_fields's required-field check; its VALUE
    # bypasses make_attribute entirely.
    "compound_attributes": [make_iterator_attribute("lItemsToProcess", return_to_variable="sCurrentItem")],
    "children": [
        {
            "package": "Rest",
            "command_key": "rest#restget",
            "fields": {
                "uriOption": "text", "uri": "https://api.example.com/item",
                "authenticationMode": "NoAuthentication", "proxyType": "SYSTEM", "timeOut": 30000,
            },
            "return_to": {"type": "VARIABLE", "variableName": "dApiResponse"},
        },
    ],
    "branches": [catch_node],
}

nodes = compile_steps("api_task", catalog, [loop_step])
```

Two things this example exercises that are easy to get wrong by guessing:
- **Rest's `uri` field only exists nested under `uriOption`'s chosen RADIO
  branch** -- it's invisible in the catalog's flat top-level attribute
  list. `compile_steps` resolves this the same GROUP/RADIO-aware way
  `validate_step_fields` does (see that function's own docstring), so
  `uri`/`proxyType`/`timeOut` all just work as ordinary fields here --
  but if you're ever hand-building a node's attributes directly instead
  of through `compile_steps`, remember a required field can be
  conditionally nested, not always a flat top-level entry.
- **`loop#loop.commands.start`/`loop#loop.commands.continue`/`loop#loop.
  commands.break`** -- the full catalog command keys, with the `loop#`
  prefix -- not the bare `loop.commands.start`-style string that appears
  as the *value* of the `loopType`/`commandName` fields elsewhere. Mixing
  these up produces `UnknownCommandError` (missing prefix) or a silently
  wrong catalog lookup (wrong prefix).

For a Step's own contents (as opposed to a Loop or an If), the same
`"children"` key works identically -- a `Step` node is just another
catalog command (`command_key` `"step#step"`, package `"Step"`) whose
only field is `title`.

## Guard clauses (`If` + `ErrorHandler.throw`)

Validate inputs before using them, and fail loudly with a specific message
rather than let bad input propagate into a confusing downstream error.
An `If` node's `condition` attribute is opaque in the catalog (`type:
CONDITIONAL`, no declared internal shape) — it is NOT discoverable via
`validate_step_fields`. Use `scripts.bot_builder.make_conditional_
attribute()` rather than hand-building this node -- it builds the whole
attribute entry (confirmed against `tests/fixtures/real_bots/
ForTraining.json`, with a regression test locking the shape:
`tests/test_bot_builder.py::test_make_conditional_attribute_puts_
attributes_as_sibling_of_value`):

```python
condition_attr = make_conditional_attribute(
    "condition", "numberVariable", "Number",
    sub_attributes=[
        make_attribute("variable", "NUMBER", value_expr),
        make_attribute("operator", "TEXT", "NEQ"),  # only NEQ is fixture-confirmed; LT/GT/EQ/GTE/LTE follow the same convention but are unconfirmed guesses until checked live
        make_attribute("value", "NUMBER", compare_value),
    ],
)
if_node = make_node("if", "If", [condition_attr], children=then_children, branches=[])
```

**Do not hand-build this dict** -- `"attributes"` is a SIBLING of
`"value"` on the outer entry, not nested inside it, which is a real
mistake a previous session made (a reasonable-looking guess, since every
*other* compound type documented in this file does nest everything
inside `"value"`), and one that produces no exception anywhere; AA's
editor just silently doesn't recognize the condition.
`conditional_name` varies by the compared variable's type
(`"numberVariable"` and `"stringVariable"` are both confirmed live; a STRING
comparison needs `matchCase` and `isIgnoreCarriage` too, and an empty string
is a valid value. Do not hand-write them: `aa_node_helpers.string_eq(var,
value, children, else_children)`, `if_number_gt(...)`, `str_assign`,
`new_variable`, `comment` and `step` build the nodes an API Task is made of,
and `bot_builder.compile_steps` compiles the catalog commands between them.)

## Try/Catch/Finally (`ErrorHandler` package)

Wrap a block that can fail — an external call, a parse, a conversion — so
one failure doesn't crash the whole automation. Confirmed node shape (two
real fixtures, `tests/fixtures/real_bots/UpsertListings.json` and
`https://github.com/AutomationAnywhere/aa-code-community-edition/blob/main/tests/fixtures/real_bots/MarketcheckListingsFetch.json`, both use this
exact structure to catch a REST call failing inside a loop):
```python
catch_node = make_node("catch", "ErrorHandler", [make_attribute("exceptionType", "EXCEPTION", "BotException")], children=catch_children)
try_node = make_node("try", "ErrorHandler", [], children=try_children, branches=[catch_node])
```
`exceptionType`'s value is a compound `EXCEPTION`-type attribute —
`{"type": "EXCEPTION", "exceptionName": "BotException", "packageName":
"ErrorHandler"}` — handled by `make_attribute_value` the same way
`SESSION` is (pass the plain exception name string; only `"BotException"`,
the generic catch-all, has been observed). `catch`'s own fields are
optional (`continueOnError` defaults to continuing past a failure).

**Finally** is a second branch of the `try`, after the `catch`:
```python
finally_node = {"uid": ..., "commandName": "finally", "packageName": "ErrorHandler", "attributes": [], "children": cleanup, "disabled": False}
try_node["branches"] = [catch_node, finally_node]          # aa_node_helpers.try_catch(work, on_failure, cleanup) builds all three
```
Run live 2026-11-10 in API Tasks built with this shape:
* A Finally runs whatever happened. A Try that succeeded gave the trace `try;tryEnd;finally;after;`; a Try that threw
  gave `try;catch;finally;after;`. The bot carries on after the Finally either way.
* It is where cleanup goes, written once: a worker that opens a JSON session in the Try and closes it only in the
  Finally ran twice in a row with nothing left open, and closed cleanly when the Try failed.
* **An action in a Finally that fails, fails the bot**, after the Catch already handled the first failure. `Json: End
  session` for a session that never opened ended the run `RUN_FAILED` ("Unable to find any open session"). So a close in
  a Finally gets its own Try whenever what it closes may not have opened (the Try failed before the open).
* The maintainer opened a bot built with this shape in the editor on 2026-11-11 and confirmed the Try / Catch / Finally is correct.

**A `catch` that follows a `Json.StartSession` must close that same
session itself, explicitly.** A named `Json` session left open by a
failure (e.g. `StartSession` succeeds, a later `GetNodeValue` in the same
`try` throws) blocks every later `StartSession` call using that same
session name — a session name collision is itself an error. This is
real and was hit live (a per-item loop's second-and-later iterations all
failed once the first iteration left a session open). Never wrap a large
block spanning multiple sessions in one `try`/`catch` for this reason —
split it into one small `try`/`catch` per session, each one's `catch`
calling `EndSession` on the exact session its own `try` opened before
falling through to `loop_continue()` (or whatever recovery makes sense).
A giant try around "everything this item needs" is a common first
instinct, but it means one failure anywhere loses precise knowledge of
which sessions were actually open at that point.

**A REST call's default failure behavior matters here**: a command's
`captureFailureResponse` attribute (seen on `Rest.restGet`/`restPost`)
defaults to `false`, which means a non-2xx HTTP response throws an
exception at that node rather than returning a response body to inspect
for a status code — so wrapping the REST call in a `Try` is normally
sufficient to handle "the API returned an error", without needing to read
an HTTP status code out of the response (whose availability as a
`returnTo` dictionary key, beyond the confirmed `"Body"`, is itself
unconfirmed — don't assume a `"StatusCode"` key exists without checking).

## A `for each item in list` loop (`Loop`, `loopType: ITERATOR`)

Use `scripts.bot_builder.make_iterator_attribute()` rather than
hand-building this node -- confirmed shape, independently, against
**three** real fixtures (`tests/fixtures/real_bots/UpsertListings.json`,
`MarketcheckListingsFetch.json`, `EbayListingsFetch.json`), with a
regression test locking the exact shape
(`tests/test_bot_builder.py::test_make_iterator_attribute_matches_real_
fixture_shape`):

```python
loop_start = make_node(
    "loop.commands.start", "Loop",
    [
        make_attribute("loopType", "TEXT", "ITERATOR"),
        make_iterator_attribute("lCleanListings", return_to_variable="sCurrentCleanListingsRow"),
    ],
    children=per_item_children,
)
```

Same "sibling, not nested" rule as `CONDITIONAL` above -- the iterator's
own fields (`list`, `forOptions`) sit alongside `"value"` on the outer
entry, not inside it. `iteratorName` is always the literal string
`"list.iterators.list"` in every confirmed fixture regardless of what's
actually being iterated; what varies is which list (`list`) and which
variable receives each item (`returnTo`).

## A WHILE loop's stop condition needs `loop_break()`, not just a flag

Setting the boolean a `WHILE` loop conditions on (e.g. `LoopActive =
False`) does **not** stop the rest of the current iteration's body from
running — AA only re-checks the loop condition at the start of the
*next* iteration, `checkConditionAtEnd` or not. A pagination loop that
checks "have we seen everything?" mid-body, sets the flag, and then goes
on to fetch/process the next page anyway will fetch and process one page
too many every time. Confirmed live: a real search with `total: 21` on
one page of up to 50 came back with 42 items (21 duplicated) from
exactly this bug — the flag got set correctly, but the page that had
already been fetched still got processed in full afterward, and only the
*following* iteration was actually skipped.

Two fixes, and prefer applying both: (1) process this iteration's data
**before** deciding whether to continue, not after, so a page that
shouldn't have been fetched at least isn't fetched; and (2) use
`Loop.commands.break` (the same `loop_break()` used for ITERATOR loops)
to actually exit immediately — it's the same `Loop` package regardless
of `loopType`, so it works identically on a `WHILE` loop. A flag only
ever prevents a loop from *starting again* — `break` stops it *now*,
mid-iteration, which is what a "we now have all the data" check actually
needs.

## A `LIST` variable needs a `subtype`, or Control Room will flag it

Every `LIST`-typed entry in a bot's top-level `variables` array needs a
`"subtype"` field naming the element type (`"STRING"` for every case
confirmed so far — `Json.GetNodeList` always returns a list of
already-serialized JSON strings, per the SESSION-per-item pattern used
throughout this skill). Confirmed against every real fixture's `LIST`
variable (`tests/fixtures/real_bots/*.json`, e.g.
`{"name": "lCleanListings_output", "type": "LIST", "subtype": "STRING",
...}`). Omitting it doesn't raise `hasErrors` on push and doesn't show up
in `find_type_mismatches` — it silently produces a `LIST` variable the
Control Room editor considers invalid until you manually reopen it, set
its subtype, and re-save (confirmed live: the editor flagged two
API-pushed `LIST` variables as having an incorrect subtype even though
the field looked populated; round-tripping through the UI once fixed
them). Always write `"subtype": "STRING"` on every `LIST` variable
declaration up front rather than relying on this round-trip.

**A `DICTIONARY` variable's `subtype` is the same kind of requirement,
but load-bearing in a way that's easy to miss**: it's not just an editor
nicety, it constrains what you can *do* with the values afterward.
Reported from real use: a `DICTIONARY` declared `subtype: "STRING"`
can't have arithmetic done on its values later (`$dStats{a}$ -
$dStats{b}$`), even if a `Dictionary: Put` action's own per-item
`subtype: "Number"` field is set when writing that value in — the
per-item field does NOT override the dictionary's own declared subtype.
Decide up front based on how the values will be used downstream: declare
`subtype: "NUMBER"` if you'll do arithmetic on them later, `subtype:
"STRING"` if you'll only ever display or concatenate them. To read a
`NUMBER`-subtype dictionary's value into a `STRING` context (a
`MessageBox`, a string concatenation), convert first with `Number:
ToString` (`number#tostring`) into a plain `STRING` variable, then
reference that — don't interpolate the dictionary value directly.
Mismatches here don't error at compile time or on push; they show up
only as a wall of red error icons in the Control Room editor, so decide
the subtype deliberately rather than defaulting to `STRING` out of
habit.

## Preferring the Credential Vault over an insecure-string input

When a build needs an API key/secret, check whether the user already has
(or is willing to create) a Credential Vault entry for it before
defaulting to an insecure-string input variable — ask where it lives
(locker/credential/attribute names) rather than assuming plaintext is
fine. The insecure-string pattern from this skill's very first build
(Twilio) was an explicit one-off per that user's request, made before any
vault entry existed for it, not a general default.

Use `scripts.bot_builder.CredentialRef(locker_name, credential_name,
attribute_name)` wherever a `CREDENTIAL`-typed field is needed (Basic
Auth's `basicUserName`/`basicPassword`, `Database.connect`'s `auth`,
etc.) — confirmed shape (`tests/fixtures/real_bots/UpsertListings.json`,
`Database.connect`'s `auth` field, referencing locker `"ExampleLocker"` /
credential `"EVScout"` / attribute `"NEON_DB_API_KEY"`):
```python
make_attribute("basicUserName", "CREDENTIAL", CredentialRef("ExampleLocker", "EVScout", "EBAY_APP_ID"))
```
which serializes to `{"type": "CREDENTIAL", "credential": {"name":
"EVScout", "lockerName": "ExampleLocker", "attributeName": "EBAY_APP_ID"}}`.
List a locker's credentials via the Credential Vault API (Swagger:
`/v2/credentialvault/lockers/list`, then `/v2/credentialvault/lockers/
{id}/credentials`) to confirm exact locker/credential/attribute names
before using them — don't guess these from what the user says out loud,
since capitalization and spacing matter and are easy to get slightly
wrong (e.g. "ExampleLocker" vs "Example Locker").

A `CREDENTIAL`-backed field needs no empty-string guard clause the way a
plain input variable might — the vault always supplies a real value, so
drop that class of input validation when switching a field to
`CredentialRef`.

## OAuth Connections — a second, separate auth mechanism from the Credential Vault

Packages that talk to an OAuth-based API a user already connected in
Control Room (Package → OAuth Connections — confirmed live for Google
Sheets and Gmail/Calendar-via-Rest) use a completely different field type
than `CREDENTIAL`: `OAUTHCONNECTION`. Confirmed shape, consistently
across two different packages in two real fixtures
(`tests/fixtures/real_bots/OpportunityIntakeListener.json`'s Google
Sheets v1 `connect`, and `FetchEmails.json`'s Rest `restGet`/`restPost`):
```json
{"type": "OAUTHCONNECTION", "oauthConnection": {"connectionName": "oli-capstone-project", "isShared": false}}
```
Use `scripts.bot_builder.OAuthConnectionRef(connection_name, is_shared=False)`:
```python
make_attribute("oAuthConnection", "OAUTHCONNECTION", OAuthConnectionRef("oli-capstone-project"))
```
`connectionName` references a connection the user already set up — this
doesn't create one, the same relationship `CredentialRef` has to the
Credential Vault. Ask for the exact connection name rather than guessing
it (same capitalization/spacing caution as Credential Vault names).

On `Rest`, this is a `RADIO`-branch-nested field: `authenticationMode`'s
value is the literal string `"oAuthConnector"` (a new confirmed value
alongside `"NoAuthentication"`), and `oAuthConnection` only appears once
that branch is selected — same GROUP/RADIO resolution `compile_steps`
already handles for `uriOption`/`uri`, no special case needed.

## Triggers — a bot's `triggers` array is not always empty

Every fixture in this codebase until now had `"triggers": []` — a first
real trigger is now confirmed
(`tests/fixtures/real_bots/OpportunityIntakeListener.json`, a `universalTrigger`
webhook listener):
```json
{
  "uid": "...", "triggerName": "UniversalListener", "packageName": "universalTrigger",
  "triggerType": "CLOUD", "disabled": false,
  "anchor": {"type": "STRING", "string": "Universalwebtrigger"},
  "attributes": [
    {"name": "listenerName", "value": {"type": "STRING", "string": "oli_opportunity_intake", "label": "oli_opportunity_intake"}},
    {"name": "signatureScheme", "value": {"type": "STRING", "string": "NO_VALIDATION"}}
  ],
  "returnTo": {"type": "DICTIONARY", "dictionary": [{"key": "Response", "value": {"type": "VARIABLE", "variableName": "sResponse"}}]}
}
```
No builder helper exists yet for this shape (this skill has never needed
to build a trigger before) — hand-build via `make_node`-style
construction if a trigger-based automation comes up, using this as the
confirmed reference rather than guessing.

## A real TaskBot fixture confirms the design assumption that was previously unverified

`OpportunityIntakeListener.json` is this codebase's first real,
human-built **TaskBot** export (every other fixture is an API Task). Its
top-level `properties` object is byte-identical in shape to every API
Task fixture's (`botCodeVersion`, `improvedNumberSupport`, `timeout`,
`automationPriority`, `runInChildWindow`, `runInChildWindowMode`) — no
TaskBot-specific fields. This confirms `compile_bot`'s hardcoded
`properties` dict (previously "correct by construction, not yet
round-tripped against a real TaskBot export" per this skill's own status
notes) is genuinely correct for both targets, not just assumed to be.
Also confirmed: a real TaskBot's top-level `nodes` list is not required
to be wrapped in `Step` nodes at all — this one is a flat list of 15
top-level nodes with no grouping. `Step` wrapping (documented elsewhere
in this skill) is good practice for readability, not a structural
requirement AA enforces.

## `DATETIME`: expression embedding confirmed, literal construction still unconfirmed

A `DATETIME`-typed field embeds a bare `$variableName$` token the same
way `STRING`/`NUMBER` do, under the `"expression"` key — confirmed
(`tests/fixtures/real_bots/DateResolver.json`, `Datetime.toString`'s
`source` field): `{"type": "DATETIME", "expression": "$dConvertedDate$"}`.
`make_attribute_value("DATETIME", "$var$")` handles this. **No confirmed
shape exists yet for a DATETIME literal** (every real usage found so far
is a bare variable reference, never a literal date/time value) — passing
one raises `UnmappedAttributeTypeError` rather than guessing a shape;
confirm this live (build one through the real Control Room editor, fetch
it back) before it's needed.

### The current date and time (verified live, 2026-11-05 and 2026-11-06)

`$System:Date$` is the current date and time. It is a **DATETIME** system variable, not a string. `System:Day`, `System:Hour`,
`System:Minute`, `System:Month` and `System:Year` are **NUMBER** system variables. Both errors people hit come from misusing them, not from
a missing clock:

* "could not find variable Date in package System" means the `System` package is missing from `packages[]`. `collect_packages_used` adds it.
* "source expecting String received ZonedDateTime" means a DATETIME was given where a string was expected (for example a Datetime
  **Assign** with the `constant` option, or `$System:Date$` dropped straight into text).

The working shapes (from a bot built in the editor and fetched back):

* Text: `Datetime: To string` with `source` `{type DATETIME, expression $System:Date$}` and a pattern (`selectPattern` `PREBUILT`,
  `preBuiltPattern` e.g. `RFC_1123_DATE_TIME`, or a custom pattern), `returnTo` a STRING variable.
* One part as a number: `Datetime: Get` with `source` `{type DATETIME, expression $System:Date$}` and `getOptions` (e.g. `DAYOFMONTH`),
  `returnTo` a NUMBER variable. Or read `$System:Day$` (and the others) directly.
* A NUMBER part inside text: convert it inline, `$System:Day.Number:toString$` (the `Number` package goes in `packages[]` too).
* A DATETIME variable: Datetime **Assign** with the `variable` option and `dateTime` `{type DATETIME, expression $System:Date$}`. It ran in
  an API Task and in a TaskBot.

Use one step to read the time and pass the value on to later steps. Tests check the format of a time value, not its exact value. Older
workarounds (a PythonAPITask `time.strftime`, an uninitialised DATETIME variable, `LogToFile` with `appendTimestamp`) are not needed.

## AI Skills (`.prompt`) and AI Agents (`.aiagent`) are not node-graph automations

They have no `nodes`/`triggers`; `compile_bot`/`make_node` don't apply. Both are now buildable and editable
through `scripts/aa_assets.py` -- see `capabilities/ai-skill/references/ai-skills.md` (shape, model connection, prompt in two places,
CLONED vs CHECKED_OUT, calling a skill with `GenAIPromptCommand`) and `capabilities/ai-agent/references/ai-agents.md` (tool snapshots,
`make_agent_tool_node`, system-prompt structure). Real exports are pinned in `tests/fixtures/ai_assets/`.

## `Json` package: JsonPath filter predicates don't reliably work

A `Json.GetNodeValue`/`GetNodeList` path like `$.Results[0].Make` (plain
dot/array-index access) works fine. A JsonPath **filter predicate** --
`$.Results[?(@.Variable=='Make')].Value[0]`, matching an array element by
a field's value -- does not reliably work against this package's JSON
implementation. Confirmed live: this silently returns nothing (no
exception, no error field set) for every array item, which means a
per-item loop's every iteration falls straight into its own catch block
(assuming the recommended per-session try/catch discipline above) and the
automation reports `COMPLETED` with zero errors and zero real output.
**This is a nasty failure mode** -- it looks exactly like "the API
returned no matches," not "the query syntax is unsupported," so don't
trust that explanation without first confirming the raw response actually
had no matching data (log the raw response body before concluding the
data itself was empty).

**Prefer an API whose response is already a flat object** (e.g.
`{"make": "Vehicle", "model": "Model Y"}`) over one that returns an
array-of-records requiring a filter predicate to pick out (e.g. NHTSA's
`decodevin` endpoint, whose `Results` is a flat array of `{Variable,
Value}` pairs needing `?(@.Variable=='Make')` to extract one). When both
exist for the same data (NHTSA also has `DecodeVinValues`, returning one
flat object per VIN), the flat-object one avoids this whole class of bug.
When only an array-of-records shape is available, extract the target
value with `Json.GetNodeList` (returns the whole array) followed by a
plain `Loop`/`If` scan by index rather than a filter predicate embedded in
the path.

## A node's package MUST be listed in the bot's top-level `packages` array

**This was previously (and wrongly) documented in this file as a
"deployment-compile cache" issue needing a manual UI save to clear.**
Root-caused for real once self-testing could actually reproduce and
inspect the failure: `"We could not find the action 'assign' in package
'Boolean'. Try upgrading the package to the latest version"` happens when
a node's `packageName` is used somewhere in the bot but never listed in
the bot's own top-level `"packages"` array — confirmed live on two
separate bots (`EbayListingsFetch`, `WeatherLookup_demo_v2`) that both
hand-listed their packages and forgot `"Step"`, despite every top-level
node being `Step`-wrapped. This never fails catalog validation,
`find_type_mismatches`, or `hasErrors` on push — the only symptom is the
Control Room editor showing "Missing package version" with a blank `--`
for that package. The earlier "toggle a package version and save" fix
worked not because of any cache effect, but because editing any package
field in the UI causes the editor to fill in every package the bot
actually uses, papering over the real gap in the pushed JSON.

**The real fix**: never hand-list a bot's `"packages"` array. Use
`scripts.bot_builder.collect_packages_used(nodes, catalog)` — it walks
the fully assembled node tree (including branches and nested children)
and derives the package list from what's actually referenced, so a
package used only via a small wrapper helper (like `step()`) can't be
silently forgotten the way manually maintaining the list allowed.


## A TaskBot's platform is a file tag set at creation -- not part of the content

The Control Room UI's "Platform: macOS/Windows" is the file's **`INTENDED_TARGET` tag** (visible in
`GET /v2/repository/files/{id}` -> `tags`). A Windows and a macOS TaskBot with byte-identical content differ only in
that tag; `COMPATIBLE_TARGET` tags are separate and computed from the content (a bot using only shared commands is
compatible with both, which is why a "Windows" bot still ran fine on a Mac). Facts, all confirmed live:
* `POST /v2/repository/files` accepts `"tags": [{"namespace": "INTENDED_TARGET", "value": "MAC_OS"}]` (or `"WINDOWS"`).
  **Omit it and you get a Windows bot**, even if you meant macOS. `AAClient.create_bot` now sets it from the target.
* It is a **restricted tag**: it can never be changed afterwards (`PUT .../tags` -> 400 `restricted.tags`; PATCH/POST
  not supported). To fix a wrong platform, delete the file and recreate it with the right tag.
* API Tasks carry no `INTENDED_TARGET` (only `COMPATIBLE_TARGET`: ONDEMAND_CLOUD, REALTIME_CLOUD, WINDOWS, MAC_OS).
* Read it with `AAClient.intended_target(client.get_file_info(id))`. Verify it after every TaskBot create.

## TaskBot field shapes confirmed by the end-to-end suite (`tests/e2e/`)

* **`FILE` fields** (`TextFile.ReadFile`/`LogToFile.logToFile`/`Browser.downloadFile` "filePath", `File.*`): saved as
  `{"type":"FILE","string":"file:///abs/path"}` for a literal or `{"type":"FILE","expression":"file://$sPath$"}` with a
  variable. The `file://` prefix is part of the value; `make_attribute_value` adds it. (A repository file reference is
  `repository:///...`.)
* **`TextFile: Get text` reads `.txt` only** -- running a bot that read a `.json` path failed at run time with
  "Supported file extensions for 'filePath' are 'txt'". Download/write to `.txt`.
* **Downloads folder**: use `SystemVariablesPackage.GetSystemVariables` with `select: "GetDownloads"` and a `returnTo`
  variable. The documented-looking token `$SystemVariablesPackage:UserDownloadsDirectory$` did NOT compile in our build
  (`DEPLOY_FAILED ... could not find the variable 'UserDownloadsDirectory'`), even though other bots show it.
* **`Browser.downloadFile`** works with just `url`, `filePath`, `overwrite` (+ `version: 3810` as the editor saves it);
  no browser session had to be opened first. It is the cross-platform "download a file" for TaskBots (Rest is
  API-Task/macOS only).
* **Platform tags undercount Windows**: Windows TaskBots use `HEADLESS`-tagged commands (Step, If, Loop, Comment,
  String, Json, ...). `TARGET_REQUIRED_TAGS["taskbot_windows"]` is `{"WINDOWS", "HEADLESS"}`; only `MAC_OS`-only
  commands are refused for Windows.
* **Reading REST responses**: `Rest.restGet/restPut` return a DICTIONARY; `$dResp{"Body"}$` is the body and
  `$dResp{"Response"}$` the status text (`HTTP/ 200 OK`). A PUT body is `headerContentType: application/json`,
  `parameterOption: text`, `jsonPostParameters`.
* **Debugging a TaskBot**: build it without the try/catch and run it on the device; the run's `error.message` names the
  failing line and reason (`RUN_FAILED`/`DEPLOY_FAILED`). The swallowed-exception version only says "failed".

## Field reports from real onboarding builds (merged from shared learnings)

* **Json session `returnTo` is nested**: `{"type":"SESSION","sessionName":{"type":"STRING","string":"Post"},"sessionTarget":"LOCAL"}`
  (`bot_builder.session_ref`). A bare-string `sessionName` makes the push fail `400 invalid.bot.content.update "incompatible
  content"`; `make_node` now normalizes it.
* **A SESSION *field* takes the plain name; `session_ref` is for `returnTo` only.** `Json: Get node value`'s `session` attribute given `session_ref("Quote")` was saved double-nested
  (`sessionName.string` a dict) and the server answered 400 "incompatible content". `make_attribute_value` now keeps just the name from a `session_ref`, and `validate_bot` flags a session name that is not text.
* **`Rest` response variable**: `restGet/restPost/restPut` `returnTo` must be a DICTIONARY with **`subtype: "STRING"`**; without it the
  run is `DEPLOY_FAILED` ("returns DICTIONARY of STRING"). Applies to every collection variable (`find_unsubtyped_collections`).
* **Packages used only in a token**: `$n.Number:toString$` has no node with `packageName "Number"`, so the manifest omitted it and the run
  failed `could not find the action 'toString' in package 'Number'`. `collect_packages_used` now scans for `.<Pkg>:<method>`.
* **`$n.Number:toString$` truncates decimals** (40.71 -> "40"). Use the **`Number: To string`** action (`number#tostring`,
  `numFormatDigits` = 4) into a STRING variable, then embed `$sLat$`. Lint: `find_lossy_number_conversions`.
* **Path lookups are substring searches**: "Bots\\Claude" also matches "Bots\\ClaudesLearnings\\...". `find_file_by_path` now accepts only the exact
  path or whole trailing segments, and raises `PathNotFoundError` otherwise; `ensure_folder` creates what's missing.

## More confirmed shapes (hand-built nodes, from live bots)

All constructed in `scripts/aa_node_helpers.py`; each was copied from a node Control Room saved itself.

* **Boolean assign**: `Boolean.assign` with `source="constant"` and `userDefined="true"|"false"`, `returnTo` the variable.
* **Number assign / counter**: `Number.assignToNumber` with `input` = literal `number` or `expression "$n$ + 1"`.
  (`Number: Increment` did not change the variable -- don't use it.)
* **Conditions** (`If`, attribute `condition` of type `CONDITIONAL`): `numberVariable` (operators `GT`, `EQ`, `NEQ`...),
  `booleanVariable` (`EQ` with `boolean`), `stringVariable` (needs `matchCase` and `isIgnoreCarriage` attributes).
  An `else` is a sibling branch node under `branches`.
* **Try/Catch**: `ErrorHandler.try` with a `catch` branch whose `exceptionType` is `BotException`.
* **Sub-task**: `ApiTask.runApiTask` (see `make_run_api_task_node`): embeds the child's variables, `inputVariables`
  as `$caller$` expressions (even for LIST), outputs via a `returnTo` of type DICTIONARY.
* **Json**: `startsession` (text) returning a SESSION, `getnodelist "$"` (list of elements as JSON text),
  `getnodevalue "$"` (the whole document), `getnodevalue "decoded"` (booleans come back as "true"/"false"),
  `addnodevalue` with `valueType: "Dictionary"` + `dictionaryVal` (edits the open session's document in place),
  `jsontodictionary`, `endsession`.
* **Python Script**: `openScript` (script text in the field) -> `executeFunction` (`functionName`, `argument`,
  `returnTo` a STRING) -> `closeScript` (session `Default`). One function call per item; close on every path.
* **Skill call**: `GenAIPrompt.GenAIPromptCommand` (`make_skill_call_node`), reply in `returns.topChoice`.
* **Gmail send as HTML**: `Gmail.Send` with `bodyFormat: HTML` and the body in `htmlMessage`.

## Logging nodes (package `LogToFile`) -- confirmed by a bot built in Control Room

* **Log to Server** (`logToServer`; TaskBots and API Tasks): `textToLog` (literal `string`, or `expression` when it has a `$var$`), `variables`
  `{"type": "VARIABLEMAP", "variableMapNames": ["sfilepath", ...]}` (**lowercased**; empty = all variables), `tags` (text), `logLevel` (`Info`, `Debug`,
  `Warn`, `Error`, `Emergency`). Builders: `make_log_to_server_node`, or a step with `logtofile#logtoserver` (the compiler maps the `VARIABLEMAP2` type).
* **Log text to file** (`logToFile`; TaskBots only): `filePath` (`FILE`, `file://` + path), `logContent`, `appendTimestamp` (bool), `logOption`
  (`APPEND_FILE`/`OVERWRITE_FILE`), `encodingValue`. Builder: `make_log_to_file_node`. There is also `logVariablesToFile`.
* Both are for debugging; see `references/debugging-with-logs.md` (the `bLogging` switch, the ~900 character limit, reading the logs back).

## Excel (Excel_MS) on macOS and Windows -- confirmed by a TaskBot that ran on a Mac

Evidence: `tests/fixtures/live_runs/ExcelDownloadLoop_macOS.json` (download an .xlsx, loop its 390 rows, show a Message Box; the row
count matched the file). Helper: `scripts/aa_node_helpers.excel_row_iterator`.

* **The Excel session is the Open node's `returnTo`, not a field.** `OpenSpreadsheet` has no `session` attribute. Give the node
  `return_to=SESSION("ExcelFile")` (nested `sessionName` + `sessionTarget: LOCAL`). Everything that touches the workbook
  (`CloseSpreadsheet`'s `session`, the row iterator's `session`) must name the same session. Without it the push is accepted but the
  deploy fails ("File not found" / compile error).
* **Row loop**: a `Loop` with `loopType: ITERATOR` and the compound attribute from `excel_row_iterator(session, record_var)`
  (`loop.iterators.excel`, `loopSelection ALL_ROWS`, `readOption READ_CELL_VALUE`). `record_var` is a RECORD variable; read a
  cell as `$rExcelRow{Header}$` (the header text of the column). The workbook must be opened with `containsHeader: True` for that.
* **Loop body**: `compile_steps` children must be step dicts, not built nodes. Compile the Loop step, then attach the body nodes
  to `loop["children"][0]["children"]`.
* **Open in `EDIT` mode** (`fileAccessMode: "EDIT"`) even for a read-only job, and close with `isSave: False`. With `READ_ONLY`
  the iterator failed on macOS with "Unable to fetch values for range 'A1:E391'" (observed once; EDIT worked, nothing was saved).
* **A Message Box with `closeMsgBox: True` and `timeOut: 30`** (a checked checkbox plus its child, as flat siblings) was accepted by
  Control Room and ran. Whether the box really closes after 30 seconds was not separately watched.
* **`Number: To string` truncates, it does not round**: with `numFormatDigits: 2`, 19199461.4388 came out as 19199461.43.
  Round first if you need rounding.

* **`String: Find` returns a NUMBER, 1-based, and 0 when the text is not found** (never -1). Confirmed in two mock API Tasks that decide "contains"/"ends with": a regex `Find` with `If nPos GT 0`.
  The catalog gives no return types for actions, so a wrong guess runs green and decides wrongly: saving the result to a BOOLEAN variable is refused at deploy ("returns a value of data type 'NUMBER' ... saves it to ... 'BOOLEAN'"),
  but comparing it as if -1 meant "not found" silently makes every input match. A regex such as `@bigcorp\.example\z` worked for "ends with".

## Document-Extraction: extract a document through a learning instance (Windows TaskBot) -- confirmed live

Two nodes, both from package `Document-Extraction` (Windows Bot Agents only). Builder: `scripts/da_extract_bot.py`.

```json
{"commandName": "ExtractionCommand", "packageName": "Document-Extraction",
 "attributes": [
   {"name": "inputFilePath", "value": {"type": "FILE", "expression": "$fInputFile$"}},
   {"name": "SelectLearningInstance", "value": {"type": "STRING", "string": "FROM_TEXT"}},
   {"name": "learningInstanceFromText", "value": {"type": "STRING", "expression": "$sLearningInstanceName$"}},
   {"name": "learningInstanceFromTextVersion", "value": {"type": "STRING", "string": ""}},
   {"name": "outputMode", "value": {"type": "STRING", "string": "OUTPUT_MODE_SERVER"}},
   {"name": "additionalSetting", "value": {"type": "STRING", "string": "None"}},
   {"name": "aariRefId", "value": {"type": "STRING", "string": ""}}],
 "returnTo": {"type": "VARIABLE", "variableName": "rExtractResult"}}
{"commandName": "GetDocumentData", "packageName": "Document-Extraction",
 "attributes": [{"name": "documentID", "value": {"type": "STRING", "expression": "$sDocumentId$"}}],
 "returnTo": {"type": "VARIABLE", "variableName": "rGetResult"}}
```

- `rExtractResult` and `rGetResult` are `RECORD` variables. `$rExtractResult[0]$` is the document id and `$rExtractResult[3]$` the
  status text. `$rGetResult[3]$` is the whole extracted payload as one JSON string (`{"fields": {...}, "tables": {"table": [...]}}`);
  the other slots are nested maps and cannot be assigned to a STRING.
- `SelectLearningInstance` is a two-option radio. `FROM_TEXT` ("Variable") takes the learning instance NAME in
  `learningInstanceFromText`; `FROM_API` ("Server instance") is for one instance picked from the dropdown. `FROM_API` with an expression
  ran through the API but the editor flagged the content, and the Control Room's message named `inputFilePath`, not the real field.
- Packages needed in the bot's `packages`: `Document-Extraction`, `Step`, `String`. Give each Step a `title`.

