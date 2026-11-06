import sys, uuid
sys.path.insert(0, "scripts")
from da_li import read_dw, write_dw, bump_version, check_li, add_custom_field, find_field

SRC = "shed_order_form.dw"
li, meta, clusters = read_dw(SRC)

# Mirror the contains_table field the user added in the Control Room UI (same name/prompt/required-ness),
# so our next import doesn't clobber it.
try:
    find_field(li, "contains_tabl")
    print("contains_tabl already present locally, skipping add")
except Exception:
    f = add_custom_field(li, {
        "name": "contains_tabl",
        "displayName": "contains table",
        "dataType": "TEXT",
        "prompt": "Does this document contain a table?[@GenAIVision]",
        "required": True,
    })
    f["isFieldHeuristicFeedbackEnabled"] = False  # match this domain's other fields (Unstructured doc = no feedback)
    print("added contains_tabl field locally")

def u():
    return str(uuid.uuid4())

rule = {
    "id": u(),
    "name": "TableMissingCheck",
    "expression": "COND-TBL1 AND COND-TBL2",
    "conditions": [
        {"id": u(), "name": "COND-TBL1", "operator": "AND",
         "value": {"domainFieldName": "contains_tabl", "ruleType": "IS_EQUAL_TO", "ruleValue": ["Yes"]}},
        {"id": u(), "name": "COND-TBL2", "operator": "AND",
         "value": {"domainFieldName": "quantity", "ruleType": "IS_EMPTY", "ruleValue": ["true"]}},
    ],
    "actions": [
        {"id": u(), "value": {"domainFieldNames": ["quantity"], "actionType": "SHOW_WARNING",
                               "value": "Document appears to contain a parts table (per GenAI Vision check) but no line items were extracted. Please verify."}},
    ],
}

li.setdefault("rules", [])
li["rules"] = [r for r in li["rules"] if r.get("name") != "TableMissingCheck"]  # replace if re-run
li["rules"].append(rule)

v = bump_version(li)
problems = check_li(li, clusters)
if problems:
    raise SystemExit("check failed: " + "; ".join(problems))
write_dw(SRC, li, clusters, meta)
print(f"added TableMissingCheck document rule, bumped to version {v}, wrote {SRC}")
