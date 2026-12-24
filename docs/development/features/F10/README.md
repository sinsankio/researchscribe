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
