# Custom connectors: any REST API as a package

A **custom connector** is a package-like wrapper for one REST API. Each *action* is one HTTP call; once published, the connector is a normal package
(Packages > Published, "Created from: Connector") whose commands appear in API Tasks and TaskBots with proper inputs and outputs. Use it when an API will
be called from more than one automation, or by people who should not hand-write REST calls: write the connector once, everyone reuses the actions.
For a single one-off call, a REST node is still simpler (integration order in `SKILL.md`: out-of-the-box package, saved choice, **existing connector**, REST/Python, custom package).

Everything here was run on a real Control Room (2026-10-31): the editor was driven through its UI, its API calls were recorded and replayed, a no-authentication
connector (JSONPlaceholder) was published twice and all six of its actions ran from an API Task, and an authenticated one (eBay: eight actions, its logo, a token from
the Credential Vault) was built through the API only, published twice, and called from an API Task.

## The flow

```bash
python3 scripts/connectors.py create  spec.yaml [--icon logo.svg] [--auth bearer]   # OpenAPI 3 file (YAML needs PyYAML; JSON always works) -> a DRAFT, reviewed
python3 scripts/connectors.py test    ID "Get a post" id=3 # the editor's Test tab, from the API: real call, status + body
python3 scripts/connectors.py publish ID                   # DRAFT -> package, next version (1.0.0 the first time); ask the user first
python3 scripts/connectors.py update  "Package name" spec2.yaml   # change a published one: new draft, then publish again
python3 scripts/connectors.py list | delete ID [ID ...]    # drafts only
```

`create` prints **notes** (things in the spec it did not cover, e.g. an authentication type) and **problems** (what `review_connector` found in what the Control Room
actually stored). Fix both before publishing; `publish` refuses a draft with problems unless `--force`.

**Publishing is visible to everyone who can see packages, and the plugin has no call to take a published version back** (the Published tab has Remove and
Disable buttons; their API was not tried). Build and test as a draft, and publish only when the user has said to. A draft can be deleted freely.

No OpenAPI file? Build the document by hand (`scripts/connector_builder.py` documents the shape) or let the user create actions in the editor
(Manage > Packages > Connectors > **Create connector**); every API call below works on a connector made either way.

## What the editor's own import leaves undone (and `connector_builder.py` does)

The editor can import an OpenAPI file itself (Import API definition). It parses the file in the browser (no API call), saves with the Save button, and leaves
these for the author. They matter once many people reuse the connector:

| The import leaves | `connector_from_openapi` does |
|---|---|
| base URL keeps its trailing slash, so calls go to `https://host//posts` | strips it |
| `Accept` / `Content-Type` are inputs every bot author must fill in | **hard coded** (fixed value, not an input) |
| every body field is optional, even when the spec requires it | spec-required fields are **mandatory** (`optional: False`) |
| body fields have no description | spec description, else "Value for 'x'." (never blank) |
| response is not mapped, so a later step cannot pick out a field | each response field becomes an output (nested objects flattened, arrays as one LIST) |

Action names come from the spec's `summary`, else the `operationId` in words, else method + path; they are kept unique and cut to 50 characters (the editor's limit
for the connector's own name; no limit for actions was seen). `review_connector(doc)` checks any document (generated, imported, hand-edited) for exactly these, plus a path placeholder with no matching parameter and names over the limits.

## The document (what the editor saves)

`PUT /acf/v1/connector/update/{id}` takes the whole thing: `{name, description, version:"", baseUrl:{raw}, apiType:"REST", actions:[...], connectorVersion:1}`.
Each action: `{name, description, method, uri ("/posts/{id}"), params:[{type: PATH_PARAM|QUERY_PARAM|HEADERS, attribute:[...]}], request?, response?, error:{hasError:false}}`.

An **attribute** is one value. The two flags are what the editor's labels mean:

| Editor setting | Stored as |
|---|---|
| Value will be: **User provided** | `requiredInput: true` |
| Value will be: **Hard coded** (fixed, cannot change after publishing) | `requiredInput: false, optional: false, label: null, description: null`, value in `value.string` |
| Is this field mandatory? **Yes / No** | `optional: false / true` |
| Secured | `secure: true` |

`value` is `{"type": "STRING"|"NUMBER"|"BOOLEAN"|"LIST", "string"|"number"|"boolean": ...}`. Path and query values are STRING (that is what the import makes); body fields follow the schema.

* **Request body**: `request: {type:"RAW", raw:{body:"<sample JSON>", variables:[{path:'$["userId"]', attribute}]}}`. JSON bodies only; form/multipart bodies are not generated (a note says so).
* **Response mapping**: `response: {body:"<sample JSON>", variables:[{path, attribute}]}`. An object response maps each leaf at its JSON path (`$["address"]["city"]`);
  the editor names a nested leaf by its last key (`city`), so two same-named leaves would shadow each other, and the builder joins the path (`address_city`) only then.
  Any array, at the root or inside an object, is **one LIST attribute** (root array: path `""`, name `list`). A 204/no-body response has no mapping.
