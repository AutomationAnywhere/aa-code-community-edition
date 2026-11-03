# A small API Task, start to finish (copy, then change)

The shortest complete API Task the plugin builds: two inputs, status outputs, a decision with an Else, a REST POST and a parse of the answer. Every
piece is the form already confirmed live. `tests/test_docs_skeletons.py` runs this block, so it cannot rot.

```python
import copy, json
from scripts.aa_node_helpers import bool_assign, comment, new_variable, step, str_assign, string_eq
from scripts.bot_builder import collect_packages_used, compile_steps, find_type_mismatches
from scripts.bot_validator import validate_bot
from scripts.build_catalog import load_catalog

catalog = load_catalog()                       # the tenant catalog saved at onboarding
C = lambda steps: compile_steps("api_task", catalog, steps)
VAR = lambda name: {"type": "VARIABLE", "variableName": name}

# Variables: inputs, the two status outputs every API Task returns, the real outputs, then internals. Descriptions are linted (40+ characters, an example).
variables = [
    new_variable("STRING", "sCountry", "Country the supplier is registered in (e.g. Canada).", input_=True),
    new_variable("STRING", "sName", "Supplier name as typed on the request (e.g. Northwind Traders).", input_=True),
    new_variable("BOOLEAN", "bSuccess", "True if every step completed; false means sErrorMessage says what failed.", output=True),
    new_variable("STRING", "sErrorMessage", "Reason when bSuccess is false; an empty string when everything worked.", output=True),
    new_variable("STRING", "sTier", "HIGH when the country is on the high-risk list, otherwise LOW (e.g. LOW).", output=True),
    new_variable("STRING", "sCrmId", "Id the CRM gave the new record (e.g. 101).", output=True),
    new_variable("DICTIONARY", "dResponse", "Internal: the full REST response (Body, Response keys).", ),
    new_variable("STRING", "sBody", "Internal: raw JSON body of the REST response."),
]
variables[6]["subtype"] = "STRING"            # a DICTIONARY or LIST variable must have a subtype

nodes = [
    step("Initialize outputs", [comment("Outputs first, so a failure below still returns defined values."),
                                bool_assign("bSuccess", True), str_assign("sErrorMessage", ""), str_assign("sTier", "LOW"), str_assign("sCrmId", "")]),
    step("Rate the country", [
        string_eq("sCountry", "Freedonia", [str_assign("sTier", "HIGH")],       # Then ...
                  [string_eq("sCountry", "", [str_assign("sTier", "HIGH")], [comment("Any other country stays LOW.")])]),   # ... Else (a string_eq may be nested)
    ]),
    step("POST the record", C([
        {"package": "Rest", "command_key": "rest#restpost", "return_to": VAR("dResponse"), "fields": {
            "uriOption": "text", "uri": "https://jsonplaceholder.typicode.com/posts", "proxyType": "SYSTEM", "authenticationMode": "NoAuthentication",
            "headerContentType": "application/json", "parameterOption": "text", "jsonPostParameters": '{"title": "$sName$", "tier": "$sTier$"}',
            "captureFailureResponse": False, "allowInsecureConnection": False, "acceptCookies": False, "timeOut": 30000}},
    ]) + [str_assign("sBody", '$dResponse{"Body"}$')]),
    step("Read the id from the answer", C([
        {"package": "Json", "command_key": "json#startsession", "return_to": {"type": "SESSION", "sessionName": {"type": "STRING", "string": "Answer"}, "sessionTarget": "LOCAL"},
         "fields": {"inputType": "text", "data": "$sBody$"}},
        {"package": "Json", "command_key": "json#getnodevalue", "return_to": VAR("sCrmId"), "fields": {"session": "Answer", "nodePath": "$.id"}},
        {"package": "Json", "command_key": "json#endsession", "fields": {"session": "Answer"}},
    ])),
]
content = {"triggers": [], "nodes": nodes, "variables": variables, "packages": collect_packages_used(nodes, catalog),
           "properties": {"botCodeVersion": "7", "improvedNumberSupport": True, "timeout": "0s", "automationPriority": "PRIORITY_MEDIUM",
                          "runInChildWindow": False, "runInChildWindowMode": "DESKTOP"}, "workItemTemplateName": None}

problems = find_type_mismatches(nodes, variables) + validate_bot(content, catalog)
assert problems == [], problems
# then: id = client.create_bot("RateSupplier", "description", folder_id, "api_task"); client.save_bot_content(id, content, "api_task");
#       client.run_cases(id, [{"name": "Freedonia", "inputs": {"sCountry": "Freedonia", "sName": "Zed"}, "check": lambda o: None if o["sTier"] == "HIGH" else o}])
```

Notes learned the hard way:
* A `Find` (or any command) returns the type its catalog entry says (`String: Find` returns a NUMBER, 1-based, 0 when not found); `validate_bot` and `run_cases` refuse a variable of another type.
* `string_eq(var, value, then, else)` takes an empty string as a value and may nest in the Else.
* An "ends with" / "contains" test: `String: Find` with `isRegularExpression` true, then `If nPos GT 0` (`if_number_gt`).
* A Split branch or a step name is an anchor in a Process; in an API Task the step titles only need to be present.
