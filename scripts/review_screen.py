"""A Co-Pilot review screen in ONE read-only rich text field, and the reviewer's answer read back from the returned HTML.

The pattern (full write-up: `capabilities/process/references/copilot-review-screen.md`): a Form step shows a single read-only RichTextEditor whose value
is an HTML fragment -- a title, a decision dropdown and note box, tabs, cards, pills, collapsible sections. The task's own Submit button completes it.
The Form returns the field's HTML as written, not the state of its controls, so each control carries an inline `oninput` handler that writes its
state into the markup; `parse_decision` and `parse_note` read that markup back. Confirmed in one tenant (Salami Slicing demo, 2026-11-11); inline
handlers, CSS-only tabs and `<details>` only respond while the field is read-only.

    html = screen("Invoice 4711", "PO 8812 - Acme", [("Clear", "Clear: release"), ("Hold", "Hold for audit")], "Hold",
                  tabs([("Case", case_html), ("Insights", insights_html)]))
    form = review_form("InvoiceReview", height=1250)               # forms.create_form(client, name, folder, form)
    # Form step input RichTextEditor0 = the screen HTML; after Submit:
    decision = parse_decision(returned_html, ["Clear", "Hold"], default="Hold")
    note = parse_note(returned_html)
"""
import html as _html
import re

from scripts import forms as _forms

PLACEHOLDER = "Add your note here"
FIELD_ID = "RichTextEditor0"
DECISION_ID = "cp_dec"
NOTE_ID = "cp_note"

# Writes the chosen option into the markup (technique from the balance sheet review process); a plain select loses its state otherwise.
SELECT_HANDLER = ("var o=this.options;for(var i=0;i!=o.length;i++){if(i==this.selectedIndex){o[i].setAttribute('selected','selected')}"
                  "else{o[i].removeAttribute('selected')}}")
TEXTAREA_HANDLER = "this.textContent=this.value"

# Form designer > Styles. The Form CSS reaches only the outer wrapper of the rich text field, so the editor's inner areas are made transparent too
# (inline styles in the HTML still win, so cards keep their fill). The stored JSON shape of a form's styles was not captured: paste this in the designer.
FORM_CSS = """.aa_form-container {
  background-color: white;
  border-radius: 12px;
}
.aa_field--richtexteditor,
.aa_field--richtexteditor * {
  background-color: transparent;
  border: none;
}"""

# kind: (background, text, border, prefix)
PILLS = {"green": ("E6F4EA", "1E7B34", "B7DFC1", "● "), "blue": ("E8F1FD", "1F5FBF", "B9D3F5", "● "),
         "orange": ("FFF1E0", "C25E00", "F5C58B", "⚠ "), "red": ("FDE8E8", "B42318", "F5B5B0", "⚠ "),
         "grey": ("EEF0F3", "5B6573", "D5DAE0", "")}


def esc(text) -> str:
    """Text for the HTML. A dollar sign becomes `&#36;`: in a Process a `$...$` pair is a variable reference, so the screen must carry none."""
    return _html.escape(str(text), quote=True).replace("$", "&#36;")


def pill(text, kind="grey") -> str:
    """A status pill. green and blue get a dot, orange and red a warning sign. What each colour means is a project decision (say it in the prompt)."""
    if kind not in PILLS:
        raise ValueError(f"pill kind must be one of {', '.join(PILLS)}")
    bg, fg, border, prefix = PILLS[kind]
    return (f"<span style=\"display:inline-block;padding:2px 10px;border-radius:14px;font-size:12px;font-weight:600;"
            f"background:#{bg};color:#{fg};border:1px solid #{border}\">{prefix}{esc(text)}</span>")


def card(label, value_html) -> str:
    """A compact rounded card: small grey label over a 13px value. `value_html` is trusted HTML (use `esc` or `pill`)."""
    return ("<table style=\"border-collapse:separate;margin:0;display:inline-table\"><tr><td style=\"border:1px solid #E3E7EC;border-radius:8px;"
            "background:#FFFFFF;padding:4px 10px;margin:0;font-size:13px\">"
            f"<div style=\"font-size:11px;color:#6B7785\">{esc(label)}</div><div style=\"font-size:13px\">{value_html}</div></td></tr></table>")


