# F04 · Workspace navigation

**Design approved.** On 2026-12-22 Sineth approved the F04 scope and navigation design for implementation in the project conversation. A researcher can tell which project and section are open, return to its dashboard, or switch to another saved project from the same controls. F04 applies the desktop rail and narrow-screen menu from pages 27–28 and 49 of the [approved technical plan](../../../design/researchscribe-technical-plan-v3.pdf) and the [UI handoff](../../../design/researchscribe-ui-handoff-v3.zip).

## Workspace interface

```text
Desktop
┌──────────────────────┬────────────────────────────────┬────────────────────┐
│ RS  ResearchScribe   │ Orchard / Project home         │ No folder selected │
├──────────────────────┼────────────────────────────────┼────────────────────┤
│ Project home · active│ Orchard                        │ Research access    │
│ Open saved project   │ Project details                │                    │
│                      │ Create another project         │                    │
└──────────────────────┴────────────────────────────────┴────────────────────┘

Compact
┌──────────────────────────────────────┐
│ RS    Orchard / Project home  [Menu] │
├──────────────────────────────────────┤
│ Workspace menu                       │
│ Project home · active                │
│ Open saved project                   │
│ Close                                │
└──────────────────────────────────────┘
```

Orchard is the handoff's fictional study. On desktop, the rail marks **Project home** as the current page and holds **Open saved project**. Below 1200 px, **Menu** opens the same choices in a drawer. At phone widths, research access stays below the content. The compact RS control has the accessible name **ResearchScribe home** and returns to the welcome screen. **Create another project** remains on the dashboard. The welcome screen retains its saved-project picker and form.

Show destinations as their features ship. At F04, **Project home** is the project destination, and **Open saved project** moves between projects using the existing picker. The breadcrumb shows the saved project name and current section. Long names wrap without hiding the menu control. The active page has a visible state and `aria-current="page"`.

Closing the drawer by Escape or **Close** returns focus to **Menu**. Choosing **Open saved project** closes the drawer and opens the picker. Canceling that picker returns focus to **Menu** on compact screens or to the rail action on desktop. Selecting a different project moves focus to the new dashboard heading. Opening and closing the picker on the welcome screen preserves the in-progress project form.

## Integration contract

| Surface | Behavior |
| --- | --- |
| `/#/` or the root URL | Open the welcome screen through the existing F01/F02 flow. |
| `/#/projects/{id}` | Keep existing F02 and F03 links valid. Resolve the selected project and show its dashboard with the matching active navigation state. |
| `/#/projects/{id}/{section}` | Reserve a project-scoped path for sections as they ship. Resolve the project first. An unavailable section on a valid project shows a return link to that project's home. A missing project offers a return to the welcome screen. |
| Navigation state | Derive project and section from the URL, so refresh and browser Back and Forward reproduce the same view. During loading, show a neutral breadcrumb until the route's project is known. |
| Project data | Reuse F02's authenticated project detail and list endpoints, the existing picker, and the current local session. Navigation stays in the browser and uses the saved project ID. |

## Acceptance and researcher walkthrough

1. Open a saved project on desktop. Use the existing launch instructions and create two sample projects if needed. Check that the project name appears above the dashboard, **Project home** is marked current, and **Open saved project** is available from the rail.
2. Switch between two saved projects. Check the address, breadcrumb and dashboard name agree. Refresh the page, then use Back and Forward and verify that each view follows the URL.
3. At tablet and phone widths, open **Menu** using the keyboard. Close it with Escape, reopen it, then open and cancel the project picker. Verify focus returns to the menu trigger and the access panel remains reachable.
4. Try an unavailable section URL for an existing project and follow its recovery link. Try a missing project ID and verify the recovery link leads to the welcome screen.
5. From the welcome form, type a sample name and select a starting point. Open and cancel the picker. Confirm the unsaved name and selection are preserved.
6. Check a long project name at phone width. The breadcrumb should remain readable and the menu accessible without horizontal scrolling.

## Verification record

The production build, eight Python checks and four Chrome tests passed. The F04 test covered existing project links, active-page indication, switching projects, refresh and browser history, recovery from an unavailable section, and preservation of the welcome form. At 1000 px and 320 px it verified that Escape returns focus from both the menu and picker and that a long project name fits without horizontal scrolling.

In a separate walkthrough of the running application, I created two sample projects, switched from the desktop rail, then opened the compact menu and switched again. The breadcrumb and dashboard showed the selected study. [Desktop rail](desktop.png) · [Compact menu](compact-menu.png).

Local verification used Chrome and viewport resizing. Physical phone and screen-reader testing remain outside this verification.

## Acceptance and merge checkpoint

Sineth confirmed final approval in the project conversation. GitHub confirmed [PR #5](https://github.com/sinsankio/researchscribe/pull/5) merged on 2026-12-22 at `a2f81848316cb5abc6ef534b8518b6ac6d146e5e`. All four GitHub checks passed.

Local main was fast-forwarded to the same two-parent merge commit. The production build, three foundation tests, five integration tests, and four live Chrome tests passed on the merged checkout.
