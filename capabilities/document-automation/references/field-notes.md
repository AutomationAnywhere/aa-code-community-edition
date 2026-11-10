# Document Automation field notes (general lessons)

Empirical lessons from tuning real learning instances (LIs). Customer and vendor names are removed; the lessons stand. Read the section that matches the symptom. Companion docs: `tuning-playbook.md` (what to do) and `li-reference.md` (file format).

## 1. Prompts, aliases and fields

**1.1 Alias match bypasses the prompt (check this first).** If any `defaultAliases` or `customAliases` entry matches a label on the document, AA does a plain OCR key/value extraction and never runs the GenAI prompt (or the ASQ). Only when no alias matches does the prompt run. When a prompt is "ignored", ask which alias is matching before rewriting anything. The earlier theory that aliases are injected into the prompt was wrong; pruning the matching alias fixes both cases, which is why the error survived.

**1.2 `defaultAliases` are effectively immutable.** Removing built-in default aliases in a `.dw` is silently reverted on the next export. Disabling a built-in field does not help either: disabled fields still count in the cross-field alias uniqueness check. What works:
1. Delete the whole built-in field entry from `fields`, then add a custom field with a different `name` and `displayName` and exactly the aliases you want. AA accepts the deletion and does not re-inject the field. Update any ASQ or rule that referenced the old name.
2. Add a separate aliasless auxiliary field for GenAI-only logic.
3. Validator-UI heuristic feedback for a single document (last resort, section 4.6).
`customAliases` removals do persist.

**1.3 Bare generic aliases are a footgun on aggregate-amount fields.** `total`, `tax`, `amount` and `balance` match every subtotal label (`TOTAL INSURANCE`, `TOTAL REAL ESTATE TAX`) on reconciliation-style documents. Audit built-in aliases on `total_amount` and `tax_amount` when starting a new LI. Pruning is not always enough, so combine with 1.2.

**1.4 Credits need a separate aliasless field.** Prompt rewrites on the primary amount field did nothing across several iterations because aliases matched on every document. Add a custom field such as `Is Credit` with empty aliases and `@GenAIVision`, asking for Yes/No, and negate the amount in post-processing.

**1.5 Multi-amount-column tables.** "The amount column" defaults to the leftmost or most prominent column. List the actual column-name pairs seen (`Total / Tenant Share`, `Projected / Actual`) and say which one is wanted. The same applies to form-field amounts when documents show gross/net or projected/actual pairs.

**1.6 Description columns are the most vendor-specific column.** Exclusion lists ("do not include codes") cause truncation. Inclusion lists ("include ALL text") cause contamination from adjacent columns. Keep the global prompt neutral ("return the text from the Description column; do not include data from other columns") and fix individual vendors with column-only ASQs.

**1.7 Geographic date logic regresses.** A global hint like "APAC invoices use DD/MM" got applied to every vendor and cost double-digit accuracy. Global date guidance should cover only unambiguous separators (periods are DD.MM). Leave slash dates to normalization, and to ASQs where the format is known.

**1.8 "Return nothing" can suppress real values.** Use "Do NOT return the word 'null'" and "if the field is truly not present, leave it blank". A blunt "return nothing if not found" made the model give up on ambiguous cases.

**1.9 Currency symbols.** If truth expects `USD` and the document shows `US$`, no prompt can reconcile that. Flag inconsistent truth data to the user instead of engineering around it.

**1.10 Bank account fields are ASQ-first.** Each vendor wants a different format. Set a sane baseline and move to per-vendor ASQs quickly.

## 2. ASQ patterns

