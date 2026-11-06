# Automation Anywhere Document Automation — Extraction Optimization Playbook

> **Purpose:** Prescriptive guide for modifying DA learning instances to improve extraction accuracy. Covers prompt engineering patterns, tool selection (global query vs ASQ vs rules), troubleshooting methodology, and tested before/after examples.
>
> **Companion file:** `aa-da-learning-instance-reference_v4.md` — the .dw format specification. This playbook assumes familiarity with LI structure, field schemas, ASQ, and prompt tags documented there.
>
> **Status:** Living document. Each case study is validated through import testing on a real CR.

---

## 1. Optimization Tools Overview

DA provides four primary mechanisms for improving extraction. They differ in scope, complexity, and risk profile.

### 1.1 Tool Summary

| Tool | Scope | Where in LI | When to Use |
|---|---|---|---|
| **Field/Column Search Query** | All documents | `field.searchQuery.searchQueryValue` | Default extraction prompt is too vague or returns wrong format |
| **Table Prompt** | All documents | `table.tablePrompt` | Table extraction needs structural guidance (which table to target, how to handle totals, etc.) |
| **Prompt Tags** | All documents (or per-cluster via ASQ) | Appended to search query or table prompt | Enable vision-based extraction, link columns, identify specific tables |
| **ASQ (Adaptive Search Queries)** | Single cluster (document layout) | Cluster file → `feedback.adaptiveKeyValues[]` / `feedback.adaptiveTables[]` | A specific vendor/layout needs different instructions than the global default |
| **Normalization (Auto-Formatting)** | Per field/column | `field.isNormalizationEnabled` + `field.normalizationFormat` | Date or numeric values need consistent output formatting (date patterns, currency/symbol stripping) |

### 1.2 Decision Framework

```
Extraction problem identified
    │
    ├─ Is this a format/presentation problem (right value, wrong format)?
    │   └─ Consider Normalization first (Section 4A)
    │       ├─ Date format inconsistency → Set dataType: DATE + normalizationFormat
    │       ├─ Currency symbols / number formatting → Set dataType: NUMBER + normalization
    │       └─ Still have extraction (content) issues? → Continue below
    │
    ├─ ★ REVIEW THE SOURCE DOCUMENT(S) ★
    │   Before deciding scope, open the actual PDF(s) where extraction failed.
    │   Understand what the model is seeing — layout, proximity of fields,
    │   ambiguous labels, visual noise, table structure. This informs whether
    │   the fix is a global pattern or a layout-specific quirk.
    │   See Section 1.6 below for full guidance.
    │
    ├─ ★ SCAN TRUTH DATA FOR THE FAILING FIELD ★
    │   Before deciding global vs ASQ, check the truth data values for
    │   that field across ALL documents — not just the failing one.
    │   Ask: is the pattern I'm about to fix vendor-specific, or does
    │   the truth data show the same expectation across many vendors?
    │   See Section 1.7 below for full guidance.
    │
    ├─ Affects most/all document layouts?
    │   └─ Modify the global search query or table prompt
    │       └─ Consider: will this regress other vendors?
    │           ├─ Low risk (additive instruction) → Global query change
    │           └─ High risk (layout-specific logic) → ASQ instead
    │
    └─ Affects one or few specific layouts?
        └─ Use ASQ on those clusters
            ├─ Field ASQ: completely replaces the global query for that field/cluster,
            │   so include all relevant instructions (not just the delta)
            └─ Table ASQ: two options —
                ├─ Column-only override: keeps global table prompt, overrides
                │   only the specific column(s) that need it (preferred for targeted fixes)
                └─ Full table override: replaces the entire table extraction for
                    that cluster (use when table structure itself is unusual)
```

**Key principle:** Global query changes affect every document processed by the LI. ASQ scopes a prompt to a single trained layout. Normalization handles format standardization as a post-processing step — use it before adding format instructions to prompts. Default to global changes for common patterns; use ASQ for source-specific edge cases. (Throughout this playbook, "vendor" is used as shorthand for any document source — a vendor on an invoice, a payer on an EOB, a carrier on a waybill, etc.)

### 1.4 Truth Data Coverage — Full Field Enablement

When building or revising a learning instance against truth data, **every field and column present in the truth data must be represented in the LI** — even if the field is only populated in a small fraction of the sample documents. Do not skip creating fields or columns because they appear sparse.

