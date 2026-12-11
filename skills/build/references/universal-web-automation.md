# Universal Web Automation (custom package): how it works

A **custom package**, so not every tenant has it and not every user wants it. Check the catalog for `Universal Web Automation` first; if it is
missing, build with Recorder instead. It starts its **own Playwright browser** (Chromium, Firefox or WebKit, headless or visible) and needs
neither the Automation Anywhere browser extension nor a window title. Never mix it with Recorder in one bot (different browsers). When both
are available and the user has not chosen, propose the choice: see "Web engine" in `ui-automation.md`.

Read from twelve hand-checked bots (`tests/fixtures/ui_bots/UWA_*.json`); builders are in `scripts/uwa_nodes.py` and compile through
`bot_builder.compile_steps` against the catalog. A builder-generated bot (login, read two values) ran on a real Mac, and so did the failure path.

## Sessions
- `LaunchBrowser` starts a named session: `sessionName`, `pageURL`, `visibleMode` ("false" = headless), `browserType`.
- Every other action carries the same `sessionName` (a literal such as `Default`, or a `$sSessionName$` variable). `CloseBrowser` ends it.
- Every action returns a dictionary (`result`, `status`, `elapsed_ms`, `error_message`). Capture it with `return_to` a DICTIONARY variable
  (`dResult`) and copy the value with `String.assign` from `$dResult{result}$` (`uwa_nodes.result_value()`).

## Deterministic actions
Selectors are `selectorType` (`css` or `text`) + `selectorValue`. Put a `Wait` (`waitType: element_visible`, the selector goes in `condition`)
before the first action on each new page.

| Action | Notes |
|---|---|
| `SetText` / `SetRichText` | `textToType` |
| `ClickObject` | click by selector or visible text (`selectorType: text`) |
| `GetText` | value in `$dResult{result}$` |
| `SelectDropdown` | `mode: value`, `option` |
| `InsertKeystrokes` | types into the focused element; rarely needed |
| `NavigateToUrl`, `MaximizeBrowser` | |
| `ExecuteJavaScript` | `script`; a top-level `return` works here and lands in `result` (unlike Browser > Run JavaScript) |

Verified quirks (from live runs):
- `Wait` needs `seconds` for every wait type even though the catalog marks it optional (an unset value arrives as an empty string and fails with
  "'seconds' expecting 'Double'"). `uwa_nodes.wait_visible` always sets it.
- `ExecuteJavaScript` evaluates the script like a function body: write `return document.title`. An expression or arrow function silently returns nothing.
  Use `return JSON.stringify({...})` for structured data.
- `SetRichText` types literal text into a contenteditable element (HTML is not interpreted). `SetText` leaves the caret in the field, so an immediate
  `InsertKeystrokes` appends to it.
- A brand-new bot's first deploy can fail with "File not found" (or 400); retry a few times before bisecting steps.

## Full Self-Driving (FSD)
`FullSelfDrivingTypeSafe` takes one plain-English `request` (it may contain `$variables$`) and works out the clicks itself.
`FullSelfDrivingMultiTurn` (gpt-5) is the other variant. It acts on an **already launched session**.
- Needs Credential Vault entries: a TypeSafe API key (`typeSafeApiKeySS`) and an OpenAI key (`openAiApiKeySS`). Ask the user for locker / credential /
  attribute names (`CredentialRef`); never put a key in the bot.
- Settings: `writerModel` (gpt-4.1-mini), `maxSteps`, `maxRunSeconds`, `minConfidence` (0.3-0.4), `outputFormatSchema` (JSON text such as
  `{"confirmation": "string"}`; decides the shape of `data`).
- Result dictionary (`return_to` a DICTIONARY): `stopReason` (`done` = finished), `numberOfSteps`, `data` (JSON text; read it with Json
  StartSession / `GetNodeValue $.field` / EndSession), `typeSafeInputTokens`, `openAiInputTokens`, `openAiOutputTokens` (text; convert with
  `$s.String:toNumber$`).
- **Trust but verify**: FSD can say `done` when the goal was not met. Check the end state with a `Wait` on a success element and fail the run if
  it is missing. Use deterministic steps where the page is known; FSD where the path is not.

## Bot shape (`uwa_nodes.guarded_body`)
Initialize outputs (`bSuccess` true, `sErrorMessage` empty) -> Try { numbered Steps, `CloseBrowser` } -> Catch { `bSuccess` false, message,
nested Try { `CloseBrowser` } Catch { comment } }. The nested Try matters: closing in the Catch when no session exists must not fail the run.
Every opened session is closed on every path.
Packages: Universal Web Automation, ErrorHandler, Step, Comment, String, Boolean, plus Json / Number / If / Delay as needed.
Variables the shape expects: `bSuccess`, `sErrorMessage`, `dResult`, and `dFsd` for FSD.
Mac and Windows bots are identical in content; the package lists both targets.