- **Column-only table ASQ is the default** for table issues (`adaptiveTablePrompt: ""`, `isDefaultPromptProvided: true`). Use a full table ASQ only when the structure is unusual (multiple tables, nested tables, wrong table targeted).
- **Single-line tables** confuse the model into extracting summary rows. Name both the one line item to keep and the summary rows to skip.
- **Stacked or supporting-document PDFs** (primary invoice followed by sub-invoices, certificates, ledgers) contaminate table extraction. A per-cluster ASQ naming the page or section is mandatory.
- **ASQ requires the cluster to exist.** A document that fingerprint-matches an existing cluster has no cluster of its own. The user must retrain it in the Validator UI (or flatten the PDF, which changes its fingerprint) before an ASQ can target it. Check the latest export for the document's own cluster before proposing an ASQ.
- **Same vendor, different truth expectations** need separate ASQs per cluster.
- **ASQs that merely state the right interpretation often do not fire.** Be directive, but first look at the document: the model may already be right.
- **An ASQ can destabilize other fields on its cluster.** After adding ASQs to a cluster, check every field for that cluster in the next run.

## 3. Fingerprints and import

- **For a TRAINED instance, always build from a fresh export.** (An untrained instance, or an edit to the vendor, a field switch or a custom field, needs no export: `doc_automation.py update` edits it in place. Section 6.) Fingerprints drift on every export/import cycle, and carrying cluster files forward orphans ASQs. Expect roughly 10 to 15 percent ASQ loss per import. Verify retention in the next export and re-inject.
- **Use Merge, not Replace,** when importing feedback.
- **Some clusters never stabilize.** After two consecutive losses, mark a cluster as persistent drift and prefer a global fix.
- **Clusters can merge unrelated documents.** A sparse single-line invoice fingerprint-matched a different vendor's cluster and inherited ASQs that did not fit. If a document returns mostly empty fields, suspect a wrong cluster match first, then retrain it in the Validator UI.
- **Importing a modified copy with a new id fails.** Use the UI's Copy function to duplicate an LI.
- **Update mode:** `name` must match and `learningInstanceVersion` must increase. Create mode works for LIs built from scratch.

## 4. Workflow

**4.1 Ask Required vs Optional before the first build.** Optional for everything is almost always right during tuning.
**4.2 Ask for a fresh LI export with every set of results when tuning with cluster files.** (Not for simple edits: `update` needs no export.) Without cluster files there is nothing to inject ASQs into. The export API call is asynchronous: it queues the export and the Control Room notifies the user with a download link, so the user supplies the file.
**4.3 Global prompts first, then ASQs.** Get global prompts stable in two or three iterations before layering ASQs, otherwise you cannot tell global from local failures.
**4.4 Review the source PDF before writing any prompt.** The comparison shows what went wrong; only the document shows why. Several rounds of ever-stronger ASQ language failed because the model was already right.
**4.5 Check truth data format against normalization output.** Truth must be in the post-normalization format. DD/MM dates in truth against MM/DD normalized output produced "swap errors" that were really format mismatches and cost two iterations.
**4.6 Validator-UI heuristic feedback is the last resort.** Correct the value in the Validator and save; AA stores it as cluster feedback that bypasses OCR and GenAI for that field on that layout. It is per document, per field, and does not generalize.
**4.7 Add an always-trip field during testing.** With every field optional, clean documents skip the Validator queue. A dummy custom field that always raises a validation issue routes every document there for bulk review. Remove it before production.
**4.8 Cosmetic differences are not failures.** Leading zeros in dates, equivalent numbers (`169.6` vs `169.60`) and whitespace around separators should be tolerated by the comparer and never get an ASQ. Watch for Excel mangling long numbers in truth data (scientific notation).

## 5. Document quality

Some scanner compression formats break AA's batch renderer even though test mode handles them:
- **MRC** (HP multifunction scans with a mask layer). Detect: `pdfimages -list doc.pdf | awk '$3=="mask"' | wc -l` is non-zero.
- **JBIG2** (many Xerox scans). Detect: `pdfimages -list doc.pdf | awk '$5=="jbig2"' | wc -l` is non-zero. JBIG2 also has a history of silently swapping digits.

Symptom: batch extraction returns mostly empty fields, the Validator shows a washed-out page, and test mode works. Fix: flatten before processing. Render each page with `pdftoppm -r 300 -png` and bundle with `img2pdf`. File size grows (6x to 40x), and the flat file fingerprints differently, which also forces a new cluster. `scripts/doc_automation.py check-docs` runs both detection checks.

