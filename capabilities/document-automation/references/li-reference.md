# Automation Anywhere Document Automation — Learning Instance (.dw) Reference

> **Purpose:** Enable Claude to understand, parse, audit, and generate Automation Anywhere Document Automation learning instance export files (`.dw`).
>
> **Source:** Reverse-engineered from nine LI exports (invoice, EOB, user-defined, waybill, bill of lading) across cloud and on-prem environments, cross-referenced with official AA documentation and validated through systematic import testing.
>
> **Companion file:** `domain-catalog.json` — structured data file containing all built-in fields and table columns for each domain (Invoice, Waybill, Bills of Lading) with `domainObjectId`, `providerFieldName`, `defaultAliases`, and default `searchQueryValue`. Use for programmatic LI generation.

---

## 1. File Format Overview

A `.dw` file is a **ZIP archive** containing:

| File | Description |
|---|---|
| `metadata.json` | Export metadata: ID, version, creation timestamp, and list of cluster file UUIDs |
| `learningInstance.json` | The core LI definition: fields, tables, rules, GenAI settings |
| `clusterFiles/<uuid>.json` | One per trained document cluster — fingerprint geometry + optional feedback/ASQ overrides |

### 1.1 metadata.json

```json
{
  "id": "<export-uuid>",
  "version": { "major": 5, "minor": 1 },
  "createdOn": "2026-03-27T15:35:20Z",
  "learningInstanceFile": "learningInstance.json",
  "clusterFiles": [ "<uuid-1>", "<uuid-2>", "..." ]
}
```

- `version` refers to the export format version, not the LI version.
- `clusterFiles` lists UUIDs without `.json` extension; actual files are at `clusterFiles/<uuid>.json`.
- `clusterFiles` can be an **empty array** for untrained LIs. The `clusterFiles/` directory will not exist in the archive in this case.

### 1.2 .dw Archive Construction Specification

#### Compression and Encoding

| Property | Value |
|---|---|
| Archive format | ZIP (standard) |
| Compression method | DEFLATE (method 8) on all entries |
| Character encoding | UTF-8, **no BOM** |
| Line endings | LF (`\n`) — not CRLF |
| Trailing newline | **None** — files end with the closing `}` byte (`0x7d`), no trailing `\n` |

#### File Ordering in the Archive

1. `learningInstance.json`
2. `clusterFiles/<uuid>.json` — one per cluster, in the same order as `metadata.json` → `clusterFiles[]`
3. `metadata.json`

There are **no directory entries** in the archive. Files are stored with their full relative path (e.g., `clusterFiles/9dde48f3-fed2-43b9-9dc3-6c57e2d0b94e.json`) but no separate directory record.

#### JSON Formatting

All JSON files are **pretty-printed with 2-space indentation**. Production DA exports use a non-standard compact array style where arrays of objects use `[{` / `}, {` / `}]` on the same line as the property name. However, **standard `json.dumps(indent=2)` formatting is accepted by the import process** — matching the production format is optional.

**Simple arrays** (strings, numbers) and **empty arrays** are inline on one line: `"customAliases": []`, `"defaultAliases": ["vendor name", "vendor"]`.

#### Property Ordering

JSON properties are serialized in a **fixed order** (not alphabetical). The canonical property orders are:

**learningInstance.json top-level:**
`id`, `name`, `description`, `domainId`, `domainLanguageId`, `fields`, `tables`, `domainLanguageProviderId`, `classicLearningInstanceId`, `isHeuristicFeedbackEnabled`, `ocrEngineId`, `modelId`, `modelApiVersion`, `locale`, `rules`, `domainLanguageProviderParserId`, `useGenai`, `providerId`, `isHeuristicFeedbackLockEnabled`, `genaiProvider`, `learningInstanceVersion`, `isDefault`, `isTestModeEnabled`, `isImportRequest`, `isCloudExtraction`, `modelConnectionId`, `modelConnectionName`

**Field object:**
`id`, `domainObjectId`, `name`, `displayName`, `dataType`, `featureType`, `confidenceThreshold`, `isCustom`, `isRequired`, `isEnabled`, `defaultAliases`, `customAliases`, `fieldRules`, `providerFieldName`, `isNormalizationEnabled`, `normalizationFormat`, `useForExtraction`, `regexForExtraction`, `rules`, `searchQuery`, `isFieldHeuristicFeedbackEnabled`

**Table object:**
`id`, `name`, `description`, `tableHeaders`, `tablePrompt`

> **Note:** When modifying an exported LI, preserve the existing property order. When generating from scratch, use the canonical orders above. Matching production order is the safest approach, though the import may be order-insensitive.

#### Python Generation Example

```python
import zipfile
import json

def write_dw(li_json: dict, metadata_json: dict,
             cluster_files: dict[str, dict] | None = None,
             output_path: str = "output.dw"):
    cluster_files = cluster_files or {}
    with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        # 1. learningInstance.json (first)
        li_bytes = json.dumps(li_json, indent=2, ensure_ascii=False).encode('utf-8')
        zf.writestr('learningInstance.json', li_bytes)
        # 2. Cluster files in metadata order
        for uuid in metadata_json.get('clusterFiles', []):
            if uuid in cluster_files:
                cluster_bytes = json.dumps(
                    cluster_files[uuid], indent=2, ensure_ascii=False
                ).encode('utf-8')
                zf.writestr(f'clusterFiles/{uuid}.json', cluster_bytes)
        # 3. metadata.json (last)
        meta_bytes = json.dumps(metadata_json, indent=2, ensure_ascii=False).encode('utf-8')
        zf.writestr('metadata.json', meta_bytes)
```

---

## 2. learningInstance.json — Top-Level Schema

```json
{
  "id": "<li-uuid>",
  "name": "string",
  "description": "string",
  "domainId": "<uuid>",
  "domainLanguageId": "<uuid>",
  "domainLanguageProviderId": "<uuid>",
  "domainLanguageProviderParserId": "string",
  "classicLearningInstanceId": "string",
  "locale": "en-US",
  "ocrEngineId": "<uuid>",
  "providerId": "<uuid>",
  "modelId": "string",
  "modelApiVersion": "string",
  "modelConnectionId": "string",
  "modelConnectionName": "string",

  "useGenai": true,
  "genaiProvider": "Gemini",
  "isCloudExtraction": true,
  "isHeuristicFeedbackEnabled": true,
  "isHeuristicFeedbackLockEnabled": false,
  "isTestModeEnabled": true,
  "isDefault": true,
  "isImportRequest": false,
  "learningInstanceVersion": 1,

  "fields": [ /* array of Field objects */ ],
  "tables": [ /* array of Table objects */ ],
  "rules":  [ /* array of Document Rule objects */ ]
}
```

### Key properties

| Property | Type | Description |
|---|---|---|
| `name` | string | LI display name |
| `locale` | string | Extraction locale. Known values: `"en-US"`, `"en-CA"` |
| `useGenai` | boolean | Whether GenAI extraction is enabled |
| `genaiProvider` | string | `"Gemini"`, `"Open_AI"`, `"Anthropic"`, or `"NA"` (model connection) |
| `isCloudExtraction` | boolean | Cloud vs on-prem extraction. Cloud extraction runs on AAI infrastructure and works only with the AAI-hosted models: an instance with a model connection (`genaiProvider: "NA"`) must use `false` |
| `isHeuristicFeedbackEnabled` | boolean | Learning from validator corrections |
| `isHeuristicFeedbackLockEnabled` | boolean | Lock heuristic feedback |
| `isTestModeEnabled` | boolean | Test mode toggle |
| `learningInstanceVersion` | integer | Increments with each update/save |
| `fields` | array | Document-level (form) fields |
| `tables` | array | Table definitions with column headers |
| `rules` | array | Document-level validation rules (cross-field) |

### 2.1 Property Classification for Generation and Modification

#### Global Constants — Fixed Across All CRs

These UUIDs are identical across different Control Rooms (confirmed by cross-CR comparison). UUID casing may vary between CRs but the values are the same. Copy from any existing LI export of the same domain type:

| JSON Property | Scope | Description |
|---|---|---|
| `domainId` | Per document type | Different for each domain type (Invoice vs User-Defined) |
| `domainLanguageId` | Per language | Same UUID across both Invoice and User-Defined domains |
| `domainLanguageProviderId` | Per domain+language | Differs between Invoice and User-Defined |
| `providerId` | Per provider group | Tied to the domain's extraction provider. Invoice, Waybill, and BoL all share the same `providerId` (`b4dbacba-5c86-4e32-a522-f668d48cc74b`) — the original assumption that Invoice had its own value was wrong. User-Defined value not yet confirmed. Same across all LIs of the same domain type regardless of `genaiProvider` |
| `ocrEngineId` | Per OCR provider | Google Vision = `230e83f9-ecbb-4cc0-9470-1e7ed5154204`, ABBYY = `5a43bd9c-62ee-4726-b343-1c85c20cb9fd` |

#### LI-Specific — Generate Fresh UUIDs for New LIs

`id`, `learningInstanceVersion` (set to `1`), all field/table/column/rule/condition/action `id` values.

#### LI Configuration — User-Configurable Settings

| JSON Property | UI Field | Notes |
|---|---|---|
| `name` | LI name | User-specified |
| `description` | LI description | Can be empty |
| `locale` | Locale | `"en-US"`, `"en-CA"`, etc. |
| `useGenai` | Generative AI-driven data extraction ✓ | Boolean toggle |
| `genaiProvider` | GenAI model selector | `"Gemini"`, `"Open_AI"`, `"Anthropic"` for defaults; `"NA"` for model connection |
| `isHeuristicFeedbackEnabled` | Improve accuracy using validation ✓ | Boolean toggle |
| `isHeuristicFeedbackLockEnabled` | Lock feedback | Boolean toggle |
| `isTestModeEnabled` | Test mode | Boolean toggle |
| `isCloudExtraction` | (not visible in UI) | Cloud vs on-prem |
| `isDefault` | (not visible in UI) | Always `true` in observed exports |
| `isImportRequest` | (not visible in UI) | Always `false` in observed exports |

#### Model Connection Properties

Populated only when using a custom model connection (`genaiProvider: "NA"`). Model connections are manually configured per CR — preserve existing values, do not fabricate:

| JSON Property | Default provider | Model connection |
|---|---|---|
| `genaiProvider` | `"Gemini"`, `"Open_AI"`, or `"Anthropic"` | `"NA"` |
| `modelConnectionId` | `""` | CR-specific UUID |
| `modelConnectionName` | `""` | Display name (e.g., `"SE GPT54"`) |
| `modelConnectionVendorName` | `""` (or absent) | Vendor label |
| `modelConnectionModelName` | `""` (or absent) | Model identifier |

