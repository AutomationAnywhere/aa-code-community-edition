# Debugging with logs: stop flying blind

When a run fails or gives a wrong answer and the cause is not obvious, **do not guess and re-run.** Make the automation tell you
what it is doing. A real macOS Excel build took about six runs to find "Unable to fetch values for range" because nothing
reported where it was; two log lines would have shown it in one.

Two channels, both written by the `LogToFile` package:

| | Log to Server (`logToServer`) | Log text to file (`logToFile`) |
|---|---|---|
| Works in | **TaskBots and API Tasks** | TaskBots only (writes on the bot-runner device) |
| Where it lands | Control Room (Activity > the run > **Logs** tab) | a file on the device you choose |
| How you read it | `client.wait_for_server_logs(activity_id)` | open the file (the user's own Mac/PC; read it directly when the device is this computer) |
| Each line holds | text + chosen variables' values + level (Info, Debug, Warn, Error, Emergency) | any text; append or overwrite; optional timestamp; encoding |
| Limit | **about 900 characters per line (text + variable values combined); longer lines are silently dropped** | none worth knowing |

## Turn it on only when you need it

Add a `bLogging` BOOLEAN **input** (default false; `aa_node_helpers.logging_variable()`), and wrap every log in `If bLogging is true`
(`aa_node_helpers.debug_log(...)` builds exactly that). Normal runs then cost nothing; a debug run passes `bLogging=true`.

```python
from scripts.aa_node_helpers import debug_log, logging_variable, step
variables.append(logging_variable())                          # input bLogging, default false
LOGFILE = "$sDownloadsDir$/MyBot_debug.log"                   # TaskBot only; pass None in an API Task
nodes = [
    step("Open the workbook", [open_node, debug_log("opened workbook, path=$sFilePath$", file_path=LOGFILE)]),
    step("Loop the rows",     [loop_node]),                   # inside the loop: debug_log("row $nRowCount.Number:toString$ value=$rExcelRow{Value}$")
    step("Show the result",   [debug_log("done: rows=$nRowCount.Number:toString$ total=$nTotalValue.Number:toString$", file_path=LOGFILE)]),
]
```

Where to log: just before and after each risky action (open, download, REST call, loop entry), and **inside a loop only for the first
few rows** (`If nRowCount < 4`), or you will drown in lines. Put the values you care about in the text with `$var$` tokens.

## The debugging loop

1. Run once. Failure text now includes the real cause (`error.details`), so read all of it first.
2. Still unclear? Add `debug_log` before/after the suspect steps, push, run with `bLogging=true`.
3. Read the logs (below). The last line that appears is the last thing that worked.
4. Fix, run again with logging still on, confirm, then run once with it **off** to prove the normal path.
5. Leave the (disabled-by-default) logging in if the user wants it, or remove it. Say which.

Do not wrap the steps in a try/catch while debugging: it swallows the error (the run says COMPLETED with `bSuccess=false`).

## Reading the logs

```python
from scripts.aa_client import AAClient
c = AAClient.from_config()
dep = c.deploy_headless(bot_id, bot_input=c.tag_inputs({"bLogging": True}))        # API Task
act = c.poll_activity(dep)                                                          # TaskBot: run_on_device_and_capture_output
for line in c.wait_for_server_logs(act["id"]):                                      # waits for the index to catch up
    print(line["time"], line["level"], line["text"], line["variables"])
```

`act["id"]` (the activity id, e.g. `73a99bd1-...._e09350ada0c02c4c`) is the `executionId`. It is the last part of the URL of the run's page in
Control Room. `wait_for_server_logs` is needed because logs reach Control Room's search index **20-40 seconds after the run ends**: an
immediate read shows only some lines (or none), which looks exactly like "the log was not written".

## Facts confirmed live

* The Logs tab calls `POST /v1/customautomation/logs` with `{"filter": {"operator": "eq", "field": "executionId", "value": <activity id>}, "page": {...}}`.
  Other field names (`activityId`, `automationExecutionId`) return an empty list, not an error. A bad `sort` field returns "Failed to connect to Elasticsearch".
* An empty variable map on an API Task records **all** the run's variables; a map records only the named ones. In the saved bot the names are
  **lowercased** (`sfilepath`); `make_log_to_server_node` and the step compiler do that for you.
* **Size**: lines of text up to 950 characters, or text plus one variable value up to ~900 combined, were kept; 1000+ combined were dropped, with no error and
  no sign in the run. A multi-line message logged together with ten mapped variables (one of them the same message) was dropped this way. The lint
  `find_oversized_log_text` catches literal over-long text; for variable text, map few variables.
* **Characters**: on an API Task these all arrived intact: curly braces and JSON text, double quotes, newlines, tabs, `#`, `:`, `|`, `%`, backslashes, `< > &`,
  brackets, and unicode. A report that curly braces break Log to Server on a TaskBot was not reproduced; the drop that was investigated was the size limit.
  If a line is missing, check its length first, then wait for the index, then try the same text in an API Task.
* Log to file: `filePath` is `file://` + a path (`make_log_to_file_node` adds it); options `APPEND_FILE` / `OVERWRITE_FILE`; encodings ANSI, UNICODE, UTF8, UTF-16LE.
  Append with a timestamp for a trace; overwrite for "the latest state". `UTF8` writes a byte-order mark at the start of the file (harmless, but it shows up
  if you compare bytes); each timestamped line looks like `(2026/10/31 16:22:31) text`.
* **Caveat (observed, a Control Room behaviour, not this plugin's):** in a large API Task (about 40 variables of mixed types) a *conditional* Log to Server (inside `If bLogging`) emitted nothing, while the
  same line unconditionally did. Another session's robust sample (`If bLogging` around every log) also produced no lines. If a conditional log is missing, try the unconditional one before suspecting your text; the cause was not isolated.
* Proven live with `debug_log`: an API Task and a macOS TaskBot, each run with `bLogging` false (nothing written) and true (server line with the mapped variable; file line).
