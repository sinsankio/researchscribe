# F10 · Activity and progress monitoring

**Design approved.** On 2026-12-24 Sineth approved the F10 design in the Claude Code conversation: “I approve the F10 design, go ahead.” F10 adds **Activity** to the project rail and compact menu. It shows a saved timeline of project changes and updates while the view is open. The [approved technical plan](../../../design/researchscribe-technical-plan-v3.pdf) specifies visible task states on page 12 and replayable events on page 15.

At this stage the activity comes from the existing project, workflow and review commands. Agent tasks will supply queued, running, paused, failed and completed events when task management arrives in F14.

## Interface

The following sample uses fictional reviews and illustrative times.

```text
Orchard / Activity                         Live

Workflow initialized
2 reviews awaiting a decision          [Open approvals]
Next setup step · Choose a document target

Recent activity
10:15  Requirements brief · Thesis · Revision 2 approved
                                          [Open history]
10:10  Requirements brief · Thesis · Revision 2 submitted
                                          [Open review]
10:05  Workflow initialized                [Open phases]

[Load older activity]
```

The summary shows workflow setup and the number of current review candidates awaiting a decision. Count both ready and prerequisite-blocked candidates, with those two counts available in the summary. Historical approvals stay attached to their original revisions. The timeline shows newest entries first and links to the relevant saved revision or project view.

Show **Live**, **Reconnecting…**, or **Connection unavailable** in text. Keep the last loaded activity visible during reconnect, mark it as awaiting refresh, and offer **Reconnect** after a persistent failure. An expired session provides relaunch guidance. Announce connection changes and new-entry counts politely without moving keyboard focus. At phone width, stack the time, event description and action.

## Integration contract

| Surface | Behavior |
| --- | --- |
| `/#/projects/{id}/activity` | Open the activity summary and timeline within the existing shell, with Activity marked current. |
| `GET /v1/projects/{id}/state` | Return a consistent snapshot of workflow setup, current review counts and the latest event cursor. Read the snapshot and cursor together so reconnect can resume from that point. |
| `GET /v1/projects/{id}/activity?before={sequence}` | Return a page of saved events, newest first, and the cursor for the next older page. |
| `GET /v1/projects/{id}/events` | Stream events after a supplied cursor over the existing local session. Resume with the last event ID. If the cursor cannot be replayed, send a reset instruction so the browser reloads the state and timeline. |
| SQLite | Add an event table with a sequence unique and increasing within each project. Write the event in the same transaction as project creation, workflow initialization, candidate submission or a review decision. Replaying a completed command returns its original result and creates no extra event. |
| Payload | Store an event kind, timestamp, project ID, optional target and review/revision references, and a short display summary. Use approved display fields and references. Exclude credentials, private reasoning and manuscript bodies. |
| Recovery and ownership | Check the local session and project ownership on every read. Close streams when leaving the view. Reconnect merges events by project and sequence and refreshes the summary. Missing projects and inaccessible storage get the existing recovery messages. |

The event log starts with the F10 migration. Existing projects keep their saved workflow, review and decision state in the summary. Show **Activity recording began with this upgrade** for those projects. Older records remain available in Approvals and Revision history. The migration preserves their original decision times.

## Acceptance and researcher walkthrough

1. Upgrade an F09 workspace. Confirm existing project, settings, workflow and decision records still load. Open Activity and verify the recording-start notice and the summary match the current records.
2. Create a project and initialize its workflow. Submit fictional review candidates through the existing isolated test fixture, then approve one and request changes on another. Verify each successful change produces one correctly scoped timeline entry.
3. Open Activity in one tab and decide a review in another. Verify the timeline and review counts update while the first tab stays open. Open the event's link and confirm it points to the saved revision.
4. Lose a successful decision response and retry. Verify the event and decision each appear once. Reconnect after several changes and verify no entries are missed or repeated.
5. Load older pages and force a stream reset with an invalid cursor. Verify the timeline reloads and the summary remains consistent. Switch projects and verify the stream follows the selected project.
6. At desktop and phone widths, use the keyboard to load more entries, open a referenced review and reconnect. Verify status is understandable in text and new events preserve focus and reading position.

The implementation review will include transaction, replay and browser checks, plus a live walkthrough using fictional project activity.

## Verification record

The production build passed, along with four repository checks, twenty-two Python checks and twelve Chrome regression tests. Five Python checks are new:

- **Upgrade.** A simulated F09 upgrade keeps the existing settings, workflow, reviews and original decision times. It starts the timeline with one recording-start entry.
- **One entry per change.** Project creation, workflow initialization, candidate submission, approval and change requests each add exactly one entry, scoped to the project. Replaying a create, an initialization or a lost decision response adds none. Feedback text stays out of the event payload.
- **Rollback.** When the event write fails, the project or decision is not saved either.
- **Paging and replay.** Pages of twenty run newest first, with a cursor for the next older page. Replay after a cursor returns exactly the missing events. An out-of-range or malformed cursor returns a reset instruction.
- **Session and project scope.** Each endpoint needs the local session and returns 404 for a project that doesn't exist.

The two new Chrome tests cover:

- A decision in a second tab, which updates the timeline and review counts in the first.
- A dropped stream and blocked retries, ending in **Connection unavailable**, while new entries are written in the meantime. **Reconnect**, operated from the keyboard, restored every missed entry once, in order.
- A client reset, which reloads the timeline.
- An expired session during a reconnect, which shows relaunch guidance.
- Loading older entries from the keyboard at phone width. Focus moves to the first loaded entry.
- Switching projects, after which the stream follows the selected project.

A separate check confirmed that the server stops polling within two seconds after the browser disconnects. Shutdown waits at most one second for open streams.

In a Chrome walkthrough with the fictional sample workspace:

- I opened Activity. It showed **Live**, three reviews awaiting a decision (two ready, one waiting on a prerequisite), and six entries, newest first.
- I approved the sample requirements brief in a second tab. The first tab added the approval entry while it stayed open. Its summary changed to two awaiting and none waiting on a prerequisite, because the approval satisfied the source-scope prerequisite.
- **Open history** opened revision 2 with its saved approval.

Screenshots: [desktop](activity.png) · [phone width](activity-phone.png) · [simulated F09 upgrade](activity-upgrade.png). Playwright captured the screenshots.

**Coverage limits:**
- Chrome could not shrink its window in this desktop session, so phone width was checked by the 390 px Playwright test and screenshot, not in the live walkthrough.
- Physical phone and screen-reader testing were outside this verification.
- In a background tab, Chrome can delay the summary refresh by about a second. The timeline entry itself arrives immediately.
- The upgrade was simulated by removing the event table from a fictional workspace, not by running the F09 release.
- The page title still reads "ResearchScribe · Project home" on every screen. This has been the case since F01 and is outside F10.
