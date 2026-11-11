# Connector or package? (when no action exists)

Use this after the out-of-the-box check (`SKILL.md`, "Reaching an outside system": an existing package always wins). Ask only what the user has not already said, in plain words, then recommend one and get a yes.
`python3 scripts/capabilities.py extension --rest yes|no --local yes|no --repeated yes|no` returns the recommendation and which question is still open.

## The three questions

1. **Does the application have a REST API** (JSON over HTTP, with an API key, a bearer token or a login)? "Connect to some app that has an API" is the connector case.
2. **Is the work more than HTTP calls?** Local files or a desktop app, a SOAP or binary protocol, a system that is only reachable through its own Java/.NET library, signing requests, a multi-step login, uploading a file or a form body, or logic that has to run on the device.
3. **Will more than one automation call it** (or other people, or an AI agent)?

## What to recommend

| Answers | Recommend | Why |
|---|---|---|
| REST API, nothing beyond HTTP, used in several places | **Custom connector** | no Java; built from the API's OpenAPI file; actions have proper inputs and outputs; works in API Tasks and TaskBots |
| REST API, one bot, one or two calls | **Neither**: a REST Web Service action (or Python) | a new asset to publish and maintain is more than the job needs; offer a connector if usage grows |
| More than HTTP calls (question 2 is yes) | **Custom package** | Java can do anything a device can; it runs only in TaskBots on a Windows or macOS device |
| Not REST and not local | Ask them to describe what the action must do | usually a different tool (a database or file package, UI automation) |

## What each costs

| | Custom connector | Custom package |
|---|---|---|
| Built with | an OpenAPI file (or by hand in the editor) | Java, JDK 11, the package SDK (bundled) |
| Runs in | **API Tasks and TaskBots** | **TaskBots on a Windows/macOS device only** |
| One action is | one HTTP call | any code |
| Handles | JSON bodies, API key / bearer authentication (tested) | anything: files, SDKs, other protocols, custom parsing into tables, a session held across actions |
| Not covered | form or multipart bodies, file streaming, Basic or request-signing authentication, OAuth client credentials (generated, not run); Windows bots on connector commands were not tested | needs a build and upload for every change |
| Detail | `custom-connectors.md` | `package-development.md` |

Both are published to the whole Control Room and the plugin has no call to take a published version back: build and test first, and publish only when the user has said to.
If a connector cannot do part of the job (for example a file upload), say which part, and offer a package for that part only -- or an API Task that calls the connector for the rest.
