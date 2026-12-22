# F07 · Phase management

**Design approved.** Sineth accepted the F07 scope and Phases design for implementation in the project conversation. F06 saves the sequence of phases for a project. F07 adds a **Phases** view where the researcher can inspect that sequence, open a phase, and see what needs to be in place before work can begin. The [approved technical plan](../../../design/researchscribe-technical-plan-v3.pdf) defines the seven phases on page 4, assigns phase records to document targets on page 14, and shows source intake and assessment within phase 2 on page 21.

A **document target** is the thesis or paper to which phase work and decisions belong. F07 gives initialized projects a phase view before any target exists. F16 supplies actual targets, and F08 handles researcher decisions on phase reviews. Until a target exists, the phase view presents the saved definition and its prerequisites. Project-level browsing leaves phase and approval records untouched.

## Phases interface

```text
Orchard / Phases

Awaiting document target
Choose a thesis or paper target before starting phase work.

Phase                         Prerequisite
1 Set requirements            Select a document target
2 Select sources              Requirements approved
3 Research                    Sources and assessment approved
4 Plan the argument           Research package approved
5 Draft and revise            Argument plan approved
6 Verify                      Assembled manuscript approved
7 Release                     Verification approved
```

Orchard is the fictional study from the handoff. **View phases** on the F06 workflow card opens the overview. The F04 desktop rail and compact menu also offer **Phases**. Each phase name opens a detail page with its purpose, prerequisite, and what the researcher reviews there. In **Select sources**, the details show source-scope review and research assessment as two steps of the same phase.

If the workflow is uninitialized, the overview points to the existing dashboard action. A missing phase offers **Back to phases**. Keep the project name and navigation state visible. At phone widths, stack each phase label and prerequisite. Opening a phase moves focus to its heading, and loading and errors are announced in text.

## Integration contract

| Surface | Behavior |
| --- | --- |
| `/#/projects/{id}/phases` | Open the overview in the existing project shell. Highlight **Phases** in the rail and compact menu. |
| `/#/projects/{id}/phases/{phase_key}` | Open details by a stable key from F06. Refresh and browser Back and Forward follow the URL. An unknown key offers recovery to the phase list. |
| `GET /v1/projects/{id}/phases` | Use the existing local session. Return `workflow_required` before initialization. After initialization return the pinned definition version and ordered phase descriptors, including each predecessor key and prerequisite explanation. Both views consume the same response. |
| Phase readiness | Derive the current blocker on the server. With no document target, return `target_required`. The phase prerequisite model takes decisions for the selected target when those data are available. Each definition version retains its own ordered keys and prerequisite rules. |
| Persistence and recovery | Read the F06 workflow record as the source of truth. Return `404` for a missing project, `401` for an expired session, and `503` for unavailable storage. The UI offers retry for recoverable reads. |

## Acceptance and researcher walkthrough

1. Open **Phases** in a project with no workflow. Follow its dashboard link and initialize through F06.
2. Open the initialized phase overview. Verify all seven phases use the saved order and the view shows **Awaiting document target**.
3. Open **Select sources** and verify that source scope and assessment appear together. Verify each later phase names the relevant preceding review. Reload the detail URL, then test Back and Forward.
4. Open a different project and verify the visible state follows the selected project. Try an unknown phase key and return to its phase list. Simulate a failed read and retry after recovery.
5. At desktop and phone widths, open the phase list from workspace navigation and inspect a phase with the keyboard. Verify focus, active navigation, and readable prerequisites.
6. Use automated fixtures to verify stable keys, prerequisite ordering, and that eligibility uses the approvals supplied for the selected target. The live F07 walkthrough uses real targetless projects.

## Verification record

The production build and sixteen Python checks passed. Contract tests verified session access, the pinned phase order and keys, phase prerequisites, a missing project, and independent eligibility results for thesis and paper approval fixtures. Seven Chrome tests passed, including uninitialized and initialized projects, phase details through refresh and history, recovery from an unknown phase and a failed read, and keyboard navigation at phone width.

In a separate Chrome walkthrough I created Orchard, opened Phases before initialization, returned to the dashboard to initialize, and then inspected **Select sources**. The desktop overview showed the saved sequence and prerequisites. The phone-width detail showed source scope and assessment together. [Desktop overview](phases.png) · [Compact phase detail](phase-detail.png).

The live walkthrough used Chrome with a resized viewport. A physical phone, a screen reader, and real target decisions were outside this verification.

## Merge checkpoint

Sineth confirmed that PR #8 had merged and requested that F08 begin. GitHub confirmed [PR #8](https://github.com/sinsankio/researchscribe/pull/8) merged on 2026-12-22 at `493fc6ec5050fcda84bf3baa2b590a71a1367d3a`. All four GitHub checks passed. The conversation records the merge confirmation and request to proceed.

Local main was fast-forwarded to the same two-parent merge commit. The production build, three foundation tests, thirteen integration tests, and seven live Chrome tests passed on the merged checkout.