Diagnostic order when extraction is mostly empty: own cluster or wrong cluster match; page renders normally in the Validator; MRC or JBIG2; then prompts.

## 6. What creating an instance does (confirmed live on a CE tenant, compared UI against `.dw` import)

- **Both routes make the same assets.** In the user's private workspace, under `Bots\Document Workspace Processes\<name>\`: the process
  (`<name>`, a workflow), `<name>_extractionbot`, `<name>_downloadbot` (TaskBots) and `<name>_initform` (a form). Sizes match to within the
  length of the name. The parent `Document Workspace Processes` folder is created on first use, and each user has their own, because the
  workspace is private. Another user's folder answers 403.
- **A direct create also makes a `Test Mode-<name>` set; an import does not.** Inside the instance's folder, `Test Mode-<name>\` holds a
  second workflow, extraction bot and init form (no download bot; it reuses the main one). The `.dw` import path makes only the main set.
  Whether anything needs the Test Mode set (the instance's Test mode switch in the UI) is not yet checked.
- **The UI creates an instance with JSON, not a file.** The wizard calls `GET /cognitive/v3/learninginstances/checkavailability/<name>`
  (answers `{"available": true}`), `GET /cognitive/v3/domains/<domainId>?language=<id>&provider=<id>` (the domain's 50 objects), then one
  `POST /cognitive/v3/learninginstances`. `doc_automation.py create` makes the same call (confirmed live, including a custom field), and the
  server stores exactly what is sent. The body needs a flat `domainId` (without it: `IQLI200 Domain ID cannot be null or empty`) and, like
  the wizard's, carries **every** built-in field of the domain (38 for Invoices) with the unused ones `isEnabled: false`, and every table column
  (12) the same way. `import` stays for bringing back an export (trained fingerprints, backups, another tenant) and for domains the catalog does not cover.
- **A custom field's label must differ from every built-in label, used or not.** `IQLI114` "duplicate field display names Vendor Name"
  comes back when a custom field reuses the label of an unused built-in field (Vendor Name is one in Invoices). `da_li.check_li` and
  `build_li` now refuse it with that explanation. A user-defined (custom) document type has no built-in fields, so it does not collide.
- **What the wizard lets you set per field** (the Form fields and Table fields tabs): name, label, confidence 0-100, data type, required or
  optional, "Extract field using pattern" (`regexForExtraction`), validation feedback, the Generative AI search query (the prompt; default
  "What is the <Label>?") with an optional prompt tag, custom aliases beside the read-only defaults, and per-field **Field Rules** and
  **Document Rules** (an "Add Rule" button on each; both start empty). A field rule is stored in the field's `rules[]` as
  `{id, name, expression: "COND-<n>", conditions: [{id, name, operator: "AND", value: {domainFieldName, ruleType: "IS_EMPTY",
  ruleValue: ["true"]}}], actions: [{id, value: {domainFieldNames: [..], actionType: "SHOW_ERROR", value: "<message>"}}]}`. The builder
  does not write rules yet.
- **The generated bots are Windows only.** Both use the `Document-Extraction` package and carry `INTENDED_TARGET`/`COMPATIBLE_TARGET` =
  `WINDOWS`, even for cloud extraction. Running the generated process needs a connected **Windows** Bot Agent device for the download step; a
  macOS default device cannot run them.
- **The generated process is not a normal Process.** Its steps are `InitialStep`, `DocumentExtractionStep`, `BotStep`, `IFrameStep` (the
  Validator, `sub_type IQBOT`) and `schedule` / `exit` steps from the `HBCWorkflow` package. It takes six inputs: `LearningInstanceName`,
  `InputFile` (FILE), `InputFileName`, `OutputFolder`, `GroupLabel`, `Version`.
- **Looking the process up by path needs the private workspace.** An unscoped repository file search returns nothing for these assets.

## 7. The Unstructured document type (captured from the wizard, created and read back live)

- **What it is.** A document type with **no built-in fields or columns**: every field is custom and the question you give it is the whole
  extraction. Domain `8cfac775-8dea-4cf0-85db-6683d90d6f73` ("Unstructured document", "Unstructured domain like contracts"), provider
  `c9c9a577-ee89-4dbd-9ed3-22da484ee4e8` ("Automation Anywhere (User-defined)"), `domainLanguageProviderId`
  `6c847b8d-9a9d-4c4a-98aa-7426f8fe3486`. `GET /cognitive/v3/domains/<id>` answers with `domainObjects: []` and
  `genaiFeature.tableFieldSupported: true`. Build it with `doc_automation.py build-li --domain unstructured --spec spec.json`; it needs at
  least one custom field, so no clash with a built-in label can happen.
- **Validator feedback learning is off** for it (`isHeuristicFeedbackEnabled` and every field's `isFieldHeuristicFeedbackEnabled` are false),
  unlike Invoices. The question is therefore the only thing that steers a value.
- **Write each question as a sentence about the document, not the field name.** The wizard's default is "What is the <Label>?"; a person who
  tuned these wrote "What is the name of the renter in this lease document?" and "What is the address of the rental property?" instead, because
  naming the document and the role removes ambiguity (renter against landlord, property against mailing address). `build_li` now defaults to
  the label, never the internal name, when no question is given.
- **Dates and amounts can stay TEXT** (the captured lease fields all are). Add normalization only when the output must be one format.
- **Cloud extraction** (`isCloudExtraction: true`, the default here) runs the model on Automation Anywhere's side with an AAI-hosted model.
  Provider limits seen in the response: 50 MB per file, 100 pages, PDF/JPEG/PNG/TIFF. The generated process still has a Windows-only download
  bot, so running that generated process needs a Windows device even with cloud extraction (section 6). A Process with a native
  `DocumentExtraction` step set to `subType: CLOUD_EXTRACTION` (the editor saves one: `learningInstanceName`, `inputFilePath` from a file
  field, output `$&DocumentExtraction{output}{ExtractionBotOutput}{DocumentID}$`) has no bot in it. The Process builder does not write that
  step yet.
- **Editing an existing instance needs no file.** `PUT /cognitive/v3/learninginstances/{id}`, the call the Control Room UI makes when a
  field is edited. Its body is **not** the answer of `GET` on the same URL: the GET nests `domain`, `provider`, `ocrEngine` and `languages`
  and has no flat ids, while the PUT wants flat `domainId`, `providerId`, `ocrEngineId`, `domainLanguageId` and
  `domainLanguageProviderId` (the last is not in the GET answer; it is the fixed per-domain value in `domain-catalog.json`). The GET body
  unchanged: `400 IQLI200.domain.is_null`. With only `domainId` added: `400 IQLI703.domain_language_provider_combination.match_not_found`.
  With all five: `200`. `da_li.li_to_update_body` does the adaptation; `da_api.get_li` / `update_li` and `doc_automation.py update` use it.
  After a clean PUT the version number is unchanged and both the main and the Test Mode process sets are intact; nothing needs republishing.
  Confirmed on an untrained Invoice instance: vendor change (a made-up vendor is refused with `400 json.deserialization.exception` and
  nothing is stored), enabling a built-in (`vendor_name`, `payment_terms` start switched off in Invoices), adding a custom field and re-running
  a document (the new column came back populated), and a no-op PUT of an unchanged read-back. **Not confirmed:** a trained instance's cluster
  files and corrections through a PUT, `modelConnectionId`, and any domain other than Invoices.
- **Reading the data back without a process:** a TaskBot can call `Document-Extraction: Extract data` and `Get document data` itself, on a
  Windows device. See ROLE.md "Getting the extracted data back" and `scripts/da_extract_bot.py`. Pick the instance with the Variable option
  (`FROM_TEXT`, the NAME), not Server instance (`FROM_API`): with an expression the API run succeeds but the editor flags the content, and
  its error names a neighbouring field.
- **The generated process's output is a CSV on the run device.** There is no API for the extracted values of a process run; the direct
  TaskBot route returns them as JSON instead.
