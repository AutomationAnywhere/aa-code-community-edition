"""Web-UI nodes that the catalog compiler cannot build by itself: Recorder `capture` nodes (the normal way people
automate UI: textboxes, buttons, dropdowns, radios, labels), Keystrokes, Browser open and the WINDOW variable that binds them to one browser window.

A Recorder node carries a base64 `uiObject.blob` (the captured element) plus a `criteria` map; the Recorder UI makes them
by pointing at a page. Without the UI you can clone a REAL captured node and rewrite its selectors -- confirmed on a
Windows TaskBot (10 Excel rows of CLICK + Keystrokes ran clean). The templates in scripts/data/recorder_templates.json are
real nodes exported from working bots. Needs the Automation Anywhere browser extension in Chrome on the device.

See skills/build/references/ui-automation.md for when to use this vs BrowserAutomation JavaScript vs the UIAgent.
"""
from __future__ import annotations
import base64
import copy
import json
import re
import uuid
from pathlib import Path

_TEMPLATES = json.loads((Path(__file__).parent / "data" / "recorder_templates.json").read_text())
_ENABLED_CRITERIA = ("HTML Tag", "DOMXPath", "CSS Selector", "HTML HasFrame")
_STALE_PROPERTIES = ("HTML ID", "HTML Class", "HTML InnerText", "innerHTML", "outerHTML", "HTML Name", "HTML Value")
# kind -> (template, name of the action attribute, default action). SETTEXT is the default for text fields: it works on
# nearly every site. Only fall back to CLICK + Keystrokes when the page ignores it (see ui-automation.md).
_KINDS = {"textbox": ("textbox_settext", "textboxAction", "SETTEXT"),
          "button": ("button_click", "buttonAction", "CLICK"),
          "combobox": ("combobox_select", "comboboxAction", "SELECTITEMBYTEXT"),
          "radio": ("radio_select", "radioAction", "SELECT"),
          "label": ("label_getproperty", "labelAction", "GETPROPERTY")}


def _uid() -> str:
    return str(uuid.uuid4())


def wildcard_title(title: str) -> str:
    """'Shop \u00b7 Shane's Shirt Shack' -> '*Shane's Shirt Shack*'. Recorder matches a window by title and page titles change from
    page to page (login, shop, checkout), so a wildcard on the part that stays the same keeps one window variable valid across
    them. Pass the stable part only; a title that already contains '*' is returned unchanged."""
    return title if "*" in title else f"*{title.strip('* ')}*"


def window_variable(name: str, page_url: str, title: str = "", wildcard: bool = False) -> dict:
    """The read-only WINDOW variable ('Browser1') that Recorder/Keystrokes nodes bind to (`$Browser1$`).
    wildcard=True wraps the title in asterisks (see wildcard_title) so it survives page changes."""
    v = copy.deepcopy(_TEMPLATES["window_variable"])
    v["name"] = name
    w = v["defaultValue"]["window"]
    title = title or "Web page"
    w["name"], w["browserTabUrl"] = (wildcard_title(title) if wildcard else title), page_url
    return v


def close_browser_node(window_variable_name: str = "Browser1", timeout_seconds: int = 30) -> dict:
    """Browser.close of the tab bound to the window variable. Every bot that opens a browser must close it, on the failure path
    too (put this in the Finally / catch branch as well as at the end). Shape taken from a working bot.
    timeout_seconds: Close WAITS this long when no matching window exists (observed: a close on an already-closed window hung a run until a
    240 s timeout, so the default is short; the catch-path close is exactly where the window may already be gone)."""
    return {"uid": _uid(), "commandName": "close", "packageName": "Browser", "disabled": False, "attributes": [
        {"name": "whatToClose", "value": {"type": "STRING", "string": "Tab"}},
        {"name": "tabValue", "value": {"type": "WINDOW", "expression": f"${window_variable_name}$"}},
        {"name": "timeoutValue", "value": {"type": "NUMBER", "number": str(timeout_seconds)}},
        {"name": "version", "value": {"type": "NUMBER", "number": "3810"}}]}


def _derive_id(xpath: str, css: str) -> str:
    """The element's HTML id when the selectors are id-based (//input[@id='email'] or input#email), else ''."""
    m = re.search(r"@id\s*=\s*['\"]([^'\"]+)['\"]", xpath) or re.fullmatch(r"[A-Za-z0-9]*#([\w-]+)", css.strip())
    return m.group(1) if m else ""