* Control Room fills the rest (`location`, `prefix`, `disabled`, `streamFiles`, the default icon); send only what the builder sends.
* **Limits the editor shows**: name 50, description 255, label 40 characters. Real specs have long HTML descriptions (eBay's run to 2,800 characters), so the builder
  strips the tags and cuts at the end of a sentence (`tidy`). A parameter's `default` becomes the input's default value (eBay's marketplace header defaults to `EBAY_US`).
* **The logo is not part of the document.** `PUT /update` accepts an `icon` and silently keeps the default one. The logo goes up with its own call (below), SVG only,
  under 100 KB; the editor fits a non-square logo to a square, and `icon_from_svg` does that centring itself and refuses scripts, event handlers and external references.

## Using a published connector from a bot

The package name is the connector's name; each action is a command named after the action ("Get a post" -> `GetAPost`, catalog key `claude jsonplaceholder#getapost`).
Refresh the catalog first (`setup.py` / `build_catalog.refresh_catalog`), then:

```python
from scripts.aa_node_helpers import connector_call, step
call = lambda action, inputs, ret: connector_call(catalog, "Claude JSONPlaceholder", action, inputs, return_to=ret,
                                                  base_url="https://jsonplaceholder.typicode.com")
nodes = compile_steps("api_task", catalog, [call("Get a post", {"id": "3"}, "dPost")])      # + DICTIONARY variable dPost (subtype ANY)
#   then read it:  str_assign("sTitle", "$dPost{title}$")
```

What a connector command looks like (all found by running it):

* Every command has `session` (text, default `Default`: the name from an Authentication action; keep `Default` when the connector has none) and `baseUrl`
  (typed **CREDENTIAL** but just the URL; the editor offers Credential / Variable / Insecure string for such a field, and `PlainValue(url)`, which `connector_call` uses, is the Insecure string: `{"type": "STRING"}`. A bare string for a CREDENTIAL field is still refused on purpose; a real secret goes through `CredentialRef`).
* The inputs are **not** named after the API's fields: the editor numbers them by position (`id3`, `userid4`, `title5`, `body6`). `connector_call` resolves the real names from the catalog, so pass the API's field names (case and punctuation ignored).
* The result is a **DICTIONARY** with `response` (the raw body text), `statusCode`, `headers`, and each mapped field (`list` for an array response).
  **`statusCode` is a NUMBER**: `$dResult{statusCode}$` into a String assign fails with "expecting 'String' received 'Double'"; take it with a Number assign (`assignToNumber` with an expression). Mapped numbers (`id`) are numbers too.
* The package listed `allowedAgentTargets` HEADLESS and MAC_OS. **Windows was not shown on this tenant's connector package and was not tested**; check the catalog entry's `allowedAgentTargets` before building a Windows TaskBot on a connector.
* Proof: `tests/fixtures/live_runs/ConnectorCall_APITask.json` (all six actions: Get 200, Create 201 with id 101, List 200, Get a user, Update, Delete 200) and `tests/test_connector_nodes.py` rebuilds those nodes exactly.

## The API (Control Room "ACF", `/acf/v1/connector/...`, the same `X-Authorization` token)

| Call | Path | Notes |
|---|---|---|
| list drafts | `POST /list` `{}` | a connector leaves this list when published |
| create | `POST /create` `{name, description, type:"REST", baseUrl}` | 201, a DRAFT with no authentication |
| read | `GET /definition/{id}` | the document the editor opens |
| save | `PUT /update/{id}` | whole document; `{"success": true}` |
| edit details | `PUT /edit/{id}` `{name, description, type, baseUrl}` | what the editor's File properties dialog sends |
| test an action | `POST /test/{id}` `{method, url, headers:[{key,value,type:"STRING"}], request:{type:"RAW", raw}}` | Control Room makes the call; returns `{apiResponse, apiResponseCode, apiHeaders}` |
| publish | `POST /publish/{id}` `{"version": "1.0.1"}` | **version is required** (`{"packageVersion"}` and an empty body are both 400 "Package version is blank"); asynchronous; poll `list_package_versions` |
| draft from a published one | `POST /package/edit` `{id, version, artifactName, packageName}` | the id/version/artifactName are a `list_package_versions` row; returns a new DRAFT |
| logo | `PUT /icon/{id}` multipart: `isSystemDefault=false` and `pkg_icon` (the .svg file) | the editor's Edit icon > Save. A `file`/`icon` field name answers 400 "Package icon is empty" |
| delete drafts | `DELETE /` `{"ids": [...]}` | |

After publishing, the new version is `DEFAULT` and the previous stays `ENABLED`. Names are limited to 50 characters, descriptions to 255.
**Names: letters, digits and spaces only.** A name with a hyphen ("Claude Open-Meteo") makes `publish` answer `{"success": true}` and then never produce a package, with no error anywhere
(`wait_for_connector_package` times out). Rename the draft (`PUT /edit/{id}`) to "Claude OpenMeteo" and publish again: it appears at once. `review_connector` flags such names.
Wrapped by `AAClient.list_connectors / create_connector / get_connector_definition / save_connector / set_connector_icon / test_connector_action / publish_connector / edit_published_connector / delete_connectors / wait_for_connector_package`.

## Authentication

The editor's **Authenticated** switch adds an `Authentication` action; the document carries it as `authAction`. The types: Basic, OAuth 2.0 (a Control Room managed
connection, set up by an administrator), API Key, AWS Signature, Custom. The builder writes two of them from the spec's `securitySchemes`:

| Spec says | Builder writes | Run on a real Control Room |
|---|---|---|
| `apiKey` in a header; `http` `bearer` | `API_KEY`: `{apiAuth: {location: HEADER, header: [{keyName, prefix}]}}` | yes: eBay (Bearer) and an echo API (`X-Api-Key`) |
| `oauth2` `clientCredentials` (token URL on the connector's own host) | `CUSTOM`: a token request (POST, form `grant_type` + `scope` hard coded, `Authorization` header as a secured input) whose `access_token` is sent on later calls as `Authorization: Bearer` | accepted and stored by the Control Room (read back); **not run** (see the Basic header below) |
| the same with `--auth bearer` | `API_KEY` Bearer: the bot brings the token | yes |
| anything else (API key in the query, Basic, authorization code, OpenID) | nothing; `spec_notes` says what to switch on in the editor | no |

What running them taught (all in tests):

* **A prefix has no trailing space.** The Control Room puts one between the prefix and the value. `Bearer ` is sent as `Bearer  token` (two spaces; seen in an echo of the
  request headers) and eBay answered "Missing access token". `review_connector` flags it.
* **`customAuth` must not contain its own `error` block**: 400 "Invalid request payload found". The `error` belongs on `authAction`.
* **After authentication the commands change.** `Authentication` takes `session`, `baseUrl` and the credential (`token`; the name comes from the type). Every other
  command takes only `session`, with no `baseUrl`, and its `session` must be the one the Authentication used (any text; there is no "Default" any more).
  `connector_call` handles both: `connector_call(cat, pkg, "Authentication", {"token": PlainValue("$sToken$")}, base_url=..., session="ebay")`.
* **The credential field takes an "Insecure string", which may name a variable.** `PlainValue("$sToken$")` saves `{"type": "STRING", "expression": "$sToken$"}` and the token a REST step
  fetched reached the connector; nothing secret is written into the bot. Do not use `{"type": "CREDENTIAL", "string"/"expression": ...}`: it runs, but the editor shows
  the field empty and red (a person opening the task sees a broken bot; that is how it was caught), and a Variable-mode field wants a credential-typed variable. A static
  secret goes through `CredentialRef`.

### eBay, the worked example
`tests/fixtures/connectors/ebay.openapi.json` is eBay's published Browse and Taxonomy definitions cut down to eight application-token actions (search, get item,
get item by legacy id, get items in a group, default category tree, category suggestions, subtree, item aspects) with trimmed responses.
`https://github.com/AutomationAnywhere/aa-code-community-edition/blob/main/tests/fixtures/live_runs/EbayConnector_APITask.json` ran COMPLETED against the real eBay API (token from the user's Credential Vault credentials through the REST
package, as their EbayListingsFetch task does; then the connector). Things eBay (not the connector) needs:

* **The token request wants `Authorization: Basic base64(app id:cert id)`.** No bot command computes base64, and the vault holds the two ids separately, so the generated `CUSTOM`
  authentication needs a vault attribute that already holds the whole `Basic ...` header value. Without one, use `--auth bearer` and fetch the token with a REST node (Basic mode
  reads the two vault attributes itself), as the sample task does. (An administrator can also create a Control Room OAuth 2.0 connection and use the `OAuth 2.0` type; not tried.)
* An item id such as `v1|123|0` contains `|`, which is not valid in a URL: replace it with `%7C` in a String replace step before passing it as a path value (a raw `|` fails with
  "Error executing the command"). The connector does not encode path values.
* Taxonomy category ids belong to one tree: tree `0` is eBay US; eBay Motors categories (6001, 180045) are in another and answer 400 "does not belong to specified category tree".

## Not covered or not verified

* Running the generated `CUSTOM` (OAuth client credentials) authentication; Basic, AWS signing, an API key in the query string, the Control Room OAuth 2.0 connection type.
* Non-JSON bodies (form, multipart), file streaming, cookie parameters. PATCH actions are generated but were not tested.
* Windows bots on connector commands (see `allowedAgentTargets` above). `$ref`s to other files (only `#/...` references inside the spec are followed). Swagger 2.0 (convert to OpenAPI 3 first).
* Removing or disabling a published connector version: the Published tab has Remove and Disable buttons; their API was not tried. Do it in the UI if the user wants a version gone.