> `modelConnectionVendorName` and `modelConnectionModelName` are not present in all CR exports. `modelId` and `modelApiVersion` remain empty in all observed exports.

#### Always Empty — Include as Empty Strings

`classicLearningInstanceId`, `domainLanguageProviderParserId`, `modelId`, `modelApiVersion`.

#### Known Domain IDs

| Document Type | `domainId` | Built-in fields | Built-in columns | Notes |
|---|---|---|---|---|
| Invoices | `33ded827-3dc4-4201-b478-7c15b94af522` | 38 | 12 | 6 fields + 4 columns enabled by default |
| Bills of Lading | `f19df05b-2157-4cd1-85ec-b505d6e17dc3` | 11 | 3 | All enabled by default |
| Waybills | `e2bf8486-cf32-482b-84b8-d2cfa4c4dd8b` | 11 | 3 | All enabled by default. Same field names as BoL but different `domainObjectId` values and `defaultAliases` |
| User-Defined | `60edf320-891f-4ee3-8c40-babe6369a15a` | 0 | 0 | Blank canvas — all fields are custom. Used by EOB and other non-standard types |

> **Note:** These are global constants confirmed across multiple CRs. UUID casing may vary. Waybill and BoL share the same 11 field names and 3 column names (`description`, `quantity`, `weight`) but each domain has its own `domainObjectId` values — use the correct domain's catalog when generating.

#### Field `id` vs `domainObjectId`

| Property | Built-in (`isCustom: false`) | Custom (`isCustom: true`) |
|---|---|---|
| `id` | LI-specific — fresh UUID per LI | LI-specific — fresh UUID per LI |
| `domainObjectId` | Domain library constant — fixed UUID from catalog | Empty string `""` |

Custom fields also have: `providerFieldName: ""`, `defaultAliases: []`.

**Generation implications:** When modifying, preserve existing `id`/`domainObjectId`. When creating with built-in fields, copy `domainObjectId`/`providerFieldName` from the domain catalog (`domain-catalog.json`). When creating custom fields, use fresh `id`, empty `domainObjectId`/`providerFieldName`.

#### UI-to-JSON Mapping Reference

```
┌─────────────────────────────────────────────────────────┐
│  Document Type: [Invoices / User-Defined]               │
│       → domainId, domainLanguageProviderId, providerId  │
│                                                         │
│  Language:      [English]           → domainLanguageId   │
│  Locale:        [English (US)]      → locale            │
│  OCR Provider:  [ABBYY / Google]    → ocrEngineId       │
│                                                         │
│  ☑ Improve accuracy using validation                    │
│       → isHeuristicFeedbackEnabled                      │
│  ☐ Lock feedback                                        │
│       → isHeuristicFeedbackLockEnabled                  │
│                                                         │
│  ☑ Generative AI-driven data extraction                 │
│       → useGenai                                        │
│    [OpenAI GPT ▾]   → genaiProvider ("Open_AI")         │
│    [Gemini ▾]       → genaiProvider ("Gemini")          │
│    [Anthropic ▾]    → genaiProvider ("Anthropic")       │
│    [Model Connection ▾] → genaiProvider ("NA")          │
│         + modelConnectionId, modelConnectionName,       │
│           modelConnectionVendorName,                    │
│           modelConnectionModelName                      │
└─────────────────────────────────────────────────────────┘
```

---

## 3. Field Object Schema

Each entry in the `fields` array defines a document-level (form) field for extraction. All 21 properties must always be present (see Section 11).

```json
{
  "id": "<field-uuid>",
  "domainObjectId": "<uuid>",
  "name": "vendor_name",
  "displayName": "Vendor Name",
  "dataType": "TEXT",
  "featureType": "KEY_VALUE",
  "confidenceThreshold": 0.0,
  "isCustom": false,
  "isRequired": true,
  "isEnabled": true,
  "defaultAliases": ["vendor name", "vendor"],
  "customAliases": [],
  "fieldRules": [],
  "providerFieldName": "vendor_name",
  "isNormalizationEnabled": false,
  "normalizationFormat": "",
  "useForExtraction": false,
  "regexForExtraction": "",
  "rules": [],
  "searchQuery": {
    "useSearchQuery": true,
    "searchQueryValue": "What is the Vendor Name?"
  },
  "isFieldHeuristicFeedbackEnabled": true
}
```

### 3.1 Field Properties

| Property | Type | Description |
|---|---|---|
| `name` | string | Internal field name. Built-in fields: `snake_case` (e.g., `vendor_name`). Custom fields: any format — spaces, mixed case, apostrophes, slashes, parens all valid (e.g., `"Plan's share"`, `"CPT/HCPCS"`, `"Medicare Adjustment: Code -1"`) |
| `displayName` | string | Human-readable label shown in UI. **Must be unique** across all fields in the LI |
| `dataType` | enum | `TEXT`, `NUMBER`, `DATE`, `ADDRESS` |
| `featureType` | enum | `KEY_VALUE` for form fields, `TABLE_HEADER` for table columns |
| `confidenceThreshold` | number (0–100) | Minimum confidence score; `0` = accept all |
| `isCustom` | boolean | `false` = built-in domain library field; `true` = user-created |
| `isRequired` | boolean | Whether the field is required for extraction |
| `isEnabled` | boolean | Whether active for extraction. `false` = defined but skipped. Disabled fields **cannot** be referenced in rules |
| `defaultAliases` | string[] | Built-in OCR label aliases inherited from the domain library (empty for custom fields). **Effectively immutable from the LI side** — see note below |
| `customAliases` | string[] | User-added label aliases. **Mutable** — additions and removals via programmatic .dw edits or the UI both persist through import |
| `providerFieldName` | string | Provider's internal field name (empty for custom fields). May differ from `name` — see domain catalog |
| `isNormalizationEnabled` | boolean | Whether output normalization is active |
| `normalizationFormat` | string | Format string for normalization (e.g., date formats) |
| `useForExtraction` | boolean | Whether to use regex pattern for extraction |
| `regexForExtraction` | string | Regex pattern (when `useForExtraction` is true) |
| `rules` | array | Field-level validation rules (see Section 6) |
| `fieldRules` | array | Always `[]` — rules use the `rules` array instead |
| `searchQuery` | object | GenAI search query configuration (see Section 5) |
| `isFieldHeuristicFeedbackEnabled` | boolean | Per-field heuristic feedback toggle |

> **Built-in field mutability:** While `name` is fixed by the domain library, `displayName` and `dataType` can differ across LI configurations. For example, `receiver_address` can be `displayName: "Billing Name"` / `dataType: TEXT` or `displayName: "Receiver Address"` / `dataType: ADDRESS`.

> **`defaultAliases` are effectively immutable, but the field itself can be deleted.** The UI does not expose a remove control for built-in default aliases. Programmatic deletions from `defaultAliases` in a `.dw` file are also silently reverted on import — AA restores the domain-library-defined defaults on the next export. Empirically confirmed in a real project (two attempts to remove `'total'`, `'total:'`, etc. from `total_amount.defaultAliases` were both undone by the next re-export cycle). `customAliases` modifications, by contrast, do persist through import.
>
> **However, deleting the entire built-in field entry from `li.fields` does work.** AA's import accepts the deletion and does NOT re-inject the field from the domain library. Empirically confirmed in v18 of the same project. This gives you a clean workaround when a built-in field's defaultAliases are causing recurring problems:
> 1. Delete the built-in field entry from the LI definition.
> 2. Create a custom replacement field with a different `name` (e.g., `total_amt` instead of `total_amount`) and `displayName` (e.g., `Total Amt` instead of `Invoice Amount`) — `displayName` must be unique LI-wide so a distinct name is required.
> 3. Set `customAliases` to exactly the alias set you want (custom fields have empty `defaultAliases`, so all alias content is under your control).
> 4. Copy the search-query prompt verbatim if you want the same extraction behavior.
> 5. Update any rules, ASQs, or downstream consumers that referenced the original field name.
>
> This is the recommended workaround when a built-in field's `defaultAliases` are matching unwanted labels on a document (e.g., bare `'total'` matching `TOTAL INSURANCE`). Smaller-impact options if you can avoid full replacement: (a) add an aliasless auxiliary custom field for the GenAI-only logic and combine in post-processing (§5.1 below), (b) use Validator-UI heuristic feedback per document to override the wrong value, or (c) ASQ on the cluster that needs different behavior (note: ASQ only fires when no alias match occurs, so this only helps if the matching `defaultAlias` is incidental).

#### Alias uniqueness rules

The validator applies different case-sensitivity rules at different scopes. Get this wrong and import fails with `duplicate alias` errors:

| Scope | Casing | Example |
|---|---|---|
| **Within a single field** (between `defaultAliases` and `customAliases`, or within either list) | **Case-sensitive** | Allowed: `defaultAliases: ["Ship Date", "ship date"]` on `ship_date`. Rejected: adding `customAliases: ["ship date"]` when `defaultAliases` already contains the lowercase `"ship date"` |
| **Across different fields/columns** | **Case-insensitive** | Rejected: adding `"SHIP DATE"` or `"ship datE"` to a second field if `"ship date"` already lives anywhere in the LI |

When generating an LI programmatically, dedupe within a field with case-sensitive comparison (preserve case-only variants — they're allowed and AA's own domain library uses them). Dedupe across fields with case-insensitive comparison.

> **Disabled fields participate in cross-field uniqueness checks.** Setting `isEnabled: false` on a field does NOT exempt its aliases from the cross-field uniqueness rule. The import validator considers aliases on every field declaration in the LI, including disabled ones. **Empirically confirmed** in a real project: an attempt to disable built-in `total_amount` and replace it with a custom `total_amt` (carrying overlapping aliases) failed at import on cross-field collisions, even though `total_amount` was disabled. Combined with `defaultAliases` being effectively immutable, this means you cannot fully decommission a built-in field's alias surface by disabling alone. To fully replace a built-in field's aliases, **delete the field entry entirely** from `li.fields` (see the box above on `defaultAliases` immutability) — AA preserves the deletion on import. Then add a custom replacement with whatever alias set you want. The disable-only approach is dead-end for alias conflicts.

### 3.2 Data Types

