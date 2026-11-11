# Co-Pilot review screen in one rich text field

Use it when a Process sends a person a review screen that needs more than text boxes: a large title, a decision dropdown with a note, tabs, compact cards, status pills, collapsible sections. The whole screen is the value of **one read-only RichTextEditor** on one Form step. The task's own Submit button completes it, and the Process reads the reviewer's choice and note back from the HTML the Form returns.

Source: a pattern built and verified in one tenant on 2026-11-11 (Salami Slicing demo, request 586-25), ported to the native CE tools. The markup builders and the read-back are in `scripts/review_screen.py` (tested offline); the live behaviour below was confirmed in that tenant only. AI-generated content: review before customer-facing use.

## How it relates to the display-only approach
The hybrid plugin already directs an AI Skill to write an HTML fragment into one large read-only Rich text editor field, with the decision in native fields (dropdown, text area) below it. That stays valid and is the safer choice when the tenant might block inline handlers. This pattern goes further: the decision and note live inside the same field, so the whole screen is one element and nothing sits below it. Carried over unchanged: a worked example in the skill prompt, no dollar signs, clean the skill's reply down to the HTML (strip a leading ```html fence and any text before the first tag), and ask the user once whether they want a traditional Form or an HTML screen. An agent cannot set a Rich text editor field (hybrid's relay workaround is a hidden TextArea plus a form rule, which CE does not build), so use this in a Process step, not as an agent's Form tool.

Which to recommend: B (display-only HTML above native decision fields) for a rich, non-interactive presentation that leads to a simple approve or deny; this pattern (C) when the presentation should be more interactive, with tabs, collapsible detail and the decision kept with the content. Tabs and sections also work in B, because both use a read-only field: what separates B from C is where the decision lives (native fields below, or inside the field).

## What the tenant showed (each point was tested)

| Finding | Consequence |
|---|---|
| The Form returns the field's HTML as it stands at the **last input event**, not the state of controls inside it. A plain select, input, textarea, checkbox or radio loses its state. Changes a script makes to the markup are kept if an input event fires afterwards. | Each control carries an inline `oninput` handler that writes its state into the markup (`SELECT_HANDLER`, `TEXTAREA_HANDLER`). Code that changes the screen fires an input event on a control that has the handler when it is done (`el.dispatchEvent(new Event('input',{bubbles:true}))`). |
| A `<script>` tag does not run; inline handlers do. | Put code in `onclick`, `oninput` or a hidden `<img src="x" onerror="...">`. |
| Inline `oninput` handlers run in a read-only field. | The decision block works in a read-only field. |
| `<details>` sections and CSS-only radio tabs respond to clicks only when the field is read-only. | Keep the field read-only. |
| Text typed into a `contenteditable` cell is returned too. | Possible for free text, but a textarea with a handler is cleaner. |
| Native Form fields (text area, dropdown, radio) return what the reviewer entered. | Valid fallback if handlers are ever blocked: native fields below the HTML, no parse step. CE builds TextBox, TextArea, Label, RichTextEditor and Date only, so a dropdown or radio would have to be added in the Form designer. |
| The field height is fixed in the design. | Measure it (see "Sizing"). |
| The field label shows as small text on top. | Label empty; the title goes in the HTML. |
| Form CSS reaches only the outer wrapper of the field; the editor's inner area has its own grey background. | Add `.aa_field--richtexteditor *` with a transparent background (`FORM_CSS`). Inline styles in the HTML still win, so cards keep their fill. |
| Grey left after that is the panel written into the HTML. | Change the panel colour in `screen(background=...)`, not in the Form CSS. |

## Build it (native CE tools)

