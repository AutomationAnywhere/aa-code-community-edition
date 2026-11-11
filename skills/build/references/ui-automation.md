# Automating web and desktop UIs (TaskBots): which approach, and how

Everything here was run on real devices: a Windows machine (Recorder + Keystrokes, BrowserAutomation JavaScript) and a Mac
(UIAgent). Real bots to read: `tests/fixtures/ui_bots/` (`RPAChallenge_Recorder.json`, `RPAChallenge_Solver.json`,
`UiAgentListingReader_macOS.json`). Node builders: `scripts/ui_nodes.py`. UI work always runs in a **TaskBot on a device you own
with the Bot Agent connected** (never an API Task), so follow the TaskBot rules in `capabilities/taskbot/ROLE.md`.

## 1. Pick the approach (ask the user these in this order)

1. **Is there an API?** If the app has one, an **API Task** (REST) is faster, steadier and testable headlessly. Use the UI only
   when there is no API, or the task is genuinely about the screen.
2. **Is the page structure known and stable?** Then choose between:

| Approach | Use when | Package | Notes |
|---|---|---|---|
| **Recorder** (`Recorder.capture`: SETTEXT, SELECT, CLICK, GETPROPERTY...) | The normal, supported way to drive UI apps (web *and* desktop). **Default for forms.** The user or a maintainer will open and edit the bot in Control Room. Selectors can be re-captured later. | Recorder, Keystrokes, Browser | Needs the **Automation Anywhere browser extension** in Chrome on the device. Best default for maintainability. |
| **Browser Automation JavaScript** (`executejs`, `gettextelement`, `elementloaded`) | Web only, many fields/rows, speed matters, or you want to read/verify precisely. | BrowserAutomation, Browser | Not in every tenant's catalog (check). Fast and compact; selectors live in script text. |
| **UIAgent** (`UIWebAgentStart/Run/End`) | The page layout or navigation **can't be known ahead of time**: "find the price and say whether it's a good deal", "get to the page that lists X". An AI drives the browser from a goal. | UIAgent | **Not in every Control Room** -- check the catalog first. Slow (45-60 s per page), non-deterministic: treat output as text to validate. |

3. Mix them: probe or bulk-fill with JavaScript, click and read with Recorder, hand the unknown pages to the UIAgent.

## 2. Recorder (default for web forms and desktop UIs)

**Use the Recorder's own actions first.** `SETTEXT` for text fields, `SELECTITEMBYTEXT` for dropdowns, `SELECT` for radios and
checkboxes, `CLICK` for buttons, `GETPROPERTY` to read text. They work on almost every site. Reference: `HumanitarianResponseChallenge.json`
(a hand-built bot, no Keystrokes): open browser -> download the Excel -> loop rows (`$rExcelRow{"First Name"}$` reads a field of the
row RECORD) -> SETTEXT each textbox, SELECTITEMBYTEXT the state, SELECT the matching radio inside an If/ElseIf/Else on the row's value ->
CLICK add / submit -> label `GETPROPERTY innerHTML` into STRING outputs. Read the result back and assert on it.

| Control | `kind` in `ui_nodes.recorder_node` | Default action | `value=` |
|---|---|---|---|
| text field | `textbox` | `SETTEXT` (also `APPENDTEXT`, `CLICK`, `GETPROPERTY`) | the text, e.g. `'$rExcelRow{"Email"}$'` |
| dropdown | `combobox` | `SELECTITEMBYTEXT` | the item text |
| radio / checkbox | `radio` | `SELECT` | -- |
| button / link | `button` | `CLICK` | -- |
| text on the page | `label` | `GETPROPERTY` | property: `innerHTML`, `HTML InnerText`, `HTML Value` (+ `return_to="sResult"`) |

**Fallback only when SETTEXT doesn't take: Recorder CLICK on the field, then Keystrokes** (`keystrokes_node`). Some framework forms
ignore SETTEXT because they listen for key/input events -- the RPA Challenge (Angular, built to be awkward) scored 0 of 70 with SETTEXT and
70 of 70 with click + Keystrokes (`RPAChallenge_Recorder.json`). That is the exception: try SETTEXT, read the page back, and only switch
if the page didn't register the values.

