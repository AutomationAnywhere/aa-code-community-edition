# Automation Anywhere Document Automation — Truth Data Creation Guide

> **Purpose:** Prescriptive procedure for using Claude to create an *initial* truth data file (the expected-extraction "answer key") from a set of sample documents plus a user-supplied field list, optionally on top of a base learning instance (LI).
>
> **Companion files:**
> - `aa-da-learning-instance-reference_v4.md` — `.dw` schema, field/table structure, normalization, ASQ.
> - `aa-da-extraction-optimization-playbook.md` — how the LI then gets tuned against this truth data.
> - `domain-catalog.json` — built-in fields/columns per domain (Invoice, Waybill, Bills of Lading) used for field-to-domain mapping.
>
> **Audience:** Claude (this project), assisting an Automation Anywhere SE/practitioner who is standing up a new POC or extraction use case.
>
> **Non-goal:** Tuning the LI. Truth data is the *measuring stick*; tuning happens later via the optimization playbook. Truth data accuracy is paramount because every accuracy number Claude reports against this dataset is anchored to it — a wrong cell in truth data invisibly poisons every later optimization decision.

---

## 1. Inputs and Outputs

### 1.1 Inputs the user provides

| Input | Form | Required | Notes |
|---|---|---|---|
| **Sample documents** | PDFs in `Learning Instance Assets/documents/` (or attached) | Yes | The corpus the truth data describes. Quality and breadth here determines how representative the truth data is. |
| **Field list** | Spreadsheet (xlsx/csv) **or** described in chat **or** derivable from annotated samples (below) | Yes | The columns of the truth data. May be flat fields, table fields, or a mix. May or may not be aligned with AA built-in domain fields. |
| **SE context / known gotchas** | Stated in chat | **Strongly recommended — ask if not provided** | What the customer is trying to do, what they've already tried, and which fields/layouts have historically broken. See §4.1a for the specific prompts to ask. |
| **Annotated sample documents** | PDFs/images with callouts, boxes, or labels mapping fields → values | **Strongly recommended — ask if not provided** | One or a few representative docs marked up by the customer/SE showing which value on the page maps to which field. Treated as authoritative for the (doc, field) pairs they cover. See §4.1b. |
| **Base learning instance** | Exported `.dw` in `Learning Instance Assets/learning instance export/` | Optional | If provided, Claude treats its fields/columns as authoritative for naming, normalization, and required vs optional. If absent, Claude proposes an LI shape (see §6). |
| **Domain selection** | Stated in chat | Optional | E.g., "Invoice", "Bills of Lading", "User-defined". Defaults to whatever the base LI declares; otherwise Claude asks. |

### 1.2 Output Claude produces

A single `.xlsx` truth data workbook delivered to `Learning Instance Assets/truth data/`, following the conventions in §5. This is the deliverable — do not embed truth data in chat tables and call it done.

---

## 2. Why Truth Data Accuracy Is Paramount

Truth data is the contract everything downstream is measured against:

1. **Every accuracy claim is relative to it.** "Field X improved from 60% to 85%" is meaningless if the 100% reference is wrong.
2. **Wrong truth data hides regressions.** A truth value that matches a bad model output looks like a passing extraction. The bug ships.
3. **Wrong truth data drives wrong fixes.** If the truth says `$8,025.43` but the doc actually says `$8,025.43 CR`, Claude will "improve" the LI by stripping the `CR` — corrupting every other doc that uses that convention.
4. **Truth data is reused across LI versions.** A subtle error written once gets carried through every iteration until someone notices.

The bar is **not "best effort"**. The bar is: *Claude can defend every cell against the source PDF.* If Claude can't, that cell must be flagged for the user before delivery, never silently guessed.

---

## 3. Procedure (High Level)

```
[1] Intake — field list + SE context + annotated samples (ask for any not provided)
       │
[2] Map fields → AA domain (consult domain-catalog.json)
       │
[3] Normalization & format conventions   ──── CHECKPOINT 1 (user confirms field set + format rules)
       │
[4] Per-document deep read (every page)
       │
[5] Per-field value extraction (per doc, with discipline rules in §4)
       │
[6] Cross-document consistency pass
       │
[7] Sanity / arithmetic / referential checks
       │
[8] Compile ambiguity batch                ──── CHECKPOINT 2 (user resolves flags)
       │
[9] Final xlsx write to /truth data/
       │
[10] Deliver + handoff to LI build/tune
```