def tabs(items: list, key: str = "") -> str:
    """CSS-only radio tabs, the verified skeleton generalised to any number of tabs: `items` is [(title, html), ...], the first is open. With the default
    `key` the ids and classes are exactly the tested ones (cpt1, cpt2, cp-p, cp1, cp-l, cl1). A second tab set on the same screen needs its own `key`
    (say "b"), or the two sets switch each other."""
    if len(items) < 2:
        raise ValueError("tabs need at least two items")
    n_ = range(1, len(items) + 1)
    show = ",".join(f"#cpt{n}{key}:checked~.cp{n}{key}" for n in n_)
    act = ",".join(f"#cpt{n}{key}:checked~.cl{n}{key}" for n in n_)
    css = (f"<style>.cp-p{key}{{display:none}}{show}{{display:block}}.cp-l{key}{{display:inline-block;padding:6px 16px;cursor:pointer;font-weight:bold;"
           f"font-size:13px;color:#6B7785;border-bottom:2px solid transparent;margin-bottom:6px}}{act}{{color:#FF6B00;border-bottom:2px solid #FF6B00}}</style>")
    radios = "".join(f'<input type="radio" name="cpt{key}" id="cpt{n}{key}"{" checked" if n == 1 else ""} style="display:none">' for n in n_)
    labels = "".join(f'<label class="cp-l{key} cl{n}{key}" for="cpt{n}{key}">{esc(t)}</label>' for n, (t, _) in zip(n_, items))
    panes = "".join(f'<div class="cp-p{key} cp{n}{key}">{body}</div>' for n, (_, body) in zip(n_, items))
    return f'{css}<div style="font-family:Segoe UI,Arial,sans-serif;font-size:13px;color:#1D2D3E">{radios}{labels}{panes}</div>'


def section(title, body_html, open_=False) -> str:
    """A collapsible section (`<details>`); it opens and closes on a click only while the field is read-only."""
    return (f"<details{' open' if open_ else ''} style=\"margin:6px 0\"><summary style=\"cursor:pointer;font-weight:600;font-size:13px\">{esc(title)}"
            f"</summary>{body_html}</details>")


def decision_block(options: list, default: str, note_text: str = PLACEHOLDER, title: str = "Your decision") -> str:
    """The yellow decision card: a dropdown of `options` ([(value, label), ...]) and a note box. `default` is the value preselected: make it the safe
    choice, because a reviewer who presses Submit without touching the dropdown has chosen it."""
    values = [v for v, _ in options]
    if len(values) < 2 or len(set(values)) != len(values):
        raise ValueError("decision options need two or more distinct values")
    if default not in values:
        raise ValueError(f"default {default!r} is not one of the option values")
    sel = ' selected="selected"'
    opts = "".join(f'<option value="{esc(v)}"{sel if v == default else ""}>{esc(l)}</option>' for v, l in options)
    return ("<div style=\"background:#FFF8E1;border:1px solid #F5DFA0;border-radius:8px;padding:8px 12px;margin:8px 0;font-size:13px\">"
            f"<div style=\"font-weight:600;margin-bottom:4px\">{esc(title)}</div>"
            f"<select id=\"{DECISION_ID}\" name=\"{DECISION_ID}\" style=\"font-size:13px;padding:3px\" oninput=\"{SELECT_HANDLER}\">{opts}</select>"
            f"<div style=\"margin-top:6px\"><textarea id=\"{NOTE_ID}\" name=\"{NOTE_ID}\" rows=\"3\" style=\"width:98%;font-size:13px\" "
            f"oninput=\"{TEXTAREA_HANDLER}\">{esc(note_text)}</textarea></div></div>")


