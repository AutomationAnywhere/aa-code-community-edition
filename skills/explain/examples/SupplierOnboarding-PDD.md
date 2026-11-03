# Process Design Document: SupplierOnboarding

*Written from the saved code only (`python3 scripts/explain.py 101627733`). Nothing here comes from how the process was built or run.*

## 1. Purpose and scope

The stored description is "Supplier onboarding: screening, an AI risk agent and a person's decision, then one record write (mock data)." Someone requests a new supplier (name, tax id, contact email, country, what they will supply). The process screens it. A clean supplier is written to the vendor master and announced. A supplier that the screening stops is assessed by an AI agent, then a person decides: approve (the supplier joins the same record-writing path as a clean one) or reject (the supplier is told).

* **Started by:** the form `StartForm`, request title "Supplier onboarding".
* **Ends:** a written supplier ends with End (SUCCESS); a rejected supplier ends with End (CANCEL). There is no End with FAIL.
* **Mock data:** screening, the record write, the notices, the sanctions check and the credit check are stand-ins (their comments say "Mock data"). Nothing is written to a real system.

## 2. Inputs (start form `StartForm`, titled "New supplier")

| Field | Label | Mandatory | Used for |
|---|---|---|---|
| TextBox0 | Supplier name | yes | screened, assessed, shown to the reviewer, stored, announced, named in the rejection email |
| TextBox1 | Tax id (leave empty if none) | no | an empty value stops the supplier for review; stored on the record |
| TextBox2 | Contact email | yes | stored on the record; the portal login; the rejection email's address |
| TextBox3 | Country | yes | screened, assessed, shown to the reviewer, stored |
| TextArea0 | What will they supply? | no | not used by any step |

The form performs no check other than "mandatory".

## 3. Process overview

`ValidateSupplier` screens the supplier. If its `sResult` equals `REVIEW`, the AI agent `SupplierRiskAgent` (step `AssessRisk`) screens and rates it, a form (`ReviewSupplier`) shows the person the reason and the agent's assessment, and their button decides. **Approve supplier** sends the process to `CommitSupplier` with a Go to; **Reject supplier** composes a rejection email and ends (CANCEL). If `sResult` is anything else, `CommitSupplier` runs directly. After `CommitSupplier`, two steps run in parallel (a note to purchasing and a portal login), and the process ends (SUCCESS).

`CommitSupplier` is written once in the process. The review path reaches it with a Go to rather than a second copy of the step.

```mermaid
flowchart TD
  A[Start form] --> B[ValidateSupplier]
  B -->|sResult = REVIEW| C[AI Agent: AssessRisk]
  B -->|otherwise| M[CommitSupplier]
  C --> D[Form: ReviewSupplier]
  D -->|button = Approve supplier| G{{Go to CommitSupplier}}
  G -.-> M
  D -->|any other button: Reject supplier| R[NotifyRejection] --> E2([End CANCEL])
  M --> S{In parallel}
  S --> P1[NotifyBuyer]
  S --> P2[ProvisionPortal]
  P1 --> J[both finished]
  P2 --> J
  J --> E1([End SUCCESS])
```

## 4. Step-by-step logic

| # | Step | Kind | Takes | Gives |
|---|---|---|---|---|
| 1 | **ValidateSupplier** "Screen the supplier" | API Task `ValidateSupplier` | sSupplier ← Supplier name; sTaxId ← Tax id; sCountry ← Country | `sResult` (CLEAN / REVIEW), `sReason` |
| 2 | **Needs review?** | decision | `ValidateSupplier.sResult` equals `REVIEW` | which branch |
| 3 | **AssessRisk** "Assess the supplier's risk" | AI Agent `SupplierRiskAgent` | sSupplier ← Supplier name; sCountry ← Country; sReason ← `ValidateSupplier.sReason` | `sAssessment` |
| 4 | **ReviewSupplier** "Decide on the supplier" | Form | pre-filled: Supplier, Country, "Why it stopped" ← `sReason`, "Risk agent's assessment" ← `AssessRisk.sAssessment` | pressed button; comment `TextArea2` |
| 5 | **Approved?** | decision | the button pressed on ReviewSupplier equals `Approve supplier` | which branch |
| 6 | **Go to CommitSupplier** | Go to | none | the process continues at step 8 |
| 7 | **NotifyRejection** "Tell the supplier they were not approved" | API Task `NotifyRejection` | sSupplier, sEmail ← Contact email; sReason ← the reviewer's comment (`TextArea2`) | `sMessage` |
| 8 | **CommitSupplier** "Write the supplier record" | API Task `CommitSupplier` | sSupplier, sTaxId, sEmail, sCountry ← the start form | `sRecordId` |
| 9a | **NotifyBuyer** "Tell purchasing" (branch Purchasing) | API Task `NotifyBuyer` | sSupplier; sRecordId ← `CommitSupplier.sRecordId` | `sMessage` |
| 9b | **ProvisionPortal** "Create the portal login" (branch Portal) | API Task `ProvisionPortal` | sSupplier, sEmail; sRecordId ← `CommitSupplier.sRecordId` | `sPortalUser` |

