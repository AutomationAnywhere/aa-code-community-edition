# AI Skills (`.prompt` assets): building, editing, calling

An AI Skill is a saved prompt + model connection that an API Task calls (`GenAIPrompt` package) or an
AI Agent uses. It is NOT a node graph: no `nodes`/`packages` to compile, so `compile_bot` does not apply.
Helpers live in `scripts/aa_assets.py` (`new_ai_skill`, `set_skill_prompt`, `set_skill_variable`,
`make_skill_call_node`); the real shape is pinned by `tests/fixtures/ai_assets/DraftEmail.aiskill.json`.
Content type: `application/vnd.aa.prompt` (`target="ai_skill"` in `AAClient`).

## Shape

```
{metadata, query, messages, variables, outputVariables, desktopOperationInput, packages}
metadata.connectionDetails = {name, model, vendor, customSettings{...}}     # the model connection
query    = {type: PROMPT, children:[{type: PLAIN_TEXT, attributes:[{name:"text", value:{string: <prompt>}}]}]}
messages = [ {type: SYSTEM_PROMPT, children:[PLAIN_TEXT]}, {type: PROMPT, children:[PLAIN_TEXT]} ]
variables = [ {"variable": {name, description, type:"STRING", defaultValue, input:true, inputRequired:true, ...},
               "sampleValue": {...}} ]          # NOTE the extra "variable" wrapper, unlike an automation's flat list
```

* **The prompt text lives in two places that must stay identical**: `query...string` and the `PROMPT`
  entry of `messages`. The `SYSTEM_PROMPT` message is separate. `set_skill_prompt` writes both.
* Inputs are referenced in the prompt as `$variableName$` (put the data at the end of the prompt, after
  the instructions, so it is the last thing the model reads).
* **A skill that runs is not a skill that opens.** Skills built without the fields below ran fine but the editor
  refused to open them. Compared with one the editor created (fixture `skill_template_aiae_skills_ui.json`), two
  things were missing: `customSettings.data_filter` (an empty LIST) and the current GenAIPrompt package version (13.2.5;
  older 13.1.1 was used). `new_ai_skill` now emits both. (`sampleValue` on the input variables is only an optional
  placeholder for the editor's test pane; it is not needed.)
  For a skill that already exists, `lint_skill_shape(content)` lists what is missing and `repair_ai_skill(client,
  file_id)` patches it in place (private, checked-out files only). Run the lint on any skill you create or find.

## Creating one -- bind it to a REAL model connection the user may use

A skill is bound to a model connection by **the connection's own id** (`metadata.id` = the connection id) plus its name, model, vendor
and that connection's own parameters as `customSettings`. Anything invented -- a made-up id, a hard-coded model name, a parameter
set that isn't the connection's -- saves cleanly but produces a "corrupt" skill that won't open in the editor or fails at run time
(`User input is missing for temperature`). So never guess; ask the Control Room:

```python
from scripts.aa_assets import usable_model_connections, pick_model_connection, create_ai_skill
for c in usable_model_connections(client):              # GET /gai/prompttools/v1/modelconnection/list (Chat models), + permission check
    print(c["name"], c["vendor"], c["model"], "USABLE" if c["usable"] else "not usable: " + c["reason"])
conn = pick_model_connection(client, "AIAE - Skills")    # raises PermissionError/ValueError with the usable alternatives
file_id = create_ai_skill(client, "DraftEmail", "Writes a deal-analysis email as JSON {subject, body}.", folder_id, PROMPT, SYSTEM,
    [{"name": "sDealsJson", "description": "JSON array of deals ... (format, example, where it comes from)", "default": SAMPLE}], conn)
```

* **Permission is role-based.** A connection lists the roles allowed to use it (`selectedRoles` on its detail); the user must hold at least one
  of them (their roles: `GET /v2/usermanagement/users/{id}` -> `roles`, works for a non-admin API user). `usable_model_connections` does this
  check for you and only lists as usable what the user can actually use -- on the training tenant 17 of 29 were. Offer only usable ones.
  If the connection the user wants isn't usable, say so and tell them to ask a Control Room admin to add one of their roles to it (or pick
  another); don't build on it, the skill would fail when run.