| dataType | Description | Special conditions | Design guidance |
|---|---|---|---|
| `TEXT` | Free text | `IN_LIST`, `NOT_IN_LIST` | Safe default — avoids failures when model returns non-numeric text |
| `NUMBER` | Numeric value | `FORMULA`, `IS_NOT_FORMULA` | Use when formula validation rules will be applied. Enables "Format Number" normalization |
| `DATE` | Date value | — | Enables "Format Date" normalization with selectable output format |
| `ADDRESS` | Address text | `IN_LIST`, `NOT_IN_LIST` | — |

### 3.3 Normalization (Auto-Formatting)

Normalization is a post-extraction formatting step that transforms the raw extracted value into a standardized output format. It is controlled by two field/column properties:

| Property | Type | Description |
|---|---|---|
| `isNormalizationEnabled` | boolean | Enables auto-formatting. In the UI, this appears as the "Format Date" or "Format Number" checkbox depending on the field's `dataType` |
| `normalizationFormat` | string | The target output format. Only applicable to `DATE` fields — `NUMBER` fields have no additional format options |

#### DATE Normalization

When `dataType` is `DATE` and `isNormalizationEnabled` is `true`, the extracted date value is automatically reformatted to the pattern specified in `normalizationFormat`. The UI presents a dropdown with the following format options:

| `normalizationFormat` value | Example output |
|---|---|
| `DD.MM.YYYY` | 19.04.2024 |
| `DD/MM/YYYY` | 19/04/2024 |
| `DD-MM-YYYY` | 19-04-2024 |
| `MM.DD.YYYY` | 04.19.2024 |
| `MM/DD/YYYY` | 04/19/2024 |
| `MM-DD-YYYY` | 04-19-2024 |
| `YYYY.MM.DD` | 2024.04.19 |
| `YYYY/MM/DD` | 2024/04/19 |
| `YYYY-MM-DD` | 2024-04-19 |

When enabled, the platform parses the model's raw date output and reformats it to the selected pattern. This means the search query prompt does not need to include format instructions for the final output — the model just needs to return a recognizable date, and normalization handles the formatting.

```json
{
  "dataType": "DATE",
  "isNormalizationEnabled": true,
  "normalizationFormat": "MM/DD/YYYY"
}
```

#### NUMBER Normalization

When `dataType` is `NUMBER` and `isNormalizationEnabled` is `true`, the extracted value is automatically cleaned. There are no additional format options — the normalization strips currency symbols and codes (e.g., `$`, `S$`, `USD`, `SGD`, `AUD`) and standardizes thousands/decimal separators to the standard format (commas for thousands, period for decimal).

Examples of NUMBER normalization behavior:

| Raw extracted value | Normalized output |
|---|---|
| `S $ 3.600.00` | `3,600.00` |
| `USD 107,231.58` | `107,231.58` |
| `$21,522.88` | `21,522.88` |
| `SGD 5,297.40` | `5,297.40` |

```json
{
  "dataType": "NUMBER",
  "isNormalizationEnabled": true,
  "normalizationFormat": ""
}
```

> **Note:** `normalizationFormat` should be `""` (empty string) for NUMBER fields. The format options only apply to DATE.

#### Normalization and Search Query Interaction

Normalization operates as a post-processing step after the GenAI model returns its raw extraction. This has implications for prompt design:

- **With normalization enabled:** The search query can focus on *what* to extract and *where* to find it, without needing format instructions (e.g., "strip currency symbols", "return in MM/DD/YYYY"). The platform handles formatting.
- **Without normalization:** The search query must include explicit format instructions in the prompt, since the raw model output becomes the final extraction value.
- **Partial overlap is safe:** If the prompt also includes format instructions, normalization applies on top. There is no conflict, but the prompt instructions become redundant.

#### Normalization Applicability

Normalization applies to both form fields (`featureType: "KEY_VALUE"`) and table columns (`featureType: "TABLE_HEADER"`). Common candidates by document type:

**Invoices:**

| Field/Column | Recommended `dataType` | Normalization |
|---|---|---|
| `invoice_date` | `DATE` | `isNormalizationEnabled: true`, `normalizationFormat: "MM/DD/YYYY"` |
| `total_amount` | `NUMBER` | `isNormalizationEnabled: true`, `normalizationFormat: ""` |
| `subtotal` / gross amount | `NUMBER` | `isNormalizationEnabled: true`, `normalizationFormat: ""` |
| `tax_amount` | `NUMBER` | `isNormalizationEnabled: true`, `normalizationFormat: ""` |
| `unit_price` (column) | `NUMBER` | `isNormalizationEnabled: true`, `normalizationFormat: ""` |
| `total_price` (column) | `NUMBER` | `isNormalizationEnabled: true`, `normalizationFormat: ""` |
| `quantity` (column) | `NUMBER` | `isNormalizationEnabled: true`, `normalizationFormat: ""` |
| `tax_column` (column) | `NUMBER` | `isNormalizationEnabled: true`, `normalizationFormat: ""` |
| `vendor_name` | `TEXT` | Not applicable — no normalization for TEXT |
| `invoice_number` | `TEXT` | Not applicable — normalization would alter the raw value |

**EOBs / Claims (User-Defined domain):**

| Field/Column | Recommended `dataType` | Normalization |
|---|---|---|
| Service Date / Date of Service | `DATE` | `isNormalizationEnabled: true`, `normalizationFormat: "MM/DD/YYYY"` |
| Statement Date | `DATE` | `isNormalizationEnabled: true`, `normalizationFormat: "MM/DD/YYYY"` |
| Total Billed / Amount Billed | `NUMBER` | `isNormalizationEnabled: true`, `normalizationFormat: ""` |
| Amount Allowed (column) | `NUMBER` | `isNormalizationEnabled: true`, `normalizationFormat: ""` |
| Paid Amount (column) | `NUMBER` | `isNormalizationEnabled: true`, `normalizationFormat: ""` |
| Discount Amount (column) | `NUMBER` | `isNormalizationEnabled: true`, `normalizationFormat: ""` |
| Patient Name / Subscriber ID | `TEXT` | Not applicable |
| Claim Number | `TEXT` | Not applicable — normalization would alter the raw value |

**Waybills / Bills of Lading:**

| Field/Column | Recommended `dataType` | Normalization |
|---|---|---|
| Ship Date / Date of Shipment | `DATE` | `isNormalizationEnabled: true`, `normalizationFormat: "MM/DD/YYYY"` |
| Total Charges / Freight Charges | `NUMBER` | `isNormalizationEnabled: true`, `normalizationFormat: ""` |
| Weight (column) | `NUMBER` | `isNormalizationEnabled: true`, `normalizationFormat: ""` |
| Quantity (column) | `NUMBER` | `isNormalizationEnabled: true`, `normalizationFormat: ""` |
| Shipper Name / Consignee | `TEXT` | Not applicable |
| Tracking / PRO Number | `TEXT` | Not applicable — normalization would alter the raw value |

**General principle:** DATE and NUMBER fields/columns are normalization candidates. TEXT fields should generally not be normalized — normalization can strip characters or reformat values in ways that alter the raw extracted content. Identifier fields (invoice numbers, claim numbers, tracking numbers) should always remain TEXT even when they contain digits.

---

## 4. Table Object Schema

An LI can define **one or more tables**. LIs with multiple tables typically use different tables for different data structures (e.g., service line items vs. adjustment codes).

> **Note:** An empty placeholder table (`name: "table"`, zero columns, empty prompt) may be present as a system-generated first entry. However, `name: "table"` does not always indicate a placeholder — it can also be the sole active table.

```json
{
  "id": "<table-uuid>",
  "name": "table",
  "description": "",
  "tablePrompt": "Your goal is to accurately extract invoice lines...[@GenAIVision]",
  "tableHeaders": [ /* array of Column objects */ ]
}
```

### 4.1 Table Properties

| Property | Type | Description |
|---|---|---|
| `name` | string | Internal table name (must be unique across tables) |
| `description` | string | Optional description (can be `""`) |
| `tablePrompt` | string | GenAI prompt for table extraction; can include prompt tags. Can be `""` — extraction relies on column search queries |
| `tableHeaders` | array | Column definitions — same 21-property schema as Field objects but with `featureType: "TABLE_HEADER"` |

---

## 5. GenAI Search Queries

### 5.0 Extraction modes — OCR vs vision

A given field/column/table is extracted in one of three modes, and the choice determines whether OCR quality matters for that item:

| Mode | Configuration | Input the model sees |
|---|---|---|
| Pure key/value | No GenAI prompt (legacy / non-GenAI extraction) | OCR text only |
| Text-based GenAI | GenAI prompt without `@GenAIVision` | OCR text only |
| Vision-based GenAI | GenAI prompt with `@GenAIVision` (or `@GenAIVisionPlus` on tables) | The page image directly — **OCR is bypassed** for this item |

**Implication for diagnosis:** when a field, column, or table is configured with a vision tag, OCR quality is irrelevant for that item — the model reads the page image. Empty or wrong extractions on vision-tagged items are *not* an OCR problem. The fix is in the prompt, the table layout instructions, or per-cluster ASQ — not in OCR settings, the OCR engine choice, or scan quality.

Conversely, blank values on a non-vision-tagged item are a signal to either (a) check the OCR text in the Validator UI, (b) add the vision tag, or (c) switch OCR engines.

**Handwriting.** OCR engines differ materially on handwritten content:

| OCR engine | `ocrEngineId` | Handwriting capability |
|---|---|---|
| Google Vision | `230e83f9-ecbb-4cc0-9470-1e7ed5154204` | Reasonably capable — usually fine for fields with handwritten values |
| ABBYY | `5a43bd9c-62ee-4726-b343-1c85c20cb9fd` | Not capable of reliably extracting handwriting |

If sample documents contain handwritten content for an extracted field/column/table, and the LI is configured with ABBYY OCR, the agent should ask the user whether to (a) switch the LI to Google Vision OCR (`ocrEngineId` change at the top level), or (b) add `@GenAIVision` to the affected fields/columns/table so the model reads the page image directly and bypasses OCR. Either resolves the handwriting limitation. If the affected items are already vision-tagged, OCR engine choice is moot for them — only OCR-mode items (pure key/value, or text-based GenAI without the tag) are constrained by the OCR engine's handwriting capability.

### 5.1 Default Search Query (per field/column)

Every field and table column has a `searchQuery` object:

```json
{
  "useSearchQuery": true,
  "searchQueryValue": "What is the Vendor Name?"
}
```

> **1000-character limit on every prompt — checked at import.** AA's import validator rejects the LI if **any** prompt exceeds 1000 characters: `searchQueryValue` on form fields, `searchQueryValue` on table columns, `tablePrompt` on the table object, `adaptiveSearchQuery` on cluster ASQ overrides, and `adaptiveTablePrompt` on table ASQ overrides. The limit applies regardless of how the prompt got there — from-scratch generation, in-place edits to an exported LI, programmatic ASQ insertion, or anything else. Always validate every prompt length before importing. Trim by removing redundant phrasing and shortening example lists — the model usually needs 3–5 representative examples, not exhaustive enumerations.

