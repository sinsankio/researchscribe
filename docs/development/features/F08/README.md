# F08 · Approval management

**Proposed for design approval.** F07 shows the phase sequence and prerequisites. F08 adds an **Approvals** inbox where the researcher can open a submitted revision, inspect its target and review material, and approve that exact revision or request changes. The [approved technical plan](../../../design/researchscribe-technical-plan-v3.pdf) defines revision-bound decisions on page 10 and the decision API on page 15.

A **review candidate** is the saved version being considered, together with the inputs and preview shown for that version. A decision records the project, target, phase, candidate revision, reviewer and time. F08 records the decision and its outcome. F09 adds revision history and comparison, and later features supply real document targets and the material submitted for review.

## Proposed interface

Open **Approvals** from the workspace rail or compact menu. The inbox shows pending and decided reviews with their target, phase, and revision. A project without submitted reviews displays **No reviews yet**. The following example uses a fictional review for the isolated test workspace.

```text
Orchard / Approvals

Requirements brief
Thesis · Set requirements · Revision 2
Ready for review

Review material
  Saved brief preview
  Supporting inputs for this revision

[Request changes]                    [Approve revision 2]
```

**Approve revision 2** records the approval and shows the saved outcome. **Request changes** opens a feedback field. Submitting a request requires feedback and shows **Changes requested** alongside the revision and saved comment. Both actions use the review shown on screen.

If another tab changes the candidate or records a decision, explain that the displayed review changed and let the researcher load the current version. Preserve typed feedback through a failed save. Loading a newer version requires reading it and submitting a fresh decision. If a prerequisite is missing, display the reason next to the action. On phones, keep the target and revision above the review material and stack the actions below it.

The live implementation walkthrough uses clearly labeled, fictional candidates in a separate local test workspace. Normal project creation leaves the inbox empty until a workflow feature submits a real candidate.

## Proposed integration contract

| Surface | Behavior |
| --- | --- |
| `/#/projects/{id}/approvals` and `/#/projects/{id}/approvals/{review_id}` | Show the project's inbox or open one review in the existing shell. Retain the project context across refresh, browser history and compact navigation. |
| `GET /v1/projects/{id}/reviews` and `GET /v1/projects/{id}/reviews/{review_id}` | Use the existing authenticated local session and verify review ownership by project. Return the current candidate, its decision status, and whether prerequisites permit a decision. Detail includes an `ETag` for the exact revision and decision state displayed. |
| `POST /v1/reviews/{review_id}/decisions` | Use the authenticated same-origin session. Require `If-Match`, `Idempotency-Key`, and an action of `approve` or `request_changes`. Validate feedback for change requests. Return `412` when the displayed version or state is stale, and `409` for blocked prerequisites or a key reused with different input. |
| SQLite | Store immutable review candidates and append decisions bound to one candidate. In one transaction, verify the revision and target-scoped phase prerequisite, record the decision, and save the retry key and result. An identical retry returns the original result even after the review state changes. Existing projects and workflow definitions survive migration. |
| Candidate submission | Register candidates through an internal application command. Test fixtures use the same data contract in an isolated workspace. Review material stays local, and decisions affect the review state without creating jobs. |

## Acceptance and researcher walkthrough

1. Open **Approvals** in a regular project and verify the empty state. In the sample workspace, open a ready review and check the target, phase, revision, and review material.
2. Approve one exact version and request changes with feedback on another. Refresh and reopen both reviews. Verify each saved outcome remains attached to its original revision.
3. Open the same pending review in two tabs. Submit from one tab and verify the other tab reports a stale review and retains its typed feedback. Reload the saved outcome.
4. Simulate a lost successful response and retry. Verify a single decision exists. Exercise a blocked prerequisite, invalid feedback, and a review ID outside the selected project.
5. At phone and desktop widths, verify active navigation, keyboard focus, the feedback field, and readable state and recovery messages.

The implementation review will include the migration and decision API tests plus a live browser walkthrough with both empty and sample inbox states.
