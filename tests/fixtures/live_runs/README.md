Bots that were built by the plugin, pushed to a real Control Room and **ran to completion on a real device**.
They are evidence for node shapes, not input to the schema cross-check (their packages can be newer than
`reference/aa_full_command_schema.json`).

* `ExcelDownloadLoop_macOS.json` -- macOS TaskBot, 2026-10-31: download an .xlsx, open it in Excel (named session, EDIT mode),
  loop every row with the Excel row iterator, close without saving, show the result in a Message Box (390 rows, total matched).
* `ConnectorCall_APITask.json` -- API Task, 2026-10-31: calls all six actions of a published custom connector (Get, Create, List, Get a user, Update,
  Delete) built with `connector_call`; COMPLETED with statuses 200/201/200/-/-/200. See skills/build/references/custom-connectors.md.
* `EbayConnector_APITask.json` -- API Task, 2026-10-31: eBay token from Credential Vault credentials (REST node copied from the EbayListingsFetch task),
  then the `Claude eBay` connector's Authentication (API key / Bearer) and eight actions; COMPLETED, seven answered 200 and the made-up item group 404.
  Rebuilt node for node by tests/test_connector_nodes.py. See skills/build/references/custom-connectors.md.
* `ExcelDownloadLoop_macOS_logging.json` -- the same bot after the user added a Log to Server node (with a variable map) and a Log text
  to file node (OVERWRITE, no timestamp). The run (activity `73a99bd1-...`) completed on the Mac; the first server log appeared, the
  second (text taken from a multi-line variable) did not -- see skills/build/references/debugging-with-logs.md.