Step 8 reads only the start form, so it receives the same values whichever path reached it. Steps 9a and 9b run in parallel; the End after them runs once both have finished.

## 5. Decisions and business rules

**In the process**

| Decision | Condition | If true | Otherwise |
|---|---|---|---|
| Needs review? | `ValidateSupplier.sResult` equals `REVIEW` (case sensitive) | agent, then form | `CommitSupplier` |
| Approved? | pressed button equals `Approve supplier` (case sensitive) | Go to `CommitSupplier` | `NotifyRejection`, End (CANCEL) |

**Inside `ValidateSupplier`** (the three rules run in this order; a rule that applies sets REVIEW and its reason, and a later rule that applies replaces an earlier reason)

| Order | Rule | Result | Reason text |
|---|---|---|---|
| 1 | `sSupplier` equals `Shell Holdings Ltd` | REVIEW | The supplier name is on the internal watch list. |
| 2 | `sCountry` equals `Freedonia` | REVIEW | The supplier is registered in a high-risk country. |
| 3 | `sTaxId` equals empty text | REVIEW | No tax id was provided. |
| – | none apply | CLEAN | (empty) |

The code comment calls these "mock" rules standing in for a vendor master and screening service.

**Inside the agent's tools**

| Tool | Rule | Result |
|---|---|---|
| `CheckSanctions` | supplier equals `Shell Holdings Ltd` | `sMatch` POSSIBLE, "The name matches an entry on the restricted list." |
| `CheckSanctions` | country equals `Freedonia` (checked after the name; replaces the detail) | `sMatch` POSSIBLE, "The country is on the restricted list." |
| `CheckSanctions` | neither | `sMatch` NONE, "No match on the restricted list." |
| `CheckCredit` | supplier equals `Shell Holdings Ltd` | `sRating` C, "Recently formed with no payment history." |
| `CheckCredit` | anyone else | `sRating` A, "Strong payment history." |

## 6. The AI agent: `SupplierRiskAgent` (step `AssessRisk`)

* **Assigned to:** the team `Claude Test Team` (a team named in the step, not the requester).
* **Goal:** "Assess a new supplier that the automatic checks stopped, so a person can decide quickly." Role: a supplier risk analyst who gives a short recommendation to the person who decides.
* **Model connection:** `AIAE - Agents` (Automation Anywhere, claude-sonnet-4.5).
* **Receives:** sSupplier, sCountry, sReason. **Returns:** `sAssessment`, "Three short lines for the reviewer: Recommendation, Sanctions, Credit."
* **Tools:** `CheckSanctions` ("Screens a supplier name and country against a restricted list. Run first."), `CheckCredit` ("Looks up the credit rating (A, B or C)... Run after the screening."), and a human-in-the-loop tool (the agent can ask a person for help).
* **What its prompt tells it to do:** run `CheckSanctions`, then `CheckCredit`; say so rather than guess if a tool reports `bSuccess` false; recommend REJECT if the sanctions check says POSSIBLE or the credit rating is C, otherwise APPROVE; fill in `sAssessment` as exactly three short lines (Recommendation, Sanctions, Credit) under 400 characters and finish with the SUCCESS end state. It states a person makes the final decision and it only advises, and it tells the agent not to ask a human for help.
* **Use of its result:** only the reviewer's screen. No step tests the recommendation; the Approved? decision reads the person's button.

