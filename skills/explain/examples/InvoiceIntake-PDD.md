# Process Design Document: InvoiceIntake

*Written from the saved code only (`python3 scripts/explain.py 101627707`). Nothing here comes from how the process was built or run.*

## 1. Purpose and scope

The stored description is "Invoice intake with an exception review form (mock data)." A person submits an invoice (vendor, invoice number, amount, optional purchase order number). The process checks it, and either pays it automatically or stops and asks a person to decide. Every payment is posted and archived; a rejected invoice results in a notice to the supplier.

* **Started by:** the form `StartForm`, request title "Invoice intake".
* **Ends:** every path ends with End (SUCCESS). There is no End with FAIL or CANCEL anywhere in the process.
* **Mock data:** the checking, payment and notice steps are stand-ins for real systems (their comments say "Mock data"). Only the archive step writes anything real: a line in a file on the machine it runs on.

## 2. Inputs (start form `StartForm`)

| Field | Label | Mandatory | Used for |
|---|---|---|---|
| TextBox0 | Vendor | yes | the supplier checked, paid or notified |
| TextBox1 | Invoice number | yes | identifies the invoice in every later step |
| TextBox2 | Amount (USD) | yes | checked against the 10,000 limit; the amount paid |
| TextBox3 | PO number (leave empty if none) | no | an empty value makes the invoice an exception |

The form itself performs no check other than "mandatory"; the amount is text.

## 3. Process overview

Check the invoice (`ValidateInvoice`). If the result is `EXCEPTION`, send a decision form to the person who started the request. If they press **Approve payment**, post the payment and archive the record; if they press **Reject invoice**, tell the supplier. If the result is anything other than `EXCEPTION`, post the payment automatically and archive it.

```mermaid
flowchart TD
  A[Start form: vendor, invoice, amount, PO] --> B[ValidateInvoice]
  B -->|sResult = EXCEPTION| C[Form: ReviewException]
  B -->|otherwise| M[PostMatchedPayment]
  M --> N[ArchiveMatched] --> E1([End SUCCESS])
  C -->|button = Approve payment| P[PostApprovedPayment]
  P --> Q[ArchiveApproved] --> E2([End SUCCESS])
  C -->|any other button: Reject invoice| R[NotifySupplier] --> E3([End SUCCESS])
```

## 4. Step-by-step logic

| # | Step | Kind | Takes | Gives |
|---|---|---|---|---|
| 1 | **ValidateInvoice** "Check the invoice against the purchase order" | API Task `ValidateInvoice` | sVendor ← Vendor; sInvoiceNumber ← Invoice number; sAmount ← Amount; sPoNumber ← PO number | `sResult` (MATCHED / EXCEPTION), `sReason` |
| 2 | **Exception?** | decision | `ValidateInvoice.sResult` equals `EXCEPTION` | which branch |
| 3 | **ReviewException** "Decide on the invoice exception" | Form | pre-filled: Vendor, Invoice number, Amount, "Why it stopped" ← `ValidateInvoice.sReason` | pressed button; comment `TextArea1` |
| 4 | **Approved?** | decision | the button pressed on ReviewException equals `Approve payment` | which branch |
| 5a | **PostApprovedPayment** "Post the payment" | API Task `PostPayment` | vendor, invoice, amount; sApprovalNote = "Approved after exception review: " + the reviewer's comment | `sLine` |
| 6a | **ArchiveApproved** "Archive the payment record" | TaskBot `ArchiveRecord` | sLine ← `PostApprovedPayment.sLine` | archive file written |
| 5b | **NotifySupplier** "Tell the supplier the invoice was rejected" | API Task `NotifyVendor` | vendor, invoice number; sReason ← the reviewer's comment (`TextArea1`) | the notice text |
| 5c | **PostMatchedPayment** "Post the payment" | API Task `PostPayment` | vendor, invoice, amount; sApprovalNote = `AUTO matched` | `sLine` |
| 6c | **ArchiveMatched** "Archive the payment record" | TaskBot `ArchiveRecord` | sLine ← `PostMatchedPayment.sLine` | archive file written |

## 5. Decisions and business rules

**In the process**

| Decision | Condition | If true | Otherwise |
|---|---|---|---|
| Exception? | `ValidateInvoice.sResult` equals `EXCEPTION` (case sensitive) | review form | post and archive automatically |
| Approved? | pressed button equals `Approve payment` (case sensitive) | post and archive | notify supplier |

