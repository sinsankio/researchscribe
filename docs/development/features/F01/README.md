# F01 · Application bootstrap and launch

**Design approved.** On 2026-12-21 Sineth approved the F01 scope and welcome screen for implementation in the project conversation. A researcher starts ResearchScribe from the repository root, opens a local browser session and can tell whether the application and its local storage are ready. Project creation begins in F02. Dashboard, workspace navigation, settings and provider connections follow in their own features.

## Launch contract

After the documented dependency setup and Vite build, run `uv run researchscribe`. Start one FastAPI/Uvicorn worker on an available loopback port and serve the built React/TypeScript interface and API from the same origin. Open the default browser. If auto-open fails, show a one-time local launch link in the interactive terminal. Ctrl+C stops the server and releases the port.

Exchange the single-use launch token for an HttpOnly, SameSite local session cookie, then remove the token from the browser URL. Validate Host and Origin as applicable. Exclude tokens from routine logs. A reused token or expired session prompts a fresh launch.

Check writable application storage and initialize the SQLite application schema outside the research folder. Repeated starts preserve existing data. F01 reads no research files and requires no external provider. An authenticated GET to `/api/health` returns HTTP 200 with `{"status":"ready","storage":"ready"}` or HTTP 503 with a stable error code such as `storage_unavailable`. The UI offers Retry for recoverable failures. If the server cannot start or the UI build is missing, the launcher prints the corrective step and exits with a failure status.

## Proposed welcome screen

Revision 3 pages 27–28 supply the brand, entry layout and accessibility rules. The following is the proposed first-launch state before a project exists.

~~~text
┌──────────────────────┬────────────────────────────────┬───────────────────────┐
│ RS  ResearchScribe   │ Project home                   │ No folder selected    │
├──────────────────────┼────────────────────────────────┼───────────────────────┤
│ Project home         │ Welcome to ResearchScribe      │ Local storage         │
│                      │ Your research, thoughtfully    │ Ready                 │
│                      │ documented.                    │                       │
│                      │                                │ Research folder       │
│ Execution disabled   │ Local workspace ready          │ No folder selected    │
└──────────────────────┴────────────────────────────────┴───────────────────────┘
~~~

At 1440 px use the 224 px rail, flexible center and 360 px inspector, with 16 px body text on an 8 px grid. Below 1200 px collapse the rail to an RS home control named “ResearchScribe home” and expose status details in a drawer. Below 760 px stack storage and access beneath the welcome message. Project name, entry-mode cards and Continue arrive with project creation.

During startup the status reads “Checking local workspace…”. On storage failure it reads “Local storage unavailable” and shows the corrective instruction and a Retry button at the bottom right. Retry repeats the live check. Use text alongside color, polite status announcements, visible focus and 44 px touch targets. Closing the drawer returns focus to its trigger.

## Acceptance and researcher walkthrough

1. From a clean checkout, follow the documented setup and launch command. A local browser opens at the branded welcome screen and reports ready after the storage check.
2. Refresh, stop with Ctrl+C, then relaunch against the same data directory. The session can be re-established, storage reopens and no project or research-folder selection appears.
3. Launch with an unwritable test data location. Verify the visible remedy, restore write access and retry. Separately remove the test build and verify the terminal identifies the build command needed.
4. Verify that an unauthenticated request cannot read readiness, a consumed launch link cannot establish another session, and the server listens only on loopback.
5. Exercise desktop, collapsed-rail and narrow layouts with keyboard navigation. Check readable status, drawer focus return and Retry behavior.

The implementation PR should include automated API, launcher and UI checks, an actual browser walkthrough, observed results and any coverage gaps. Researcher final acceptance follows that review.

## Verification record

The production build passed. All three repository checks and both bootstrap integration tests passed. In Chrome the live application recovered from an unavailable storage location after Retry, remained ready on refresh and rejected a consumed launch link. At 1000 px the details drawer opened by keyboard and Escape returned focus. At 390 px storage details appeared inline without horizontal overflow.

A separate Chrome launch at 1440 px showed the full rail, approved tagline, ready status and folder-access details. [Desktop screenshot](welcome.png). Browser verification used the one-time link printed by the launcher. The Python test client emitted a dependency deprecation warning.

## Acceptance and merge checkpoint

Sineth recorded final acceptance in the project conversation with “F01 PR is accepted and merged to remote main.” The conversation gives the decision without details of the researcher's walkthrough. GitHub confirms [PR #2](https://github.com/sinsankio/researchscribe/pull/2) merged on 2026-12-21 at `309e188097c9cb17ba1b1b9bcb3285f801613ade`. Both foundation and bootstrap checks passed for the push and PR.

Local main was fast-forwarded to the same two-parent merge commit and verified clean. The production frontend build, three foundation checks, two bootstrap integration tests and live Chrome walkthrough all passed on merged main. The Chrome walkthrough used the printed launch link. The results cover local launch, storage failure and retry, session refresh, and responsive layouts. Default-browser auto-opening was outside the post-merge walkthrough.