## 7. Human task: `ReviewSupplier`

* **Assigned to:** `CREATOR` (the person who started the request).
* **Form `ReviewForm`, title "Supplier needs a decision":** read-only Supplier, Country, "Why it stopped" and "Risk agent's assessment"; one editable field, "Your comment (sent to the supplier if you reject)" (`TextArea2`, optional).
* **Buttons:** **Approve supplier** (primary) and **Reject supplier**.
* **Effect:** Approve supplier → Go to `CommitSupplier`; the comment is not used. Any other button (only Reject supplier exists) → `NotifyRejection` with the comment as the reason.

## 8. Automation assets

**ValidateSupplier (API Task):** "Mock supplier screening: stops a supplier with no tax id, from a high-risk country or on the watch list." Inputs sSupplier, sTaxId, sCountry; outputs sResult, sReason, bSuccess, sErrorMessage. Assumes CLEAN with an empty reason, then applies the three rules in section 5.

**CommitSupplier (API Task):** "Mock vendor master write; the one place a supplier record is created." Inputs sSupplier, sTaxId, sEmail, sCountry; output sRecordId = `SUP-` + the supplier name. Its comment: "A real build would insert the row here, once." Only sSupplier is used; the other inputs are not read.

**NotifyRejection (API Task):** "Mock rejection email to the supplier." Output sMessage = `To <email>: <supplier> was not approved as a supplier. <reason>`. It composes text only.

**NotifyBuyer (API Task):** "Mock note to the purchasing team that a supplier is approved." Output sMessage = `Purchasing: <supplier> is approved (record <id>). Orders can be raised.`

**ProvisionPortal (API Task):** "Mock creation of the supplier's portal login." Output sPortalUser = the contact email.

