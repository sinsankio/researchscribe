# F06 · Workflow initialization

**Design approved.** On 2026-12-22 Sineth approved the F06 scope and dashboard design for implementation in the project conversation. A researcher can initialize the approved seven-phase workflow from an existing or newly created project's dashboard. Initialization saves which workflow definition the project uses. A **workflow definition** is the ordered set of phase names and identifiers that later features use to track work and approvals.

Page 4 of the [approved technical plan](../../../design/researchscribe-technical-plan-v3.pdf) supplies the seven phases. Page 21 illustrates source intake and research assessment as steps within phase 2. Page 14 assigns phase records to document targets. F06 stores the project-level definition and its initialization date. F16 supplies the thesis or paper target, which later owns its own phase records. F07 and F08 supply phase transitions and researcher decisions.

## Dashboard interaction

```text
Orchard / Project home

Workflow
Not initialized
Set up the seven-phase workflow for this project.

[Initialize workflow]
```

After a successful save, the same card shows the saved state and sequence.

```text
Workflow                                    Initialized
Next setup step  ·  Choose a document target

1  Set requirements
2  Select sources
3  Research
4  Plan the argument
5  Draft and revise
6  Verify
7  Release
```

Orchard is the fictional study from the design handoff. Both F02 starting points show the same workflow. The current project name remains visible, and the workflow card fits the existing desktop and phone layouts. **Choose a document target** is an informational next step. Its control arrives in F16.

While a save is pending, announce **Initializing workflow…** and disable the button. After success, move focus to the saved workflow heading. If the connection or storage fails, show that initialization could not be confirmed and offer a retry. The same retry also works when the first request succeeded and its response was lost.

## Integration contract

| Surface | Behavior |
| --- | --- |
| `GET /v1/projects/{id}/workflow` | Use the existing local session. For a known project, return `not_initialized` or the saved definition version, initialization time and ordered phase list. Opening the dashboard reads the state. |
| `PUT /v1/projects/{id}/workflow` | Require the local session and same origin. Initialize the project once, returning `201` on first save and `200` with the original record on repeat. The server selects the approved definition. |
| SQLite | Add a versioned migration for one workflow row per project, referenced by project ID. Store the definition version and initialization time. Resolve phase keys from the pinned definition so a later definition change leaves existing projects readable. |
| Failure handling | Return `404` for an unknown project, `401` for an expired session, and `503` for a storage failure. Create the row in one transaction so concurrent requests can only produce one record per project. |

Initialization records project setup. Research-file access, phase work, approvals and agent jobs each enter through their own features.

## Acceptance and researcher walkthrough

1. Upgrade a test workspace with an F05 project. Confirm its name, starting point and settings still load, and confirm the workflow card shows **Not initialized**. Creating a new project should show the same initial state.
2. Select **Initialize workflow**. Verify the card shows **Initialized**, the seven approved phases in order, and document-target selection as the next setup step.
3. Refresh and restart against the same data directory. Reopen the project and confirm the saved definition is still present. Switch to another project and verify that initialization belongs only to the first project.
4. Submit initialization from two tabs and retry after a simulated lost response. Verify the server returns one stable workflow record. Simulate a storage failure and verify the UI can recover without showing a false success.
5. Use the keyboard at desktop and phone widths. Verify pending and saved states are announced, focus moves to the saved workflow heading, and the phase list remains readable.

## Verification record

The production build, fourteen Python checks and six live Chrome tests passed. The Python suite verified the F05 database upgrade, preservation of settings and projects, session and origin checks, version pinning, and two concurrent requests returning the same saved row. The F06 browser test exercised a local storage failure, a lost response after saving, retry from the dashboard, reload and restart, and independence between two projects. At phone width the list remained readable without horizontal scrolling.

In a separate Chrome walkthrough I created Orchard through the form, initialized its workflow and refreshed the dashboard. All seven phases and the next setup step were still shown. I created a second study, confirmed it remained uninitialized, then switched back to Orchard and saw its saved workflow. [Initialized dashboard screenshot](initialized-workflow.png).

Local browser verification used Chrome and viewport resizing. Physical phone and screen-reader testing remain outside this verification.

## Merge checkpoint

Sineth confirmed that PR #7 had merged and requested that F07 begin. GitHub confirmed [PR #7](https://github.com/sinsankio/researchscribe/pull/7) merged on 2026-12-22 at `92d0d29f2d0006e86623cbdc2fbf7f3e7e45f635`. All four GitHub checks passed. The conversation records the merge confirmation and request to proceed.

Local main was fast-forwarded to the same two-parent merge commit. The production build, three foundation tests, eleven integration tests, and six live Chrome tests passed on the merged checkout.