**Rationale:** Truth data defines the extraction contract. A field that appears in 3 of 26 documents today may appear in 30% of production documents. Omitting it means those extractions can never be measured or improved. The cost of including a rarely-populated field is low (the model returns nothing when the data isn't present), but the cost of omitting it is a blind spot in accuracy measurement.

**Implementation:** If the truth data column maps to a built-in LI field or column, enable it. If no built-in field exists, create a **custom field or column** (`isCustom: true`, `domainObjectId: ""`, `providerFieldName: ""`, `defaultAliases: []`) with an appropriate search query. Custom columns are added to the `tableHeaders` array with `featureType: "TABLE_HEADER"`.

**Required vs Optional:** Before enabling or creating any additional fields or columns, ask the user whether all newly added fields/columns should be set to **Optional** (`isRequired: false`) for ease of testing, or whether specific fields should be **Required** (`isRequired: true`). Required fields that extract as empty will surface as validation errors in the DA Validator, which can slow down testing workflows. During iterative optimization it is often practical to keep everything optional until extraction accuracy stabilizes, then tighten requirements for production. If the user does not want all-optional, get explicit direction on which fields should be required.

### 1.4a Truth Data Format Must Match Normalization Output

When the LI has normalization enabled on a field or column (Section 4A), the DA system reformats the extracted value as a post-processing step. **Truth data must be written in the post-normalization format**, not the format printed on the source document. If truth data is transcribed as-is from a document that uses a different format than the normalization target, the comparison will flag correct extractions as failures.

**Date fields with Format Date enabled:** If `normalizationFormat` is set to `MM/DD/YYYY`, truth data must use MM/DD/YYYY — even when the source document prints dates in DD/MM/YYYY, DD.MM.YYYY, YYYY-MM-DD, or any other format. The DA system will convert the extracted date to MM/DD/YYYY, so the truth must match that output. Pay special attention to slash-separated dates from APAC/European vendors where DD/MM is the local convention — transcribing `02/07/2025` as-is from a Singapore invoice creates a truth value in DD/MM, but the system will output `07/02/2025` (MM/DD). These look like swap errors but are actually format mismatches.

**Number fields with Format Number enabled:** The normalization strips currency symbols, standardizes decimal separators, and may remove thousands separators. Truth data should reflect the normalized numeric format, not the document's printed format (e.g., truth should be `1624.00` not `S$1,624.00` if normalization strips currency prefixes).

**Verification step:** When starting a new LI optimization engagement, or when adding normalization to a field for the first time, audit the truth data for that field against the normalization settings. For date fields, check that any ambiguous slash-separated dates from DD/MM-convention vendors have been converted to MM/DD. For number fields, check that currency symbols and formatting match what the normalization will output.

**What can go wrong if this is missed:** False comparison failures → unnecessary ASQ creation → ASQs that fight correct model behavior → wasted iteration cycles. In one case, this consumed two full optimization iterations before document review revealed the model was already extracting correctly.

### 1.5 Extraction Tolerance — When NOT to Optimize

Not every mismatch between extracted output and truth data warrants a prompt or ASQ change. Some differences are cosmetic and do not affect downstream processing. Spending ASQ budget on cosmetic issues adds complexity to the LI without meaningful accuracy gains, and increases the risk of unintended side effects.

**Cosmetic spacing differences are tolerated.** The following should NOT trigger ASQ overrides or prompt changes:

- Spaces around separators: `IT - SI - 010252` vs `IT-SI-010252`
- Spaces around slashes: `2025 / IV000000978` vs `2025/IV000000978`
- Spaces inserted into continuous strings: `AST 306330271` vs `AST306330271`
- Spaces removed from spaced strings: `6501 261508` vs `6501261508`

These are normalization/formatting concerns, not extraction errors. The model found the correct value — it just added or removed whitespace. If downstream systems are sensitive to spacing, handle it there (e.g., a trim/normalize step) rather than burning ASQ overrides on individual clusters.

**When spacing IS worth addressing:** If a spacing difference changes the semantic meaning (e.g., a space splits one value into two fields, or the system parses the value as two separate tokens and fails), that's a real extraction issue and should be fixed. But simple whitespace variation around separators is cosmetic.

### 1.6 Source Document Review — When and How to Review the Actual PDF

**The rule: review the source document before writing or modifying any prompt — global or ASQ.** Comparing truth data to extracted output tells you *what* went wrong, but only the source document tells you *why*. Without seeing the actual layout, you're guessing at the root cause, and guesses produce poorly targeted prompts.

**When document review is mandatory:**

- **Before deciding global vs ASQ scope.** The decision framework (Section 1.2) asks "does this affect most layouts or just one?" You can't answer that from truth-vs-extracted comparisons alone. You need to see why the model made the wrong choice — is it a confusing layout unique to this vendor, or a pattern that appears across many documents?
- **Before writing any ASQ prompt.** An ASQ is a set of instructions for the model to follow when extracting from a specific document layout. If you haven't looked at that layout, you're writing instructions blind. What looks like "the model ignoring the date format" in comparison data might actually be "the date is printed in a footer the model can't reach" or "two dates appear on the document and the model picked the wrong one."
- **When an ASQ didn't work after one attempt.** If a strengthened prompt still fails, the most likely explanation is that your mental model of the document is wrong. Go look at it. Common surprises: the value isn't where you think it is, there are multiple candidates, the OCR is garbling the text, or adjacent fields are visually confusing the model.
- **When a change caused an unexpected regression on a different document.** Look at both the intended target document and the regressed document to understand what they have in common and how the prompt change affected both.

**What to look for during review:**

- **Field proximity and labeling:** Is the target value clearly labeled? Are there other values nearby that could be confused for it? (e.g., two dates on the same line, or a "total" that could mean subtotal or gross)
- **Table structure:** Where does the header row start? Are there shaded rows, merged cells, summary rows, or sub-tables that could confuse extraction? Are column boundaries visually clear or ambiguous?
- **Visual noise:** Stamps, watermarks, handwritten annotations, logos overlapping text, grey-shaded regions that might look like data
- **Multi-value ambiguity:** Multiple bank accounts, multiple dates, multiple addresses — which one does the truth data expect, and is it obvious from the layout which is "correct"?
- **Language and script:** Non-English labels, mixed-language content, character sets that might affect OCR accuracy

**Practical workflow:** You don't need to review all 26 documents before every iteration. Review the specific documents that have failures you're about to address. For the initial global-vs-ASQ scoping pass at the start of optimization, scan a representative sample (5-8 documents spanning different vendors) to understand layout diversity before writing any global prompts.

### 1.3 Risk Assessment

| Change Type | Risk Level | Regression Risk | Notes |
|---|---|---|---|
| Normalization — enable on field/column | Low | None | Post-processing only; does not change what the model extracts, only how it's formatted |
| Global query — add conditional instruction | Low | Low | "If X is present, do Y" only fires when condition is met |
| Global query — change output format | Medium | Medium | All vendors now get new format; test broadly |
| Global query — add `@GenAIVision` | Medium | Low-Medium | Vision generally improves accuracy but may affect processing time |
| ASQ — field override (new or modified) | Low | None | Only affects that one field on that one layout |
| ASQ — column-only table override | Low | None | Overrides specific columns only; global table prompt and other columns unaffected |
| ASQ — full table override | Low-Medium | Low | Replaces entire table extraction for that cluster; other columns may regress if their prompts aren't also included |
| Table prompt — structural changes | Medium-High | Medium | Affects all table extraction across all vendors |

### 1.7 Truth Data Scan — Scoping Global vs ASQ Before You Write the Prompt

When a failure is identified on one cluster, the instinct is to write an ASQ for that cluster. But the failure may reflect a pattern that appears across many vendors — in which case a global prompt revision is the architecturally correct fix. **Before deciding scope, scan the truth data for the failing field across all documents.**

**How to do it:** Pull the truth data values for the failing field from every truth CSV. Group and categorize: how many vendors share the same expectation? Is the pattern you're about to encode in an ASQ actually the majority behavior?

**Example — bank account with currency:** One vendor's bank_account extraction is missing the currency code. Before writing an ASQ for that vendor, scan all 26 truth files. If 8 of 13 vendors with bank account data include currency, that's a majority pattern — the global prompt should instruct the model to include currency when the document shows it. An ASQ would fix one vendor while leaving the other 7 underserved.

**Example — description truncation:** One vendor's description is missing the SPEC# suffix. Before writing an ASQ, check whether other vendors' truth data also expects component codes as part of description. If it's just one vendor's convention, an ASQ is correct.

**What to look for:**

- **Consistent format across many vendors** → the global prompt is too narrow or actively discouraging the correct behavior. Revise the global prompt.
- **One or two vendors deviate from the majority** → the global prompt is fine for most documents. Write ASQs for the outliers.
- **Mixed formats where the document dictates** → the global prompt should say "match the formatting style shown on the document" rather than prescribing one format. ASQs are for vendors whose specific layout needs more explicit instructions.

**The risk of skipping this step:** You write an ASQ that solves one vendor, but the same gap persists silently on other vendors that haven't been compared yet. Or worse, the global prompt actively contradicts what the truth data expects (as happened with "if only one account, return just the number" — which suppressed currency for single-account vendors whose truth data included it).

---

## 1A. Document Type Considerations

The optimization tools, decision frameworks, and prompt patterns in this playbook apply to **all document types** supported by DA — invoices, EOBs, waybills, bills of lading, and user-defined domains. The underlying extraction engine is the same regardless of domain. However, different document types present different extraction challenges, and being aware of these differences helps you calibrate expectations and choose the right tool.

**Invoices** — Extraction challenges center on disambiguation (multiple dates, amounts, and addresses on a single document), format variation across vendors (regional date formats, currency symbols, number separators), and multi-value fields (multiple bank accounts, PO numbers). Table extraction is typically straightforward — most invoices have a single line items table with relatively clear columns. ASQ usage is often driven by vendor-specific labeling or layout quirks.

**EOBs and Claims** — These documents tend to have dense, multi-column tables with medical terminology. The key challenges are overlapping field names (billed vs. allowed vs. paid vs. co-insurance — all dollar amounts with similar labels), multi-page table continuation, and domain-specific codes (CPT/HCPCS, ICD-10, place of service). User-Defined domain is typically used, meaning all fields are custom — there are no built-in field definitions to start from. Validation rules (Section 6 in the reference doc) become especially valuable for cross-checking arithmetic relationships between columns.

**Waybills and Bills of Lading** — These documents have highly spatial layouts where position matters as much as labeling. The same label ("Address", "Name") might appear in shipper, consignee, and notify party sections. Extraction depends heavily on the model understanding which section of the document it's reading. `@GenAIVision` is often critical. Table extraction may involve commodity/freight detail lines with weight, dimensions, and piece counts. Bills of Lading and Waybills share the same field names but have different `domainObjectId` values — use the correct domain catalog.

**User-Defined (general)** — Any document type that doesn't fit the built-in domains. This is a blank canvas: no pre-defined fields, no default aliases, no built-in search queries. Every field must be created as custom (`isCustom: true`). The upside is complete flexibility; the downside is more upfront work to define fields and write initial search queries. The optimization methodology is identical — you're just starting from zero rather than from a pre-populated field library.

**What stays the same across all types:** The decision framework (global vs. ASQ), the batch analysis workflow, fingerprint mechanics, import behavior, normalization, prompt tags, validation rules, and the anti-patterns. If you've optimized one document type, the skills transfer directly.

---

## 2. Search Query Prompt Engineering

### 2.1 Prompt Structure

A well-constructed search query typically includes these elements, in order:

1. **Core question** — What value to extract
2. **Context/disambiguation** — Where to find it, what it might be labeled as
3. **Format instructions** — How to return the value
4. **Multi-value handling** — What to do when multiple values exist
5. **Fallback behavior** — What to return when the value is absent
6. **Examples** — Concrete input→output pairs using fictional data

Not every query needs all six elements. Scale complexity to the extraction difficulty (see Section 2.2).

### 2.2 Complexity Tiers

**Tier 1 — Simple (single, well-labeled field)**
```
What is the Invoice Number?
```
```
What is the Patient Name?
```
```
What is the Shipper Name?
```
Use when: The field has a clear, consistent label across document sources. No format transformation needed.

**Tier 2 — Guided (format or disambiguation needed)**
```
What is the Invoice Date? Return only the date in MM/DD/YYYY format.
```
```
What is the PO Number? If none is present, return "N/A"
```
```
What is the Service Date? If a date range is shown (e.g., 03/01/2025 - 03/31/2025),
return only the start date.
```
```
What is the PRO Number? May also be labeled as Tracking Number or Shipment ID.
```
Use when: The value exists but the model might return it in the wrong format, or needs guidance on absence or label variation.

**Tier 3 — Complex (multi-value, conditional logic, structural guidance)**
```
What are the Beneficiary Bank Account Numbers? If the invoice lists multiple
bank account numbers for different currencies (e.g., USD, SGD), return ALL
of them separated by commas, including the currency in parentheses.
Example: 123-4567-89-0 (USD), 123-4567-89-1 (SGD). If only one account
is present, return just that number.
```
```
What is the Diagnosis Code? If multiple diagnosis codes are listed (e.g., ICD-10
codes), return ALL of them separated by commas. Example: M54.5, G89.29.
If only one code is present, return just that code.
```
Use when: The field can appear in multiple formats, may have multiple values, or requires combining information from different parts of the document.

### 2.3 Prompt Patterns

#### Multi-Value Extraction
When a field may contain multiple values (e.g., multiple bank accounts, multiple PO numbers, multiple diagnosis codes):

```
What are the [Field Names]? If multiple [values] are listed [qualifying context],
return ALL of them separated by commas[, including qualifying label].
Example: [fictional example]. If only one [value] is present, return just that [value].
```

**Invoice example:** "If the invoice lists multiple bank account numbers for different currencies (e.g., USD, SGD), return ALL of them..."

**EOB example:** "What are the Diagnosis Codes? If multiple ICD-10 codes are listed, return ALL of them separated by commas. Example: M54.5, G89.29."

**Key elements:**
- Explicit "ALL" instruction — models default to returning the first match
- Separator specification — comma, semicolon, etc.
- Qualifying context — "for different currencies", "from different line items", "for different diagnoses"
- Label inclusion — "including the currency in parentheses", "including the code type prefix"
- Single-value fallback — prevents the model from adding unnecessary formatting when there's only one value

#### Value Combination
When a single logical value is split across multiple labeled fields on the document (e.g., BSB + Account Number, Date of Service From + Date of Service To):

```
What is the [Combined Field]? Combine the [Part A] and [Part B] into a single
value in the format [format description]. For example, if [Part A] is [fictional A]
and [Part B] is [fictional B], return [fictional combined].
```

**Invoice example:** "Combine the BSB Number and Account Number into a single value in the format BSB-AccountNumber."

**EOB example:** "Combine the Date of Service From and Date of Service To into a date range. For example, if From is 03/01/2025 and To is 03/31/2025, return 03/01/2025 - 03/31/2025."

**Key elements:**
- Name both source labels so the model knows where to look
- Specify the combination format explicitly
- Use a concrete fictional example

#### Negative Instructions
When the model consistently returns unwanted content:

```
What is the Total Amount? Return only the amount, do not include currency
abbreviations or symbols and ensure no spaces. ex: 123.45 not USD $123.45
```
```
What is the CPT/HCPCS Code? Return only the procedure code. Do not include
the modifier or description. ex: 99213 not 99213-25 Office visit.
```

**Key elements:**
- "do not" / "do not include" — explicit exclusion
- Positive example alongside the negative — shows both what TO do and what NOT to do

#### Conditional Extraction
When the field may be labeled differently depending on the document:

```
What is the Ship To Address? If nothing like Ship To is present, look for Sold To.
```
```
What is the Service Date? If no Service Date is present, look for Date of Service,
Treatment Date, or Statement Date.
```
```
What is the Consignee Name? If no Consignee is present, look for Deliver To or Receiver.
```

#### Domain-Specific Context
When the model needs background knowledge to extract correctly:

```
What is the Invoice Date? This may include chinese characters, please respond
with only the date in MM/DD/YYYY format.
```
```
What is the Place of Service code? This is a two-digit CMS code indicating where
medical services were provided (e.g., 11 = Office, 21 = Inpatient Hospital).
Return only the numeric code.
```

### 2.4 Prompt Inclusivity and Column Boundary Confusion

Table column prompts must balance two competing failure modes: **truncation** (the model cuts off part of the value) and **contamination** (the model pulls in data from adjacent columns). Overly inclusive language designed to prevent truncation can cause contamination, especially on documents without clear column borders or grid lines. This is common across document types — invoices with borderless tables, EOBs with dense multi-column layouts, and waybills with adjacent shipment detail fields are all susceptible.

**Problematic patterns — avoid these in column prompts:**

```
Return the COMPLETE text from the description column.
Include ALL text that appears in the description cell.
Include part numbers, work order references, batch numbers, sub-descriptors...
```

The phrase "Include ALL text" gives the model permission to be maximally inclusive. When column boundaries are visually ambiguous (common on borderless tables), the model interprets nearby data — product codes, PO numbers, reference fields — as "part of the description cell" and pulls them in. Explicitly listing data types to include (e.g., "Include part numbers") compounds the problem by actively directing the model toward data that often lives in separate columns.

**Better approach — be neutral about boundaries, specific about exclusions:**

```
What is the product Description for this line item?
Return the text from the Description column for this row.
Do NOT include data from other columns (item number, quantity, unit price, amount).
```

This prompt identifies what to extract (the description column) without encouraging the model to be over-inclusive. The negative instruction handles the contamination risk. If truncation becomes a problem for specific vendors, address it with targeted instructions ("include text that wraps to multiple lines") rather than blanket "Include ALL" language.

**Why this matters for table columns specifically:** Form fields typically have a single labeled value in a distinct location on the document. Table columns sit adjacent to other columns, often without clear visual separation. The model must infer column boundaries from layout cues, and inclusive prompt language weakens its boundary judgment by telling it to grab more rather than less.

### 2.5 Example Guidelines

When including examples in prompts:

- **Always use fictional data** — never use actual values from processed documents. Real values could bias the model toward those specific patterns.
- **Match the structural pattern** — the example should have the same format characteristics (number of digits, separator style, etc.) as real data, just with different values.
- **Use obviously fictional values** — e.g., `000-111-222333444` rather than something that could be a real account number.
- **Include both the "if found" and "if not found" cases** when both are relevant.

---

## 3. ASQ (Adaptive Search Queries)

### 3.1 When to Use ASQ vs Global Query

| Scenario | Approach |
|---|---|
| A common pattern shared by many vendors (multi-currency accounts) | Global query with conditional instructions |
| A vendor-specific format (AU BSB+Account concatenation) | Field ASQ on that vendor's cluster |
| A language-specific extraction need (Japanese field labels) | Field ASQ on clusters for that language's documents |
| One or two table columns extract incorrectly for a specific vendor | Column-only table ASQ (override just those columns, keep global table prompt) |
| A vendor with a unique table structure (nested tables, multiple tables, summary rows) | Full table ASQ (custom table prompt + column overrides as needed) |

### 3.2 ASQ Prompt Authoring

**Field ASQ** prompts completely replace the global search query for that field on that cluster. **Column-only table ASQ** overrides replace only the specified columns — other columns and the table prompt stay on global defaults. **Full table ASQ** replaces the entire table extraction for that cluster. When writing an ASQ prompt:

- Include all relevant extraction instructions, not just the delta from the global query
- Be more specific than the global query — you know exactly what this document looks like
- Reference the specific labels/layout of this vendor's documents
- Use fictional examples that match the vendor's format pattern

**Example — Global query (broad):**
```
What are the Beneficiary Bank Account Numbers? If the document presents a
currency code alongside the account number (in a column header, parenthetical,
or label), include it. Format examples: 123-4567-890 (USD), 123-4567-891 (SGD)
— or — USD: 704742207, SGD: 704742193 — or — 837284682 AUD. Match the
formatting style shown on the document. If no currency is shown with the
account, return just the number.
```

**Example — ASQ override for Australian vendor (specific):**
```
What is the Beneficiary Bank Account Number? This is an Australian invoice.
Combine the BSB Number and Account Number into a single value in the format
BSB-AccountNumber. For example, if BSB No is 000-111 and Account No is
222333444, return 000-111-222333444.
```

### 3.3 Column-Only Table ASQ

When a table column issue is vendor-specific but the overall table structure extracts fine, use a column-only override rather than a full table ASQ. This is the preferred approach for targeted column fixes because it leaves the global table prompt and all unspecified columns untouched.

**Structure in the cluster file:**

```json
"adaptiveTables": [
  {
    "id": "<uuid>",
    "name": "table",
    "adaptiveTablePrompt": "",
    "isDefaultPromptProvided": true,
    "adaptiveColumns": [
      {
        "headerDomainEntityId": "<fresh-uuid>",
        "headerFieldName": "quantity",
        "adaptiveSearchQuery": "What is the Quantity? ...",
        "isDefaultQueryProvided": false
      }
    ]
  }
]
```

Key points: `adaptiveTablePrompt` is empty string and `isDefaultPromptProvided` is `true` — this tells the system to use the global table prompt. Only columns listed in `adaptiveColumns` are overridden. Column entries use `headerFieldName` (the column's field name) as the lookup key and `headerDomainEntityId` (a fresh random UUID is accepted).

**When to use column-only vs full table ASQ:**

- Column-only: the table extracts correctly overall, but one or two columns need different prompts for this vendor (e.g., quantity is embedded in description text, product code appears in an unusual location)
- Full table ASQ: the table structure itself is unusual — multiple tables to combine, nested tables, summary rows to skip, or the majority of columns need rewriting

### 3.4 ASQ and Cluster Matching

When importing a modified `.dw` with ASQ changes, the backend matches clusters by **fingerprint data** (OCR geometry), not by cluster UUID. This means:

- Cluster UUIDs in the `.dw` export are throwaway — they're regenerated on every export and import
- The cluster ID visible in the CR UI will not match the UUID in any `.dw` export
- Fingerprint matching is similarity-based, not exact — but fingerprints drift across export/import cycles as OCR geometry is recomputed

**Critical: always build from the most recent CR export.** Fingerprint data changes on every export/import cycle. If you carry cluster files across multiple build iterations (e.g., v3→v6→v7→v8), the fingerprints go stale and the backend can no longer match them to the correct clusters. This causes ASQ feedback to land on orphan cluster entries that no documents are matched to — the ASQs exist in the LI data but never fire during extraction. To avoid this, always start from a fresh export of the current CR state and inject ASQ modifications into those cluster files.

**Import mode: use Merge, not Replace.** When importing a modified `.dw`, the CR offers "merge" or "replace" for validation feedback data. "Replace" deletes all existing feedback first, then imports — if any cluster fingerprints can't be matched, those ASQs become orphans. "Merge" adds imported feedback into existing clusters, which is more resilient to minor fingerprint drift.

**Verification after import:** Always verify ASQ placement by checking the test-mode UI. The "Adaptive search query" panel shows which columns have custom overrides ("Use default" button) vs global defaults ("Default" label). If an ASQ you added doesn't appear in test mode for the expected document, the fingerprint match failed and the ASQ is orphaned.

---

## 4. Prompt Tags

### 4.1 Tag Selection Guide

| Tag | Effect | When to Add |
|---|---|---|
| `@GenAIVision` | Enables vision-based extraction — model reads the page image directly, **bypassing OCR** for the tagged item | Field value is in a visually distinct area (header box, footer section, bordered region) or OCR-based extraction is missing it. **Diagnostic implication:** when this tag is already on a field/column/table, blank or wrong extractions are *not* an OCR problem — don't switch OCR engines or chase OCR quality. Fix the prompt, the table-layout instructions, or add a per-cluster ASQ instead |
| `@GenAIVisionPlus` | Advanced vision for complex tables | Multi-page tables, nested tables, tables without clear borders |
| `@LinkingField` | Marks a column as the linking key between tables | Multi-table extraction where tables need to be correlated |
| `@TableIdentifier *Title*` | Targets a specific table by title | Document has multiple tables and extraction hits the wrong one |

### 4.2 Tag Placement

- **Form field:** Append to `searchQueryValue`: `"What is the Invoice Number?[@GenAIVision]"`
- **Table column:** Append to column's `searchQueryValue`: `"What is the Description?[@LinkingField,@GenAIVision]"`
- **Table prompt:** Append to `tablePrompt`: `"Extract all line items.[@GenAIVision,@GenAIVisionPlus]"`
- **ASQ:** Same syntax — append to the ASQ prompt string

---

## 4A. Normalization (Auto-Formatting)

### 4A.1 Overview

Normalization is a post-extraction formatting step built into the DA platform. When enabled on a field or column, it automatically transforms the raw GenAI output into a standardized format — without requiring prompt-based format instructions. This makes it the lowest-risk and simplest way to fix format-related extraction issues.

Normalization is controlled by two properties on each field/column: `isNormalizationEnabled` (boolean toggle) and `normalizationFormat` (format pattern string, applicable to DATE only). In the UI, these appear as "Format Date" (with a format dropdown) or "Format Number" (a simple checkbox) depending on the field's `dataType`. For full property details, see the LI reference doc Section 3.3.

### 4A.2 When to Use Normalization

Normalization is the right tool when the model is extracting the **correct value** but returning it in an **inconsistent or unwanted format**. Common scenarios:

| Symptom | Without Normalization | With Normalization |
|---|---|---|
| Date returned as "19.04.2024" instead of "04/19/2024" | Add format conversion instructions to the search query prompt | Set `dataType: DATE`, `normalizationFormat: "MM/DD/YYYY"` |
| Amount returned as "S $ 3.600.00" | Add "strip currency symbols" + "convert European separators" to prompt | Set `dataType: NUMBER`, `isNormalizationEnabled: true` |
| Amount returned as "USD 107,231.58" | Add "remove currency codes" to prompt | Set `dataType: NUMBER`, `isNormalizationEnabled: true` |
| Date format varies across vendors (DD/MM, MM/DD, DD.MM) | Complex prompt with conditional conversion rules per format | Set `dataType: DATE`, `normalizationFormat: "MM/DD/YYYY"` — platform handles all formats |

### 4A.3 When NOT to Use Normalization

Normalization is the wrong tool when the problem is **what** the model extracts, not how it's formatted:

- Model returns the wrong date (due date instead of invoice date) → fix with search query disambiguation, not normalization
- Model returns the wrong currency amount (SGD instead of USD on FX invoices) → fix with search query or ASQ, not normalization
- Model returns a partial value (truncated description) → fix with search query, not normalization
- Field contains non-standard content (mixed text + numbers, multiple values) → keep as TEXT; normalization may corrupt the value

### 4A.4 Normalization + Prompt Engineering

Normalization and prompt engineering are complementary. A good optimization strategy uses both:

- **Normalization** handles format standardization (the "how") — date patterns, currency stripping, separator standardization
- **Search query prompts** handle extraction guidance (the "what") — which value to find, where to look, disambiguation, multi-value handling

When normalization is enabled, format instructions in the search query become redundant. This means you can simplify prompts by removing lines like "Return only the numeric value without currency symbols" or "Return the date in MM/DD/YYYY format" — the platform does this automatically. Simpler prompts are less likely to cause unintended side effects or confuse the model.

However, some format-adjacent instructions still belong in the prompt even with normalization enabled. For example, "If the date uses period separators, it is DD.MM.YYYY format" is a parsing hint that helps the model (and normalization) correctly interpret ambiguous dates — this is extraction guidance, not format instruction.

### 4A.5 Applying Normalization in the LI JSON

To enable normalization, change two (or three) properties on the target field or column:

**For DATE fields:**
```json
{
  "dataType": "DATE",
  "isNormalizationEnabled": true,
  "normalizationFormat": "MM/DD/YYYY"
}
```

**For NUMBER fields:**
```json
{
  "dataType": "NUMBER",
  "isNormalizationEnabled": true,
  "normalizationFormat": ""
}
```

When switching `dataType` from TEXT to DATE or NUMBER, ensure the field's search query prompt still makes sense — prompts written for TEXT output may include format instructions that are now handled by normalization and can be simplified.

---

## 5. Troubleshooting Methodology

### 5.1 Diagnosis Workflow

```
Extraction result doesn't match expected value
    │
    ├─ 1. Identify the failure mode
    │       - Wrong value extracted (model found the wrong thing)
    │       - Partial value (model found the right thing but truncated it)
    │       - Missing value (model returned nothing)
    │       - Wrong format (right value, wrong format)
    │       - Single value when multiple expected
    │
    ├─ 2. Examine the source document
    │       - Where is the expected value on the document?
    │       - How is it labeled? Multiple labels?
    │       - Is it in a table, footer, header, or body text?
    │       - Are there similar-looking values nearby that could confuse the model?
    │
    ├─ 3. Examine the current prompt
    │       - Does the search query mention the correct label?
    │       - Does it handle the format found in this document?
    │       - Does it handle multiple values if applicable?
    │       - Is @GenAIVision needed for this layout?
    │
    ├─ 4. Determine scope
    │       - Is this a one-vendor problem or a pattern across vendors?
    │       - Will a global query fix cause regressions elsewhere?
    │       - If multiple documents have issues with the same field,
    │         use the batch analysis workflow (Section 6) before making changes
    │
    └─ 5. Apply the fix
            - Global query change (broad pattern)
            - ASQ override (vendor-specific)
            - Prompt tag addition (layout-dependent)
            - Validation rule (post-extraction cleanup)
```

### 5.2 Common Failure Modes and Fixes

| Failure Mode | Typical Cause | Fix |
|---|---|---|
| Returns first value only when multiple exist | Prompt doesn't say to return all | Add multi-value instruction to prompt |
| Drops qualifying labels (currency, type) | Prompt doesn't mention including labels | Add "including [label] in parentheses" |
| Extracts from wrong location | Ambiguous label or nearby similar data | Add disambiguation context, consider `@GenAIVision` |
| Prompt/ASQ explicitly says "do not return X" but model returns X anyway | An alias on the field is matching a label on the doc, which triggers OCR-based key/value extraction and **bypasses the GenAI prompt entirely** (the prompt isn't running) | **First, identify which alias is matching.** If it's in `customAliases`: remove it from the .dw and re-import — the removal persists. **If it's in `defaultAliases`: individual alias removal will NOT persist** (the UI doesn't expose a remove control and programmatic deletions are silently reverted on import — see LI reference §3.1 and field notes §1.9). Available fixes: (a) **delete the built-in field entry entirely from `li.fields` and create a custom replacement** with a different `name`/`displayName` and the alias set you actually want — AA accepts the deletion and doesn't re-inject the field; (b) add a separate aliasless auxiliary field for the GenAI-only logic alongside the existing built-in (e.g. `Is Credit` boolean alongside `total_amount` — see LI reference §5.1); or (c) per-document Validator-UI heuristic feedback to override the wrong value |
| Returns label+value instead of just value | Prompt doesn't specify "return only the value" | Add negative instruction |
| Includes currency symbol in amount | Prompt doesn't exclude symbols | **Enable NUMBER normalization** (Section 4A) — strips symbols automatically. Or add "do not include currency symbols" + example |
| Amount has wrong thousands/decimal separators | Regional format differences (e.g., 3.600,00 vs 3,600.00) | **Enable NUMBER normalization** — standardizes separators automatically |
| Splits combined value (e.g., ignores BSB) | Prompt doesn't instruct to combine | Add combination instruction with format + example |
| Empty/missing when value exists on document | Model can't find it via OCR alone | Add `@GenAIVision`, add aliases, try ASQ |
| Wrong date format | No format instruction in prompt | **Enable DATE normalization** with target format (Section 4A). Or add "Return only the date in MM/DD/YYYY format" |
| Date format varies across vendors | Different vendors use DD/MM, MM/DD, DD.MM, etc. | **Enable DATE normalization** — platform parses all common formats and reformats to selected pattern |
| Cosmetic spacing differences | Model adds/removes spaces around hyphens, slashes, or within strings | **Tolerate** (Section 1.4). Do not create ASQ overrides for spacing-only issues |
| Model returns "null"/"none" on NUMBER/DATE field | Prompt says "return null if not found" + normalization rejects non-numeric/non-date strings | Two options: (1) change prompt to "return nothing" instead of "return null", or (2) add a field rule to clear the value when it equals "null"/"none" (see LI reference Section 6.5). Option 1 is simpler; option 2 is a safety net for unprompted null returns |

---

## 6. Batch Analysis and Prompt Synthesis

### 6.1 Core Principle

**Collect all failures for a field before modifying its prompt.** Fixing documents one at a time leads to prompt churn — each revision addresses one pattern and risks breaking another. Instead, gather a representative batch of problem documents, classify the failure patterns, and write a single prompt (or prompt + ASQ set) that addresses the full picture.

### 6.2 Workflow

```
Multiple documents failing on the same field
    │
    ├─ Step 1: COLLECT
    │   Gather all documents with extraction issues for this field.
    │   For each, record:
    │     - Document name / vendor / cluster
    │     - What's on the document (exact labels, layout, values)
    │     - Expected extraction result
    │     - Actual extraction result
    │     - Failure mode (partial, missing, wrong format, single-when-multi, etc.)
    │
    ├─ Step 2: BASELINE
    │   Sample documents where extraction IS correct for this field.
    │   Record what the current prompt gets right:
    │     - Which formats/layouts work as-is?
    │     - What patterns do the "working" documents share?
    │   These become your regression test set.
    │
    ├─ Step 3: CLASSIFY
    │   Group failures by pattern, not by document:
    │     - Pattern A: "Multiple values, only first returned" (docs 11, 12, 24, 35)
    │     - Pattern B: "Split value needs concatenation" (doc 01)
    │     - Pattern C: "Value in footer, not found by OCR" (docs 08, 22)
    │   Count how many documents fall into each pattern.
    │
    ├─ Step 4: PARTITION
    │   For each pattern, decide: global query or ASQ?
    │     - Common patterns (many documents) → global query with conditional logic
    │     - Rare/structural outliers (1-2 documents) → ASQ on those clusters
    │     - Vision-dependent (layout issue) → add @GenAIVision tag
    │   Check: are any patterns contradictory? (e.g., "always include currency"
    │   vs a vendor where the currency label is wrong). Contradictions force ASQ.
    │
    ├─ Step 5: SYNTHESIZE
    │   Write the global query ONCE, addressing all common patterns together:
    │     - Each instruction should be conditional so it only fires when relevant
    │     - Instructions must be compatible with each other
    │     - Test the prompt mentally against every document in your batch
    │       (both failures AND the working baseline)
    │   Write ASQ prompts for the outlier clusters.
    │
    └─ Step 6: VALIDATE
        Import and re-process:
          - All problem documents (did the failures resolve?)
          - Baseline documents (any regressions?)
          - If regressions appear, re-partition: move the regressed pattern to ASQ
```

### 6.3 Failure Classification Table Template

Use this format when collecting issues for a field before writing prompts:

| Doc | Vendor / Region | On Document | Expected | Actual | Failure Mode | Pattern |
|---|---|---|---|---|---|---|
| 01 | Vendor A / AU | BSB No: 012-325, Account No: 837284682 | 012-325-837284682 | 837284682 | Split value | B — Concatenation |
| 11 | Vendor B / SG | Two accounts with USD/SGD labels | Both with currency | First only, no currency | Single + no label | A — Multi-value |
| 12 | Vendor C / SG | Two accounts with SGD/USD labels | Both with currency | First only, no currency | Single + no label | A — Multi-value |

This table drives the partition decision: Pattern A has 2+ documents → global query candidate. Pattern B has 1 document with a structurally unique format → ASQ candidate.

### 6.4 Synthesis Principles

**Conditional instructions are your friend.** "If multiple accounts are listed..." only fires when there are multiple accounts. Single-account invoices pass through unaffected. Build the global query from compatible conditionals.

**Order instructions by likelihood.** Put the most common case first, edge cases later. The model weights earlier instructions more heavily.

**Watch for contradictions.** If Pattern A says "include the currency label" but one vendor prints the wrong currency on their invoice, you can't handle both in the global query. The contradictory vendor needs ASQ.

**Don't over-engineer the global query.** If you're stacking 5+ conditional instructions, the prompt becomes brittle and hard to maintain. Consider whether some of those conditions should be ASQ instead. A good global query handles 80-90% of documents; ASQ handles the rest.

**Preserve what's working.** The new prompt must still extract correctly for documents that were already succeeding. Start from the current prompt structure and add to it rather than rewriting from scratch — unless the current prompt is fundamentally flawed.

### 6.5 Anti-Patterns

| Anti-Pattern | Problem | Better Approach |
|---|---|---|
| Fix one document, import, fix the next | Each revision may break the previous fix | Collect all failures first, synthesize once |
| Copy a working value into the prompt example | Biases the model toward that specific value | Use obviously fictional examples |
| Put every vendor's specific instructions in the global query | Prompt becomes a wall of text; model performance degrades | Move vendor-specific instructions to ASQ |
| Change the global query without testing working documents | Silent regressions on previously correct extractions | Always re-test baseline documents |
| Assume one successful test confirms the fix | The model may have gotten lucky; different runs may vary | Test multiple documents per pattern |
| Use "Include ALL" or "COMPLETE text" in table column prompts | Encourages the model to pull in data from adjacent columns on borderless tables (Section 2.4) | Be neutral about boundaries; use specific exclusions instead of blanket inclusions |
| Carry cluster files across multiple build iterations | Fingerprints drift on each export/import cycle; ASQs end up on orphan clusters that no documents match to (Section 3.4) | Always build from the most recent CR export; inject ASQ changes into those cluster files |
| Select "Replace" for validation feedback on import | Deletes existing feedback first; stale fingerprints cause orphan clusters | Use "Merge" to add feedback into existing clusters |

---

## 7. Case Studies

> **Note:** The case studies below use invoice LIs, as these were the first document type optimized using this playbook. The methodology — failure collection, pattern classification, global-vs-ASQ partitioning, synthesis, and validation — applies identically to EOBs, waybills, and any other document type. The specific fields and prompt content differ, but the workflow is the same.

### 7.1 Case Study: Beneficiary Bank Account Number — Multi-Format Extraction

**LI:** an Invoice-domain LI (Gemini provider, 49 clusters)

**Field:** `ben_bank_acct` (custom field, `displayName: "Beneficiary Bank Account No."`)

**Original search query:** `"What is the Beneficiary Bank Account Number of Numbers?"`

**Problems identified across 3 test documents:**

| Document | Bank Info on Document | Expected | Extracted | Failure Mode |
|---|---|---|---|---|
| 01 — Vendor A (AU) | `BSB No: 012-325 - Account No: 837284682` | `012-325-837284682` | `837284682` | Split value — BSB ignored |
| 11 — Vendor B (SG) | Two lines: `Bank Account Number: 259-1113-05-6 (USD)` and `...00-0 (SGD)` | Both accounts with currency | First account only, no currency | Single value + dropped label |
| 12 — Vendor C (SG) | Two lines: `Account No.: 101-346-591-1 (SGD)` and `...987-5 (USD)` | Both accounts with currency | First account only, no currency | Single value + dropped label |

**Root cause analysis:**
- The original prompt gives no instruction on multi-value handling → model defaults to first match
- No instruction to include currency labels → model strips qualifiers
- No instruction to combine BSB + Account → model only returns what matches "Account Number"
- The AU BSB format is structurally different from SG multi-account format → one prompt can't elegantly handle both

**Pattern classification (per Section 6):**
- **Pattern A — Multi-value with dropped labels** (docs 11, 12): Common across SG vendors with multiple currency accounts → global query candidate
- **Pattern B — Value concatenation** (doc 01): Structurally unique to AU invoices with BSB format → ASQ candidate

**Solution — two-tier approach:**

*Global query change (handles the common SG multi-account pattern):*
```
What are the Beneficiary Bank Account Numbers? If the invoice lists multiple
bank account numbers for different currencies (e.g., USD, SGD), return ALL
of them separated by commas, including the currency in parentheses.
Example: 123-4567-89-0 (USD), 123-4567-89-1 (SGD). If only one account
is present, return just that number.
```

*ASQ on Vendor A's cluster (handles the AU-specific BSB+Account pattern):*
```
What is the Beneficiary Bank Account Number? This is an Australian invoice.
Combine the BSB Number and Account Number into a single value in the format
BSB-AccountNumber. For example, if BSB No is 000-111 and Account No is
222333444, return 000-111-222333444.
```

**Rationale for split approach:**
- The multi-currency pattern is common across SG vendors → global query covers all of them
- The global instruction is conditional ("if multiple... return ALL") → low regression risk for single-account invoices
- The AU BSB concatenation is structurally unique → ASQ scopes it to just that vendor's cluster
- Putting BSB instructions in the global query would risk confusing extraction on 45+ non-AU invoices

**Result:** All three documents now extract correctly after import.

**Additional finding — cluster UUID matching on import:**
The cluster UUID in the `.dw` export did not match the cluster ID shown in the CR UI. Despite this mismatch, the ASQ update landed correctly on the target cluster. This confirms the backend matches clusters by fingerprint geometry, not by UUID. Cluster UUIDs in `.dw` exports are regenerated on every export/import cycle and are effectively throwaway identifiers.

---

## 8. Modification Workflow

### 8.1 Standard Process

1. **Identify the problem** — Process test documents, compare expected vs actual extraction results
2. **Export the LI with clusters** — After running extraction, always export the current LI from the Control Room and provide it alongside the extracted results. This export will contain cluster data (trained document fingerprints) that is essential for building the next version — especially for adding ASQ overrides. Without a post-training export, the build script has no cluster files to inject ASQs into. **Remind the user to do this if they provide extracted results without an updated LI export.**
3. **Examine the LI** — Extract the `.dw`, find the relevant field/table, review current search query and any existing ASQ
4. **Collect and classify** — If multiple documents have issues with the same field, follow the batch analysis workflow (Section 6) before making changes
5. **Review source documents** — Before deciding scope or writing any prompt, open the actual PDFs for the failing documents. Understand the layout, field positions, table structure, and any visual ambiguity that might explain the extraction error. See Section 1.6 for what to look for. This step is not optional — writing prompts without seeing the document produces poorly targeted fixes.
6. **Scan truth data for the failing field** — Before deciding global vs ASQ, check the truth data values for that field across all documents. If many vendors share the same expectation, the global prompt may be too narrow. See Section 1.7.
7. **Determine scope** — Is this a global pattern or vendor-specific? Partition into global query vs ASQ, informed by both the source documents and the truth data scan
8. **Draft the prompt change** — Follow patterns from Section 2; use fictional examples; synthesize for all collected patterns
9. **Choose the base version** — See Section 8.1.1 below
10. **Modify the `.dw`** — Update global query and/or add ASQ entries
11. **Increment `learningInstanceVersion`** — Required for update-mode import
12. **Import and test** — Process the problem documents AND baseline documents to verify improvement without regressions
13. **Record observations** — After comparing results, update the field notes file (`aa-da-optimization-field-notes.md`) with anything learned during this iteration: prompts that caused regressions, ASQ patterns that worked or didn't, fingerprint drift issues, truth data inconsistencies, or any other empirical observation worth remembering. Focus on *surprises* — things that behaved differently than expected. Routine wins don't need entries; unexpected failures and non-obvious successes do.

#### 8.1.1 Version-Aware Iteration

When multiple LI versions exist from prior optimization cycles, the next version should not automatically build from the latest. Instead, review what is working and what isn't across versions, then make a deliberate choice about what to carry forward.

**Before building the next version, assess:**

- Which version has the best accuracy for the area you're about to change (e.g., table extraction, a specific field)?
- Which version has the best accuracy for areas you're NOT changing (the baseline you need to protect)?
- What specific changes between versions caused regressions? Can those be isolated and avoided?
- Are there improvements in later versions that would be lost if you branched from an earlier one?

**Common scenarios:**

- *Latest version regressed on tables due to a global prompt rewrite, but added valuable field ASQs* — branch from the pre-regression version and selectively re-apply the field ASQs, skipping the prompt rewrite.
- *Latest version is the best overall, with one isolated regression on a single field* — branch from the latest version and fix the regression. No need to go back further.
- *Multiple versions each have different strengths* — branch from whichever version has the strongest foundation for the changes you're planning, and cherry-pick specific improvements from other versions.

The goal is an informed decision, not a rigid rule. Sometimes the latest version is the right base. Sometimes an earlier version is. What matters is understanding why each version performs the way it does before choosing.

### 8.2 `.dw` Modification Checklist

- [ ] If multiple documents have issues with the same field, complete the failure classification table (Section 6.3) before drafting prompts
- [ ] Preserve `id` and `name` (update mode)
- [ ] Increment `learningInstanceVersion` (must exceed current CR version)
- [ ] When adding or enabling fields/columns, complete the field-vs-column assessment (Section 8.3) first
- [ ] Set `isRequired: false` on all added or newly enabled fields/columns (Section 8.4)
- [ ] For date and numeric fields/columns, evaluate whether normalization should be enabled (Section 4A). Set `dataType` to `DATE` or `NUMBER` and `isNormalizationEnabled: true` as appropriate. If enabled, simplify search query prompts by removing redundant format instructions
- [ ] Global query changes: update `field.searchQuery.searchQueryValue`
- [ ] ASQ changes: update entries in cluster file `feedback.adaptiveKeyValues[]` or `feedback.adaptiveTables[]`
- [ ] Set `isDefaultQueryProvided: false` on any ASQ entry with a custom prompt
- [ ] Use fictional data in all prompt examples
- [ ] Test with the problem documents AND a baseline sample of documents where extraction was already correct

### 8.3 Field vs. Column Assessment — Where Does the Data Point Belong?

Before adding or enabling a data point in the LI, determine whether it should be a **form field** (document-level), a **table column** (line-level), or **both**. This decision cannot be made from truth data alone — you must also examine the sample documents.

#### Why This Matters

Truth data is typically delivered as a flat CSV where document-level values and line-level values coexist in the same row. A column like `tax_amount` might appear once per document in the truth data, but that alone doesn't tell you whether it represents a single document-level total or a per-line value that was rolled up. Getting this wrong means the LI will either extract a summary value into a per-line column (returning the same total on every row) or attempt to extract a per-line value as a single form field (returning only the first row's value).

#### Assessment Workflow

```
New data point to add/enable
    │
    ├─ 1. Check the truth data
    │       - Does the value vary across line items within a single document?
    │         YES → likely a table column
    │         NO  → could be either — proceed to step 2
    │
    ├─ 2. Examine the sample documents
    │       - Where does this value physically appear on the document?
    │         ├─ In the line items / detail table (one value per row) → table column
    │         ├─ In the header/footer/summary section (one value per document) → form field
    │         └─ Both (e.g., line-level tax AND a tax total) → may need both
    │       - Is the value always in the same location across different document sources?
    │         If not, consider whether different sources need different treatment
    │
    └─ 3. Decide and document
            - Form field: add/enable in `fields[]`
            - Table column: add/enable in `tables[].tableHeaders[]`
            - Both: add/enable in both locations with distinct prompts
```

#### Example: Tax Amount — Document-Level vs. Line-Level

Consider a truth data CSV with these columns: `tax_rate`, `tax_amount`, `tax_rate_line`, `tax_column`.

From the truth data alone, `tax_amount` and `tax_column` look similar — both contain numeric tax values. You might assume `tax_amount` belongs in the table alongside `tax_column`. But examining the actual invoices reveals the distinction:

| Data Point | Truth Data Column | On the Document | Correct LI Location |
|---|---|---|---|
| Tax total for the whole invoice | `tax_amount` | Summary/footer area: "GST 9%: 2,841.35" | **Form field** (`tax_amount`) |
| Tax amount per line item | `tax_column` | Line items table, Tax column: "1,534.68" | **Table column** (`tax_column`) |
| Tax rate for the whole invoice | `tax_rate` | Summary area: "9.000 %" | **Form field** (`tax_rate`) |
| Tax rate per line item | `tax_rate_line` | Line items table: "10%" | **Table column** (`tax_rate_line`) |

Without looking at the documents, you might add `tax_amount` as a table column. The extraction model would then try to find a per-line tax amount — and on invoices where tax is only shown as a document-level total, it would either return the same total on every line or return nothing.

#### Example: EOB — Paid Amount as Form Field vs. Column

Consider an EOB truth data CSV with columns: `PaidAmount`, `Paid Amount` (in the service line detail). Both contain dollar values. From the truth data alone, these look redundant.

Examining the actual EOBs reveals the distinction:

| Data Point | Truth Data Column | On the Document | Correct LI Location |
|---|---|---|---|
| Total paid for the entire claim | `PaidAmount` | Claim summary section: "Total Paid: $1,245.00" | **Form field** (`PaidAmount`) |
| Amount paid per service line | `Paid Amount` | Service detail table, per-row: "$312.50" | **Table column** (`Paid Amount`) |
| Patient name (one per document) | `Patient Name` | Header area: "Patient: Jane Doe" | **Form field** (`Patient Name`) |
| Procedure code (per service) | `CPT/HCPCS` | Service detail table: "99213" | **Table column** (`CPT/HCPCS`) |

The same confusion arises across document types: on waybills, `Total Weight` (document-level summary) and `Weight` (per-commodity-line column) can look identical in truth data but belong in different LI locations.

**Rule of thumb:** When in doubt, look at the documents. Truth data tells you *what* to extract; the documents tell you *where* it lives.

### 8.4 Setting Fields and Columns as Optional

When adding new fields/columns or enabling previously disabled ones, always set `isRequired: false` (`"isRequired": false` in JSON). This prevents the Validator UI from flagging every document where the value is absent or couldn't be extracted.

**Why this matters:** Required fields that fail to extract generate validation errors that block automated processing. During iterative LI development, this creates noise — every test run surfaces dozens of validation flags for fields where the model is still being tuned, or where the value legitimately doesn't exist on certain document types. Setting fields as optional allows you to focus on extraction accuracy without wading through validation alerts.

**When to promote to required:** Only mark a field as required (`isRequired: true`) after extraction has been validated across a representative set of documents and you've confirmed the value exists on all (or nearly all) documents the LI will process. Even then, prefer optional for fields that are legitimately absent on some document variants (e.g., not all invoices have a PO Number or bank account details).

**In the JSON:**
```json
{
  "isRequired": false,
  "isEnabled": true
}
```

> **Note:** `isRequired` and `isEnabled` are independent. A field can be enabled (extracted) but optional (no validation flag if empty). This is the recommended default state for newly added or enabled fields during development.

---

*Last updated: 09 Apr 2026 — Generalized for all document types: added Section 1A (domain considerations), added non-invoice examples to prompt tiers (Section 2.2), prompt patterns (Section 2.3), and field-vs-column assessment (Section 8.3, EOB example), framed case studies section, clarified "vendor" terminology. Previous: truth data scan (Section 1.7), decision framework (Section 1.2), source document review (Sections 1.6, 8.1), truth data format alignment (Section 1.4a), import guidance (Sections 3.4, 6.5), column-only table ASQ (Section 3.3), normalization/auto-formatting (Section 4A)*