**CheckSanctions, CheckCredit (API Tasks, the agent's tools):** see section 5.

**StartForm, ReviewForm:** see sections 2 and 7.

## 9. Outcomes

| Path | Conditions | What was done | End |
|---|---|---|---|
| Clean | none of the three rules applies | record written; purchasing noted and portal login created in parallel | SUCCESS |
| Review, approved | a rule applies; reviewer presses Approve supplier | agent assessment, then the same record write and parallel notices via Go to | SUCCESS |
| Review, rejected | a rule applies; reviewer presses Reject supplier | agent assessment, rejection email composed | CANCEL |

## 10. Exceptions and error handling

* The API Tasks set `bSuccess` and `sErrorMessage`, but **the process never reads them**. No decision follows a step to check whether it worked.
* The only instruction for a failing agent tool is in the agent's prompt (report the failure in `sAssessment`).
* No End has a FAIL status and there is no error branch. Whether a failed step stops the request depends on a setting not in these files.

## 11. Observations

1. **One reason is shown.** When several rules apply (name on the watch list *and* no tax id), the later rule replaces the earlier reason, so the reviewer and the agent see only "No tax id was provided." and not the watch-list match.
2. **The Go to keeps the write single.** `CommitSupplier` exists once; the review path reaches it by name. Both paths pass it the same start-form values, so it cannot depend on the form or the agent.
3. **The reviewer's comment is lost on approval.** It reaches only the rejection email. `CommitSupplier` stores nothing about who approved or why.
4. **The decision goes to the person who started the request**, who also entered the supplier; no separation of duties.
5. **The agent advises, nothing enforces it.** A REJECT recommendation can be overridden by Approve supplier, and no step records the recommendation.
6. **The agent has a human-in-the-loop tool while its prompt says not to use it.** The tool is present; only the prompt discourages it. A human request from the agent would be a second, unplanned human task.
7. **The agent is assigned to a team called `Claude Test Team`.** A real deployment needs the team or role that should run it.
8. **Rejection ends CANCEL**, which marks the request differently from a supplier written; the supplier-facing email is only composed, not sent.
9. **`TextArea0` ("What will they supply?") is collected and never used.**
10. **Every business rule is mock data:** one hard-coded name, one hard-coded country, an empty-tax-id test.
11. **Not determinable from the code:** who the reviewers are, the real vendor master and screening services, the address notices go to, service levels, what happens when a step fails.

## 12. Evidence

Process `Automation Anywhere\Bots\Claude\SupplierOnboarding\SupplierOnboarding` (id 101627733). Read: StartForm, Dependencies\ReviewForm, Dependencies\ValidateSupplier, Dependencies\CommitSupplier, Dependencies\NotifyRejection, Dependencies\NotifyBuyer, Dependencies\ProvisionPortal, Dependencies\SupplierRiskAgent\SupplierRiskAgent, and its tools Dependencies\SupplierRiskAgent\Tools\CheckSanctions and CheckCredit (ids 101627730, 101627731, 101627723, 101627724, 101627725, 101627726, 101627727, 101627732, 101627728, 101627729).

## 13. Recommendations

*Items marked (code) rest on a line of the evidence pack; items marked (assumption) describe what such a process probably has around it and need the owner's confirmation.*

**Fix first**
1. (code) Show every reason, not the last. `ValidateSupplier` overwrites `sReason` with each rule that applies, so the reviewer and the agent never see the watch-list match when the tax id is also missing. Append reasons into one text, or return a list.
2. (code) Keep the reviewer's comment on approval. Pass it to `CommitSupplier` (or a log step) so the record says who approved and why; today it reaches only the rejection email.
3. (code) Assign `ReviewSupplier` to an approver role. It goes to CREATOR, so the requester approves their own supplier.
4. (code) Remove the contradiction in `SupplierRiskAgent`: it has a human-in-the-loop tool while its prompt says never to ask a human. Either remove the tool or change the prompt to say when to use it. Replace the assigned team `Claude Test Team` with the real one.

**Make it sturdier**
5. (code) No step result is read. Test `bSuccess` after `CommitSupplier` and the notices, and add an End (FAIL) branch with a notice to the owner. A half-finished onboarding (record written, portal login failed) needs a clear status.
6. (code) `CommitSupplier` reads only the supplier name and builds the id as `SUP-` plus the name. Use the tax id and country, check for an existing supplier first, and generate a unique id.
7. (code) `TextArea0` ("What will they supply?") is collected and never used. Use it (it is the best input for the agent) or remove it.
8. (code) The screening rules are mock data (one name, one country, an empty tax id). Replace them with the vendor master and a real screening service.

**Where an AI Skill would help**
9. (assumption) Suppliers usually send onboarding packs (registration certificate, bank letter, W-9). An AI Skill that extracts name, tax id, country and bank details from those documents would replace the typed start form. Inputs: document text; outputs: the five form fields; a person confirms.
10. (code) `NotifyRejection` pastes the reviewer's raw comment into the supplier email. A skill that turns the comment into a polite, standard rejection message would improve the tone and avoid leaking internal notes.

**Where an AI Agent would help**
11. (code) The agent is the right shape here (several lookups, a recommendation, a person decides). Improve it: pass it `TextArea0` so it knows what the supplier will provide, have it return a structured recommendation (APPROVE / REJECT and reasons) as well as the text so the form can pre-select a button, and add tools for the vendor master and adverse-media search. Keep the approve/reject decision with the person.
12. (code) The agent only runs for suppliers the rules stopped. A plain rule is enough for the clean path; do not call the agent there.

**Before and after this process**
13. (assumption) Before: a purchasing request or a procurement form probably starts this. Start the process from that request (an event trigger or work queue item) with the requester and budget owner as inputs, and so remove the retyping.
14. (assumption) After: purchasing is told and a portal login is created, but the supplier is probably also needed by finance (payment terms, bank details) and by the first purchase order. Hand the record id to those processes (a Go to or a nested process) and confirm which system owns the supplier record.

| Recommendation | Why | Type | Effort |
|---|---|---|---|
| Show every reason (1) | later rule overwrites `sReason` | fix | small |
| Approver role; keep the comment on approval (2, 3) | creator approves; comment lost | fix | small |
| Fix the agent's prompt, tools and team (4, 11) | human tool vs prompt; test team | agent | small |
| Test `bSuccess`; FAIL branch (5) | nothing reads step results | sturdier | medium |
| Real vendor master and screening (6, 8) | mock data and weak id | sturdier | large |
| Extract fields from supplier documents (9) | typed form; documents are the likely source | skill | medium |
| Start from the purchasing request; hand off to finance (13, 14) | process starts from a typed form | upstream, downstream | large |