**Inside `ValidateInvoice`** (checked in this order; the first that applies sets the result and the reason, the rest are skipped)

| Order | Rule | Result | Reason text |
|---|---|---|---|
| 1 | `sPoNumber` equals empty text | EXCEPTION | No purchase order number was quoted on the invoice. |
| 2 | amount (converted to a number) greater than 10000 | EXCEPTION | The amount is above the 10,000 purchase order limit. |
| 3 | `sVendor` equals `Unknown Supplies Ltd` | EXCEPTION | The supplier is not in the vendor master. |
| – | none of the above | MATCHED | (empty) |

The code comment states these three rules "stand in for a PO lookup and a vendor master": they are mock rules, not a real three-way match. The vendor rule is a single hard-coded name.

## 6. Human task: `ReviewException`

* **Assigned to:** `CREATOR` (the person who started the request), not a role or approver group.
* **Form `ReviewForm`, title "Invoice needs a decision":** read-only Vendor, Invoice number, Amount (USD) and "Why it stopped"; one editable field, "Your comment (shown to the supplier if you reject)" (`TextArea1`, optional).
* **Buttons:** **Approve payment** (primary) and **Reject invoice**.
* **Effect:** Approve payment → payment posted with the comment in the approval note, then archived. Any other button (only Reject invoice exists) → the supplier notice is composed with the comment as its reason.

## 7. Automation assets

**ValidateInvoice (API Task)**: "Mock three-way match: stops an invoice with no PO, over the PO limit, or from an unknown vendor." Inputs: sVendor, sInvoiceNumber, sAmount, sPoNumber (all text). Outputs: bSuccess, sErrorMessage, sResult, sReason. It sets bSuccess true, clears the error message, assumes MATCHED, converts the amount to a number, then applies the three rules in section 5. It touches no external system.

**PostPayment (API Task)**: "Mock ERP posting of an approved or matched invoice." Inputs: sVendor, sInvoiceNumber, sAmount, sApprovalNote. Outputs: sConfirmation (`ERP-` + invoice number), sLine (`POSTED <invoice> <vendor> <amount> ref <confirmation> note: <approval note>`), bSuccess, sErrorMessage. The comment says a real build would call the ERP payables API.

**NotifyVendor (API Task)**: "Mock rejection notice to the supplier." Inputs: sVendor, sInvoiceNumber, sReason. Output sMessage = `To <vendor>: invoice <invoice> was not paid. Reason: <reason>`. It only builds the text; the comment says a real build would email it.

**ArchiveRecord (TaskBot, macOS per its description)**: "appends a line to the invoice archive log in Downloads." Input sLine. It reads the system variable `HOME`, sets `sArchivePath` to `<HOME>/Downloads/invoice_archive.log`, and appends sLine (with a timestamp, UTF-8) to that file. Output sArchivePath. It runs on a device as a TaskBot step (execution mode REMOTE).

**StartForm** and **ReviewForm**: see sections 2 and 6.

## 8. Outcomes

| Path | Conditions | What was done | End |
|---|---|---|---|
| Matched | PO given, amount ≤ 10000, vendor not `Unknown Supplies Ltd` | posted with note `AUTO matched`, archived | SUCCESS |
| Exception, approved | any rule 1–3 applies and the reviewer presses Approve payment | posted with the reviewer's comment, archived | SUCCESS |
| Exception, rejected | any rule 1–3 applies and the reviewer presses Reject invoice | supplier notice composed | SUCCESS |

## 9. Exceptions and error handling

* The bots set `bSuccess` and `sErrorMessage`, but **the process never reads them**: no decision follows a step to check whether it worked.
* The process contains no End with a failure status and no error branch. Whether a failed step stops the request depends on a setting that is not in these files.
* `ValidateInvoice` converts the amount text to a number without checking it is numeric; the code shows no handling for non-numeric input.

## 10. Observations