> **Alias matches bypass the GenAI prompt entirely — they trigger OCR-based key/value extraction instead.** At extraction time, AA checks whether any of a field's `defaultAliases` or `customAliases` matches a label on the document. **If a match is found, AA performs a simple OCR-based key/value extraction using that label, and the GenAI prompt (or ASQ `adaptiveSearchQuery`) is NEVER invoked.** Only when no alias matches does AA fall back to the GenAI prompt. Aliases and GenAI prompts are alternative extraction paths, not competing instructions on the same path.
>
> **Implications for prompt and ASQ design:**
> - A prompt or ASQ saying "do NOT return X" or "always return Y" is only consulted when no alias matches. If an alias matches a label on the doc, OCR returns whatever's next to that label, regardless of what the prompt says.
> - Strengthening prompt language on a field where aliases reliably match the doc is wasted effort — the prompt isn't running.
> - To force GenAI extraction on a doc that would otherwise trigger an alias match, the alias must be removed.
>
> **Two common patterns for fixing alias-vs-prompt conflicts:**
>
> 1. **Prune the matching alias** so GenAI falls through and the prompt runs. Example: an invoice shows both `LEASE # 4049049` (the landlord's lease number) and `STORE #09177L01` (the customer's store ID). The `lease #` and `tenant #` aliases on a `Lease ID / Store ID` field were OCR-matching `LEASE # 4049049` and returning `4049049`, so an ASQ saying "always return `09177L01`" never ran. Removing those aliases let the ASQ take effect. Similarly on an `Expense Type` field, removing `billing type` from `customAliases` (which matched a raw billing code) allowed the normalization ASQ to run.
>
> 2. **Use a separate auxiliary field with no aliases** for the GenAI-only logic, when the primary field's aliases are needed for the common case. Example: `total_amount` has aliases that match `Total Amount Due` / `Grand Total` / `Balance Due` on every doc — so OCR always extracts, no prompt ever runs, and credit indicators like parentheses around the value get stripped at the OCR layer. Pruning the aliases entirely would break the common case. Solution: add a separate `Is Credit` boolean field with empty aliases and a `@GenAIVision` prompt asking "is this invoice a credit?" — the field forces GenAI extraction. Post-processing then negates `total_amount` when `Is Credit == "Yes"`.
>
> Earlier versions of this doc described aliases as being "injected into the GenAI prompt as viable label options" — that was an incorrect interpretation of the symptom. The actual mechanism is the alternative-path one described above.

**Prompt authoring patterns (from production):**

- Direct question: `"What is the Invoice Number?"`
- Format instruction: `"What is the Invoice Date? Return only the date in MM/DD/YYYY format."`
- Negative instruction: `"What is the Tax Rate? If not present, do not return anything."`
- Output format: `"What is the Total Amount? Return only the amount, do not include currency abbreviations or symbols and ensure no spaces. ex: 123.45 not USD $123.45"`
- Fallback: `"What is the PO Number? If none is present, return \"N/A\""`
- Ambiguity handling: `"What is the Ship To Address? If nothing like Ship To is present, look for Sold To."`
- Domain knowledge: Complex prompts with enumerated valid values, conditional logic, structured output requests (JSON arrays)
- Multi-alias: `"What is the Document Number? May also be referred to as invoice number, remittance number, or Bill Number"`

### 5.2 Table Prompt

The `tablePrompt` provides extraction instructions for the entire table, with optional prompt tags at the end:

**Invoice example:**
```
Your goal is to accurately extract invoice lines from the itemized table.  Ensure you do not create duplicates or "phantom" lines. Do not extract "Total" lines from within the table.[@GenAIVision]
```

**EOB/Claims example:**
```
Extract all service line items from the claim detail table. Each row represents one procedure or service. Do not extract summary or totals rows.[@GenAIVision]
```

**Waybill example:**
```
Extract all shipment items from the commodity or freight detail table. Each row represents one item or commodity being shipped.[@GenAIVision]
```

---

## 6. Validation Rules

Validation rules run **after extraction** to clean, validate, and transform extracted values.

### 6.1 Field Rules (`field.rules[]`)

Field-level rules are associated with a specific field and execute **before** document-level rules. Rules are stored in the `rules` array on the field/column object. (A `fieldRules` key also exists on field objects but is deprecated and always empty — use `rules`.)

```json
{
  "name": "Field Rule 1",
  "expression": "COND-6698",
  "conditions": [
    {
      "id": "<uuid>",
      "name": "COND-6698",
      "operator": "AND",
      "value": {
        "domainFieldName": "total_amount",
        "ruleType": "REGEX",
        "ruleValue": ["\\$\\d+.*"]
      }
    }
  ],
  "actions": [
    {
      "id": "<uuid>",
      "value": {
        "domainFieldNames": ["total_amount"],
        "actionType": "REGEX_EXTRACT",
        "value": "(?<=\\$).*"
      }
    }
  ]
}
```

### 6.2 Rule Structure

Every rule follows: `IF [conditions] THEN [actions]`

**Condition Object:**

| Property | Description |
|---|---|
| `name` | Condition identifier (e.g., `"COND-6698"`) — auto-generated pattern `COND-XXXX` |
| `operator` | `"AND"` or `"OR"` for chaining |
| `value.domainFieldName` | Field `name` the condition evaluates |
| `value.ruleType` | Condition type |
| `value.ruleValue` | Array of values |

**Available Condition Types (`ruleType`):**

| ruleType | JSON value | Notes |
|---|---|---|
| Equal to | `IS_EQUAL_TO` | |
| Not equal to | `IS_NOT_EQUAL_TO` | |
| Contains | `CONTAINS` | |
| Doesn't contain | `NOT_CONTAINS` | |
| Starts with | `STARTS_WITH` | |
| Doesn't start with | `NOT_STARTS_WITH` | |
| Ends with | `ENDS_WITH` | |
| Doesn't end with | `NOT_ENDS_WITH` | |
| Is empty | `IS_EMPTY` | `ruleValue: ["true"]` |
| Is not empty | `IS_NOT_EMPTY` | `ruleValue: ["true"]` |
| Does match regex | `REGEX` | |
| Doesn't match regex | `NOT_REGEX` | |
| Does match formula | `FORMULA` | NUMBER only. True when formula **matches** |
| Doesn't match formula | `IS_NOT_FORMULA` | NUMBER only. True when formula **doesn't match** |
| Is in list | `IN_LIST` | TEXT/ADDRESS only |
| Is not in list | `NOT_IN_LIST` | TEXT/ADDRESS only |

**Action Object:**

| Property | Description |
|---|---|
| `value.domainFieldNames` | Array of field names the action applies to |
| `value.actionType` | Action type |
| `value.value` | Action-specific value (meaning depends on `actionType`) |

**Available Action Types (`actionType`):**

| JSON value | Description | Action value |
|---|---|---|
| `SET_VALUE` | Sets field to a specific value | `value`: the value to set |
| `CLEAR_VALUE` | Clears the field | `value`: `"true"` |
| `SHOW_ERROR` | Displays error in Validator | `value`: error message |
| `SHOW_WARNING` | Displays warning in Validator | `value`: warning message |
| `REPLACE` | Find-and-replace | Uses `replaceActionValue: { "pattern": "...", "replacement": "..." }` instead of `value` |
| `REGEX_EXTRACT` | Extracts first regex match | `value`: regex pattern. No match → empty string |

### 6.3 Multi-Condition Rules and Expressions

- `expression` defines the logic: `"COND-3835 AND COND-6608"` or `"COND-8436 OR COND-1924"`. This is the authoritative control for how conditions are combined.
- Each condition's `operator` field indicates how it chains to the next condition. The operator on the last condition in the list defaults to `"AND"` and is irrelevant since there is no subsequent condition.
- `ruleValue` holds one value per condition. To match multiple values (e.g., both "null" and "none"), create separate conditions — one per value — joined with OR in the expression.
- Multiple actions per rule execute sequentially.
- Rule `name` can be any descriptive string: `"HC"`, `"ServiceDateEmpty"`, `"Field Rule 1"`, etc.

### 6.4 Document Rules (`learningInstance.rules[]`)

Document-level rules execute **after** field rules and can reference **multiple fields** for cross-field validation.

**Formula Functions (for NUMBER fields):**

| Function/Operator | Example |
|---|---|
| `SUM` | `total_amount == SUM(subtotal, tax_amount, shipping)` |
| `SUB` | `subtotal == SUB(total_amount, tax_amount)` |
| `MUL` | `total_price == MUL(quantity, unit_price)` |
| `+` (direct) | `Amount_Billed==Discount_Amount+Amount_Allowed` |
| `COLSUM` (2-arg) | `PaidAmount==COLSUM("Table Details","Paid Amount")` |
| `COLSUM` (1-arg) | `Total_amount_billed==COLSUM("Amount_billed")` |

**`COLSUM`:** Sums a table column. Two-argument form specifies table + column; single-argument form (column only, underscored) works when one active table exists.

**Formula field name convention:** Spaces in field names → underscores in formulas: `"Total amount billed"` → `Total_amount_billed`.

#### Document Rule Examples

**COLSUM cross-validation:**
```json
{
  "name": "Provider Amount Table Row Rule",
  "expression": "COND-3325",
  "conditions": [
    { "name": "COND-3325", "operator": "AND",
      "value": { "domainFieldName": "PaidAmount", "ruleType": "IS_NOT_FORMULA",
        "ruleValue": ["PaidAmount==COLSUM(\"Table Details\",\"Paid Amount\")"] } }
  ],
  "actions": [
    { "value": { "domainFieldNames": ["Paid Amount", "PaidAmount"],
        "actionType": "SHOW_WARNING", "value": "Provider Paid Amount form field mismatch with table values" } }
  ]
}
```

**Multi-condition AND:**
```json
{
  "name": "ServiceDateEmpty",
  "expression": "COND-3835 AND COND-6608 AND COND-8564",
  "conditions": [
    { "name": "COND-3835", "operator": "AND",
      "value": { "domainFieldName": "Service Date", "ruleType": "IS_EMPTY", "ruleValue": ["true"] } },
    { "name": "COND-6608", "operator": "AND",
      "value": { "domainFieldName": "Date of Service From", "ruleType": "IS_EMPTY", "ruleValue": ["true"] } },
    { "name": "COND-8564", "operator": "AND",
      "value": { "domainFieldName": "Date of Service To", "ruleType": "IS_EMPTY", "ruleValue": ["true"] } }
  ],
  "actions": [
    { "value": { "domainFieldNames": ["Service Date", "Date of Service From", "Date of Service To"],
        "actionType": "SHOW_WARNING", "value": "Check Date" } }
  ]
}
```