The two **checkpoint** steps are mandatory. Skipping them is the most common way Claude produces confident-looking but wrong truth data.

---

## 4. Procedure (Detailed)

### 4.1 Step 1 — Intake

Intake covers three things, not just the field list. **If any are missing from the user's initial message, ask for them before going further.** They are inexpensive for the user to provide upfront and dramatically more expensive to recover later through guesswork.

#### 4.1.0 Field list

Read the user-provided field list (spreadsheet or chat) and produce a normalized list:

- Field name (as it should appear in the truth data column header).
- Data type intent: text / date / number / currency / boolean / table.
- Whether it's a **flat field** or a **table column** (table columns belong to a named table — ask the user which one if not obvious).
- Whether the user expects this field to be populated in *every* document or only sometimes.

If the field list came from a spreadsheet, do not assume the column headers are clean — the user may have a row of notes, merged headers, or an example values row. **Read the file, don't just trust its name.**

If no field list was provided but **annotated samples** were, the field set can be inferred from the annotation labels — but still confirm the inferred list back to the user at Checkpoint 1 before treating it as final.

#### 4.1a SE / customer context — ask explicitly if not provided

The SE running the POC almost always knows things about the corpus that aren't visible from the docs alone. This context shapes which fields to be careful about, which docs to expect trouble on, and which "ambiguities" Claude finds during extraction are actually well-known landmines vs. genuine new problems.

If the user hasn't volunteered context, ask before starting:

- **What is this corpus and what is the business use case?** (e.g., "lease reconciliation invoices that AP pays quarterly", "freight bills feeding a TMS").
- **Has the customer attempted automated extraction before?** With what tool, and where did it fail? Specific fields, specific vendors/layouts, specific document types?
- **Known gotchas the customer has already flagged?** Common examples: credits use parens, vendor X uses a non-standard field label, certain docs are addressed to property managers rather than the customer, multiple invoices are sometimes stacked into one PDF, particular pages are rotated.
- **Out-of-scope or edge-case docs in the sample set?** Sometimes the user has knowingly included a doc that "shouldn't" be there but they want to see how the model handles it.
- **Production volume / vendor count expectations?** Not strictly needed for truth data, but it informs whether a sparse field is worth modeling carefully.
- **Anything specific the user wants this LI to nail vs. just to handle?** Priorities for accuracy.

Capture answers in a short summary that goes into the workbook's `_meta` sheet and flows forward into the per-doc deep read in §4.4 and the ambiguity batch in §4.8.

#### 4.1b Annotated sample documents — ask explicitly if not provided

Annotated samples are PDFs (or images) where the customer or SE has marked the document with callouts, boxes, or labels showing which value on the page maps to which field. They are the single highest-leverage input after the docs themselves: they collapse field-to-value ambiguity that would otherwise require multiple Checkpoint 2 round-trips.

If the user hasn't provided annotations, ask:

> "Do you have any sample documents that have been annotated to show which value on the page maps to which field? Even one or two is helpful — it lets me lock in field-to-value mapping for the trickier fields without guessing."

When annotations are provided, treat them as follows:

- **Authoritative** for the (doc, field) pairs they cover. If the annotation points the `Lease ID` callout at `STORE #04657-01`, that's the truth value for that field on that doc — Claude does not second-guess it.
- **Generalizable** to similar layouts in the corpus. An annotation on one vendor's invoice telling Claude that `Tenant Portion` (not `Total Center Cost`) is the column to read also informs how Claude reads other multi-amount-column tables — but Claude should call this out at Checkpoint 1 ("I'm applying this rule to docs X, Y, Z — confirm?") rather than silently extrapolating.
- **Not a substitute for reading the doc.** Annotations show *what* maps to a field, not *every* field on the doc. Claude still needs the deep read in §4.4.
- **Conflict resolution.** If an annotation appears to conflict with the doc's text (e.g., the callout points at one number but the label is for a different field), surface it at Checkpoint 2 — don't try to outsmart the annotator.

Record every (doc, field, value) annotation pair in the working notes; they become the seed truth data and the rest of §4 fills in around them.

### 4.2 Step 2 — Map fields to the AA domain

For each field, decide its identity in the LI:

1. **Built-in match.** Search `domain-catalog.json` for the user's stated domain. If a built-in field exists with matching semantics (not just matching name — e.g., "Vendor" vs "Payee" can be the same field), use the built-in `domainObjectId` and `providerFieldName`.
2. **Custom field.** If no built-in matches, mark as custom (`isCustom: true`, `domainObjectId: ""`). Note this for the LI build step — it does not change the truth data column itself.
3. **Table columns.** Same exercise, but against `tableHeaders` of the table the user wants. If the user hasn't named the table, propose one.

This mapping is recorded as a side artifact (Claude shows it back to the user at Checkpoint 1) — it's not part of the truth data spreadsheet itself, but it's how Claude will name columns and choose normalization.

### 4.3 Step 3 — Normalization and format conventions

Decide the format every value will be written in. This is where most truth data errors are silently introduced.

| Type | Convention to confirm with user |
|---|---|
| **Date** | ISO `YYYY-MM-DD`? Or doc-native string? Must match the format the LI's `normalizationFormat` will output. (See `aa-da-extraction-optimization-playbook.md` §1.4a — truth and normalized output must match exactly.) |
| **Number / currency** | Decimal places, thousands separators, currency symbol included or stripped? Negatives as `-1234.56`, `(1234.56)`, or `1234.56 CR`? Pick one and stick to it across the whole sheet. |
| **Identifiers (lease ID, store #, invoice #)** | Preserve case, leading zeros, and embedded prefixes/suffixes (`#`, `-01`, `L01`). Do **not** "tidy" identifiers. |
| **Addresses** | Single-line vs multi-line. If multi-line, what's the joiner — `\n` or `, `? |
| **Empty** | Distinguish *truly absent on the document* from *not yet captured*. Convention: leave the cell empty for "absent on doc"; never use `N/A`, `-`, or `null` strings unless the user explicitly wants them. |
| **Multi-value fields** | If a doc legitimately has two values for a single field (e.g., two lease IDs), pick one rule — first occurrence, primary, or pipe-delimited — and document it. |

★ **CHECKPOINT 1.** Before any extraction, present back to the user:
- Final field list (with name, type, table membership, required/optional).
- Field → domain mapping (built-in vs custom).
- Format conventions chosen above.
- **Workbook layout preference.** The default layout is one tab per document (see §5). State this explicitly and ask the user to confirm or pick an alternate (e.g., the consolidated `Fields` + per-table-sheet layout in §5.1). This question is mandatory on the *initial* truth-data request for a corpus — don't skip it. On follow-up edits to an existing truth-data workbook, keep whatever layout is already there unless the user asks to change it.
- A short summary of the SE / customer context Claude captured at §4.1a, so the user can correct or extend it.
- Any rules Claude is inferring from the annotated samples and intends to generalize across the corpus — explicitly listed, with the docs it'll be applied to.
- Anything in the user's field list that didn't make sense and needs clarification.

Do not proceed past this checkpoint until the user confirms.

### 4.4 Step 4 — Per-document deep read

For each sample doc:

- **Read every page**, not just page 1. Multi-page docs frequently have the actual numbers on page 2+ (detail breakdowns, signature pages, attached invoices). One lease corpus had a 28-page doc whose summary was on page 1 but where pages 4–28 were *separate underlying invoices* — those are supporting documentation, not the truth data target. Decide which is the target before extracting.
- **Note structural quirks** as you read: multiple invoices stacked into one PDF, sideways/rotated tables, multi-amount-column tables (Total Center / Tenant Share / Other), credit vs charge convention, internal worksheets without identifying header info.
- **Read with the SE context from §4.1a in mind.** If the user told you certain fields or vendors are historically unreliable, those get extra attention here (and end up flagged at Checkpoint 2 even if they look OK at first glance — the user knows things you don't).
- **If this doc has annotations from §4.1b, start there.** Annotated values are the seed; fill in only the unannotated fields by reading. If a field is annotated, do not re-extract it from the page text and silently overwrite — the annotation wins.
- **Capture per-doc context** in a working note (which doc, what's unusual). This becomes the "Notes" you'll need at Checkpoint 2.

If a document doesn't actually fit the use case (e.g., it's an internal worksheet, or it's addressed to a third party rather than the customer), **say so and ask** — don't force-fill its row with empties or guesses. The user may want it excluded, kept as a known-edge-case, or replaced.

### 4.5 Step 5 — Per-field value extraction (discipline rules)

For each (document, field) pair:

1. **Extract from the document, not from inference.** If the field is "Invoice Amount" and the doc shows `($7,054.22)`, the truth value is the credit-formatted value the user chose at Checkpoint 1 — not `$7,054.22` or `-7054.22` if those don't match the convention. Don't compute values that aren't on the page (e.g., don't multiply share % × total to derive the tenant amount unless that's the only place the value can come from *and* the user has agreed).
2. **Disambiguate near-duplicates carefully.** Common traps:
   - **Lease address vs payee/landlord mailing address.** They are usually different. The lease address is the property; the payee address is where the check goes.
   - **Period vs invoice date vs billing date.** A 2024 reconciliation can be billed in 2025 — three different dates that all look "right".
   - **Customer share % vs other tenants' share %.** Multi-tenant docs list everyone's share.
   - **Total center cost vs tenant portion** in multi-amount-column tables.
3. **Preserve the doc's value.** If the doc's identifier is `STORE #04657-01` on page 1 and `STORE #04657L01` on page 2, that's a real ambiguity — flag it (Checkpoint 2), don't pick silently.
4. **Empty means empty on the doc, not "I didn't look hard enough."** Before writing empty for a field that the user expects to be populated, read the doc again specifically for that field.
5. **Watch the credit/negative convention.** A large fraction of real-world reconciliation docs are credits. If the truth data convention is parens for credits, every credit doc must use parens — and every non-credit must not. Mixing these is a frequent silent error.
6. **Tables: row alignment matters.** When extracting line items, the row order in the truth data must match the doc's row order, and "missing" rows should not be quietly dropped — a missing line item changes line counts and breaks per-row comparisons later.

### 4.6 Step 6 — Cross-document consistency pass

After all docs are extracted, audit *across* the sheet, not just within a single row:

- Same field, same format everywhere. (Dates, numbers, credit convention.)
- Identifier formatting is consistent (every Lease ID either keeps or strips the `#`, never some of each).
- Addresses joined with the same separator.
- Empty cells truly mean "absent on doc" and not "I forgot this one".

A column-by-column read often surfaces 5–10 inconsistencies that are invisible row-by-row.

### 4.7 Step 7 — Sanity / arithmetic / referential checks

Where the data permits, verify cross-field relationships before declaring done:

- **Arithmetic.** If the sheet has both Tenant Share % and Total Center Cost and Tenant Amount, spot-check that share × total ≈ amount. Mismatches usually indicate the wrong column was extracted.
- **Sign consistency.** Credits should be paired with the right invoice-amount sign and the right "amount due" semantics.
- **Period vs date consistency.** Invoice Date should not be earlier than the start of the Period it covers.
- **Identifier-to-payee plausibility.** A given Lease ID across multiple docs should correspond to the same payee/store, if the corpus has repeats.
- **Address-to-period plausibility.** Property addresses don't usually move; if the same Lease ID has two different addresses, one is wrong.

These are *spot checks*, not exhaustive proofs. Their purpose is to catch the obvious stuff before the user has to.

### 4.8 Step 8 — Compile ambiguity batch

Build a single consolidated list of every cell Claude is *not* fully confident in:

- Per-cell entries: doc, field, the value Claude chose (or left empty), and *why it's flagged* (e.g., "doc shows two different lease IDs", "amount could be $X gross or $Y net of admin fee", "doc is addressed to a property manager, not to the customer").
- Per-document concerns (e.g., "this doc looks like an internal worksheet — should it be excluded?").
- Per-field-list gaps (e.g., "user asked for Insurance Amount but 4 docs combine CAM + Insurance into one line — split or report combined?").

★ **CHECKPOINT 2.** Present this batch to the user and wait for resolutions before final write. Do not pick the "least bad" answer silently.

### 4.9 Step 9 — Final xlsx write

Apply the user's resolutions, then write the workbook (see §5 for layout) to `Learning Instance Assets/truth data/`. Use the `xlsx` skill — do not hand-roll xlsx generation.

### 4.10 Step 10 — Deliver + handoff

Deliver via `computer://` link. Briefly summarize:
- Doc count and field count covered.
- Any docs excluded at the user's direction.
- Any fields the user opted to keep blank by convention.
- Pointers to the LI build/tune step (`aa-da-extraction-optimization-playbook.md`).

Stop there. Do not proceed to LI changes in the same turn unless the user asks.

---

## 5. Truth Data Workbook Conventions

**The default layout is one tab per document.** Claude follows this unless the user opts otherwise at Checkpoint 1 (§4.3). On the *initial* truth-data request for a corpus, explicitly ask the user to confirm the default or pick an alternate — don't decide silently.

### 5.0 Default layout — one tab per document

Structure:

- **`Legend` sheet (front).** Cell conventions, field-mapping notes, and per-doc context (e.g., known vendor-specific quirks, flattened renderings of broken compression formats). This is the human-readable version of `_meta` from §5.1.
- **`Index` sheet.** A clickable list of every doc tab, with the filename and a one-line summary per row. Internal hyperlinks jump to each doc sheet.
- **One sheet per document.** Sheet name is a short, unambiguous identifier (must be ≤ 31 chars per Excel's limit; pick something derivable from the filename — e.g., `25540 Vendor A #9724`, `4093 Vendor B`, `Vendor C 04657-01`). Each doc sheet contains:
  - **Title row** with the full filename and a one-line summary describing the doc.
  - **Form Fields block** — three columns: `Field`, `Truth Value`, `Notes`. One row per form field, in LI field order. Number-typed cells (currency, decimals) are stored as numbers; text fields as text; blanks for absent values.
  - **Table Line Items block** below the form fields — four columns: `Row #`, `Service Description` (or whatever the table column is named), `Amount`, `Notes`. Lines in source-doc order. If a doc has no table extraction, an italic note ("No table line items defined for this document.") replaces the rows so the empty block isn't ambiguous.
- **First column of every doc sheet identifies the form-field name or row number.** No `Document` join column is needed — the sheet name *is* the join key.
- **Cell conventions** apply on every doc sheet:
  - **Empty = absent on doc.** Never `N/A`, `-`, `null`, or whitespace.
  - **`?` (yellow background)** = truth value not confirmed; flag for the user at Checkpoint 2.
  - **Negative dollar value** = credit/overpayment. Pair with the doc's `Is Credit = Yes` field (or the equivalent boolean) and gold-highlight `Total Amount` and `Is Credit` cells for visual emphasis.
  - **No formulas.** Truth data is data, not a model. Compute once, write the value.

When to pick this layout: corpora where each document has rich per-doc context (multi-vendor, varied layouts, lots of "this doc is weird because …" commentary) and the user is going to scan one doc at a time. This is the common case for lease invoice / CAM reconciliation work.

### 5.1 Alternate layout — consolidated `Fields` + per-table sheets

Use this only if the user explicitly prefers it. It's appropriate when the corpus is large (50+ docs), highly uniform, and the user wants to scan/sort/filter all docs side-by-side.

Structure:

- **One sheet per logical scope.**
  - Sheet `Fields` — flat fields. One row per document. First column is `Document` (exact filename).
  - Sheet `<TableName>` — one sheet per table (e.g., `LineItems`). One row per table-row, with a `Document` column linking back to the doc.
- **First column of every sheet is `Document`.** Use the exact filename (with extension) as it appears in `Learning Instance Assets/documents/`.
- **Header row is row 1, frozen.** No merged headers, no sub-headers, no notes row above the headers.
- **Column order in `Fields`:** `Document`, then fields in the order the user provided them, then any Claude-added fields at the end (with the user's approval at Checkpoint 1).
- **Data types in cells:** dates as Excel date values (so they sort), numbers as numbers (not strings), text as text. Mixed-type columns are not allowed.
- **Empty = absent on doc.** Never `N/A`, `-`, `null`, or whitespace.
- **A `_meta` sheet** captures conventions chosen at Checkpoint 1 (date format, currency format, credit convention, joiners, etc.) so future readers can interpret the data unambiguously. (In the default layout, this lives in the `Legend` sheet instead.)
- **No formulas.** Same rule as §5.0.

### 5.2 Naming alignment with the LI

Regardless of layout: if a base LI is provided, field labels (in the default layout) or column headers (in the alternate layout) should match the LI's `field.name` (or `column.name` for tables) exactly — case and all. The LI build/tune flow joins on these names.

---

## 6. Build-from-Scratch Mode (No Base LI)

If the user has not provided a base LI:

1. At Checkpoint 1, also ask: domain (Invoice / Bills of Lading / Waybill / User-defined), and confirm the field list will become the LI's field set.
2. Produce truth data first (this doc's procedure). Then in a *separate* step (and only when asked), build the initial LI per `aa-da-learning-instance-reference_v4.md`, using:
   - Truth data column headers → field names.
   - Domain mapping from §4.2 → built-in vs custom field decisions.
   - Format conventions from §4.3 → `dataType` and `normalizationFormat`.
   - All fields default to `isRequired: false` for ease of testing (see playbook §1.4 — confirm with user).
3. Truth data is the source of truth; the LI is built to match it, not the other way round.

If the user has provided a base LI:

1. Read the LI's `learningInstance.json`. Inventory its fields, table columns, and normalization formats.
2. Reconcile against the user's field list. Three possible outcomes per field:
   - **In both** — use the LI's name and normalization (truth data column matches).
   - **In LI only** — ask the user whether to include it in truth data.
   - **In user list only** — flag for LI extension at Checkpoint 1.
3. Truth data column names match the LI exactly.

---

## 7. Common Pitfalls (Captured From Real Cases)

These are the failure modes that have actually shown up in a lease invoice corpus and should be specifically watched for on every new corpus:

1. **CREDITs vs charges.** A majority of reconciliation docs can be credits. Mixing parens/no-parens silently across rows breaks downstream.
2. **Multiple invoices stacked in one PDF.** A single PDF may contain a CAM bill and a separate Insurance bill. Pick which one is the truth target *or* add a "doc instance" row per invoice, and document the rule in `_meta`.
3. **Multi-amount-column tables.** Tables with `Total Center / Tenant Share / Garbage / Insurance / RE Tax` columns invite picking the wrong column. Always confirm which column the user wants for "Amount".
4. **Internal worksheets and third-party-addressed docs.** A worksheet without customer-identifying header info, or a bill addressed to a property manager rather than to the customer, has no Lease ID / Store # to extract. Don't fabricate one. Flag the doc.
5. **Lease address vs payee mailing address.** These are usually different. The doc often shows the payee address far more prominently (it's at the top, in the letterhead) — this is the trap.
6. **Identifier formatting drift.** `STORE #04657-01` vs `STORE #04657L01` vs `04657` vs `Store 04657` — pick one canonical form per identifier and apply across the corpus.
7. **Page-1-only reads.** Summary is on page 1, line items are on page 3, separate insurance bill is on page 4. Don't extract from page 1 alone.
8. **Derived values written as if extracted.** If `Tenant Amount = Total × Share %`, and the doc only shows two of those three, do not silently compute the third. Either it's on the doc or it's flagged.
9. **Sideways/rotated detail pages.** OCR may degrade; extracted numbers can be misread. Spot-check rotated pages especially carefully.
10. **Period dates vs invoice dates.** A 2024 reconciliation invoiced in 2025 has both a 2024 period and a 2025 invoice date. Don't conflate them.
11. **Annotations vs. doc text conflicts.** If an annotation callout points at a value that the underlying text or label seems to contradict, do not "correct" the annotation. Surface it at Checkpoint 2 — the annotator may know something Claude doesn't (e.g., the customer's billing system uses a different label than the doc shows).
12. **Over-generalizing one annotation.** A single annotated sample is a strong signal but not necessarily a corpus-wide rule. Confirm at Checkpoint 1 which docs the inferred rule will apply to before extending it.

---

## 8. Definition of Done

Truth data is "done" only when **all** of the following hold:

- [ ] Every sample doc has a row (or is explicitly excluded with reason).
- [ ] Every confirmed field has a column.
- [ ] Format conventions in `_meta` are consistent with every cell in the sheet.
- [ ] No cell has been left "best-guessed" through Checkpoint 2 — every flag is resolved.
- [ ] Cross-doc consistency pass (§4.6) is complete.
- [ ] Sanity checks (§4.7) pass or are explicitly waived.
- [ ] File is saved in `Learning Instance Assets/truth data/` with the layout the user confirmed at Checkpoint 1 (default = one tab per document, §5.0) and the conventions of §5.
- [ ] User has been shown the deliverable via `computer://` link with a brief summary.

If any box is unchecked, the truth data is not yet a usable measuring stick — say so honestly and finish the work.

---

## 9. Handoff to LI Build / Tune

Once truth data is delivered:

- For **build from scratch** — the next step is creating the initial LI (see `aa-da-learning-instance-reference_v4.md`) so the user can export it and run it against the sample docs.
- For **base LI provided** — the next step is the optimization loop (see `aa-da-extraction-optimization-playbook.md`): run the LI on the sample docs, compare extracted output against this truth data, and iterate.

Either way, every accuracy number reported from here on traces back to this file. Treat it accordingly.