1. **AI Skill** `AS_<Name>_Screen` writes the body HTML (the tabs' content, not the title or decision block). All inputs are Strings with defaults. The prompt must demand: one HTML fragment, no code fence, no script, no input, button, textarea or select, no dollar signs, compact cards (border 1px E3E7EC, radius 8px, white, padding 4px 10px, 11px grey label over a 13px value, margin 0, a font-size on every `td`), pills from `review_screen.PILLS`, `<details>` for collapsible parts, and a bounded message length (four to six sentences). Put one **worked example row** in the prompt: without it the model produced oversized boxes and empty bars. Needs a Chat model connection (`capabilities/ai-skill/references/ai-skills.md`).
2. **API Task** `AT_Build_<Name>_Screen`: inputs as Strings; calls the skill inside Try/Catch plus a status check, with a labelled fallback table. After the call, set `sHtml` to the panel open + title + decision block + the skill's HTML + panel close. The decision block is fixed markup in the task, never written by the AI: paste the output of `review_screen.decision_block(...)` into the task. Strip anything the skill should not have written (see "Safety").
3. **API Task** `AT_Parse_<Name>_Decision`: input `sReviewHtml`; outputs `sDecision`, `sNote`. For each option, `String: Find` with `isRegularExpression` true, case sensitive, on `(<option[^>]*value="Clear"[^>]*selected)|(<option[^>]*selected[^>]*value="Clear")`: a result above 0 means that option was chosen, otherwise the safe default. Note: extract the text after `id="cp_note"`, then after `>`, then before `</textarea>`; replace `&lt;`, `&gt;`, `&amp;`; trim; empty or the placeholder text becomes `N/A`. `review_screen.parse_decision` and `parse_note` do the same in Python, which is what the self-test uses to check the task's answers.
4. **Form**: `form = review_screen.review_form("<Title>", height=<measured>)` then `forms.create_form(client, name, folder_id, form)`. Paste `review_screen.FORM_CSS` into the Form designer's Styles (the stored JSON shape of a form's styles was not captured, so `create_form` leaves them empty).
5. **Process**, in this order: `api("Build", ...)`, `form_step("Review", path, form, ["Submit"], {"RichTextEditor0": ref("Build", "sHtml")}, task_name=...)` (contributor CREATOR as for every demo form), `api("Parse", ..., {"sReviewHtml": ref("Review", "RichTextEditor0")})`, then an `if_` on `ref("Parse", "sDecision")` and the apply step. The pressed button does not carry the decision (there is one button), so branch on the parsed value.
6. **Test with a real person pressing Submit**, once per decision, and read the returned HTML. Values submitted through the API do not run the handlers and prove nothing about the screen.

## Fixed pieces (in `scripts/review_screen.py`)

* `decision_block(options, default)`: yellow card (FFF8E1) with `<select id="cp_dec" name="cp_dec" oninput=...>` and `<textarea id="cp_note" name="cp_note" rows="3" oninput=...>Add your note here</textarea>`. The default option is preselected and must be the **safe** choice: a reviewer who presses Submit untouched has chosen it.
* `screen(title, subtitle, options, default, body)`: white panel, centred 28px bold title, 12px grey line under it (case id, PO, vendor), decision block, body.
* `tabs([(title, html), ...])`: the tested CSS-only radio skeleton for any number of tabs; a second tab set on the same screen needs its own `key`.
* `card`, `pill` (green and blue get a dot, orange and red a warning sign), `section` (`<details>`).
* `parse_decision(html, values, default)`, `parse_note(html)`: unclear input (no option or several marked, no textarea) falls back to the default and `N/A`.
* `lint_fragment(html)`: problems in what the skill wrote.
* Dollar signs: a `$...$` pair is a variable reference in a Process, so `esc()` writes `&#36;`. That entity is untested in the tenant; if a screen shows `&#36;` literally, say so.

## Optional: the screen starts an API Task and shows its answer (demo use)
Tested by the same colleague in four probes and one build on 2026-11-11 (requests 589-1 to 592-2; reported to us, not re-run in CE). The screen can start an API Task from the reviewer's browser, read its output and change itself while the person looks at it, for a moment the audience should see ("Check live SAP status"). **It puts a Control Room token in the page. Use it for demos and rehearsals; for production, run the lookup as a Process step before the Form, or a second Form step.**