Authoring without the Recorder UI: `scripts/ui_nodes.py` clones a real captured node and rewrites its selectors --
`recorder_node(kind, xpath, css, tag, action=, value=, return_to=)`, `open_browser_node`, `window_variable("Browser1", page_url)`,
`keystrokes_node`. Prefer stable id/name selectors (`//input[@id='email']`), then attribute selectors; avoid positional paths. Control Room
accepts all the generated node kinds (a pushed bot read back with no errors), and the click-and-type recipe ran on a real Windows device;
a generated SETTEXT + GETPROPERTY pair (id-anchored, wildcard window `*Shane's Shirt Shack*`, closed in the try and catch paths) ran on a real Mac and read the typed value back; combobox/radio/label nodes follow the shapes of a working hand-built bot but have not been run from generated nodes -- so for a
real build, run it on the device and read the page back. Needs the **Automation Anywhere browser extension** in Chrome on the device.
Add Browser, Recorder (and Keystrokes, Excel_MS...) to `packages[]` with the catalog's versions.

**Keep a recording's WINDOW variables.** A user-recorded capture stores its window as `uiObject.uiObjectWindow` (expression `$Window1$`), which a
print of the node's attributes does not show. Deleting the recording's window variables made the whole bot fail with `DEPLOY_FAILED`
"preprocessing" and no line detail; restoring them fixed it. Rename them if you like (replace the expression in the nodes too) and give the
window name a wildcard such as `*eBay*` so it survives a changing page title. To find which node breaks, bisect with temporary bots: a compile
failure reports `DEPLOY_FAILED`, a run failure `RUN_FAILED`.

### Web engine: Recorder or Universal Web Automation (propose it, don't mix)

There are two separate engines for web automation, and one bot uses **one of them, never both**:

| | **Recorder + Browser package** (default) | **Universal Web Automation** (custom package) |
|---|---|---|
| Browser | The device's own default browser, driven through the **Automation Anywhere browser extension** | Launches its own **Playwright** session (Chromium, Firefox or WebKit, optional headless) |
| Availability | Standard in every Control Room | A **custom package**: not everyone has it, and not everyone wants it. Check the catalog (`Universal Web Automation`) before offering it |
| Also drives | Thick-client / desktop apps | Web only |
| Sessions | Windows and `$Var$` window titles | Named sessions (`sessionName`) |

Because the sessions are different browsers, a Recorder step cannot act on a Playwright page and the reverse. **Do not mix them in one bot.**
How the package works, and builders for it: `universal-web-automation.md`. The hierarchy below (Recorder, then Run JavaScript) applies to the Recorder engine only.

When the user asks for web automation:
1. Check the tenant catalog for `Universal Web Automation`. If it is absent, use Recorder and do not mention the other engine.
2. If it is present, **propose the choice in one or two lines** and let the user decide: Recorder if the bot will be maintained by people in Control Room
   or must use the user's signed-in browser and extension; Universal Web Automation if they want headless or a clean isolated browser with no
   extension. Default to Recorder when the user has no preference.
3. If the user already named an engine, use it without asking.
4. The same rule holds for the close step: whichever engine opened the browser closes it on every path.

### Tool hierarchy for web pages (Recorder engine)

1. **Recorder first.** Use Recorder operations for everything it can do (text, password, textarea, dropdown, radio, checkbox, buttons, links, reading text).
   It is the supported, readable path, and it waits for elements to appear.
2. **Browser > Run JavaScript when Recorder has trouble or cannot handle the object type** (color picker, a React/Vue field that rejects SETTEXT, content
   inside a same-origin iframe, anything needing page logic). Use the Manual input field. The script's value is its first expression, so write a bare
   expression or an IIFE; do not use a top-level `return`. **Browser > Call a JavaScript function** runs an existing page function with typed arguments
   but does not return a value; read results with Run JavaScript. Prefer Run JavaScript over click + Keystrokes (no window focus needed).
3. **Keystrokes and UIAgent are last resorts.**
4. **Every window opened is closed on every path** (see the Recorder rules below).

### Object types, verified on a real Mac (Recorder engine)
- Recorder handled text, password, textarea, datalist, a date typed into a text input and range (SETTEXT); dropdown (SELECTITEMBYTEXT); radio (SELECT);
  checkbox (CLICK, built with the `button` kind). SETTEXT on a **color picker** gives the wrong value: set it with Run JavaScript (native value setter + `input` event).