1. **A rejection ends in SUCCESS.** The "Reject invoice" path ends with End (SUCCESS) like a payment does; nothing in the code marks the request as rejected.
2. **The decision goes to the person who started the request**, who may also be the person who submitted the invoice. The code has no separation of duties or approver role.
3. **An empty rejection comment produces a notice ending "Reason: "** : `NotifySupplier` passes the optional comment straight through with no default text.
4. **Every business rule is mock data**: one hard-coded vendor, a fixed 10,000 limit, an empty-PO test. A real vendor master or PO lookup is not present.
5. **Mock results are not stored anywhere** except the archive line; `sConfirmation` is computed but not used by a later step.
6. **The archive step is operating-system and device specific** (a macOS TaskBot writing under the home folder's Downloads); on another machine the path differs.
7. **Not determinable from the code:** who the approvers are, the real ERP, the supplier's contact address, service levels, and what happens to the request when a step fails.

## 11. Evidence

Process `Automation Anywhere\Bots\Claude\InvoiceExceptions\InvoiceIntake` (id 101627707). Read: StartForm, Dependencies\ReviewForm, Dependencies\ValidateInvoice, Dependencies\PostPayment, Dependencies\NotifyVendor, Dependencies\ArchiveRecord (ids 101627706, 101627955, 101627704, 101627705, 101627953, 101627954).

## 12. Recommendations

*Items marked (code) rest on a line of the evidence pack; items marked (assumption) describe what such a process probably has around it and need the owner's confirmation.*

**Fix first**
1. (code) A rejected invoice ends with End (SUCCESS). End it with CANCEL (or FAIL) so the request status shows the rejection and reports can count it.
2. (code) An empty rejection comment sends the supplier "Reason: ". Make the comment mandatory when Reject invoice is pressed, or default the reason text in `NotifyVendor`.
3. (code) The reviewer is the person who started the request. Assign the form to an approver role so the submitter cannot approve their own exception.

**Make it sturdier**
4. (code) Nothing reads `bSuccess` or `sErrorMessage`. Add a decision after each API Task and TaskBot step and an End (FAIL) branch with a notice to the owner.
5. (code) `ValidateInvoice` converts the amount without checking it is a number. Check it first and route a non-number to the exception form.
6. (code) The rules are mock data (one vendor name, one 10,000 limit). Replace them with a purchase-order lookup and the vendor master, and keep the limit in a configuration value rather than in the bot.
7. (code) `ArchiveRecord` is a macOS-only TaskBot writing under Downloads. Archive to a shared location or a database so it runs wherever the process runs.

**Where an AI Skill would help**
8. (assumption) Invoices usually arrive as PDFs or emails, but this process asks a person to type vendor, number, amount and PO. An AI Skill (or Document Automation) that extracts those four fields from the attachment would replace the start form's typing; a person only confirms. Inputs: the document text; outputs: `sVendor`, `sInvoiceNumber`, `sAmount`, `sPoNumber`.
9. (code) The reviewer's comment goes straight into the supplier notice. A skill that drafts a polite, consistent rejection message from the reviewer's short note would fix the blank-reason problem and the tone.

**Where an AI Agent would help**
10. (code) Exceptions are judged by three hard-coded rules and then by a person. An agent with tools for a PO lookup, the vendor history and a duplicate-invoice check could attach a recommendation and the evidence to the `ReviewException` form, so the person decides faster. Keep the approve/reject decision with the person, as now. A plain rule is enough for the matched path; do not put an agent there.

**Before and after this process**
11. (assumption) Before: invoices probably arrive by email or from a supplier portal. Start the process from an email trigger or a work queue item rather than a typed form, and pass the source document along.
12. (assumption) After: the posted payment is a stand-in for an ERP posting. The real ERP reference, the archive record and the supplier notice should feed whatever reports on payables and the audit trail; confirm which system owns each.

| Recommendation | Why | Type | Effort |
|---|---|---|---|
| End a rejection with CANCEL; mandatory comment (1, 2) | rejection ends SUCCESS; blank reason | fix | small |
| Check `bSuccess` and add a FAIL branch (4) | no step result is read | sturdier | medium |
| Approver role instead of CREATOR (3) | submitter approves own exception | fix | small |
| Replace mock rules with PO and vendor lookups (6) | everything is mock data | sturdier | large |
| Extract invoice fields with an AI Skill (8) | typed input; documents are the likely source | skill | medium |
| Agent that prepares the exception review (10) | three hard-coded rules then a person | agent | medium |
| Email or queue trigger; connect the ERP and archive (11, 12) | process only starts from a typed form | upstream, downstream | large |
