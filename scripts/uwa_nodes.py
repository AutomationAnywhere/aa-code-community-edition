"""Step builders for the **Universal Web Automation** custom package (a Playwright-driven browser; not everyone has it).

Each function returns a step dict for `bot_builder.compile_steps(target, catalog, steps)`, so fields are validated against the
tenant catalog like any other package. Shapes come from twelve hand-checked bots (tests/fixtures/ui_bots/UWA_*.json):

* One session per bot: `launch` starts it by name, every other action names the same session, `close` ends it.
* Every action returns a dictionary (`result`, `status`, `elapsed_ms`, `error_message`); capture it with `return_to="dResult"` and copy the value
  with `result_value("dResult")` (`$dResult{result}$`).
* Selectors are `selector_type` ("css" or "text") plus a value. `wait_visible` before touching a field on a new page.
* Full Self-Driving (`fsd_type_safe`, `fsd_multi_turn`) takes one plain-English goal and needs Credential Vault entries (TypeSafe + OpenAI).
  It acts on an already-launched session and returns `stopReason`, `numberOfSteps`, `data` (JSON text) and token counts.
* `guarded_body` wraps the steps in the verified shape: Try { ...steps, close } Catch { failure flags, nested Try { close } Catch { } },
  so a failed run never leaves a browser open.

Do not mix this engine with Recorder in one bot: Recorder drives the device's own browser through the Automation Anywhere extension, this
package starts its own Playwright browser. See skills/build/references/ui-automation.md.
"""
from __future__ import annotations

from scripts import aa_node_helpers as h
from scripts.bot_builder import CredentialRef, compile_steps

PKG = "Universal Web Automation"


def _step(command: str, session: str, fields: dict, return_to: str | None = "dResult") -> dict:
    s = {"package": PKG, "command_key": f"universal web automation#{command}", "fields": {"sessionName": session, **fields}}
    if return_to:
        s["return_to"] = {"type": "VARIABLE", "variableName": return_to}
    return s


def result_value(result_var: str = "dResult") -> str:
    """Expression that reads the value out of an action's result dictionary."""
    return f"${result_var}{{result}}$"


def launch(session: str, url: str, *, visible: bool = False, browser: str = "chromium", return_to: str | None = "dResult") -> dict:
    """Start a Playwright browser session. browser: chromium | firefox | webkit. visible=False runs headless."""
    return _step("launchbrowser", session, {"pageURL": url, "visibleMode": "true" if visible else "false", "browserType": browser}, return_to)


def maximize(session: str) -> dict:
    return _step("maximizebrowser", session, {})


def navigate(session: str, url: str) -> dict:
    return _step("navigatetourl", session, {"url": url})


def wait_visible(session: str, selector: str, seconds: int = 10, selector_type: str = "css") -> dict:
    """Wait until an element is visible (`condition` holds the selector). Put one before the first action on every new page."""
    return _step("wait", session, {"waitType": "element_visible", "seconds": seconds, "selectorType": selector_type, "condition": selector})


def set_text(session: str, selector: str, text: str, selector_type: str = "css") -> dict:
    return _step("settext", session, {"selectorType": selector_type, "selectorValue": selector, "textToType": text})


def click(session: str, selector: str, selector_type: str = "css") -> dict:
    return _step("clickobject", session, {"selectorType": selector_type, "selectorValue": selector})


def get_text(session: str, selector: str, selector_type: str = "css") -> dict:
    return _step("gettext", session, {"selectorType": selector_type, "selectorValue": selector})


def select_dropdown(session: str, selector: str, option: str, mode: str = "value", selector_type: str = "css") -> dict:
    """mode: how `option` is matched (the verified bots use "value")."""
    return _step("selectdropdown", session, {"selectorType": selector_type, "selectorValue": selector, "mode": mode, "option": option})


def insert_keystrokes(session: str, text: str) -> dict:
    """Types into the focused element (click the field first). A last resort; SetText is the normal path."""
    return _step("insertkeystrokes", session, {"text": text})


def run_js(session: str, script: str) -> dict:
    """Run a script in the page. Unlike Browser > Run JavaScript, a top-level `return` works here and its value lands in `result`."""
    return _step("executejavascript", session, {"script": script})


def close(session: str) -> dict:
    return _step("closebrowser", session, {}, return_to=None)


def fsd_type_safe(session: str, request: str, *, typesafe_key: CredentialRef, openai_key: CredentialRef, output_schema: str | None = None,
                  model: str = "gpt-4.1-mini", max_steps: int = 30, max_run_seconds: int = 150, min_confidence: float = 0.3,
                  return_to: str = "dFsd") -> dict:
    """One plain-English goal; the package picks every click. `request` may contain $variable$ tokens. output_schema is JSON text such as
    '{"confirmation": "string"}' and decides what comes back in `data`. Verify the end state yourself (a Wait on a success element): FSD can
    report `done` when the goal was not met."""
    fields = {"typeSafeApiKeySS": typesafe_key, "openAiApiKeySS": openai_key, "writerModel": model, "request": request,
              "maxSteps": max_steps, "maxRunSeconds": max_run_seconds, "minConfidence": min_confidence}
    if output_schema:
        fields["outputFormatSchema"] = output_schema
    return _step("fullselfdrivingtypesafe", session, fields, return_to)


def fsd_multi_turn(session: str, request: str, *, openai_key: CredentialRef, output_schema: str | None = None, model: str = "gpt-5",
                   max_turns: int = 30, max_run_seconds: int = 120, js_timeout_seconds: int = 120, return_to: str = "dFsd") -> dict:
    fields = {"openAiApiKeySS": openai_key, "model": model, "request": request, "maxTurns": max_turns,
              "maxRunSeconds": max_run_seconds, "jsTimeoutSeconds": js_timeout_seconds}
    if output_schema:
        fields["outputFormatSchema"] = output_schema
    return _step("fullselfdrivingmultiturn", session, fields, return_to)


def guarded_body(target: str, catalog: dict, session: str, body_steps: list, *, failure_message: str = "The web automation failed; see this run's log.",
                 titled: bool = True) -> list:
    """Compile `body_steps` (dicts from the builders above) into nodes inside the verified error-handling shape.

    Returns [init step, try node]. The caller's variables must include bSuccess (BOOLEAN output), sErrorMessage (STRING output), dResult
    (DICTIONARY) and, for FSD, dFsd (DICTIONARY). The browser is closed at the end of the Try and again, safely, in the Catch.
    `session` is the session name used by the body (a literal such as "Default", or a "$sSessionName$" token)."""
    try_children = compile_steps(target, catalog, [*body_steps, close(session)])
    close_in_catch = compile_steps(target, catalog, [close(session)])
    catch_children = [
        h.bool_assign("bSuccess", False),
        h.str_assign("sErrorMessage", failure_message),
        h.try_catch(close_in_catch, [h.comment("No browser session was open.")]),
    ]
    init = h.step("Initialize outputs", [
        h.comment("Outputs are set first so a failed run still leaves well-defined values."),
        h.bool_assign("bSuccess", True),
        h.str_assign("sErrorMessage", ""),
    ])
    return [init, h.try_catch(try_children, catch_children)]
