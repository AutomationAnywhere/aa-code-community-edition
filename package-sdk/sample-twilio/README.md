# Twilio package for Automation Anywhere A360

A custom bot-command package that puts Twilio's core APIs in the Automation Anywhere action palette, so bots,
TaskBots and AI agents can text, call, verify, look up numbers, manage recordings and run Studio flows and
Conversational Intelligence without a script or a server.

**44 actions**, one session per bot run, one result shape for all of them. The full list with every input is in
[docs/ACTIONS.md](docs/ACTIONS.md).

| Area | Actions |
|---|---|
| Session | Connect, Disconnect |
| Messaging | Send message (SMS, MMS, WhatsApp, Content templates, scheduling), Get, List, Update (redact / cancel scheduled), Delete |
| Voice | Make call (URL or inline TwiML), Get, List, Update (hang up, redirect, replace TwiML), List / Get / Download / Delete recordings, List and end conferences, List participants |
| Verify | Create service, Start verification (SMS, call, email, WhatsApp), Check verification |
| Lookup | Look up phone number (validity, line type, caller name, SIM swap, SMS-pumping risk...) |
| Numbers | Search available, List yours, Buy, Update webhooks, Release |
| Studio | Start flow execution, Get execution |
| Intelligence | Create transcript from a recording or URL, Get, Get sentences (as plain text), List |
| Conversations | Create conversation, Add participant, Send message, List messages |
| Account | Get account, Get balance, Get usage |
| TwiML | Build ConversationRelay, Build Say |
| Security | Validate request signature (form and JSON webhooks) |
| Generic | Send API request, for any Twilio REST endpoint without a dedicated action |

## What it deliberately does not do

A bot is not a web server. Anything where **Twilio calls you** (an inbound webhook, or the WebSocket behind
ConversationRelay) needs a hosted endpoint that is always on. This package gives that endpoint what it needs
(*Validate request signature*, *Build ConversationRelay TwiML*) and gives the bot everything that is **you
calling Twilio**. A split that works well: a small hosted relay owns the live audio, and Automation Anywhere
owns every decision and lookup behind it.

## Using it

