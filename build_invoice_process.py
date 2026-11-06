import sys, json
sys.path.insert(0, ".")
from scripts.aa_client import AAClient
from scripts import process_builder as pb
from scripts import forms

client = AAClient.from_config()

bot_info = client.get_file_info("101643121")
bot_content = client.get_bot_content("101643121")
bot_path = bot_info["path"]
bot_interface = [{"name": v["name"], "type": v["type"], "input": v.get("input", False), "output": v.get("output", False)} for v in bot_content["variables"]]

project_folder_id = client.ensure_folder("Bots\\Claude\\InvoiceProcessing")

form = forms.new_form("InvoiceProcessing", [
    forms.label("Heading", "Process invoices in a folder"),
    forms.textbox("InputFolder0", "Folder to read invoices from", default=r"C:\airgap\Invoices",
                  hint="Every PDF/JPG/PNG in this folder is listed and consolidated. Extraction itself is run "
                       "separately today (doc_automation.py, or the InvoiceProcessing Document Workspace Process "
                       "in Control Room) -- see this process's own description."),
])
form_id = forms.create_form(client, "InvoiceProcessing_StartForm", project_folder_id, form)
form_info = client.get_file_info(form_id)
form_path = form_info["path"]
print("form path:", form_path)

root = pb.root("InvoiceProcessing", form_path, form, task_name="Request Creation")

consolidate_step = pb.bot(
    "Consolidate", bot_path, bot_interface,
    inputs={"sInputFolder": pb.ref("ProcessRequest", "InputFolder0", "input")},
    task_name="Import and consolidate invoice results",
)

end = pb.end("SUCCESS")
proc = pb.build(root, [consolidate_step, end])

problems = pb.check(proc)
print("check problems:", problems)
warns = pb.warnings(proc)
print("warnings:", warns)
if problems:
    raise SystemExit("fix problems before saving")

import os
if os.path.exists("invoice_process_file_id.txt"):
    file_id = open("invoice_process_file_id.txt").read().strip()
    print("reusing process file_id:", file_id)
else:
    file_id = client.create_bot(
        "InvoiceProcessing",
        "Entry point: collects the folder to read invoices from (default C:\\airgap\\Invoices), then runs the "
        "Consolidate TaskBot, which lists every invoice there and merges whatever the InvoiceProcessing Document "
        "Automation learning instance's generated process has already written into results\\_extraction into one "
        "CSV at results\\invoice_results.csv. Needs the extraction itself to be run separately first (see the "
        "Consolidate TaskBot's own description) -- no confirmed native way exists yet, on this tenant, for a "
        "Process/TaskBot to start that extraction process itself.",
        project_folder_id, target="process",
    )
    print("created process file_id:", file_id)
    with open("invoice_process_file_id.txt", "w") as fh:
        fh.write(str(file_id))

client.save_bot_content(file_id, proc, target="process")
print("saved.")