**Table column arithmetic with mixed AND/OR:**
```json
{
  "name": "Document Rule 1",
  "expression": "COND-9316 AND COND-8532 OR COND-7476 OR COND-5771",
  "conditions": [
    { "name": "COND-9316", "operator": "AND",
      "value": { "domainFieldName": "Amount Billed", "ruleType": "IS_NOT_FORMULA",
        "ruleValue": ["Amount_Billed==Discount_Amount+Amount_Allowed"] } },
    { "name": "COND-8532", "operator": "OR",
      "value": { "domainFieldName": "Discount Amount", "ruleType": "IS_NOT_EMPTY", "ruleValue": ["true"] } },
    { "name": "COND-7476", "operator": "OR",
      "value": { "domainFieldName": "Discount Amount", "ruleType": "CONTAINS", "ruleValue": ["NA"] } },
    { "name": "COND-5771", "operator": "AND",
      "value": { "domainFieldName": "Amount Allowed", "ruleType": "CONTAINS", "ruleValue": ["NA"] } }
  ],
  "actions": [
    { "value": { "domainFieldNames": ["Amount Billed"], "actionType": "SHOW_WARNING",
        "value": "Value calculation doesnt match" } }
  ]
}
```

### 6.5 Common Rule Patterns

- **Dollar sign stripping:** IF matches `\$\d+.*` → REGEX_EXTRACT `(?<=\$).*`
- **Alpha-only clearing:** IF matches `^[a-zA-Z]+$` → CLEAR_VALUE (clears text labels in numeric fields)
- **Default on empty:** IF IS_EMPTY → SET_VALUE `"Not Available"` or `"0.00"`
- **Verification warning:** IF IS_NOT_EMPTY → SHOW_WARNING (forces manual review)
- **REPLACE cleanup:** REPLACE `replaceActionValue: { "pattern": "HC:", "replacement": "" }`
- **Null/none clearing:** IF IS_EQUAL_TO "null" OR IS_EQUAL_TO "none" → CLEAR_VALUE. Use on NUMBER or DATE fields where the model may return the string "null" when no value is found — normalization will reject "null" as an invalid number/date, causing a validation hard stop. Clearing the value avoids this. See example below.

