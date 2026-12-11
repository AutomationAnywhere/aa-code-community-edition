# Document Automation (learning instances)

**Job:** extract data from documents (invoices, forms, referrals, bills of lading, receipts, utility bills, scanned PDFs and images). Build the
Document Automation learning instance from the domain catalog and create it in the Control Room with one API call, no file (which also creates its
Document Workspace Process, extraction and download bots and init form), get the extracted data back from a TaskBot, run sample documents, and
optionally create truth data and tune the instance against it. A `.dw` file is only for import/export (trained fingerprints, backups, another tenant). Also improve the
accuracy of an existing instance, build truth data, fix an import error, or diagnose empty extractions.

This is a capability of the build skill (`skills/build/SKILL.md`), chosen when a request has to read, extract, classify or pull fields or tables
from documents, including requests that only say "read the PDF". `PROJECT_ROOT` is the plugin root. Scripts:
`python3 "$PROJECT_ROOT/scripts/doc_automation.py" <command>` (list with `--help`).
References (open by section, not front to back), all in `capabilities/document-automation/references/`: `li-reference.md` (the learning instance and .dw format),
`tuning-playbook.md`, `field-notes.md`, `truth-data-guide.md`, `domain-catalog.json`, `process-template/` (what the generated process looks like).

**Before you start**, read what this machine and other users have learned about Document Automation (kept separate
from the general build learnings): `python3 "$PROJECT_ROOT/scripts/learnings.py" show --domain da` and
`references/community-learnings.md`. Apply them.

## The default: document extraction means Document Automation

