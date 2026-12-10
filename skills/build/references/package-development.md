# Building, uploading and installing custom A360 packages

Everything here was verified building the Twilio package
(44 actions) and uploading it to a live Control Room. The upload endpoints are undocumented; they were read from a
browser HAR of a manual upload and then exercised through the API.

## 0. Four rules that are easy to get wrong (read first)

1. **Targets: `WINDOWS` and `MAC_OS` only**, otherwise Control Room rejects the JAR with "invalid signature" (and it can't be used in API Tasks).
2. **Never put actions in `com.automationanywhere.botcommand`** (clashes with the SDK's `BotCommand` interface). Use a sub-package. Build with JDK 11.
3. **Always find and use a real SVG logo** for `icons/pkg.svg`; never ship a hand-drawn stand-in for a real brand.
4. **Upload through the API** (`upload_package` then `set_default_package_version`); don't ask the user to click through the UI.

The SDK and javadoc change between releases; the current ones are always at
<https://docs.automationanywhere.com/r/automation-360/cloud-create-package-overview> -- check it before starting a new package.

## 1. When to build a package (decision rules -- apply in this order)

1. **An out-of-the-box package in this Control Room always wins.** Search the catalog first (`~/.aa-code-ce/catalog/`;
   look for the application by name, and for generic packages such as REST Web Service, Database, Excel, Email). If a
   package that covers the application exists and is enabled, use it -- do not build or propose a competing one. Say
   which package you are using and why.
1b. **Is it just a REST API? Then a custom connector, not a package.** A connector needs no Java, works in API Tasks as well as TaskBots, and covers
   "one HTTP call per action". Walk the user through `references/connector-or-package.md` before proposing a package.
2. **Build a package only if one of these is true** (and rules 1 and 1b found nothing):
   * **The user explicitly asks for a package.** Do it (still tell them about any OOB package you found).
   * **There is no OOB package for the application and it looks like a platform the user will call over and over**
     (many bots, many operations, other people will use it, an AI agent will call it as a tool). The strongest signal:
     bot authors would otherwise have to parse the API's JSON themselves. A package parses the response inside the
     action and returns a clean dictionary/list/table (for example "get users" returns `id -> name`), validates inputs,
     holds the credential and session once, and presents a tidy action palette.
3. **Otherwise don't.** A one-off call, or a single endpoint used in one bot, is a REST Web Service action (or a Python
   script / sub-task). Say so and offer the package as an upgrade if usage grows.

When you propose a package, state which rule applies, that it will run in **TaskBots on a Windows/macOS device only**
(section 2), and that you'll find a real logo and upload it through the API. Get a yes before starting.

## 1b. Starting a package: SDK, samples, scaffold (SDK downloaded on first use)

The plugin ships no SDK binaries. `scripts/package_sdk.py` downloads Automation Anywhere's own SDK zip (2.13.0) the
first time it is needed, refuses it unless its SHA-256 matches the pinned value, and keeps it in
`~/.aa-code-ce/package-sdk/2.13.0/`. Tell the user before the first download (about 20 MB, from Automation Anywhere).
If the machine can't reach the download (proxy, offline), have the user download the zip from the docs page below and pass
it with `--sdk-zip` / `--zip`; it is checked the same way.

```bash
python3 scripts/package_sdk.py fetch --javadoc    # prints the SDK folder, its samples and the javadoc
```

| Path | What |
|---|---|
| `<sdk>/libs/` | `package-compileonly-sdk-1.7.0.jar` and `package-runtime-sdk-1.0.0.jar` (copied into new projects by `new_package.py`) |
| `<sdk>/../javadoc/` | SDK javadoc 2.13.0 (with `--javadoc`) -- open `index.html`, or grep it for annotation/option names (`@Pkg`, `AttributeType`, `DataType`...) |
| `<sdk>/src/main/java/com/automationanywhere/botcommand/samples/` (`<samples>` below) | Automation Anywhere's own sample actions: one demo per input type, sessions, hierarchy, conditionals, iterators, triggers, variables (section 1c) |
| `package-sdk/sample-twilio/` | A complete, verified 44-action package (sessions, fixed result envelope, validation, retries, local-server tests) -- read it for any pattern |
| `package-sdk/template/` | The minimal working starter (Connect, Disconnect, one `GetItems` read action that parses JSON into a dictionary, a test against a local HTTP server) |
| `skills/build/references/package-best-practices.md` | The full engineering standard for packages |

The docs.automationanywhere.com page (<https://docs.automationanywhere.com/r/automation-360/cloud-create-package-overview>) always
has the **newest** SDK and javadoc. If it is newer than 2.13.0, update the version, URLs and pinned hashes in
`scripts/package_sdk.py` (that is a plugin change, so it goes through review).

**Scaffold a new project (verified: builds and passes its tests on JDK 11):**

```bash
python3 scripts/new_package.py Acme --out ~/GitHub/Acme-Package --author "Your Name"   # first run downloads the SDK
cd ~/GitHub/Acme-Package && JAVA_HOME=$(/usr/libexec/java_home -v 11) ./gradlew clean build   # JAR: build/libs/Acme-1.0.N.jar
```

Then: rename/replace `GetItems` with the real operations (one class per action, copy that file), write the locale text,
replace `icons/pkg.svg` with the real logo (section 3b), run the build, and upload (section 4). The JDK 11 requirement is
real; `/usr/libexec/java_home -v 11` finds it on a Mac.

## 1c. Read Automation Anywhere's sample before writing each action

The annotations are unforgiving: a wrong `AttributeType`, a missing `@Inject` or a wrong return `DataType` compiles, then
fails at upload or shows a broken form in the Control Room. Automation Anywhere's samples show the exact annotation
pattern for every input type, so **open the matching sample before you write an action, every time, and copy its
pattern rather than writing it from memory.** They are in the SDK download (`new_package.py` prints the folder; or run
`python3 scripts/package_sdk.py fetch`), under `<samples>`:

| The action needs... | Read |
|---|---|
| a text, number, boolean, date/time, file, list, dictionary, table, record or window input | `commands/basic/types/<Type>TypeDemo.java` (`TextTypeDemo`, `NumberTypeDemo`, `BooleanTypeDemo`, `DateTimeDemo`, `FileTypeDemo`, `ListTypeDemo`, `DictionaryTypeDemo`, `TableTypeDemo`, `RecordTypeDemo`, `WindowTypeDemo`...) |
| a password, API key or other secret | `commands/basic/types/CredentialTypeDemo.java` (always `CREDENTIAL`, never `TEXT`) |
| an OAuth connection | `commands/basic/types/OAuthConnectionTypeDemo.java` |
| a dropdown, radio buttons, checkbox or multi-select | `SelectTypeDemo`, `RadioTypeDemo`, `CheckBoxTypeDemo` in `commands/basic/types/`, and `commands/basic/MultiSelect.java` |
| options that show or hide other inputs | `commands/basic/HierarchyDemo.java` |
| a session (Connect / use / Disconnect) | `commands/basic/SessionDemo.java`, and `commands/basic/GlobalSession/` for a session shared across actions |
| an If condition, a Loop iterator, a trigger or a variable | `conditional/`, `iterator/`, `trigger/`, `variable/` |
| the locale file and its keys | `src/main/resources/.../samples/messages.properties` (next to `src/main/java` in the SDK folder) |

For a whole working package (result envelope, validation, retries, tests), read `package-sdk/sample-twilio/` in the plugin.

## 2. Targets decide whether you can upload it yourself

| Declared `allowed_agent_targets` | Control Room accepts an unsigned JAR? | Where actions run |
|---|---|---|
| `WINDOWS`, `MAC_OS` only | **Yes** | TaskBots on a Bot Runner device |
| any of `HEADLESS`, `ONDEMAND_CLOUD`, `REALTIME_CLOUD` | **No: "invalid signature"** (must be signed by Automation Anywhere) | also API tasks / cloud |

Consequence for solution design: a custom package can't be used from an **API Task**. If the flow must run in the
cloud with no device, use REST Web Service / Python / existing signed packages there, or put the package's work in
a TaskBot deployed to a device.

## 3. Project setup (summary; follow the package repo's own best-practices doc if it has one)

- SDK: `A360-package-sdk-2.13.0.zip` gives `package-compileonly-sdk-1.7.0.jar` + `package-runtime-sdk-1.0.0.jar`
  (copy into `libs/`; they are not redistributable, gitignore `libs/*.jar`), Gradle 7.6.2 wrapper, shadow plugin.
- **Build with JDK 11** (`JAVA_HOME=.../temurin-11.jdk/Contents/Home ./gradlew clean build`); JDK 17 breaks the
  annotation processor.
- **Do not put action classes in `com.automationanywhere.botcommand`.** The SDK ships
  `com.automationanywhere.botcommand.BotCommand` (an interface); same-package types beat imports, so `@BotCommand`
  resolves to it and compilation fails with `BotCommand cannot be converted to Annotation`. Use
  `com.automationanywhere.botcommand.<pkgname>` for actions and `.<pkgname>.utils` for helpers.
- Auto-increment the patch version on every build (`version.properties`); Control Room will not take the same
  version twice and caches by version.
- `package.template` + `locales/en_US.json` (label, description) + `icons/pkg.svg` are required resources.
- One class per action, `@Sessions` for stateful connections (Connect/Disconnect), `DICTIONARY` returns with a
  fixed envelope, `CREDENTIAL` inputs for secrets, validate before calling out, never log secrets.
- Test the real `@Execute` methods against a local HTTP server (JDK `com.sun.net.httpserver`) instead of mocks.

## 3b. Always give the package a real logo (SVG)

Every package needs `src/main/resources/icons/pkg.svg`; Control Room shows it in the action palette and package
list (`GET /v2/packages/artifacts/resource/<Name>/<ver>/icons/pkg.svg`). Do not draw a placeholder. For a package
that wraps a known product, find that product's real mark first and use it:

1. Try the brand's own press/brand page, then the **Simple Icons** set. Reliable pinned URL form:
   `https://cdn.jsdelivr.net/npm/simple-icons@13.0.0/icons/<slug>.svg` (the `raw.githubusercontent.com` and
   `cdn.simpleicons.org` forms 404 for some slugs; unpkg `@latest` can too).
2. Simple Icons files are a single `<path>` with no fill. Wrap it: `<svg xmlns="http://www.w3.org/2000/svg"
   viewBox="0 0 24 24" width="32" height="32"><title>Name</title><path fill="#BRANDHEX" d="..."/></svg>`.
3. Keep it a single self-contained SVG (no external references, no scripts). Check it renders on the dark and light
   palette. Brand marks are trademarks: fine for an integration package, say so in the README, and offer the user the
   chance to swap in the official brand-kit file.
4. If the product has no mark available, say so and ask the user for one; don't invent a lookalike of a real logo.

## 4. Upload and install via the API

All calls take `X-Authorization: <token>` (same token as the rest of the plugin's client). A package version moves
`DISABLED` (just uploaded) -> `DEFAULT` (the version new bots use) -> `ENABLED` (still usable by bots that pin it,
when a newer version becomes default).

```
POST /v2/packages/package/version
     multipart/form-data, one part:  name="upload"; filename="<Name>-<ver>.jar"; Content-Type: application/java-archive
     -> 201 {"package": {... full command metadata ...}, "metaInfo": {"id": "100022817", "status": "DISABLED",
                                                                      "commandCount": 44, "packageVersion": ...}}

PUT  /v2/packages/package/<Name>/default/version/<id>        (empty body, Content-Type: application/json)
     -> 204. That version becomes DEFAULT; the previous default becomes ENABLED.

POST /v2/packages/package/version/list
     {"fields":[],"filter":{"operator":"eq","field":"name","value":"<Name>"},"page":{"offset":0,"length":1000},
      "sort":[{"field":"label","direction":"asc"}]}
     -> {"page":{...},"list":[{"id","packageVersion","status","commandCount",...}]}

POST /v4/packages/versions/metainfo     {"packages":[{"name":"<Name>","version":"<ver>"}]}   (details for specific versions)
GET  /v2/packages/artifacts/resource/<Name>/<ver>/icons/pkg.svg                                (the icon the UI shows)
```

`AAClient.list_package_versions(name)`, `upload_package(jar_path)` and `set_default_package_version(name, version_id)` wrap these, and
`scripts/aa_package_api.py` is the command-line version (uses the connection saved by onboarding):

```bash
python3 scripts/aa_package_api.py list Twilio
python3 scripts/aa_package_api.py upload build/libs/Twilio-1.0.7.jar --make-default
python3 scripts/aa_package_api.py default Twilio 1.0.6        # roll back
```

Not observed (don't assume): deleting a package version, disabling one, or granting package roles. Do those in the UI.

## 5. After install

1. Re-run onboarding / catalog build so the new actions appear in the plugin's catalog
   (`fetch_package_metainfo`, `fetch_package_details` already read the new version).
2. A TaskBot that uses the package must run on a **device** (Windows or macOS Bot Runner); deploy with
   `unattendedRequest` / `RUN_ONLY_ON_DEFAULT_DEVICE`.
3. Smoke test with a tiny TaskBot (Connect, one read-only action, Disconnect) before building real flows.

## 6. Pre-release checklist

- [ ] Only `WINDOWS`/`MAC_OS` targets unless AA will sign it
- [ ] `./gradlew clean build` passes tests on JDK 11; one fat JAR in `build/libs`
- [ ] Version is new; `package.json` command count matches expectation
- [ ] Secrets only via `CREDENTIAL`; none in the repo (scan before committing)
- [ ] Uploaded, set default, bot smoke-tested on a device