| Test | Result |
|---|---|
| Where the HTML runs | In the top-level Co-Pilot page on the Control Room host, not a sandboxed iframe. `fetch` to the Control Room API works with a relative URL. No CORS or CSP block was seen. |
| Inline handlers | A hidden `<img src="x" onerror="...">` runs code when the field renders, so it can define a function once (`window.runLive=...`) that the button calls with `onclick`. The field re-renders, so keep it idempotent. |
| Without a token, or with browser cookies | HTTP 401 `UM1117`, "Access token expected in the 'X-Authorization' header". The Co-Pilot login does not carry over. |
| With a token | `POST /v4/automations/deploy` with `botId`, `headlessRequest` and a tagged `botInput` returns a `deploymentId`; the run shows COMPLETED in the activity list. |
| Reading the output | The deploy call returns none. Poll `POST /v3/activity/list` (filter `deploymentId`) until COMPLETED, then `GET /v3/activity/execution/{id}` and read `botOutVariables.values.<name>.string`. About 10 seconds for a small task at a 1.5 second poll. |
| Changing the screen | Script changes to text, colours and `innerHTML` show and are returned if an input event fires after them. |
| Spinner | A `<style>@keyframes ...</style>` block plus a bordered round `span` with an `animation` works, like the tab CSS. |

How to wire it (`review_screen.live_lookup_block(task_file_id, input_name, "$sPoId$", output_name, label, value_label)`):
1. A small API Task is the one task the HTML calls (input, one output text, plus `bSuccess` and `sErrorMessage`). Keep it read-only.
2. Build the live screen as a **separate variant** of the wrapper, Form and Process, so the default screen carries no token: the wrapper gets a String input `sLiveToken`, the Process passes it in, and the wrapper writes the block under the title after the lint. The block holds `$sLiveToken$` and the input's `$...$` reference, which the wrapper's variables fill at run time. The Form is taller to fit.
3. Get the token with `POST /v2/authentication` and `multipleLogin: true` (about 20 minutes), start the run with it, and log it out afterwards (`POST /v1/authentication/logout`). The colleague did this with a hybrid helper script (`start_live_demo.py`); CE has no equivalent, and `live_lookup_block` does not create tokens.
4. Inside the script attribute use no double quote, `&` or `$` other than the two tokens; `live_lookup_block` writes it that way and its tests check it (and that it parses as JavaScript).

Rules: without a token the button says "Live lookup unavailable: no token supplied" and the rest of the screen works; every failure path hides the spinner, shows a message and re-enables the button; while waiting show a spinner and no text; keep the lookup read-only (the decision and note still travel through Submit and the Parse step); start the run shortly before the screen is shown, because the button stops working when the token expires; a firewall or proxy that blocks the Control Room API from the browser also blocks the button.
**Security:** the token is readable by anyone who can open the review task or the request inputs, and stays valid until it expires or is logged out. Anything that can write HTML into the field (the AI Skill's reply, a document it summarised) could use it, so lint the skill's output before the block is added. For a customer tenant use a service user whose role can only run that one task, with a short lifetime. That restriction was not tested.

## Sizing the field

The height is not calculated at run time. Generate one real screen, render it at the field's width (about 810px inside a 900px Form), and measure the tallest state: first tab, all sections open, second tab. Add about 13% for longer AI text. In the demo: Case tab 1042 to 1106px, Insights 722 to 959px, field 1250px, Form 1340px (`review_form` adds 90px). Confirm with a screenshot of a request that no inner scrollbar shows; if one does, raise only the field height. `review_form` defaults to 1250 as a starting point, not a measurement.

## Safety

The skill's text can carry what a document or record said (prompt injection), and inline handlers run in this tenant. So the wrapper task must not trust the skill: run the fragment through the same checks as `lint_fragment` (remove script, iframe, input, button, textarea, select, any `on...=` attribute, `javascript:` links, contenteditable) with `String: Replace` (regex) steps, and in the self-test call `lint_fragment` on the skill's output. Only the decision block may contain handlers.

## Gotchas

* Set the font size on every `td`; table cells do not always inherit it.
* Use the worked example in the prompt for bars and cards, as above.
* A step that reads the Form's field is `ref("Review", "RichTextEditor0")`, an `{output}` reference like any Form element.
* An AI Skill needs a Chat model connection; an agent can use a non-chat one. Test the skill through its wrapper task.
* Keep one saved run per decision as the demo fallback.
* Handler technique source: the balance sheet review process `PR_BS_Html_Review`.

## Not verified here

The findings table and the live lookup come from one tenant. Not yet run through the CE builders end to end: the generated screen through `form_step`, the two API Tasks, and a person submitting. Not tested: other tenants or Control Room versions (handlers could be blocked; use the native-field fallback), mobile Co-Pilot, the `&#36;` entity, the live lookup (unit-tested and syntax-checked here, never run against a Control Room), a restricted service user for the live token.