1. Upload `build/libs/Twilio-<version>.jar` in the Control Room package manager, or from the command line (uses this
   plugin's saved sign-in): `python3 scripts/aa_package_api.py upload build/libs/Twilio-<version>.jar --make-default`.
   Then add the package to your bot.
2. **Connect**: Account SID, plus the secret from the Credential Vault. Prefer an **API Key** (enter the `SK...`
   SID and use the key secret) over the master Auth Token: it is revocable and scoped to one purpose.
3. Use any action with the same **Session name**; **Disconnect** at the end (the credentials are discarded).

Example, call someone back with a ConversationRelay agent and fetch the recording afterwards:

```
Connect                      -> session "Twilio"
TwiML: Build ConversationRelay -> twiml   (url = wss://agent.example.com/relay, parameters = {searchId: ...})
Voice: Make call             -> call      (To, From, Inline TwiML = twiml, Record = yes)
...                                       (later, once the call has ended)
Voice: List recordings       -> recs      (Call SID = call{sid})
Intelligence: Create transcript           (Recording SID = first recording)
Intelligence: Get transcript sentences    -> text   (feed to an AI skill for a summary)
Disconnect
```

### Results and errors

Every Twilio action returns a dictionary:

| Key | Meaning |
|---|---|
| `status` | `success` or `error` |
| `http_status` | Twilio's HTTP status |
| *action-specific keys* | `sid`, `twilio_status`, `to`, `items`, `count`, `approved`, `text`... (see the reference) |
| `json` | The raw response body, for anything not surfaced as a key |
| `error_code`, `error_message`, `error_more_info` | Twilio's error (e.g. `21211`, with the docs link) |
| `elapsed_ms` | Time spent in Twilio |

On **Connect** choose what a Twilio error does: *Fail the bot* (default; the message names the Twilio error
code, what it means and where to look) or *Return status=error* so the bot can branch on `error_code`.

List actions page through results for you up to *Maximum* items, and return `items` (a JSON array),
`count` and `truncated`.

## Design decisions

- **Sessions, not per-action credentials.** Secrets are entered once, held in memory for the run, and dropped by
  Disconnect. The `Authorization` header is only ever sent to `*.twilio.com`; pagination links and download
  redirects that point anywhere else are not followed with credentials.
- **Safe retries.** HTTP 429 is retried with backoff (honoring `Retry-After`). 502/503/504 are retried for reads
  only: a `POST` that fails with a server error may already have sent the SMS or placed the call, so it is never
  repeated automatically.
- **Identifiers can't change the request.** Every SID that goes into a URL path is validated against Twilio's
  `XX` + 32-hex format; `../`, `?`, `@` and foreign hosts are rejected before any request is made.
- **Destructive and costly actions ask twice.** Delete message/recording, Release number and Buy number fail
  unless their *Confirm* checkbox is ticked.
- **No dependencies on the Twilio Java SDK.** The package is plain `java.net.http` and Gson, so one fat JAR
  stays small (about 0.6 MB) and a new Twilio API version is a path change, not a library upgrade.
- **Windows and macOS targets only.** Control Room rejects an unsigned package ("invalid signature") if any
  action declares `HEADLESS`, `ONDEMAND_CLOUD` or `REALTIME_CLOUD`; those targets need a package signed by
  Automation Anywhere. Every action here declares only `WINDOWS` and `MAC_OS`, so the JAR uploads as a custom
  package. The consequence: the actions run in **TaskBots on a Bot Runner device**, not in cloud-hosted API
  tasks.

## Building

Needs **JDK 11** (not 17; see [docs/AA_PACKAGE_BEST_PRACTICES.md](docs/AA_PACKAGE_BEST_PRACTICES.md) §2.2) and the
two SDK jars from the A360 package SDK zip in `libs/` (`package-compileonly-sdk-1.7.0.jar`,
`package-runtime-sdk-1.0.0.jar`) plus the Gradle wrapper (`gradlew`, `gradlew.bat`, `gradle/wrapper/gradle-wrapper.jar`). None of them are committed: run
`python3 scripts/package_sdk.py fetch` from the plugin folder and copy them from the folder it prints (then
`chmod +x gradlew` on a Mac or Linux).

```bash
export JAVA_HOME=/Library/Java/JavaVirtualMachines/temurin-11.jdk/Contents/Home
./gradlew clean build                 # tests + build/libs/Twilio-<version>.jar
python3 scripts/gen_action_docs.py    # refresh docs/ACTIONS.md from the compiled metadata
```

Each build bumps the patch number in `src/main/resources/version.properties` (Control Room caches by version).
Change the major/minor in `build.gradle` for breaking changes.

## Tests

- **Unit and local-server tests (always run, no network).** The `@Execute` methods run against a real HTTP
  server on localhost that stands in for Twilio, so request building, auth, retries, pagination, redirects,
  error mapping and the credential-leak guards are exercised for real. Signature validation is checked against
  the worked example in Twilio's security documentation.
- **Live tests (opt-in).** `LiveTwilioTest` makes **read-only** calls to a real account when
  `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` (and optionally `TWILIO_PHONE_NUMBER`) are in the environment. It
  never sends, calls, buys or deletes anything.

```bash
( set -a; . path/to/.env; set +a; ./gradlew test )   # live tests run when the variables are present, skip otherwise
```

### What has and hasn't been verified

| | Against real Twilio | Against the local stand-in only |
|---|---|---|
| Connect (good and bad credentials), Get account, balance, usage | yes | yes |
| List messages / calls / numbers / recordings, Get recording, **Download recording** | yes | yes |
| Search available numbers, Look up phone number, 404 handling | yes | yes |
| Send message, Make call, Update call, Verify, Studio, Intelligence, Conversations, Numbers buy/update/release, Conferences | no (they send, charge or delete) | yes (request shape, validation, parsing) |

The request shapes for the second row follow Twilio's current API documentation, but they have not been
exercised against Twilio itself. Do that with a test number before relying on them.

**Verified:** the JAR uploads to a Control Room (manually and through the API) and registers all 44 commands.
**Not yet verified:** running the actions from a bot on a device.

## Repository layout

```
src/main/java/com/automationanywhere/botcommand/twilio/        one class per action
src/main/java/com/automationanywhere/botcommand/twilio/utils/  HTTP client, connection, result envelope, TwiML, signature
src/test/java/...                                              unit, local-server and live tests
docs/ACTIONS.md                                                generated action reference
docs/AA_PACKAGE_BEST_PRACTICES.md                              the standard this package follows
```

Action classes only validate input and shape output; the work lives in `utils/`. The action classes are
repetitive on purpose (the SDK's annotation processor needs literal annotations) and follow one template.

## Roadmap

- Trigger package for Twilio status events once a hosted receiver exists.
- Dedicated actions for Sync, TaskRouter and Video (today: *Send API request*).
- Localized labels (currently English only).