def open_browser_node(url_variable: str, timeout_seconds: int = 240) -> dict:
    """Browser.openbrowser (Chrome, new window) of the URL held in `url_variable`."""
    n = copy.deepcopy(_TEMPLATES["openbrowser"])
    n["uid"] = _uid()
    for a in n["attributes"]:
        if a["name"] == "url":
            a["value"] = {"type": "STRING", "expression": f"${url_variable}$"}
        if a["name"] == "timeoutValue":
            a["value"] = {"type": "NUMBER", "number": str(timeout_seconds)}
    return n


def keystrokes_node(string_variable: str, window_variable_name: str = "Browser1", delay: int = 1) -> dict:
    """Keystrokes 'Simulate keystrokes' typing the VALUE of `string_variable` into the focused element of the window.
    FALLBACK only: use Recorder SETTEXT first (it works on most sites). Switch to Recorder CLICK on the field + this node
    when the page ignores SETTEXT -- the RPA Challenge Angular form scored 0 of 70 with SETTEXT and 70 of 70 with click +
    keystrokes. Prove it by reading the page's result back."""
    n = copy.deepcopy(_TEMPLATES["keystrokes"])
    n["uid"] = _uid()
    for a in n["attributes"]:
        if a["name"] == "windowValue":
            a["value"] = {"type": "WINDOW", "expression": f"${window_variable_name}$"}
        if a["name"] == "stringToType":
            a["value"] = {"type": "STRING", "expression": f"${string_variable}$"}
        if a["name"] == "delay":
            a["value"] = {"type": "NUMBER", "number": str(delay)}
    return n


def recorder_node(kind: str, xpath: str, css: str, tag: str, *, action: str = "", value: str = "",
                  window_variable_name: str = "Browser1", return_to: str = "", wait_seconds: int = 15,
                  read_property: str = "", html_id: str | None = None, html_name: str = "") -> dict:
    """Recorder `capture` node on an HTML element, found by XPath + CSS selector + tag.

    kind / default action:  textbox -> SETTEXT (text field), button -> CLICK, combobox -> SELECTITEMBYTEXT (dropdown),
    radio -> SELECT, label -> GETPROPERTY (read text). Other actions per kind: textbox CLICK / APPENDTEXT / GETPROPERTY,
    button GETPROPERTY, ...
    value: for SETTEXT the text to enter, for SELECTITEMBYTEXT the item; may contain $variable$ tokens, e.g.
      '$rExcelRow{"First Name"}$' (a field of an Excel row RECORD) or '$sCity$'. For GETPROPERTY it is the property to read
      ('innerHTML', 'HTML InnerText', 'HTML Value'); read_property is an alias for that.
    return_to: STRING variable that receives a GETPROPERTY result.
    html_id / html_name: the element's id / name attribute. A unique id is the most reliable anchor Recorder has, so it is turned
    on as a match criterion next to the XPath and CSS selector. html_id is read from an id-based selector when not given.
    tag: the HTML tag in capitals ("INPUT", "SELECT", "BUTTON", "H4"). Prefer stable id/name selectors
    (//input[@id='email'], input#email), then attribute selectors (ng-reflect-name, data-*); avoid positional paths. Verify
    selectors with a BrowserAutomation JS probe before relying on them."""
    if kind not in _KINDS:
        raise ValueError(f"kind must be one of {sorted(_KINDS)}")
    key, action_attr, default_action = _KINDS[kind]
    action = action or default_action
    value = value or read_property
    n = copy.deepcopy(_TEMPLATES[key])
    n["uid"] = _uid()
    n.pop("returnTo", None)
    attrs = []
    for a in n["attributes"]:
        if a["name"] == action_attr:
            a["value"] = {"type": "STRING", "string": action}
        elif a["name"] == "wait":
            a["value"] = {"type": "NUMBER", "number": str(wait_seconds)}
        elif a["name"] == "uiObject":
            ui = a["value"]
            ui["uiObjectWindow"] = {"type": "WINDOW", "expression": f"${window_variable_name}$"}
            _rewrite_ui_object(ui["uiObject"], xpath, css, tag.upper(),
                               _derive_id(xpath, css) if html_id is None else html_id, html_name)
        elif a["name"] in ("value", "typeOfInput"):
            continue                                     # re-added below only when this action takes them
        attrs.append(a)
    takes_text = action in ("SETTEXT", "APPENDTEXT", "SELECTITEMBYTEXT")
    if kind == "textbox" and takes_text:
        attrs.insert(-2, {"name": "typeOfInput", "value": {"type": "STRING", "string": "VALUE"}})
    if value and (takes_text or action == "GETPROPERTY"):
        v = {"type": "STRING", ("expression" if takes_text and "$" in value else "string"): value}
        attrs.insert(-2, {"name": "value", "value": v})
    elif takes_text:
        raise ValueError(f"{action} needs value=")
    elif action == "GETPROPERTY":
        raise ValueError("GETPROPERTY needs value= (the property to read, e.g. 'innerHTML')")
    n["attributes"] = attrs
    if return_to:
        n["returnTo"] = {"type": "VARIABLE", "variableName": return_to}
    return n