* Prefer a Claude connection when several are usable (best for writing and analysis); otherwise let the user choose.
* `create_ai_skill` is the editor-equivalent sequence (create the file, empty content, dependencies, then `PUT /gai/prompttools/v1/prompt-templates/{id}`
  with the full template). Variables need a non-empty sample value. `new_ai_skill(..., conn)` alone builds the content if you want to save it yourself.
* Editing an existing skill is different: GET its content, patch (`set_skill_prompt`), PUT it back -- the connection is already bound.
* Right after deleting and re-creating a file with the same name, the new file can briefly answer "File not found"; wait a few seconds and retry.

Give every skill variable a real description and a **representative default** (the default is what the
person sees when they hit Test in the editor -- include every field the prompt talks about, or the new
behavior can't be exercised).

**Safest start: a skill the Control Room UI created.** Skills generated from scratch or copied from an older skill's JSON
were unreliable in the field. A UI-created skill (minimal: placeholder prompt text + a model connection) is pinned in
`tests/fixtures/ai_assets/skill_template_ui_minimal.json`. Change only the three prompt texts (`query`, the SYSTEM_PROMPT
message, the PROMPT message) and add INPUT variables; keep `metadata.id`, `connectionDetails` and the four built-in OUTPUT
variables the UI adds (`result_response`, `result_error`, `result_success_status`, `result_citations`). `new_ai_skill()` now
adds those four outputs. If the user can create an empty skill in the UI first, have them, then `set_skill_prompt` it.

## Editing an existing one

1. `GET .../content` first. The user edits skills live in Control Room; never regenerate a skill from your
   script and overwrite their changes. Patch the fetched content (`set_skill_prompt`) and PUT it back.
2. **Check `botStatus` (`client.get_file_info(id)`).** Only `CHECKED_OUT` files are editable through the API.
   A `CLONED` file (what you get when a skill was copied/imported into the private set) answers every PUT
   with `400 repository.file.clone.edit.failure "File clone cannot be changed"`; `save_bot_content` raises
   `FileCloneReadOnlyError`. A checked-in (public) file: `client.check_out(public_id)` returns the editable private copy
   (`PUT /v3/repository/checkout/{id}`, found in the Control Room's own script); edit that, then `client.check_in([private_id], comment)`
   puts it back under the same public id. Do it only for files the user said to change, because the public copy is visible to everyone.
   A private CLONED copy of a file you did not check out yourself cannot be edited.
3. Public and private working sets can hold *different* copies (same name, different file ids). Confirm which
   id the calling task actually references (`GenAIPromptCommand` -> `inputData.FilePath`) before editing.

## Writing the prompt (what worked, what failed)

* **Document every input field the model will see.** New data in the input JSON is invisible until the
  prompt explains it. When an upstream tool adds a field (e.g. `vin_decode`), add a section that lists its
  sub-fields, says how reliable each is, and says what to do when it is missing ("ignore silently, never
  invent").
* **Say how much to trust noisy fields.** A scraped boolean that is `false` often just means "not found".
  The prompt must say so explicitly, or the model states the false as fact ("this has a branded title").
  Define positive claims as allowed only on an explicit `true`.
* **Ask for interpretation, not recitation.** An email that lists each record with its fields reads like a
  spreadsheet. Structure the output as: a written analysis first (the short version, top picks by the
  model's own judgment, patterns across records, what to do next), then compact per-record reference
  cards. Tell it to compare records against each other and to vary wording.
* **Handle empty input** ("write a short honest email, do not invent one").
* **Structured output**: ask for ONE JSON object with fixed keys, "no markdown fencing". The model adds
  ```json fences anyway -- the calling task must strip them before parsing (see below).
* **HTML bodies for email**: if the sender supports HTML (Gmail Send `bodyFormat: HTML` / `htmlMessage`),
  have the skill emit real HTML in the JSON `body` and list the allowed tags (`p h3 strong a ul li hr code`).
  Markdown renders as literal asterisks. No `style`/`html`/`body` wrappers.
* **No stray dollar signs.** A literal `$` anywhere in a prompt that also contains a `$var$` token breaks the
  deploy-time token scan. Write money as words ("dollars") in the prompt; the model's *output* can contain
  `$` freely. `check_prompt_tokens` enforces this.
* Keep the system prompt short and about tone; put the task in the prompt.

## A skill that writes HTML for a Form

The usual way to give a person a rich results screen: the skill takes the data (JSON text in a String variable) and returns an HTML fragment in `topChoice`; the Process passes it to a Form with one large Rich text editor field (`scripts/forms.py` `richtext`, read-only). The same fragment can also carry the decision (`capabilities/process/references/copilot-review-screen.md`).
* **Prompt:** say who reads it and what they need first; name the sections and table columns; inline styles only; no `<html>`/`<head>`/`<body>`, no scripts, no markdown fences, no form controls; say what to show when a value is missing; bound the length of any free text. No dollar signs in the prompt or the output (a `$...$` pair is read as a variable).
* **Put a worked example in the prompt.** A layout description alone gave oversized tiles and loose spacing; a compact example fragment with "match this look and spacing; one row per input item" fixed it. Set the font size on every `td` (table cells do not always inherit it).
* **After the call:** check `success` before handing the HTML on; keep the text from the first `<` to the last `>` (models often open with a sentence or a ```html fence and close with a ```); on failure or an empty result fall back to a plain table built in code, labelled as such. Run `review_screen.lint_fragment` on the result in the self-test.
* The reply is untrusted: a document the skill summarised can make it write script or handlers. Strip them in the wrapping task before the Form shows it.

## Calling a skill from an API Task

`make_skill_call_node(skill["variables"], "<repository path of the skill>", {"sDealsJson": "sDealsJson"},
"sEmailDraftRaw")` builds the `GenAIPrompt.GenAIPromptCommand` node. The node embeds a **flattened snapshot**
of the skill's variables and references the skill by repository URL, and the reply comes back in
`returns.topChoice`. The caller's `packages` array must contain `{"name": "GenAIPrompt", "version": ...}`;
`collect_packages_used` does not detect it from this node, add it explicitly (copy the version from an
existing bot that uses it).

**Gotchas verified live (ExampleApp build):**
* The node names the skill in **two places**: `inputData[FilePath]` and `automation.file`. The engine runs
  `automation.file`. A node copied from another task and re-pointed only via FilePath silently keeps running the OLD
  skill (symptom: empty reply, no task error). `make_skill_call_node` sets both; set both when hand-patching
  (`repository:///` + path with `/` separators and `%20` for spaces).
* The node's return keys come from the **package**: `topChoice` (text), `topChoiceCitations`, `error` (text), `success`
  (boolean). Anything else (e.g. `result_response`) fails compilation: "The action returns variable key '...', but not
  defined in package". **Always map `error` and `success` while building** (`error_variable=`, `success_variable=`): a
  failed call then reads "Following variables are expected ... Missing Variables: [...]" instead of an empty answer.
* Only variables with `input=true` go in the node's `variables`/`inputVariables`. Mapping the skill's `result_*` outputs
  fails deployment with a generic "preprocessing" error. (Also caused by an undefined `$var$` or a literal `$` next to a token.)

**A prompt-only change needs no change to the caller** -- the interface (variable names/types) is what the
node snapshots. If you add/rename a skill variable, rebuild the node snapshot too.

Parse the reply defensively: strip a leading ```json (or ```) fence and a trailing ```, then `Json: Start
session` on the text and `Json: Get node value` for `subject` and `body`. Wrap parse+send in try/catch and set
`bSuccess`/`sErrorMessage` (see `solution-design.md`).

## Testing

* **A skill cannot be run on its own through the API.** Deploying the skill file gives `DEPLOY_FAILED ... No packages
  defined in the AI Prompt file`. Test it through a tiny API Task: one `make_skill_call_node(..., error_variable=,
  success_variable=)` node, inputs/outputs for each skill variable plus `sReply`/error/ok, then
  `run_and_capture_output` (verified live: two words in, a sentence out, `bSkillOk` true).

* Fastest: the user hits Test in the skill editor (the default value is the test input). Ask them to paste the
  output back; fetch the skill afterwards and compare against what was expected.
* Through the API: run the calling task headlessly (`run_and_capture_output`). If the task also sends an
  email, test with a recipient you control and say so first -- sending is an outward-facing action.
