# F05 · Application settings

**Design approved.** On 2026-12-22 Sineth approved the F05 scope and settings design for implementation in the project conversation. A researcher can choose how ResearchScribe looks and whether startup opens the browser. Both preferences belong to the local application data directory, so opening another project uses the same settings. Pages 16 and 27 of the [approved technical plan](../../../design/researchscribe-technical-plan-v3.pdf) supply the local-session and responsive layout baseline.

## Settings screen

```text
Settings
Applies to this local ResearchScribe workspace.

Appearance
  (●) System   ( ) Light   ( ) Dark

Startup
  [✓] Open the browser when ResearchScribe starts
      When off, the launcher prints a one-time link.

                                  [Save settings]
```

Open **Settings** from the welcome screen or the F04 rail and compact menu. From a saved project, keep its name in the breadcrumb and retain its **Project home** link. Use the same form and stored settings at both entry points.

- **Appearance** defaults to **System**, which follows the device's appearance. **Light** and **Dark** apply to the shell, forms, menus, dialogs and status text after Save succeeds.
- **Open the browser when ResearchScribe starts** defaults to on, matching the existing launcher. A saved change takes effect at the next launch. The existing `--no-browser` flag still prints the one-time link for that launch.
- **Save settings** is available when there are edits. Announce successful saves and show a recovery step if saving fails. Keep the draft visible on failure. For a conflict with another tab, keep the draft until the researcher chooses to reload the saved values.

Stack fields and actions at phone widths. Write status in text, associate errors with their controls, support keyboard use, and preserve visible focus in both themes.

## Integration contract

| Surface | Behavior |
| --- | --- |
| `/#/settings` and `/#/projects/{id}/settings` | Open the same application-wide form. The project-scoped route validates the project and keeps its navigation context. |
| `GET /v1/settings` | Return the saved `appearance` (`system`, `light` or `dark`), `open_browser` boolean and an `ETag` identifying the saved revision. Use the existing local session. |
| `PUT /v1/settings` | Validate both values and require the local session, same origin and the last seen `If-Match` value. Save both preferences atomically. If another tab saved first, return `412` so the researcher can reload the latest version. |
| SQLite | A versioned migration adds one application settings record per data directory with the defaults above. Verify existing project records survive the upgrade. |
| Launcher | Read the saved browser preference from the selected data directory at startup. When settings storage is unavailable, follow the current launch behavior so the workspace recovery screen remains reachable. |

Provider connections, credentials and research data access are managed by their own roadmap features.

## Acceptance and researcher walkthrough

1. Upgrade a test workspace containing saved projects. Verify Settings shows **System** and browser opening on by default, then open an existing project and check its data.
2. Save **Dark** from the welcome screen. Open a saved project and its picker and verify the theme carries across and survives refresh and restart. Save **System** and switch the device appearance to verify the app follows it.
3. Turn browser opening off, stop ResearchScribe and relaunch. Open the one-time link printed in the terminal. Turn the preference back on and verify automatic opening returns. Try `--no-browser` once to verify the temporary override.
4. Open Settings in two tabs. Save a change in the first, then try saving stale settings in the second. Verify the second tab keeps its draft and provides a way to load the saved values. Also verify a storage failure keeps the draft and permits retry after recovery.
5. Open Settings from the desktop rail and from **Menu** at phone width. Use the keyboard to change an option, save, and return to Project home. Check focus and status readability in Light and Dark.

## Verification record

The production build, eleven Python checks and five live Chrome tests passed. The Python suite exercised the F04 database upgrade, validation, session and origin checks, conflicting saves and the launcher override. The F05 browser test verified defaults, recovery from a real storage failure, preservation of a stale draft in a second tab, shared project settings, persistence after restart, the System theme, and navigation and keyboard focus at phone width.

In a separate live walkthrough, I saved Dark and turned off browser opening. After restart, the launcher printed a one-time link and the screen retained both preferences. Turning browser opening back on caused the launcher to invoke the configured browser command on the next run. The walkthrough used Chrome and a test browser command to verify that last launch decision. [Light appearance](settings-light.png) · [Dark appearance](settings-dark.png).

Physical mobile devices, additional browsers and screen readers were outside this verification.

## Acceptance and merge checkpoint

Sineth confirmed final approval after testing the implemented settings. GitHub confirmed [PR #6](https://github.com/sinsankio/researchscribe/pull/6) merged on 2026-12-22 at `28e80e6ae87e2103c7cfdc141209b2df28c39033`. All four GitHub checks passed.

Local main was fast-forwarded to the same two-parent merge commit. The production build, three foundation tests, eight integration tests, and five live Chrome tests passed on the merged checkout.