Whenever an automation needs to extract from documents, plan on Document Automation, even if the user only said
"read the PDF". Say so in the plan in one sentence ("Documents with variable layouts, scans or tables are what Document
Automation is for, so I'll build a learning instance rather than use the basic PDF package") and offer the alternative:
if the user, after seeing the plan, says to use the PDF package (or another approach), do that instead and drop this
capability. Do not argue; a fixed-layout text PDF with one or two fields is a fair reason to switch.

## Ask first, once, only what is missing

Do not build until you know these. Ask them together, skip any the request already answers.

1. **Sample documents.** "Do you have example documents I can use to test and tune with? Even 3 to 5 covering the
   different layouts helps." No samples is allowed: build an untuned instance, say plainly that accuracy is unmeasured.
2. **What to extract.** Fields (header values) and table columns (line items), with the output format you want for
   dates, amounts and identifiers. A spreadsheet or a plain list is fine.
3. **Domain.** Run `doc_automation.py domains` and pick the closest (Invoices, Bill of Lading, Waybill, Receipts,
   Utility Bill, Packing List, Standard Forms, User-defined, ...). Only Invoices has bundled constants; any other domain
   needs `--base` pointing at an export of an instance in that domain (see "Other domains").
4. **Three settings with no safe default** (li-reference 10.5):
   - **LLM and extraction mode** (decide them together). Offer two options:
     - **An AAI-hosted model** (the default; no model connection is needed). Ask for the vendor: `Open_AI`, `Gemini`
       or `Anthropic`. Works with either extraction mode: **cloud** or **task bot / on-prem**.
     - **One of their own model connections** in this Control Room. This requires **task bot / on-prem extraction**:
       cloud extraction runs on AAI infrastructure and currently works only with the AAI-hosted models. Say so when
       they pick a connection. List the choices with `doc_automation.py model-connection <file>` after building and
       ask which one.
   - **OCR engine.** `abbyy`, or `google` when handwriting is involved (ABBYY is unreliable on handwriting).
5. **Required vs optional.** Default every field to optional while tuning; ask only if they want some required.
6. **Context** (for tuning): what the documents are and the business use case, earlier extraction attempts, known
   gotchas (credits in parentheses, a vendor with unusual labels, stacked invoices), anything that must be perfect.
7. **Truth data and tuning.** "Do you already have the expected values for the samples, or should I create them from
   the documents? Or skip tuning and just build the learning instance?" Three paths below.

Also ask what the automation does with the extracted data. That decides the route (section "Getting the extracted data back").

## Path A: create the learning instance and move on

1. Document check: `doc_automation.py check-docs <folder>` flags scans that break batch extraction (MRC, JBIG2). Offer
   `flatten` for each one flagged (field-notes section 5).
2. Build and lint, with no file: `doc_automation.py check --name <name> --domain invoice --genai <p> [--ocr <abbyy|google>]
   [--on-prem] [--fields a,b] [--columns x,y] [--spec spec.json]`. `spec.json` carries `custom_fields`, `custom_columns`
   and `table_prompt` (and may also hold `name`, `domain`, `genai`, ...; see `scripts/da_li.py`). Every field is
   optional by default. Write real prompts for custom fields and columns: what to extract, labels it may appear under,
   format, what to return if absent (tiers and patterns in tuning-playbook section 2). Fields from the user's list
   that the domain does not have become custom fields, **but first check the domain's built-ins**: Invoices has
   `vendor_name` and `payment_terms`, which start switched off. Enable them (`--fields` at build time, or `update
   --enable` later); a custom field whose label matches a switched-off built-in is rejected (IQLI114). Add the
   `[@GenAIVision]` tag for values in visually distinct areas or handwriting. `--genai` is the vendor of the AAI-hosted
   model and is required (ask the user). The lint enforces the 1000-character prompt limit, unique display names and
   alias rules.
3. **Confirm with the user**: state the Control Room, the learning instance name and that creating it also makes a folder
   `Bots\Document Workspace Processes\<name>\` with the process, two bots and a form, plus a `Test Mode-<name>` copy.
4. Create it: `doc_automation.py create --name <name> --genai <p> [same options as check] --yes`. It builds the instance
   in memory and calls the same API the Control Room's own wizard calls (`POST /cognitive/v3/learninginstances`): no
   file, no upload, no waiting on an import, and it builds the whole set, Test Mode included. `create` refuses a name that
   is already taken (field-notes section 6).
5. **Changing an existing instance needs no export and no file either.** `doc_automation.py update <name> [--genai V]
   [--enable a,b] [--disable c] [--spec changes.json] --yes` reads the instance, changes it, lints it and sends it back
   (`PUT /cognitive/v3/learninginstances/{id}`). `changes.json` takes `genai`, `enable`, `disable`, `custom_fields`,
   `custom_columns`, `prompts` and `table_prompt`. The version number does not change and the generated process stays
   as it is; nothing needs republishing. Confirmed live: vendor change, enabling a built-in, adding a custom field and
   re-running a document (the new column came back populated). **Not confirmed:** whether an instance that already has
   validations (trained fingerprints and corrections) keeps them through an update, or a switch to a model connection
   by `update`. For those, and for any other domain than Invoices, take an export first.
   **A `.dw` is for these cases only:** `request-export <name>` (the user downloads the file from the Control Room's
   notification) to move or back up a trained instance or tune from its cluster files, and `import FILE.dw --yes` to
   bring one back or to create an instance in a domain the bundled catalog does not cover (`build-li --out <name>.dw`
   writes one; `validate FILE.dw` uploads it and creates nothing). A model connection still goes through the file:
   build with `build-li --out`, then `doc_automation.py model-connection <name>.dw` lists the connections and `--name
   "<connection>"` sets it (`genaiProvider` becomes `NA`), then `import`. On a cloud-extraction file it refuses unless you
   add `--task-bot`, which switches the instance to task bot extraction; only pass it once the user has agreed. `check`
   also rejects a model connection with cloud extraction. `--clear --genai <vendor>` goes back to the AAI-hosted model.
   The list comes from `GET /cognitive/v3/modelconnection/da/list`; each entry has `id`, `name`, `vendor{id,name}` and
   `model{id,name,displayName}`; connections whose model shows as "N/A" are knowledge-base connections. **The import
   form always names the model** (confirmed from HARs of working UI imports): besides `fileKey`, `feedbackOperation` and
   `isCloudExtraction` it carries `modelConnectionId=<id>` for a model connection, or `genaiProvider=<vendor>` for an
   AAI-hosted model. Without the connection part a model-connection import answers 204 and nothing is created.
   `import` waits for the new instance to appear (`POST /cognitive/v3/learninginstances/list`) and fails with exit 3 if
   it doesn't; `import` updates an existing instance by merge.
6. `doc_automation.py status <name>` shows the learning instance id and the generated process path and URI.

Creating or importing makes the whole Document Workspace Process set automatically (confirmed). Do not build it by hand. The
folder `references/process-template/` documents what it contains, for reading and for rebuilding in a Control Room
that lacks it.

## Getting the extracted data back: pick a route

**Document-Extraction runs on Windows Bot Agents only.** Every route below needs a connected Windows device for the user the
run is started as. Check with `AAClient.my_devices()` first: logging in as the same user on another machine moves their
default device (a Mac default device fails the download step with `DW_DOWNLOAD_FAILED`).

1. **Direct extraction TaskBot: the default when the automation just needs the values.** One Windows TaskBot takes a file and
   the learning instance NAME and returns the whole extraction as JSON. No generated process, no request, no device pool, no
   output folder, no CSV and no waiting for a file to appear. Create it once with `doc_automation.py extractor-bot --folder
   "Bots\\<folder>" --yes` (or copy its shape: `scripts/da_extract_bot.py`), then run it or call it as a sub-task with
   `sLearningInstanceName` and `fInputFile`; the outputs are `sExtractedDataJson` and `sExtractStatus`. The JSON is
   `{"fields": {<name>: {"value", "bounds"}}, "tables": {"table": [{<column>: {"value"}}]}}`; read it with the Json package
   (`$.fields`, `$.tables.table`). Confirmed live on an Invoice and a custom lease instance, with all fields correct. How it is
   built (each point cost an iteration): `Document-Extraction: Extract data` returns a record, `[0]` the document id and `[3]`
   the status text; `Get document data` returns a record whose `[3]` is the whole payload as one JSON string (the other slots
   are nested maps and cannot be turned into text). Pick the instance with the **Variable** option (`FROM_TEXT`, the instance
   NAME). The **Server instance** option (`FROM_API`) is for one instance picked from the dropdown: with an expression in it the
   bot still ran through the API but the editor flagged it, and the error named a neighbouring field (`inputFilePath`). A run
   that succeeds does not prove the editor accepts the content: open the bot in the Control Room after building it.
   A file that is missing or empty does not give a failure status: the run fails with `RUN_FAILED` "Failed to resolve attribute value" at
   the extraction node before it starts, so `sExtractStatus` is never set. Check the file exists before calling, or wrap the
   extraction step in a Try/Catch; an If after it is never reached.
   What this route skips: the human Validator step and the CSV. Use route 2 when a person must review low-confidence values.
2. **The generated process** (below): extraction, the Validator for anything with a missing required value or a tripped rule,
   and the CSV download. Use it when the review step matters, or as one step of a bigger Process (`process_step`).
3. **A TaskBot loop that starts the generated process for each file** (`Process.CreateRequestV2`, below): for a folder of
   documents. It needs the tenant settings described there.

## Route 2: the generated process as a node

The generated process takes `LearningInstanceName`, `InputFile`, `InputFileName`, `OutputFolder`, `GroupLabel` and
`Version`. Per document it extracts, sends anything with a missing required field or a tripped rule to the **human
Validator UI**, and downloads the result as a CSV into `OutputFolder\Success` (or `Invalid`, plus the input file under
`Failed` on errors). The Validator step always stays in: it is only used when a required value is missing or a rule
trips.

The downstream logic differs per automation. Build the main Process natively (see `skills/build/references/process-first.md`)
and make the generated process one step of it: a sub-process step that calls
`Bots\Document Workspace Processes\<name>\<name>` with the document, the learning instance name and an output
folder, followed by steps that read the CSV and act on it (for example, check criteria in a referral form, then
schedule the patient in the EMR). Use `scripts.process_builder.process_step`, passing the generated process's
`variables` (its content, read with `client.get_bot_content` on the id `status` prints) as the interface:

```python
from scripts.process_builder import process_step, ref
step = process_step("ExtractDocs", r"Bots\Document Workspace Processes\<name>\<name>", generated["variables"],
                    inputs={"LearningInstanceName": "<name>", "InputFile": ref("ProcessRequest", "<file field>", "input"),
                            "InputFileName": ref("ProcessRequest", "<file name field>", "input"),
                            "OutputFolder": r"C:\Temp\<name>"})
```

It saves as `AutomationAnywhereWorkflowTask.Process` whose `automation.file` is the generated process's path and whose
`inputVariables` carry the inputs (static values, or `$...$` expressions). Put the learning instance name in as a static
string. Build/import the learning instance before the main process (dependencies first); nothing downstream may assume
the generated process already exists in a Control Room: check with `status` and import first. A process may call
another process only one level deep; the generated process calls none. The step shape matches a Process step saved
by the Control Room editor; a real run with a document has not been exercised end to end yet.

**Route 3, looping over a folder of documents.** The nested-Process step above calls the generated process once. To fire one
request per file in a folder, a TaskBot can instead loop natively (`Loop` with `loop.iterators.files`) and call
`Process.CreateRequestV2` for each file against the generated process (confirmed live): `procDict.automation` needs a
`filePath` key (STRING, the bare `repository://...` path, not `file`/FILE), and only two `inputVariables` are required,
`LearningInstanceName` and `InputFile`. It needs two one-time, tenant-side Control Room settings this plugin cannot make:
the target process's own "Request creation: by bot" toggle (Control Room refuses to save it until the process also has a
default user group, so set that first), and a device pool or default device for the role that creates the requests;
without one the generated process's download step fails with `DW_DOWNLOAD_FAILED` even though extraction succeeds. The
process must also be checked in to the public workspace (`status` finds it there).