def screen(title, subtitle, options: list, default: str, body_html: str, background: str = "#FFFFFF") -> str:
    """The whole field value: panel, centred 28px title with a 12px grey line below, decision block, then the body (tabs, cards...).
    The panel colour lives here, not in the Form CSS."""
    return (f"<div style=\"background:{background};border-radius:12px;padding:14px 16px\">"
            f"<div style=\"text-align:center;font-size:28px;font-weight:bold;color:#1D2D3E\">{esc(title)}</div>"
            f"<div style=\"text-align:center;font-size:12px;color:#6B7785;margin-bottom:8px\">{esc(subtitle)}</div>"
            f"{decision_block(options, default)}{body_html}</div>")


def review_form(title: str, height: int = 1250, width: int = 900) -> dict:
    """The Form: one read-only rich text field with no label and no toolbar. `height` must be measured (see the reference); the Form is 90px taller."""
    field = _forms.richtext(FIELD_ID, "", height=height, read_only=True, hide_toolbar=True)
    return _forms.new_form(title, [field], width=width, height=height + 90)


# ---- optional: the screen starts an API Task and shows its answer (demo use) -------------------------------------------------------------------

def live_lookup_block(task_file_id, input_name: str, input_token: str, output_name: str, label: str = "Check live",
                      value_label: str = "Live value", token_token: str = "$sLiveToken$", poll_seconds: float = 1.5, max_polls: int = 30) -> str:
    """A button that starts one API Task from the reviewer's browser, waits, and shows one output in a cell. DEMO USE: it puts a Control Room token in the page
    (see "Optional: call an API Task from the HTML" in the guide before using it anywhere else).

    `input_token` and `token_token` are Process/task variable references the wrapper task fills in at run time (`$sPoId$`, `$sLiveToken$`): keep them as
    written, and add this block AFTER `lint_fragment` (it has a button and a handler, like the decision block). A `<script>` tag does not run in the field,
    so the code sits in an inline `onerror` of a hidden image that defines `window.runLive` once, and the button calls it. Inside that attribute the script
    must hold no double quote, `&` or `$` other than the two tokens; this function writes it that way and the tests check it. Idempotent: the field renders it more than once."""
    for name, val in (("input_name", input_name), ("output_name", output_name)):
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", val):
            raise ValueError(f"{name} must be a plain variable name")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", str(task_file_id)):
        raise ValueError("task_file_id must be the API Task's file id")
    if not (re.fullmatch(r"\$[A-Za-z_][A-Za-z0-9_]*\$", input_token) and re.fullmatch(r"\$[A-Za-z_][A-Za-z0-9_]*\$", token_token)):
        raise ValueError("input_token and token_token must each be one $variable$ reference")
    ms = int(poll_seconds * 1000)
    js = (
        "window.runLive=function(){"
        "var set=function(i,t){document.getElementById(i).textContent=t};"
        f"var tk='{token_token}';"
        "if(50>tk.length){set('lv_state','Live lookup unavailable: no token supplied');return}"
        "var H={'Content-Type':'application/json','X-Authorization':tk};"
        "var b=document.getElementById('lv_btn'),sp=document.getElementById('lv_spin');"
        "b.disabled=true;set('lv_state','');sp.style.display='inline-block';"
        "fetch('/v4/automations/deploy',{method:'POST',headers:H,"
        f"body:JSON.stringify({{botId:'{task_file_id}',headlessRequest:{{}},botInput:{{{input_name}:{{type:'STRING',string:'{input_token}'}}}}}})}})"
        ".then(function(r){return r.json()}).then(function(d){var n=0;"
        "function poll(){n++;"
        "fetch('/v3/activity/list',{method:'POST',headers:H,"
        "body:JSON.stringify({filter:{operator:'eq',field:'deploymentId',value:d.deploymentId}})})"
        ".then(function(r){return r.json()}).then(function(l){var a=(l.list||[])[0]||{};"
        "if(a.status=='COMPLETED'){"
        "fetch('/v3/activity/execution/'+a.id,{headers:H}).then(function(r){return r.json()}).then(function(e){"
        f"document.getElementById('lv_val').textContent=e.botOutVariables.values.{output_name}.string;"
        "sp.style.display='none';set('lv_state','Live, just now');b.disabled=false;"
        "document.getElementById('cp_note').dispatchEvent(new Event('input',{bubbles:true}))})}"
        f"else if({max_polls}>n){{setTimeout(poll,{ms})}}"
        "else{sp.style.display='none';set('lv_state','No answer in time');b.disabled=false}})}"
        "poll()})"
        ".catch(function(e){sp.style.display='none';set('lv_state','Live lookup failed: '+e);b.disabled=false})}"
    )
    assert '"' not in js and "&" not in js and js.count("$") == 4
    return (
        "<style>@keyframes lvspin{to{transform:rotate(360deg)}}</style>"
        "<div style=\"border:1px solid #E3E7EC;border-radius:8px;background:#FFFFFF;padding:6px 12px;margin:8px 0;font-size:13px\">"
        f"<button id=\"lv_btn\" type=\"button\" onclick=\"window.runLive()\" style=\"font-size:13px;padding:4px 12px;cursor:pointer\">{esc(label)}</button> "
        "<span id=\"lv_spin\" style=\"display:none;width:12px;height:12px;border:2px solid #D5DAE0;border-top-color:#FF6B00;border-radius:50%;"
        "vertical-align:middle;animation:lvspin 1s linear infinite\"></span> "
        "<span id=\"lv_state\" style=\"color:#6B7785\"></span>"
        f"<div style=\"margin-top:4px\"><span style=\"font-size:11px;color:#6B7785\">{esc(value_label)}</span> <span id=\"lv_val\" style=\"font-weight:600\"></span></div>"
        f"<img src=\"x\" alt=\"\" style=\"display:none\" onerror=\"{js}\"></div>")