**Null/none clearing example (field rule on a NUMBER column):**
```json
{
  "id": "<uuid>",
  "name": "Field Rule 1",
  "expression": "COND-1001 OR COND-1002",
  "conditions": [
    {
      "id": "<uuid>",
      "name": "COND-1001",
      "operator": "OR",
      "value": {
        "domainFieldName": "tax_column",
        "ruleType": "IS_EQUAL_TO",
        "ruleValue": ["null"]
      }
    },
    {
      "id": "<uuid>",
      "name": "COND-1002",
      "operator": "AND",
      "value": {
        "domainFieldName": "tax_column",
        "ruleType": "IS_EQUAL_TO",
        "ruleValue": ["none"]
      }
    }
  ],
  "actions": [
    {
      "id": "<uuid>",
      "value": {
        "domainFieldNames": ["tax_column"],
        "actionType": "CLEAR_VALUE",
        "value": "true"
      }
    }
  ]
}

---

## 7. Prompt Tags

Tags are appended to GenAI prompts in bracket syntax: `[@TagName]`.

### 7.1 Current Tags

| Tag | Where Used | Description |
|---|---|---|
| `@GenAIVision` | Form field, Table prompt, Table column | Vision-powered extraction — model reads the page image directly and **bypasses OCR** for the tagged item. When this tag is present, OCR quality is irrelevant for that field/column/table; empty or wrong extractions are a prompt or ASQ problem, not an OCR problem. **Not supported** for form fields in **unstructured** doc type |
| `@GenAIVisionPlus` | Table prompt | Advanced vision for multi-page/nested/structureless tables. May impact processing time |
| `@LinkingField` | Table column | Marks column as linking field to connect separate tables |
| `@TableIdentifier *Title*` | Table prompt | Differentiates tables by document title (in asterisks) |

**Deprecated tags** (may appear in older exports — do not use in new LIs): `@AdvancedExtraction`, `@Agent`, `@ImageEnhance`, `@LinkedField`

### 7.2 Tag Syntax

- **Not case sensitive:** `@GenAIVision` = `@genaivision`
- **Always use bracket syntax:** `[@GenAIVision]`
- **Multiple tags:** Comma-separated, **no spaces**: `[@LinkingField,@GenAIVision]`
- **Tags-only prompt:** `[@GenAIVisionPlus]` (valid as entire table prompt)
- **Table identifier:** `[@GenAIVision,@TableIdentifier *Herbicides*]`
- **Field example:** `"What is the Invoice Number?[@GenAIVision]"`
- **Column example:** `"What is the Description?[@LinkingField,@GenAIVision]"`
- **Table prompt example:** `"Extract all line items accurately.[@GenAIVision,@GenAIVisionPlus]"`


---

## 8. Cluster Files — Fingerprints and Adaptive Search Queries (ASQ)

Each cluster file represents a trained document layout. Clusters are created for **every distinct layout** during training, not just for documents with ASQ or feedback.

### 8.1 `fingerprint` — Always Present

OCR layout anchors used for document classification/matching.

```json
{
  "fingerprint": {
    "fileName": "original_training_document.pdf",
    "fingerprintProperties": [
      {
        "blockType": "",
        "blockGeometry": { "x1": 0.1345, "y1": 0.2743, "x2": 0.0, "y2": 0.0 },
        "text": "attnvertical",
        "keyText": "",
        "valueText": "",
        "confidence": 0.0,
        "ocrConfidence": 0.0
      }
    ],
    "keyValueTotalCount": 16,
    "learningInstanceId": "<li-uuid>",
    "learningInstanceVersion": 0,
    "serviceFields": [
      {
        "keyText": "NA",
        "blockGeometry": { "x1": -1.0, "y1": -1.0, "x2": 0.0, "y2": 0.0 }
      }
    ],
    "similarityThreshold": 0.0
  }
}
```

All 7 properties are always present: `fileName`, `fingerprintProperties`, `keyValueTotalCount`, `learningInstanceId`, `learningInstanceVersion`, `serviceFields`, `similarityThreshold`. `learningInstanceId` must match the LI `id` in `learningInstance.json`.

> **Fingerprints are recomputed on every export/import cycle.** The OCR geometry in `fingerprintProperties` shifts slightly each time. Cluster UUIDs are also regenerated. The backend uses similarity-based matching (not exact) to associate imported clusters with existing ones. To ensure reliable matching, always build modifications from the most recent CR export — never carry cluster files across multiple build iterations.

### 8.2 `feedback` — Optional

Present only on clusters with ASQ overrides or validator corrections. Most clusters are fingerprint-only.

```json
{
  "feedback": {
    "version": "",
    "feedbackMetadata": {
      "feedbackId": "<uuid>",
      "learningInstanceId": "<li-uuid>",
      "clusterId": "<cluster-uuid>",
      "fileNames": ["original_training_document.pdf"],
      "initialFileName": "",
      "learningInstanceVersion": 1
    },
    "pageMetadata": [],
    "feedbackAnchors": [],
    "feedbackKeyValues": [],
    "feedbackTables": [],
    "adaptiveKeyValues": [ /* ASQ field overrides */ ],
    "adaptiveTables": [ /* ASQ table overrides */ ]
  }
}
```

When present, all 8 sub-keys are always included. Sub-arrays are `[]` when empty (never omitted).

> **UUID casing:** Not consistent across environments. Some CRs use UPPERCASE in `feedbackMetadata`. Treat UUIDs as case-insensitive. When generating, use lowercase.

**`feedbackMetadata`:** `feedbackId` (unique UUID), `learningInstanceId`, `clusterId`, `fileNames` (may be empty), `initialFileName` (always `""`), `learningInstanceVersion`.

**`pageMetadata`/`feedbackAnchors`/`feedbackKeyValues`/`feedbackTables`:** Validator correction records with OCR geometry and anchor data. These are generated by the heuristic feedback system. **Preserve as-is when modifying; omit (empty arrays) when creating new LIs.**

### 8.3 Adaptive Search Queries (ASQ) — Per-Cluster Prompt Overrides

ASQ enables **different GenAI prompts per cluster** — so documents with different layouts/languages get tailored prompts.

#### `adaptiveKeyValues[]` — Field-Level ASQ

```json
{
  "id": "<uuid>",
  "domainFieldKey": "invoice_number",
  "adaptiveSearchQuery": "What is the voucher number? It will be numeric-only and explicitly listed as the \"伝票 No.\"",
  "isDefaultQueryProvided": false
}
```

| Property | Description |
|---|---|
| `domainFieldKey` | The field `name` this override applies to |
| `adaptiveSearchQuery` | Custom GenAI prompt for this field on this cluster |
| `isDefaultQueryProvided` | `false` = custom prompt; `true` = using global default |

#### `adaptiveTables[]` — Table-Level ASQ

A table ASQ entry can operate in two modes:

**Full override** — custom table prompt replaces the global table prompt for this cluster:

```json
{
  "id": "<uuid>",
  "name": "table",
  "adaptiveTablePrompt": "Custom table extraction prompt...[@GenAIVision,@GenAIVisionPlus]",
  "isDefaultPromptProvided": false,
  "adaptiveColumns": []
}
```

**Column-only override** — keeps the global table prompt, overrides only specific columns:

```json
{
  "id": "<uuid>",
  "name": "table",
  "adaptiveTablePrompt": "",
  "isDefaultPromptProvided": true,
  "adaptiveColumns": [
    {
      "headerDomainEntityId": "<column-uuid>",
      "headerFieldName": "quantity",
      "adaptiveSearchQuery": "Custom column prompt...",
      "isDefaultQueryProvided": false
    }
  ]
}
```

When `adaptiveTablePrompt` is `""` and `isDefaultPromptProvided` is `true`, the system falls back to the global table prompt. Only the columns listed in `adaptiveColumns` get overridden — all other columns use their global search queries. This is the preferred pattern when the issue is column-specific and the overall table structure/prompt is fine.

| Property | Description |
|---|---|
| `adaptiveTablePrompt` | Custom table prompt, or `""` to keep the global default |
| `isDefaultPromptProvided` | `true` = using global table prompt; `false` = custom table prompt |
| `adaptiveColumns` | Array of column-level overrides (can be empty `[]` if only the table prompt is overridden) |

#### ASQ Column Override (`adaptiveColumns[]`)

**Use Variant B** (preferred — uses `headerDomainEntityId` + `headerFieldName`):

```json
{
  "headerDomainEntityId": "<column-uuid>",
  "headerFieldName": "quantity",
  "adaptiveSearchQuery": "Custom column prompt...",
  "isDefaultQueryProvided": false
}
```

| Property | Description |
|---|---|
| `headerDomainEntityId` | Opaque UUID for the column. Not found in `.dw` exports — fresh random UUIDs are accepted |
| `headerFieldName` | The column's field name (e.g., `quantity`, `description`). This is the reliable lookup key |
| `adaptiveSearchQuery` | Custom GenAI prompt for this column on this cluster |
| `isDefaultQueryProvided` | `false` = custom prompt; `true` = using global default |

> **Note:** Variant A (`domainFieldKey` + `id`) exists in older exports but silently drops column-level ASQ entries on import. Always use Variant B.

### 8.4 ASQ Design Patterns

- **Language-specific:** `"What is the Invoice Date? This may include chinese characters, please respond with only the date in MM/DD/YYYY format."`
- **Alternative labels (Japanese):** `"What is the voucher number? It will be numeric-only and explicitly listed as the \"伝票 No.\""`
- **Multi-table combination:** Instruct to review multiple tables and combine data
- **Table selection:** Instruct to ignore summary tables and extract from itemized table
- **Column-only override (preferred for targeted fixes):** Use an `adaptiveTables[]` entry with `adaptiveTablePrompt: ""` and `isDefaultPromptProvided: true`, then provide `adaptiveColumns[]` only for the columns that need custom prompts. This avoids replacing the entire table extraction for the cluster and keeps unaffected columns on their global defaults.

### 8.5 Choosing Between Full Table ASQ and Column-Only ASQ

| Situation | Approach |
|---|---|
| Only one or two columns need different prompts; overall table layout extracts fine | Column-only override (`adaptiveTablePrompt: ""`, override specific columns) |
| The table structure itself is unusual (nested tables, multiple tables to combine, summary rows to skip) | Full table ASQ (`adaptiveTablePrompt` with structural guidance + column overrides) |
| Most columns need rewriting for this vendor | Full table ASQ (cleaner than overriding 5+ columns individually) |

Column-only overrides are lower-risk because they leave the global table prompt and other columns untouched. Full table ASQs carry more regression risk since they replace the entire table extraction pipeline for that cluster.

---

## 9. Generation Checklist

### 9.1 Required Structure

- [ ] ZIP archive with `.dw` extension, DEFLATE compression
- [ ] `metadata.json` with version `{major: 5, minor: 1}`, creation timestamp, cluster list
- [ ] `learningInstance.json` with all fields, tables, and rules
- [ ] Cluster files in `clusterFiles/` (or empty `clusterFiles: []` for untrained LIs)

### 9.2 UUIDs

- All `id` fields: valid UUID v4, **lowercase**
- Every object gets a unique UUID (field, table, column, rule, condition, action, cluster)
- Condition `name`: pattern `COND-XXXX` (4-digit number)
- `feedbackMetadata.learningInstanceId`/`clusterId`: UPPERCASE (production pattern)

### 9.3 Fields

- [ ] `name` unique; `displayName` unique across all fields
- [ ] `dataType`: `TEXT`, `NUMBER`, `DATE`, or `ADDRESS`
- [ ] `featureType`: `KEY_VALUE` for form fields
- [ ] `searchQuery` with appropriate GenAI prompt
- [ ] Built-in fields: copy `domainObjectId`/`providerFieldName` from domain catalog
- [ ] Custom fields: `domainObjectId: ""`, `providerFieldName: ""`, `defaultAliases: []`

### 9.4 Tables

- [ ] Table `name` unique across tables
- [ ] `tablePrompt` with extraction instructions + tags (or `""` for column-only extraction)
- [ ] `tableHeaders` with `featureType: "TABLE_HEADER"`
- [ ] For multi-table: use 2-arg `COLSUM("tableName","columnName")` in doc rules

### 9.5 Prompt Tags

- [ ] Only current tags: `@GenAIVision`, `@GenAIVisionPlus`, `@LinkingField`, `@TableIdentifier`
- [ ] Bracket syntax: `[@GenAIVision]`, comma-separated no spaces: `[@LinkingField,@GenAIVision]`

### 9.6 Validation Rules

- [ ] Field rules in `field.rules[]` (process first); doc rules in `learningInstance.rules[]` (process second)
- [ ] Each rule: `name`, `expression`, `conditions[]`, `actions[]`
- [ ] Conditions: `name` (COND-XXXX), `operator`, `value` with `domainFieldName`/`ruleType`/`ruleValue`
- [ ] REPLACE: uses `replaceActionValue` not `value`
- [ ] Formulas: spaces → underscores in field names; operators: `==`, `+`, `SUM()`, `SUB()`, `MUL()`, `COLSUM()`
- [ ] All referenced fields must exist and be enabled (`isEnabled: true`)

### 9.7 Empty/Null Convention

- [ ] **Every property present** — never omit, never use `null`
- [ ] Empty strings for unused strings, `[]` for unused arrays, `0`/`false` for unused numbers/booleans

---

## 10. Import Behavior and Modification

### 10.1 Import Modes

The import system determines behavior based on the LI `id`:

**Update mode** (id matches existing LI in CR):
- `name` must match exactly → `"learning instance name should not be edited"`
- LI definition is overwritten; existing cluster/training data preserved
- Increment `learningInstanceVersion` (see 10.4)

**Create mode** (id does not match any existing LI):
- New LI created with the provided `name`
- ⚠️ **Known limitation:** Importing a modified copy of an existing LI export with a fresh `id` consistently fails. Use the UI's "Copy" function to duplicate LIs. Create-mode import works for LIs built from scratch or exported from a different source

### 10.2 Validation Rules

**Import fails if:**

| Property | Validation | Error |
|---|---|---|
| `metadata.version` | Must be ≤ `{major: 5, minor: 1}` | `"please import from current or lower Control Room version"` |
| `domainId` | Must be non-empty | `"domain ID cannot be null or empty"` |
| `name` (update mode) | Must match existing LI name | `"learning instance name should not be edited"` |
| Rule field references | Must reference existing, enabled fields | `"does not have either a valid or enabled field <name>"` |
| Field `displayName` | Must be unique across LI | `"learning instance contains duplicate field display names <name>"` |

**Import succeeds with:**

Standard `json.dumps` formatting, fresh UUIDs, phantom cluster UUIDs in metadata, `learningInstanceVersion: 0`, empty `fields` array, extra/unknown JSON properties, mismatched `domainId` for LI structure.

**Late-stage failures:** Domain-level UUID collision with existing LI → `"An exception occurred while creating a learning instance"`. Resolve by deleting conflicting LI first.

### 10.3 Cluster Behavior on Import

- Cluster UUIDs are **always regenerated** by the backend
- Phantom cluster UUIDs (in metadata but no file) are silently ignored
- `fingerprint.learningInstanceId` must match the LI `id`
- Zero-cluster imports are valid (untrained LI)
- **Import mode matters:** "Merge" adds imported feedback into existing clusters; "Replace" deletes all existing feedback first. Use **Merge** when adding or modifying ASQ overrides to avoid orphaning feedback on clusters with stale fingerprints.
- **Always build from the latest CR export.** Fingerprints drift across export/import cycles. Carrying cluster files from old exports causes fingerprint mismatches, resulting in orphaned ASQ feedback (ASQs exist in the LI but are not associated with any document cluster). Inject modifications into cluster files from a fresh export to ensure reliable matching.

### 10.4 learningInstanceVersion Behavior

- **Test mode OFF:** Pass-through — backend stores the imported value as-is
- **Test mode ON:** Backend auto-increments on import (resulting = current + 1)
- **UI changes:** Enabling test mode increments; disabling does not

**Practical rule:** Always increment `learningInstanceVersion` when modifying for re-import. For new LIs, set to `1`.

### 10.5 Practical Recipes

**Modify an existing LI:**
1. Export from CR
2. Modify properties (searchQueries, tags, fields, rules, etc.)
3. Increment `learningInstanceVersion`
4. Keep `id` and `name` unchanged
5. Re-import → updates in place

**Create a new LI from scratch:**
1. **Ask the user** for the three settings that have no safe default — do not assume:
   - LLM provider (`genaiProvider`): `"Open_AI"`, `"Gemini"`, `"Anthropic"`, or `"NA"` (model connection)
   - OCR provider (`ocrEngineId`): Google Vision (`230e83f9-ecbb-4cc0-9470-1e7ed5154204`) or ABBYY (`5a43bd9c-62ee-4726-b343-1c85c20cb9fd`). When the sample documents contain handwritten content for any extracted field/column/table that isn't vision-tagged, recommend Google Vision — ABBYY does not handle handwriting reliably (see §5.0). The alternative is to add `@GenAIVision` to the affected items so OCR is bypassed
   - Extraction mode (`isCloudExtraction`): cloud extraction (`true`) or task bot / on-prem extraction (`false`)
2. Build `learningInstance.json` using domain constants from any existing export
3. Fresh UUIDs for `id` and all field/table/column/rule IDs
4. Copy `domainObjectId`/`providerFieldName` from domain catalog for built-in fields
5. Set `learningInstanceVersion: 1`
6. Empty `clusterFiles` array (untrained)
7. Import → new LI created

**Duplicate an existing LI:** Use the UI's "Copy" function (not export/import with new `id`).

### 10.6 Safe Generation Rules Summary

1. Fresh UUID for `id` (new LI) or preserve original (update)
2. Fresh UUID for `metadata.id`
3. `metadata.version: {major: 5, minor: 1}`
4. Non-empty `domainId`
5. All rule references → existing, enabled fields
6. All `displayName` values unique
7. Standard `json.dumps` formatting is fine
8. Preserve `id`/`name` for update; fresh `id` + new `name` for create

---

## 11. Empty/Null Handling Conventions

### 11.1 Core Rule

**No nulls, no omissions.** Zero `null` values appear anywhere. All defined properties for a given object type are always present. Every property has an explicit value.

### 11.2 Empty Value Conventions

| Data type | Empty convention | Example |
|---|---|---|
| String | `""` | `description`, `normalizationFormat`, `modelId` |
| Array (objects) | `[]` | `rules`, `fieldRules`, `clusterFiles` |
| Array (strings) | `[]` | `defaultAliases`, `customAliases` |
| Number (unused) | `0` or `0.0` | `confidenceThreshold`, `similarityThreshold` |
| Boolean (disabled) | `false` | `useForExtraction`, `isImportRequest` |

### 11.3 Property Counts

- **LI top-level:** 27–29 properties (some CRs include `modelConnectionVendorName`/`modelConnectionModelName`)
- **Field/column objects:** Always 21 properties
- **Cluster fingerprint:** Always 7 properties
- **Cluster feedback:** When present, always 8 sub-keys; sub-arrays `[]` when empty

### 11.4 Specific Patterns

| Context | Property | Empty value |
|---|---|---|
| Custom fields | `domainObjectId`, `providerFieldName` | `""` |
| Custom fields | `defaultAliases` | `[]` |
| All fields | `fieldRules` | `[]` (always — rules use `rules[]`) |
| All fields | `normalizationFormat`, `regexForExtraction` | `""` |
| Tables | `description`, `tablePrompt` | `""` |
| Untrained LIs | `metadata.clusterFiles` | `[]` |
| Feedback | `version`, `initialFileName` | `""` |
| Feedback | `feedbackTables` | `[]` (always empty in observed exports) |
| ASQ table override | `adaptiveTablePrompt` | `""` (when using default) |
| Fingerprint | `learningInstanceVersion` | `0` (common default) |
| Fingerprint | `blockType`, `keyText`, `valueText` | `""` |

---

## 12. Design Patterns and Conventions

Prescriptive guidance distilled from seven production LIs.

### 12.1 Data Type Selection

- **`TEXT` is the safe default.** Avoids extraction failures when the model returns non-numeric text. Used as catch-all in most EOB LIs.
- **`NUMBER` when normalization or validation is needed.** Use for monetary amounts, quantities, and other numeric fields where auto-formatting (currency symbol stripping, separator standardization) or formula validation (`FORMULA`/`IS_NOT_FORMULA`/`COLSUM`) will be applied. Pair with `isNormalizationEnabled: true` to activate auto-formatting.
- **`DATE` for structured dates.** Enables date normalization (auto-reformat to a selected pattern like `MM/DD/YYYY`). Use `TEXT` for combined date ranges or when the value is not a single parseable date.
- **`ADDRESS` for address fields.** Enables `IN_LIST`/`NOT_IN_LIST` conditions.
- **Built-in field types are mutable.** `displayName` and `dataType` can be changed per LI even for built-in fields.
- **Normalization reduces prompt complexity.** When `isNormalizationEnabled: true`, format instructions in the search query become optional — the platform auto-formats the output. This simplifies prompts and eliminates format-related extraction errors (see Section 3.3).

### 12.2 Field Configuration

- **`isEnabled: false`** retains a field in the schema without extraction. Useful for future use or disabled fields. Disabled fields cannot be referenced in rules.
- **`customAliases`** scale with document variability — from 0 (simple invoices) to 27 aliases per field (complex EOBs with many vendor formats).
- **Custom field naming** has no convention. Spaces, mixed case, apostrophes, slashes, parens, colons, hyphens all appear in production.

### 12.3 Table Design

- **Single table** is the common pattern for most document types.
- **Multiple tables** suit documents with distinct data structures (e.g., service lines + adjustment codes).
- **Empty `tablePrompt`** is valid — extraction relies entirely on column search queries. Useful for simple tables where columns are self-explanatory.
- **Empty placeholder tables** may be system-generated as the first entry.

### 12.4 Prompt Complexity

Scale prompt complexity to document variability:

| Complexity | When | Examples |
|---|---|---|
| Minimal | Simple, consistent documents | `"What is the Invoice Number?"` — no tags, no format instructions |
| Moderate | Some variability | Format instructions, fallback values, `[@GenAIVision]` |
| Complex | Highly variable documents | Domain knowledge, enumerated values, conditional logic, multiple tags, ASQ overrides per cluster |

### 12.5 Validation Rule Complexity

- **No rules** is valid for simple extraction without post-processing.
- **Field rules** for per-field cleanup: regex extraction, value clearing, defaults on empty.
- **Document rules** for cross-field validation: formula checks, COLSUM totals, multi-condition AND/OR logic.
- Rules can target both form fields and table columns. `IS_NOT_FORMULA` can reference table column arithmetic in document rules.

### 12.6 Heuristic Feedback vs ASQ

These are independent features:
- **Heuristic feedback** (`isHeuristicFeedbackEnabled`): System learns from validator corrections. Stored in `feedbackKeyValues`/`feedbackAnchors` in cluster files.
- **ASQ** (Adaptive Search Queries): Custom per-cluster prompts. Stored in `adaptiveKeyValues`/`adaptiveTables`.
- A cluster can have feedback without ASQ, ASQ without feedback, both, or neither.

---

## 13. Invoice Domain Catalog

The Invoice domain (`domainId: 33ded827-3dc4-4201-b478-7c15b94af522`) provides **38 built-in form fields** and **12 built-in table columns**. Complete data including `defaultAliases` is in the companion file `domain-catalog.json`.

Domain-level CR-stable constants (confirmed from a base Invoice LI export):

| Property | Value |
|---|---|
| `domainId` | `33ded827-3dc4-4201-b478-7c15b94af522` |
| `domainLanguageId` (English) | `b62efa19-3592-4d2b-910a-e9c1c7dae1a9` |
| `domainLanguageProviderId` (Invoice + English) | `d6cca488-207a-4fca-94e0-74e2fca38b40` |
| `providerId` | `b4dbacba-5c86-4e32-a522-f668d48cc74b` (shared with Waybill and BoL — see §13.8) |

All built-in fields/columns share these defaults: `isCustom: false`, `confidenceThreshold: 0.0`, `isRequired: true`, `fieldRules: []`, `customAliases: []`, `rules: []`, `isNormalizationEnabled: false`, `normalizationFormat: ""`, `useForExtraction: false`, `regexForExtraction: ""`, `isFieldHeuristicFeedbackEnabled: true`.

### 13.1 Default Enabled Fields (6)

| `name` | `domainObjectId` | `displayName` | `dataType` | `providerFieldName` |
|---|---|---|---|---|
| `invoice_number` | `df559b75-80e3-4b8e-a4a5-f983e5e37c13` | Invoice Number | TEXT | `invoice_number` |
| `invoice_date` | `a1dfb8cf-ac7d-4463-8347-a553759f1cc0` | Invoice Date | DATE | `invoice_date` |
| `po_number` | `487ea34d-8009-43fd-9cd7-875c38621d09` | PO Number | TEXT | `po_number` |
| `receiver_address` | `4d964b43-3e78-4220-8cd7-36765e72f972` | Receiver Address | ADDRESS | `billing_address` |
| `ship_to_address` | `223c6d11-be78-4c17-87ea-8b7281af972d` | Ship To Address | ADDRESS | `shipping_address` |
| `total_amount` | `3c654e88-d9f8-4aa7-9883-c3ad4e0b725d` | Total Amount | NUMBER | `total` |

### 13.2 Extended Fields (32, disabled by default)

> **Note:** `gross_amount` can appear in some Invoice LIs but is a **custom field** (`isCustom: true`), not a built-in domain library field. It is not included in this catalog.

| `name` | `domainObjectId` | `displayName` | `dataType` | `providerFieldName` |
|---|---|---|---|---|
| `account_balance` | `2fe6adc6-9e5c-4cae-be0f-fe30862d531e` | Account Balance | TEXT | `account_balance` |
| `account_number` | `ad84f4b2-bd13-411d-8be3-a4933f65d98f` | Account Number | TEXT | `account_number` |
| `air_waybill_number` | `5f6a3428-9987-47aa-9299-833efa3d5834` | Air Waybill Number | TEXT | `airway_bill` |
| `bank_account_number` | `d71d99cc-d020-4156-b2d7-b08df7b80de8` | Bank Account Number | TEXT | `bank_account_number` |
| `bank_name` | `2879dc16-58e4-4816-8604-808e3e8276d6` | Bank Name | TEXT | `bank_name` |
| `consignor` | `70812430-993e-4c4b-8335-05f863ca9105` | Consignor | TEXT | `consignor` |
| `container_number` | `b666bf27-8f3f-4c96-8eee-53f2d9912896` | Container Number | TEXT | `container_number` |
| `currency` | `ccf04850-d37a-11eb-b8bc-0242ac130003` | Currency | TEXT | `currency` |
| `customer_number` | `442b9e34-a5a2-48dc-a0be-a2536cbc04f8` | Customer Number | TEXT | `customer_number` |
| `due_date` | `401c9796-bc12-4f6d-a4bb-39bf58d2f795` | Due Date | DATE | `due_date` |
| `fob` | `e4086b66-74d4-498a-8260-6d09041a69dc` | FOB | TEXT | `fob` |
| `freight` | `c22320d0-6405-4f12-80af-d5ba67e877cd` | Freight | TEXT | `freight` |
| `order_date` | `7945be31-225b-4e23-9bac-7094383cfccf` | Sales Order Date | DATE | `order_date` |
| `page_num` | `a9f1776c-1ff0-40c3-85ba-4025fb3935cf` | Page Number | TEXT | `page_num` |
| `payment_terms` | `ea509aad-c090-46ea-bbc2-c772d73b7105` | Payment Terms | TEXT | `payment_terms` |
| `po_date` | `d0d5fa58-3b1d-4d0a-b38d-ca4885372b47` | PO Date | DATE | `po_date` |
| `receiver_phone` | `8b5b5d62-9c60-471a-adc8-dfca63b984f1` | Phone | TEXT | `phone` |
| `remit_to_address` | `0548c042-544f-49e7-8a3e-1e2ac5303b0c` | Remit To Address | ADDRESS | `remit_address` |
| `sales_order_number` | `550be662-effc-44c0-ac94-15fd11b2e941` | Sales Order Number | TEXT | `sales_order_number` |
| `sales_rep` | `f4f4b92f-09ca-4746-a636-77e36193ca19` | Sales Representative | TEXT | `sales_rep` |
| `ship_date` | `dded2209-6521-4185-9a6b-d256bae636e8` | Shipping Date | DATE | `ship_date` |
| `ship_via` | `16355e5d-bcaa-4f00-8bb4-b17faea758cf` | Ship Via | TEXT | `ship_via` |
| `subtotal` | `f1ad2066-05ad-423b-ad5c-92980f59d5a7` | Subtotal | NUMBER | `subtotal` |
| `swift_code` | `5fd7274a-f111-403d-b01f-f74f2ccbc845` | Swift Code | TEXT | `swift_code` |
| `tax_amount` | `aeb21064-da41-4690-b234-1897de95b5d4` | Tax Amount | NUMBER | `tax_amount` |
| `tax_rate` | `c31f89e7-fa55-45c8-a52e-4b74c08b8a10` | Tax Rate | NUMBER | `tax_rate` |
| `tracking_info` | `062d1857-40b8-4da2-ba45-80a4fc3ffaad` | Tracking Information | TEXT | `tracking_info` |
| `vendor_address` | `cac213a6-20b6-494d-be5d-9b7a816eef22` | Vendor Address | ADDRESS | `vendor_address` |
| `vendor_iban` | `1416183d-ba6e-4d9d-aca2-d9777841b182` | IBAN | TEXT | `iban` |
| `vendor_name` | `629a6493-2d4e-441d-af3f-77060574763c` | Vendor Name | TEXT | `vendor_name` |
| `vendor_phone` | `a978bbf5-30d2-4a6e-aac1-ebe18872461e` | Vendor Phone | TEXT | `vendor_phone` |
| `vendor_tax_id` | `c812562f-704f-4430-b25b-b66af85995ea` | Vendor Tax ID | TEXT | `tax_registration_number` |

### 13.3 Default Enabled Table Columns (4)

| `name` | `domainObjectId` | `displayName` | `dataType` | `providerFieldName` |
|---|---|---|---|---|
| `description` | `9bb5e711-6b8b-4b4d-809b-856d6788e359` | Description | TEXT | `description` |
| `quantity` | `ae50a99c-281c-4a83-a3c8-b1c40a038896` | Quantity | NUMBER | `quantity` |
| `unit_price` | `d43ad130-607f-45f8-8e09-7f0b672b4c59` | Unit Price | NUMBER | `unit_price` |
| `total_price` | `eea8ea0c-7ccc-4f00-bbc5-051b0fc101f2` | Total Price | NUMBER | `total_price` |

### 13.4 Extended Table Columns (8, disabled by default)

| `name` | `domainObjectId` | `displayName` | `dataType` | `providerFieldName` |
|---|---|---|---|---|
| `line_number` | `cb00ff9c-fda1-4314-985c-f934386baa20` | Line Number | TEXT | `line_number` |
| `product_code` | `d6e5c425-fb34-4442-8ae2-2baf3ce56cb9` | Product Code | TEXT | `product_info_number` |
| `quantity_backordered` | `f4eab173-d9ce-4a9d-9413-7af59aa49ec5` | Quantity Backordered | TEXT | `quantity_backordered` |
| `quantity_ordered` | `0ae1eb89-a2a7-4d62-aa56-7c12bf823be6` | Quantity Ordered | TEXT | `quantity_ordered` |
| `quantity_shipped` | `a2131bd2-83a9-47c9-b5af-af01fb1e8d27` | Quantity Shipped | TEXT | `quantity_shipped` |
| `tax_column` | `d88ad0fa-e924-4100-b0fe-a498a72004bc` | Tax | TEXT | `tax_column` |
| `unit_of_measure` | `ef1e866f-a0ef-4354-885c-d04b9662f4cc` | Unit Of Measure | TEXT | `unit_of_measure` |
| `weight` | `85786987-5d94-4886-bac8-396c15dd0ddb` | Weight | TEXT | `weight` |

### 13.5 providerFieldName Exceptions

| Field `name` | `providerFieldName` |
|---|---|
| `receiver_address` | `billing_address` |
| `ship_to_address` | `shipping_address` |
| `total_amount` | `total` |
| `vendor_iban` | `iban` |
| `remit_to_address` | `remit_address` |
| `vendor_tax_id` | `tax_registration_number` |
| `product_code` | `product_info_number` |

### 13.6 Waybill Domain Catalog

The Waybill domain (`domainId: e2bf8486-cf32-482b-84b8-d2cfa4c4dd8b`) provides **11 built-in form fields** and **3 built-in table columns**. All are enabled by default. Complete data in `domain-catalog.json`.

**Form Fields (11, all enabled):**

| `name` | `domainObjectId` | `displayName` | `dataType` | `providerFieldName` |
|---|---|---|---|---|
| `shipper_name` | `99109f23-096d-47e2-95ee-3a84033c6293` | Shipper Name | TEXT | `shipper_name` |
| `shipper_address` | `2b22d9b9-4ddb-4104-aa89-aa5487939f44` | Shipper Address | ADDRESS | `shipper_address` |
| `consignee_name` | `a187f69d-1adf-40fb-b93c-d7ea1494491b` | Consignee Name | TEXT | `consignee_name` |
| `consignee_address` | `25bee478-aec7-44de-9681-251e23472b4b` | Consignee Address | ADDRESS | `consignee_address` |
| `bill_to_name` | `bc262c77-4091-40be-acf9-ab0bcaad78ef` | Bill To Name | TEXT | `bill_to_name` |
| `billing_address` | `9e13bca8-3c42-4a01-b224-fef35a8c00fb` | Billing Address | ADDRESS | `billing_address` |
| `place_of_origination` | `560d67d0-a9a4-4fbc-8c8b-1cc28d5eeeaf` | Place of Origination | TEXT | `place_of_origination` |
| `bol_number` | `269be3fc-cc21-4ba3-8c67-023a658f7457` | Bill of Lading Number | TEXT | `bol_number` |
| `order_number` | `6e4c2ba7-88e3-43f5-9e2d-6fc6e88c4a24` | Order Number | TEXT | `order_number` |
| `shipment_date` | `565e389b-4c3a-4fe0-9bf5-e5c1c02082a6` | Shipment Date | DATE | `shipment_date` |
| `carrier_name` | `21adef32-8ece-481e-8594-eecd6ac40020` | Carrier Name | TEXT | `carrier_name` |

**Table Columns (3, all enabled):**

| `name` | `domainObjectId` | `displayName` | `dataType` | `providerFieldName` |
|---|---|---|---|---|
| `description` | `e0d1012a-0097-424e-bb12-f6dc46ece666` | Description | TEXT | `description` |
| `quantity` | `5cf28b83-ccfe-4958-863a-2b69a5aca639` | Quantity | TEXT | `quantity` |
| `weight` | `2aa65814-f822-4285-a8fe-5adefded6444` | Weight | TEXT | `weight` |

> **Note:** All `providerFieldName` values match `name` — no exceptions. All `defaultAliases` are single-entry (1 alias per field). Table columns are all `TEXT` (unlike Invoice where `quantity` is `NUMBER`).

### 13.7 Bills of Lading Domain Catalog

The Bills of Lading domain (`domainId: f19df05b-2157-4cd1-85ec-b505d6e17dc3`) provides **11 built-in form fields** and **3 built-in table columns**. All are enabled by default. Complete data in `domain-catalog.json`.

**Form Fields (11, all enabled):**

| `name` | `domainObjectId` | `displayName` | `dataType` | `providerFieldName` |
|---|---|---|---|---|
| `shipper_name` | `4cc46c3b-06aa-460a-8cfd-f5042cb57021` | Shipper Name | TEXT | `shipper_name` |
| `shipper_address` | `5ef3f0cb-2448-44e8-a72a-4d5d976bc5ef` | Shipper Address | ADDRESS | `shipper_address` |
| `consignee_name` | `50444f7b-50e9-4f07-b413-a59776842ed2` | Consignee Name | TEXT | `consignee_name` |
| `consignee_address` | `4eb84bf0-a1b0-4954-8798-56c0d55e6eab` | Consignee Address | ADDRESS | `consignee_address` |
| `bill_to_name` | `b9a157b2-7197-4e63-aa91-c9ea3b250dd5` | Bill To Name | TEXT | `bill_to_name` |
| `billing_address` | `77767049-1858-4519-8563-4e10c22e0585` | Billing Address | ADDRESS | `billing_address` |
| `place_of_origination` | `36b5b45d-4407-4e9e-bdb2-01e86df1660b` | Place of Origination | TEXT | `place_of_origination` |
| `bol_number` | `a435a9d3-476c-494f-9999-05ef1eb6dc9c` | Bill of Lading Number | TEXT | `bol_number` |
| `order_number` | `a6297853-a8dd-475b-90d4-7b47874866d2` | Order Number | TEXT | `order_number` |
| `shipment_date` | `2440bc86-4b2e-4e7d-99ab-4d4e2913867d` | Shipment Date | DATE | `shipment_date` |
| `carrier_name` | `f6ec8f62-e822-4396-a3be-89514970dcc4` | Carrier Name | TEXT | `carrier_name` |

**Table Columns (3, all enabled):**

| `name` | `domainObjectId` | `displayName` | `dataType` | `providerFieldName` |
|---|---|---|---|---|
| `description` | `536b2885-135f-4633-a38d-a0d05a503966` | Description | TEXT | `description` |
| `quantity` | `3ae227dc-15bd-4db6-b2fc-bcc7c30a4bb8` | Quantity | TEXT | `quantity` |
| `weight` | `55df06a8-9960-43cd-b937-39bc4f88acf4` | Weight | TEXT | `weight` |

> **Note:** Same field names as Waybill but **different `domainObjectId`** values. BoL has richer `defaultAliases` than Waybill (e.g., `billing_address` has 3 aliases vs Waybill's 1). All `providerFieldName` values match `name`. See `domain-catalog.json` for full alias data.

### 13.8 Cross-Domain Observations

Waybill and BoL are closely related domains that share:
- **Identical field names** (11 fields + 3 columns) with the same `displayName`, `dataType`, and `providerFieldName`
- **Same `domainLanguageId`** — confirms this UUID is per-language across all domains

They differ in: `domainId`, `domainLanguageProviderId`, all `domainObjectId` values, and `defaultAliases` (BoL generally has more/different aliases than Waybill, reflecting different document labeling conventions).

**`providerId` is shared more broadly than originally documented.** The same value (`b4dbacba-5c86-4e32-a522-f668d48cc74b`) appears in Invoice, Waybill, and BoL exports — earlier versions of this doc incorrectly stated Invoice had its own. User-Defined has not been confirmed; it may share this `providerId` as well.

---

## 14. Source LI Configuration Summary

This reference was built from nine LI exports covering the Invoice, Waybill, Bills of Lading and User-Defined domains, with Gemini, Open_AI and Anthropic providers, cloud and on-prem extraction, trained and untrained instances, single and multi-table layouts, and document rules using COLSUM, REPLACE and FORMULA expressions. Customer-specific instances are not listed here.
