# F03 · Project dashboard

**Design approved.** On 2026-12-22 Sineth approved the F03 scope and dashboard for implementation in the project conversation. F02 saves a project and opens a basic project home. F03 turns that home into a dashboard where the researcher can confirm which study is open, see its starting point and folder access, and switch to another saved study.

The dashboard follows the Project home shell and access summary in the [approved technical plan](../../../design/researchscribe-technical-plan-v3.pdf), pages 27–28, and the [UI handoff](../../../design/researchscribe-ui-handoff-v3.zip). F04 owns navigation across sections. The workflow features supply phase, progress and approval data when those records exist.

## Dashboard design

The dashboard uses the project's name as the main heading. The project details show the original starting point and the stored creation date. The access panel shows whether a research folder is selected and whether project execution is available. At this stage all F02 projects show **No folder selected** and **Disabled**.

```text
RS  ResearchScribe     Project home                       No folder selected
────────────────────┬─────────────────────────────────┬──────────────────────
Project home        │ Orchard                         │ Research access
                    │                                 │ No folder selected
                    │ Project details                 │
                    │ Starting point                  │ Project execution
                    │ Connect an ongoing project      │ Disabled
                    │ Created                         │
                    │ [saved creation date]           │
                    │                                 │
                    │ [Open saved project]            │
                    │ [Create another project]        │
```

Orchard is the fictional study from the handoff. The creation date comes from the saved project and is displayed in the browser's locale. The dashboard reflects the project record. Phase progress, document targets and research activity are introduced with the features that own those data.

- **Open saved project** opens the existing picker. Mark the current project and show the saved dates so the researcher can distinguish entries with the same name. Choosing another study updates the URL and project details, and moves focus to the updated heading.
- **Create another project** returns to the F02 welcome form and focuses its name field. Canceling the picker returns focus to its trigger.
- Keep the desktop rail and right-hand access panel. At tablet widths, put access details in the existing drawer. At phone widths, stack them below the project details. Keep text status, visible focus and the handoff's 44 px touch targets.

## Integration contract

| Surface | Behavior |
| --- | --- |
| `/#/projects/{id}` | Existing F02 project URL becomes the dashboard. Creating, reopening, refreshing and browser Back/Forward resolve the project by ID. |
| `GET /v1/projects/{id}` | Reuse the authenticated F02 response with `id`, `name`, `entry_mode` and `created_at`. Render the saved values for projects created before F03. |
| `GET /v1/projects` | Reuse the authenticated, newest-first list when opening the picker. The picker identifies the current project by ID. |
| Error states | A missing project offers a return to Project home. A storage or network failure offers Retry. An expired session asks the researcher to relaunch. During a switch, show a loading state until the selected project's record is available. |
| Persistence and access | Dashboard reads the existing SQLite records. Creating another project uses the existing F02 form. Folder grants, project configuration and workflow records enter through their own features. |

## Acceptance and researcher walkthrough

1. From the repository root, run `npm --prefix web run build`, then `RESEARCHSCRIBE_DATA_DIR="$(mktemp -d)" uv run researchscribe`. Create two test projects, one from each starting point, or use an existing F02 test workspace. Open each and verify the saved name, starting point and creation date. Confirm **No folder selected** and **Project execution disabled** on both.
2. Switch projects from the dashboard, then refresh and use browser Back and Forward. Verify the address and visible details always identify the same saved project. Try two entries with the same name and verify each opens by its own ID.
3. Choose **Create another project**. Verify focus lands in the F02 name field and the normal creation flow opens the newly saved dashboard.
4. Visit a missing project URL, interrupt an API response, and retry after restoring service. Verify each state provides the relevant recovery action.
5. At desktop, tablet and phone widths, check that the access summary stays reachable and the page fits without horizontal scrolling. Use the keyboard to open and close the picker and verify focus returns to its trigger.

## Verification record

The production build, eight Python checks and all three Playwright Chrome journeys passed. The F03 journey opened two F02-shaped records with the same display name and distinct IDs, forced a failed read while switching, then verified successful retry, browser history, refresh, a missing project, an expired session and focus behavior. At tablet and phone widths the research access summary was reachable without horizontal overflow.

In a separate Chrome walkthrough, I created an ongoing study and a new study through the normal form, switched back to the ongoing study in the picker, and checked the creation date and research access panel on the desktop dashboard. [Desktop screenshot](dashboard.png).

Local verification used Chrome. A full screen-reader audit and other browsers were outside this verification.

## Acceptance and merge checkpoint

Sineth confirmed final acceptance after testing the dashboard, and GitHub confirmed [PR #4](https://github.com/sinsankio/researchscribe/pull/4) merged on 2026-12-22 at `5383f46816a559aeed4e999696a2cd9314b1673c`. All four GitHub checks passed.

Local main was fast-forwarded to the same two-parent merge commit. The production build, three foundation tests, five integration tests, and all three live Chrome tests passed on the merged checkout.