def _rewrite_ui_object(u: dict, xpath: str, css: str, tag: str, html_id: str = "", html_name: str = "") -> None:
    blob = json.loads(base64.b64decode(u["blob"]))
    new_id = _uid()
    blob["objNode"]["uniqueID"] = new_id
    for p in blob["objNode"]["properties"]:
        if p["name"] == "DOMXPath":
            p["value"] = xpath
        elif p["name"] == "CSS Selector":
            p["value"] = css
        elif p["name"] == "HTML Tag":
            p["value"] = tag
        elif p["name"] in _STALE_PROPERTIES:
            p["value"] = ""
    u["blob"] = base64.b64encode(json.dumps(blob, separators=(",", ":")).encode()).decode()
    crit = u["criteria"]
    for name, c in crit.items():
        c["enabled"] = name in _ENABLED_CRITERIA
    crit["HTML Tag"]["value"]["string"] = tag
    crit["DOMXPath"]["value"]["string"] = xpath
    crit["CSS Selector"]["value"]["string"] = css
    crit["HTML HasFrame"]["value"]["string"] = "false"
    crit["UniqueID"]["value"]["string"] = new_id
    for name in _STALE_PROPERTIES:
        if name in crit:
            crit[name]["value"]["string"] = ""
    for prop, val in (("HTML ID", html_id), ("HTML Name", html_name)):
        if val:
            crit[prop]["value"]["string"], crit[prop]["enabled"] = val, True
            for p in blob["objNode"]["properties"]:
                if p["name"] == prop:
                    p["value"] = val
    u["blob"] = base64.b64encode(json.dumps(blob, separators=(",", ":")).encode()).decode()


def classify_page(html: str) -> dict:
    """Cheap pre-build hint from a page's SERVED html (fetch it with any HTTP client): is the form in the markup, or drawn later by a
    JavaScript framework? Evidence (5 public sites, see docs/ui-text-entry-evidence.md): server-rendered forms took SETTEXT 2 of 2;
    client-rendered ones took it 1 of 3 (React/Vue login forms that validate in framework state rejected it, a React demo form accepted it).
    So this is a RISK hint, never a verdict: 'client' means verify the first text entry against the app's response before building the
    rest. Returns {"rendering": "server"|"client"|"unknown", "mount": marker or "", "text_entry": "settext"|"probe_first"}."""
    low = html.lower()
    def _is_field(tag: str) -> bool:
        m = re.search(r"\btype\s*=\s*[\"']?([a-z]+)", tag)
        return (m.group(1) if m else "text") not in ("hidden", "submit", "button", "image", "reset")
    inputs = sum(_is_field(tag) for tag in re.findall(r"<input\b[^>]*>", low)) + len(re.findall(r"<textarea\b", low))
    mount = next((m for m in ('id="root"', "id='root'", 'id="app"', "id='app'", 'id="__next"', "<app-root", "ng-version") if m in low), "")
    if inputs and not mount:
        return {"rendering": "server", "mount": "", "text_entry": "settext"}
    if mount and not inputs:
        return {"rendering": "client", "mount": mount, "text_entry": "probe_first"}
    return {"rendering": "unknown", "mount": mount, "text_entry": "probe_first"}