- Run JavaScript can define page functions that persist for later calls and can reach a **same-origin** iframe via `contentDocument` (cross-origin untested).
- A wildcard window title can match a stale window left by a failed run, so Recorder and JavaScript act on different windows. Close leftovers before re-running,
  and never debug a device run without a Try/Catch that closes the browser. Give cleanup closes a short timeout (Close waits out the full timeout when no window matches).
- Browser **Go back** is a poor test on the Selenium practice form: that page breaks on Back even by hand.

### Choosing how to enter text (rules backed by `docs/ui-text-entry-evidence.md`)

1. **Look before you build.** Fetch the page's served HTML and call `ui_nodes.classify_page(html)`. `server` (the form is in the markup): use SETTEXT. `client`
   (an empty `#root` / `#app` / `<app-root>` shell drawn by JavaScript) or `unknown`: probe first.
2. **Probe first = a two-step test bot before the real build**: enter the text with SETTEXT, trigger the next thing the app does (submit, next page),
   and read the app's RESPONSE (an error banner, a result, the next page's heading). Pass -> keep SETTEXT. Fail -> use click + Keystrokes for every
   text field on that site.
3. **Never accept a read-back of the field as proof.** On SauceDemo SETTEXT left the right text in the field and the site still said "Username is required".
4. **Do not decide by framework name.** React sites split (SauceDemo rejects SETTEXT, DemoQA accepts it); Vue (OrangeHRM) rejected it. Only the probe knows.
5. **When SETTEXT is rejected, go to tier 2: Browser > Run JavaScript with the native value setter plus an `input` event** (worked on SauceDemo, no focus needed).
   Click + Keystrokes also worked on 5 of 5 sites but needs the window in front and `runInBackground` false, so keep it as the last resort, then UIAgent.
6. Use the same approach for every text field on a site (a form is validated together), and remember the choice for that site in the profile
   (`site_text_entry`) so the next build skips the probe.
7. Dropdowns, radios, checkboxes and buttons were not affected in any test; keep their normal actions.

### Recorder rules (from a hand-recorded reference bot, `tests/fixtures/ui_bots/ShirtShack_Recorder_Training.json`)

1. **Anchor every element on something unique.** Prefer the element's HTML id, then XPath and CSS selector built on it (`//input[@id='email']`,
   `input#email`). The reference bot matches on Tag + XPath + HTML ID + CSS Selector, and `recorder_node` now does the same. Positional paths
   (`div#grid>a:nth-of-type(9)`) are a last resort: they break when the page reorders. Check the selector with a Browser JS probe first.
2. **Every node belongs to a window, and window titles can use `*` wildcards.** A login page, a shop page and a checkout page have different
   titles, so a window variable named for one page fails on the next. Use the stable part of the title with wildcards
   (`*Shane's Shirt Shack*`; `window_variable(..., wildcard=True)`) so one variable serves many pages, and so the bot keeps working when the
   page it targets changes (a different product, a different item).
3. **Open and close are a pair.** Browser `openbrowser` launches the window, Recorder acts in it, Browser `close` (`close_browser_node`)
   ends it. Anything the bot opens, the bot closes, **on the failure path too**. Put the close in the Finally of a Try/Catch/Finally.
   Until a verified Finally node shape is captured, use `try_catch(work, catch)` and put `close_browser_node` at the end of the work
   *and* first in the catch branch (re-throw after it). A TaskBot that leaves a browser open breaks the next run.
4. **SETTEXT can set the field on screen without the page's framework noticing (React/Angular).** Reading the field back is NOT proof; read what the
   app does next (an error banner, the next page). Proof on saucedemo.com: SETTEXT on both fields, then login, showed 'Username is required'.
   Earlier note, same finding: On saucedemo.com (React) SETTEXT ran without error but the fields stayed
   empty, so the next click failed on empty credentials. Fix: Recorder CLICK on the field, then `keystrokes_node` typing a STRING variable
   (verified end to end on a Mac: login, add to cart, checkout, confirmation read back; `SauceDemoCheckout_macOS.json`). When a bot fails
   one step after a text entry, suspect the entry, not the step that reported the error.
5. **Plan a second approach.** Recorder can fail on a flaky element: try it one way, and on failure catch and try another (a different
   selector, `Keystrokes`, Browser JS) before giving up.
6. The same applies to other apps: Recorder also drives thick-client apps (launch the app, capture in its window, close it). Web is just
   the common case. The nodes are identical on Windows and macOS; only the TaskBot's platform differs.