# ---- reading the answer back -------------------------------------------------------------------------------------------------------------------

def parse_decision(returned_html: str, option_values: list, default: str) -> str:
    """The option marked selected in the returned HTML. Zero or several selected options (or an unreadable field) give `default`, the safe choice.
    Attribute order does not matter. The API Task does the same with `String: Find` (regex, case sensitive) per option."""
    hits = [v for v in option_values
            if re.search(rf'(<option[^>]*value="{re.escape(v)}"[^>]*selected)|(<option[^>]*selected[^>]*value="{re.escape(v)}")', returned_html or "")]
    return hits[0] if len(hits) == 1 else default


def parse_note(returned_html: str) -> str:
    """The text of the note box: after `id="cp_note"`, after `>`, before `</textarea>`; entities decoded, trimmed. Empty or still the placeholder is `N/A`."""
    m = re.search(rf'id="{NOTE_ID}"[^>]*>(.*?)</textarea>', returned_html or "", re.S)
    note = _html.unescape(m.group(1)).strip() if m else ""
    return "N/A" if note in ("", PLACEHOLDER) else note


# ---- checking what an AI Skill wrote ------------------------------------------------------------------------------------------------------------

_FORBIDDEN_TAGS = ("script", "iframe", "object", "embed", "form", "input", "button", "textarea", "select", "link", "meta", "base")


def lint_fragment(fragment: str) -> list:
    """Problems in the HTML an AI Skill wrote for the body (not the decision block, which the wrapper adds). Run it on the skill's output in the
    self-test and, since the skill's text can carry what a document said (prompt injection), on every run in the wrapper. Tab radios made by `tabs()` are
    the one allowed `input`; check the skill's own output before `tabs()` is applied, or pass only the part the skill wrote."""
    problems = []
    if "```" in fragment:
        problems.append("contains a code fence")
    if "$" in fragment:
        problems.append("contains a dollar sign (a $...$ pair is read as a Process variable)")
    for tag in _FORBIDDEN_TAGS:
        if re.search(rf"<{tag}\b", fragment, re.I):
            problems.append(f"contains a <{tag}> element")
    if re.search(r"<[^>]+\son\w+\s*=", fragment, re.I):
        problems.append("contains an inline event handler (on...=); only the decision block may have them")
    if re.search(r"(href|src|action)\s*=\s*[\"']?\s*javascript:", fragment, re.I):
        problems.append("contains a javascript: link")
    if re.search(r"contenteditable", fragment, re.I):
        problems.append("contains a contenteditable element (its text would come back as an answer)")
    return problems
