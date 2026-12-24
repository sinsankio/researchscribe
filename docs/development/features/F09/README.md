# F09 · Revision history

**Design approved.** Sineth accepted the F09 scope and revision-history design for implementation in the project conversation. F08 records a decision against the exact candidate you reviewed. F09 adds **Revision history** to that review, so you can open earlier candidates, see the feedback recorded on each one, and compare what changed before deciding on the current revision. Pages 10, 27, and 44 of the [approved technical plan](../../../design/researchscribe-technical-plan-v3.pdf) supply the version comparison, review history, and responsive design baseline.

## Revision history screen

Open **Revision history** from a review in **Approvals**. The history is scoped to that review and shows the same project, target, and phase. The example below is fictional.

```text
Orchard / Approvals / Revision history
Requirements brief · Thesis · Set requirements

Revision 2   Current revision · Ready for review
Revision 1   Changes requested

Viewing revision 2          Compare with [Revision 1]
                           [Compare revisions]

Preview changes
  Removed   Evaluate all recorder conditions.
  Added     Evaluate recorders A and B.

Supporting inputs and saved decisions
```

The newest revision opens by default. Each entry shows its original decision if one exists, including the feedback, reviewer, and decision time. An earlier revision without a decision reads **No decision recorded**. For a review with multiple revisions, comparison defaults to the preceding revision and lets you select another revision of the same review. For a single-revision review, show that revision and put comparison guidance beside it.

The comparison marks added and removed preview lines and shows changes to the title and supporting inputs. It reports when the selected revisions have identical content. Use text labels as well as color, and wrap the comparison into a single readable column on phones. Approvals remain on the current-review page. **Back to review** takes you there.

## Integration contract

| Surface | Behavior |
| --- | --- |
| `/#/projects/{id}/approvals/{review_id}/history` | Keep the Approvals navigation active. Encode the selected revision and comparison in the URL so refresh and Back and Forward restore the same view. |
| `GET /v1/projects/{id}/reviews/{review_id}/revisions` | Return the saved revisions newest first, with their current marker and any decision summary. Validate that the review belongs to the project and use the existing local session. |
| `GET /v1/projects/{id}/reviews/{review_id}/revisions/{revision}` | Return the exact saved title, preview, inputs, and decision for the selected revision. Reject a missing revision or one outside that review. The browser compares two authorized snapshots locally. |
| SQLite | Reuse F08's candidate and decision records, joined by candidate ID. Revision history reads these records. The approval API remains bound to the current pending revision. |
| Recovery | Offer a return to the review if the requested revision is unavailable, a retry for transient failures, and relaunch guidance for an expired session. |

## Acceptance and researcher walkthrough

1. Open a review with at least two fictional saved revisions. Verify the current marker, revision order, and the decision and feedback on each specific revision.
2. Compare two revisions. Verify a preview addition and removal and a change to supporting inputs. Compare two identical snapshots and verify the no-content-changes message. Open a single-revision review and verify its history is still useful.
3. Refresh a selected comparison and use Back and Forward. Confirm the selected revisions and labels follow the address.
4. Try a missing revision and a review link under another project. Verify the available recovery paths. Interrupt a read and retry after recovery.
5. Verify a historical approval remains attached to its original revision after a new candidate appears. Complete a new decision from the current review and confirm the earlier record stays intact.
6. At desktop and phone widths, navigate the list and comparison with the keyboard. Verify added and removed lines are understandable from text and long lines wrap.

## Verification record

The production build, twenty Python checks, and Chrome regression tests passed. The history checks covered project ownership, saved decisions, missing revisions, comparison links, browser history, changed supporting inputs, identical snapshots, and a single-revision review.

In a separate Chrome walkthrough I opened the fictional requirements brief, compared its saved revisions, and confirmed a selected comparison returned after refresh. [Revision history screenshot](history.png).

Chrome viewport resizing covered a narrow layout. Physical phone and screen-reader testing were outside this verification.

## Merge checkpoint

Sineth confirmed that the PR had merged and requested the next feature plan. GitHub confirmed [PR #10](https://github.com/sinsankio/researchscribe/pull/10) merged on 2026-12-24 at `605be6fd83a23f0d73506509b2bc0e1e6bac60a8`. All four GitHub checks passed. The conversation records the merge confirmation and request to proceed.

Local main was fast-forwarded to the same two-parent merge commit. The production build, three foundation checks, seventeen integration checks, and ten live Chrome tests passed on the merged checkout.
