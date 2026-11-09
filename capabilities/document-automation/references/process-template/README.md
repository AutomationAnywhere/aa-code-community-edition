# Document Automation default process set (template snapshot)

Captured from the default a Control Room's UI generates for a learning instance (an Invoices learning instance with task-bot extraction). `{{NAME}}` stands for the learning instance name. Tenant ids, hosts and the `Test Mode-` copies are left out. The `Test Mode-` set is created by the UI when a learning instance is put in test mode and is not built here.

Importing a learning instance (`scripts/doc_automation.py import`) creates all of this automatically. These files exist so you can read the structure, verify a generated set, or rebuild it in a Control Room where it is missing.

## Cloud extraction variant
For a cloud-extraction learning instance the extraction step is `sub_type: CLOUD_EXTRACTION` with no bot file (the same step settings otherwise); importing creates it for you, so build it only where import is unavailable.

## Folder
`Automation Anywhere\Bots\Document Workspace Processes\{{NAME}}\` containing four files, built in this order (dependencies first):

1. `{{NAME}}_initform` (Form) - `initform.json`. Always the same. Elements: LearningInstanceName, InputFile (File), InputFileName, OutputFolder, GroupLabel, Version, PackageVersion; each a Label plus an input.
2. `{{NAME}}_extractionbot` (Task bot) - `extractionbot.json`. One action: `Document-Extraction.ExtractionCommand` (package `Document-Extraction`, version taken from the tenant default). Inputs: LearningInstanceName, InputFilePath (FILE), GroupLabel, Version, RefId. Output record `ExtractionBotOutput`. Attributes: SelectLearningInstance=FROM_TEXT, outputMode=OUTPUT_MODE_SERVER, aariRefId=$RefId$.
3. `{{NAME}}_downloadbot` (Task bot) - `downloadbot.json`. One action: `Document-Extraction.DownloadCommand`. Inputs: DocumentID, OutputFolder, DocumentType. Output string `DownloadOutputStatus`. deleteDocumentAfterDownload=true.
4. `{{NAME}}` (Process, `application/vnd.aa.workflow`) - `process.json`. Process inputs: LearningInstanceName, InputFile (FILE), InputFileName, OutputFolder, GroupLabel, Version.

## Process flow (package `HBCWorkflow`)
1. `InitialStep` runs the form, then `schedule` the extraction step.
2. `DocumentExtractionStep` runs the extraction bot. `ExtractionBotOutput.Status`:
   - `DW_EXTRACT_VALIDATION` goes to the Validator step.
   - `DW_EXTRACT_SUCCESS` goes to `DownloadBot-ExtractionSuccess`.
   - the failed-extraction path uses `DownloadBot-ExtractionFailed` (exact condition not yet verified; check `process.json`).
3. `BotStep` DownloadBot-* runs the download bot. OutputFolder is `$input[OutputFolder]$/Success`, `/Failed` or per outcome. DocumentType is `OUTPUT_CSV` for success and `INPUT_FILE` for failures. Each has an `If` on `DownloadOutputStatus` = `DW_DOWNLOAD_SUCCESS`, then `exit`. A retry branch fires while the step's execution count is 2 or less, and the DownloadFailed steps `exit` with caseExit=ERROR.
4. `IFrameStep` `ValidatorUI` (sub_type IQBOT, `crdata://cognitive/validator/#/navigations/dw/pages/validator`, documentId = DocumentID) runs only when extraction fails a required field or trips a rule. Its status `VALIDATION_SUCCESS` goes to the success download, `VALIDATION_INVALID` to the invalid download, and `VALIDATION_REPROCESS` re-schedules extraction.

## Using it for a real automation
The default process only extracts and downloads the output. A real automation adds its own steps after the success download (for example, read the output CSV and schedule a patient in an EMR). Add these as extra process steps or as a downstream bot, not by editing the download bot.

## Notes
- The snapshot's task bot packages array already lists `Document-Extraction`, so the builder omission described in the learnings does not apply when saving these via content save.
- Step uids and stepIds inside `process.json` reference each other (`schedule.stepId`). When cloning, keep them consistent or regenerate all together.
- Review any generated content before it goes into customer-facing material.