## Path B: truth data, then tuning

Follow `references/truth-data-guide.md` exactly; its two checkpoints are mandatory (confirm the field list, formats
and workbook layout; then resolve every ambiguous cell with the user). Truth data accuracy anchors every later claim,
so do not guess cells. If the user already has truth data, use it, and still check its formats against the learning
instance's normalization (tuning-playbook 1.4a). Deliver the workbook as `.xlsx` (use the `xlsx` skill), one tab per
document by default.

Then iterate (tuning-playbook section 8; field-notes for failure modes):

0. **The generated bots run only on a Windows Bot Agent device** (field-notes section 6). Before starting a run, confirm
   the user has a connected Windows device; a Mac default device cannot run them.
1. Import the instance (Path A) and run the samples:
   `doc_automation.py process --li <name> --documents <folder> --output-folder <path on the run device> --yes`.
   This starts one live run per document on the user's own Bot Agent device; `output-folder` is a path on that machine.
   There is no completion API: wait until `Success\` and `Invalid\` fill, ask the user to say when results are loaded.
   Import creates the generated process but does not publish it, and an unpublished process makes the run fail with
   404. `process` looks it up and publishes only when needed (once per process version; later runs and LI version
   updates need nothing). Add `--publish` to republish after editing the process or its bots.
2. Compare: `doc_automation.py compare --results <output folder> --truth <truth.xlsx>` and read only the delta
   report it writes, never the raw CSVs or the workbook.
3. Ask for a fresh export (`doc_automation.py request-export <name>`: the Control Room notifies the user with a
   download link; the user saves the `.dw`). **Always build the next version from the newest export**, never from your
   previous build (fingerprints drift and ASQs orphan).
4. Diagnose before changing anything: open the source PDFs for the failures, scan the truth data across all documents
   (global fix vs per-cluster ASQ), and check whether an alias is matching (the prompt never ran) before rewriting a
   prompt. Collect all failures for a field and fix it once.
5. Edit with the helpers in `scripts/da_li.py` (`read_dw`, `set_prompt`, `add_field_asq`, `add_column_asq`,
   `add_custom_field`, `delete_builtin_field`, `bump_version`, `check_li`, `write_dw`), run `check`, then import (the
   import step uses MERGE for an existing instance). Keep every field optional. Global prompts first, ASQs later.
6. Repeat until the user is satisfied. Record what you verified as a **Document Automation** learning:
   `python3 "$PROJECT_ROOT/scripts/learnings.py" add --domain da --area <li_format|import|extraction|tuning|truth_data|generated_process|other> --summary "..." --detail "symptom -> cause -> fix" --evidence "..."`.
   Never put document values, file names, customer or patient details in a learning: describe the pattern ("a credit
   shown in parentheses"), not the data. Wiring the generated process into a main Process is a general build learning
   (no `--domain`). Then suggest `/automation-anywhere:improve`.

## Rules that cost iterations to learn (full text in field-notes.md)

- An alias match bypasses the prompt and any ASQ entirely. When a prompt "does nothing", find the alias first.
- `defaultAliases` cannot be removed; delete the whole built-in field and add a custom one instead. `customAliases` can
  be pruned.
- Separate aliasless auxiliary fields (for example `Is Credit`) hold logic that needs GenAI.
- 1000 characters per prompt, including every ASQ. Use fictional examples in prompts.
- Truth values must match the normalized output format exactly.
- Always build from the latest export, import with Merge (never Replace), increment `learningInstanceVersion`.
- An ASQ needs the document to have its own cluster; if not, the user retrains it in the Validator UI or you flatten
  the PDF.
- MRC and JBIG2 scans extract as mostly empty in batch even though test mode works: flatten them first.
- Do not spend ASQs on cosmetic differences (spacing, leading zeros, `169.6` vs `169.60`).
- Credits and other judgment calls go in a separate aliasless field, combined in post-processing.

## Other domains

**Unstructured documents (contracts, leases, anything with no built-in fields):** `build-li --domain unstructured` with
`custom_fields` in the spec, each with a `prompt` written as a sentence about the document (field-notes section 7). It is
created through the same `create` call; validator feedback learning is off for this type.

The bundled catalog covers Invoice fully. For Waybill, Bill of Lading, or any other domain, ask the user to export one
instance of that domain from the Control Room (or use an existing one) and pass it as `--base file.dw`; the domain
constants are copied from it. `domain-catalog.json` has the Waybill and Bill of Lading field lists. A user-defined
instance has only custom fields and also needs `--base`.

## Safety and confirmations

- Before any import, delete or document run, state the target Control Room (the commands print it) and get the user's
  go-ahead in chat; then pass `--yes`. Importing writes to their repository; running documents starts live runs.
- Never pass credentials on a command line; the commands use the onboarded credentials.
- `delete-li` is irreversible and also removes the generated process folder. Only delete what the user asked to
  delete, and look at the name first (`list-li`).
- Remind the user once that AI-generated prompts, truth data and configuration should be reviewed before they are
  used in customer-facing work.
