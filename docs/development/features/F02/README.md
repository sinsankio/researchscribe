# F02 · Research project creation

**Proposed for design approval.** A researcher can name a study and choose whether it is already under way or begins with a question. ResearchScribe saves that choice locally. Both paths start with **No folder selected**, so a researcher can create a project before deciding which evidence to share.

The entry form comes from pages 27–28 of the [approved technical plan](../../../design/researchscribe-technical-plan-v3.pdf) and the [UI handoff](../../../design/researchscribe-ui-handoff-v3.zip). The research brief, document targets and source selection have their own roadmap features. F03 adds the project dashboard, and F04 adds workspace navigation.

## Proposed screen

Extend the F01 welcome screen when the local workspace is ready. Use a required project name and a single keyboard-operable radio group with two full-width cards. Leave the starting point unselected so the researcher makes the choice explicitly.

```text
RS  ResearchScribe │ Project home                   No folder selected
───────────────────┼──────────────────────────────────────────────────
Project home       │ Welcome to ResearchScribe      Workspace details
                   │ Your research, thoughtfully    Local storage · Ready
                   │ documented.                    No folder selected
                   │
                   │ Project name
                   │ [                              ]
                   │
                   │ Choose a starting point
                   │ ( ) Connect an ongoing project
                   │     I have notes, results, or a draft.
                   │ ( ) Begin with a question
                   │     I’ll add evidence as the study develops.
                   │
                   │ [Open saved project]  [Create project]
```

**Create project** saves the name and starting point, then opens a minimal project home at a stable URL. Show the saved name, starting point and folder status. **Open saved project** appears when the database contains projects and opens a basic picker with the name and creation date. The picker lets a researcher reopen a project after relaunch. Restoring a prior review becomes applicable when the app supports reviews.

The desktop layout keeps F01's rail and inspector. On narrower screens the details move to a drawer and then below the form, with one action area. Preserve unsaved values when opening or closing the drawer or picker. Use visible focus, field-linked errors and a polite status announcement. During a save, disable submission and show **Creating project…**. On a recoverable failure, retain the entered values and allow retry.

## Proposed integration contract

| Surface | Behavior |
| --- | --- |
| `POST /v1/projects` | Accepts `name` and `entry_mode` (`ongoing` or `question`). Returns `201` and the project record. Authenticate with the F01 local session and require the same origin for the write. |
| `GET /v1/projects` | Lists saved project summaries for the picker using the F01 local session. Return projects newest first. |
| `GET /v1/projects/{id}` | Returns the saved project for its home screen or `404` for an unknown ID, after checking the local session. |
| SQLite | Add a `projects` table using a versioned migration that preserves existing F01 databases. Store a generated ID, trimmed name, entry mode and creation timestamp. Allow repeated display names since the ID identifies the project. |
| Validation and retries | Reject blank names and names over 120 characters after trimming. Report invalid inputs next to the relevant field. Use an `Idempotency-Key` generated for each intended save and kept when retrying the same payload. Store the key with the project in one transaction. Repeated requests with the same key and payload return the original record. Reusing a key with a changed payload returns `409`. Storage errors return a recoverable error without a partial project. |

Project creation writes application metadata to the existing local data directory. The form has no file-access control and triggers no research-code execution or provider call.

## Acceptance and researcher walkthrough

1. Launch with the merged F01 instructions. On a fresh data directory, verify the welcome form appears after local storage is ready.
2. Try saving with an empty or whitespace-only name, an overlong name, and no starting point. Verify the form identifies the field and preserves the other input.
3. Create one project with each starting point. Each opens a home that shows the saved name and mode with **No folder selected**. Restart against the same data directory and reopen both from the picker.
4. Exercise slow and interrupted saves. Verify repeated submission of the same request opens the original project and leaves a single saved row. Make storage temporarily unavailable and confirm the form retains its values and can retry after recovery.
5. Verify the API rejects unauthenticated reads and unauthenticated or cross-origin writes, and that an unknown ID produces a clear missing-project state. Confirm upgrading from F01 preserves existing application metadata.
6. At desktop and phone widths, use the keyboard to select a card, submit the form and open and close the picker. Verify visible focus and that the form stays usable without horizontal scrolling.

The implementation review will include automated migration, API and browser checks, a manual browser walkthrough, observed results and any remaining gaps.
