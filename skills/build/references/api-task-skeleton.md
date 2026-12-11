# A worker, start to finish (copy, then change the middle)

The shortest complete API Task the plugin builds. It already has what every worker needs: described inputs and outputs,
`bSuccess` and `sErrorMessage` set first, the work inside a Try, a Catch that returns the failure as data, and a Finally
that closes what was opened whether the work succeeded or failed. It passes the strict preflight as it stands. `tests/test_docs_skeletons.py` runs this block, so it cannot rot.
Run live on 2026-11-10 inside a Process: the success path, and with the host unreachable (`bSuccess` false, the message
below, and the Process request ended ERROR).

```python
from scripts.aa_node_helpers import bool_assign, comment, new_variable, step, str_assign, string_eq, try_catch
from scripts.bot_builder import collect_packages_used, compile_steps
from scripts.build_catalog import load_catalog
from scripts.preflight import preflight

catalog = load_catalog()                       # the tenant catalog saved at onboarding
C = lambda steps: compile_steps("api_task", catalog, steps)

# Variables: inputs, the two status outputs every worker returns, the real outputs, then internals. Every input and output is described.
variables = [
    new_variable("STRING", "sCountry", "Country the supplier is registered in (e.g. Canada), as typed on the request form.", input_=True),
    new_variable("STRING", "sName", "Supplier name as typed on the request form (e.g. Northwind Traders).", input_=True),
    new_variable("BOOLEAN", "bSuccess", "True if every step completed; false means sErrorMessage says what failed.", output=True),
    new_variable("STRING", "sErrorMessage", "What failed and what was not done when bSuccess is false; empty when everything worked.", output=True),
    new_variable("STRING", "sTier", "HIGH when the country is on the high-risk list, otherwise LOW (e.g. LOW).", output=True),
    new_variable("STRING", "sCrmId", "Id the CRM gave the new record (e.g. 101); empty when the record was not created.", output=True),
    new_variable("DICTIONARY", "dResponse", "Internal: the full REST response (Body, Response keys)."),
    new_variable("STRING", "sBody", "Internal: raw JSON body of the REST response."),
]
variables[6]["subtype"] = "STRING"            # a DICTIONARY or LIST variable must have a subtype

nodes = [
    step("Initialize outputs", [comment("Outputs first, so a failure below still returns defined values."),
                                bool_assign("bSuccess", True), str_assign("sErrorMessage", ""), str_assign("sTier", "LOW"), str_assign("sCrmId", "")]),
    try_catch([                                                                # everything that can fail sits inside the Try
        step("Rate the country", [
            string_eq("sCountry", "Freedonia", [str_assign("sTier", "HIGH")],
                      [string_eq("sCountry", "", [str_assign("sTier", "HIGH")], [comment("Any other country stays LOW.")])]),
        ]),
        step("POST the record", C([
            {"package": "Rest", "command_key": "rest#restpost", "return_to": "dResponse", "fields": {
                "uriOption": "text", "uri": "https://jsonplaceholder.typicode.com/posts", "proxyType": "SYSTEM", "authenticationMode": "NoAuthentication",
                "headerContentType": "application/json", "parameterOption": "text", "jsonPostParameters": '{"title": "$sName$", "tier": "$sTier$"}',
                "captureFailureResponse": False, "allowInsecureConnection": False, "acceptCookies": False, "timeOut": 30000}},
        ]) + [str_assign("sBody", '$dResponse{"Body"}$')]),
        step("Read the id from the answer", C([
            {"package": "Json", "command_key": "json#startsession", "return_to": {"type": "SESSION", "sessionName": "Answer"},
             "fields": {"inputType": "text", "data": "$sBody$"}},
            {"package": "Json", "command_key": "json#getnodevalue", "return_to": "sCrmId", "fields": {"session": "Answer", "nodePath": "$.id"}},
        ])),
    ], [                                                                       # the Catch: a failure is returned as data
        step("Report the failure", [
            bool_assign("bSuccess", False),
            str_assign("sErrorMessage", "RateSupplier could not create the CRM record for $sName$: the POST or its answer failed. No id was returned."),
        ]),
    ], [                                                                       # the Finally: runs after the Try or the Catch, whatever happened
        step("Clean up", [
            comment("Cleanup is written once, here. The session may never have opened (the POST failed first), so the close has its own Try."),
            try_catch(C([{"package": "Json", "command_key": "json#endsession", "fields": {"session": "Answer"}}]), [comment("Nothing was open.")]),
        ]),
    ]),
]
content = {"triggers": [], "nodes": nodes, "variables": variables, "packages": collect_packages_used(nodes, catalog),
           "properties": {"botCodeVersion": "7", "improvedNumberSupport": True, "timeout": "0s", "automationPriority": "PRIORITY_MEDIUM",
                          "runInChildWindow": False, "runInChildWindowMode": "DESKTOP"}, "workItemTemplateName": None}
description = ("Rates a supplier's country as HIGH or LOW risk and creates its CRM record. Needs the country and name; "
               "returns the tier and the CRM id. Use when a new supplier is requested.")

report = preflight(content, catalog, target="api_task", description=description, strict=True)     # what build_solution runs first
problems = [str(f) for f in report.blocking]
assert problems == [], report.text()
```

Then build it, test it and put it in a Process, in one call:

```
from scripts.aa_client import AAClient
from scripts.build_flow import build_solution
result = build_solution(AAClient.from_config(), project="Supplier Rating", worker_name="RateSupplier", description=description,
                        content=content, target="api_task", parent="Bots\\Finance",
                        cases=[{"name": "high-risk country", "inputs": {"sCountry": "Freedonia", "sName": "Zed Ltd"},
                                "check": lambda o: None if o["sTier"] == "HIGH" and o["bSuccess"] else o},
                               {"name": "ordinary country", "inputs": {"sCountry": "Canada", "sName": "Northwind"},
                                "check": lambda o: None if o["sTier"] == "LOW" and o["bSuccess"] else o}],
                        process_test={"inputs": {"sCountry": "Freedonia", "sName": "Zed Ltd"}, "expect": "SUCCESS"})
print(result["summary"])
```

Notes learned the hard way:
* The error message in the Catch is text you write, naming the phase and what was not done. The Control Room does not
  hand a Catch the error's own text in a shape this plugin has confirmed; for the real cause, log inside the Try
  (`debugging-with-logs.md`) or read the run's activity record.
* An action returns the type its catalog entry says (`String: Find` returns a NUMBER, 1-based, 0 when not found); the
  preflight and `run_cases` refuse a variable of another type. `catalog.py show <Package> <action>` prints it.
* `"$.id"` is a JSON path with a literal dollar: the builder saves it as the expression `$$.id`, which reads the same
  path (run live). Write it naturally.
* `string_eq(var, value, then, else)` takes an empty string as a value and may nest in the Else. For "contains", use the
  String condition's Includes operator (`catalog.py conditions String`), or `String: Find` and `if_number_gt(nPos, 0, ...)`.
* **Finally is where cleanup goes.** It runs after the Try when the work succeeded and after the Catch when it failed, so
  a close written there is written once. Anything in a Finally that can fail on its own (closing a session that never
  opened) gets its own Try, or it fails the bot after the Catch already handled the first failure.
* A node object goes in the bot once. To use the same action in two places, build the node twice.
* A Split branch or a step name is an anchor in a Process; in an API Task the step titles only need to be present.