* Bind every node to the browser with the read-only WINDOW variable (`Browser1`, `windowType BROWSER_CHROME`, `browserTabUrl`):
  `uiObjectWindow {type: WINDOW, expression: $Browser1$}`. Close it with `Browser.close` (whatToClose Tab) at the end.
* A bot that "finishes" proves nothing about the page: always read a confirmation back (`label` GETPROPERTY) and return it.

## 3. Browser Automation JavaScript (verified on Windows: 70 of 70 in one run)

Skeleton (see `RPAChallenge_Solver.json`): `StartSessionWebAutomation` (CHROME) -> `openurl` -> `elementloaded` -> loop rows with
`executejs` filling every field in one script -> `executejs` click submit -> `gettextelement` for the result.

* **End every script with `return ...;`** (e.g. `return true;`, or wrap: `return (function(){ ...; return true; })();`). Without it the
  step fails with `Execute JavaScript failed : null`, even for a bare expression like `document.title`.
* `openurl` `selectMethod` accepts `maximized`, `dimensions`, `fullscreen`, `minimized` (not "current"). The `headless` option on
  Start Session is a BOOLEAN attribute (the compiler maps it like a checkbox).
* For framework inputs set `.value` **and dispatch a bubbling `input` event**, as the solver does: `e.value=v; e.dispatchEvent(new Event('input',{bubbles:true}));` -- all seven fields and the submit click go in one script, with the row's `$variables$` embedded in the script text.
* **Browser > Run JavaScript needs a BROWSER window variable.** On a NATIVE-type window variable (as a recording can create) it fails with
  "Run JavaScript action is supported only for web applications". With a `BROWSER_CHROME` window it ran, but on one heavy site it
  timed out ("Could not execute chrome request within the supplied timeout"), so do not depend on it to scroll a page.
* Probe first: a one-step bot returning `document.title` or `document.querySelector(...)!==null` proves the selector before the loop.

## 4. UIAgent (verified on macOS; use when structure is unknown)

Skeleton (see `UiAgentListingReader_macOS.json`): `UIWebAgentStart` (agent narada|nova, browser) -> `UIWebAgentRun` with
`goalList [{session, url, userGoal}]` -> `UIWebAgentEnd`, all inside Try/Catch with an End in the catch path so the browser session never leaks.

* `UIWebAgentRun` returns a **STRING JSON envelope**; the answer is at `results[0].output`. Unwrap with Json `StartSession` +
  `GetNodeValue` into a **different variable** than the one that fed the session (same variable returned empty); assign the raw
  text to the output first as a fallback.
* Write the `userGoal` as an instruction with the exact fields wanted and a format ("return the price, mileage and any warning
  text as plain lines"). Keep goals single-purpose; chain goals for multi-page flows.
* Slow and costly: don't use it for known, repeatable pages. If the page turns out stable, rebuild the step with Recorder/JS.

## 5. Tenant differences you must plan for (catalog first)

Every Control Room has different packages, versions and even *different builds of the same package name*. Always build against the
catalog of the tenant you are building in (`build_catalog.py`), and expect this:
* A package may be absent (BrowserAutomation, UIAgent) -> say so, and offer the next approach in section 1.
* A **custom or forked package may be more or less capable than the one you saw elsewhere.** Example: `SystemVariablesPackage`
  (Get Downloads folder) is a custom package; on one tenant it has Windows support, on another the compiler refuses it for Windows
  (`UnsupportedForTargetError`, no agent targets). Don't fight it: use what the tenant has. For the user's Downloads folder use the
  standard **System** package, `systemInformation` with `variableOption BY_TEXT`, `systemNameByText USERPROFILE` (Windows) or `HOME`
  (macOS, unverified), then append `\Downloads` / `/Downloads`. `tests/e2e/builders.py` does exactly this fallback.
* If a needed action truly doesn't exist anywhere, that is the "custom package" decision in `package-development.md`.

## 6. Testing UI bots

* Run on the user's **own** device (`run_on_device_and_capture_output`), never anyone else's. A UI bot steals the screen: tell the
  user before running, and don't run it while they're working in that browser.
* Return a result string from the page (`sResultMessage`) and assert on it. `bSuccess` true with a failed outcome is the typical
  UI failure (the Recorder SETTEXT case above).
* Keep a probe bot habit: one tiny bot to prove a selector or script before building the loop.
