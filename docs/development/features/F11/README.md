# F11 · Codex connection management

**Proposed for design approval.** F11 adds a **Codex connection** section to Settings. ResearchScribe starts and supervises its own Codex App Server process, checks the installed version, and completes the protocol handshake. It reports whether a Codex account is signed in and which models are available, and lets the researcher sign in, sign out and reconnect.

The [approved technical plan](../../../design/researchscribe-technical-plan-v3.pdf) defines the client on pages 3 and 11: a stdio process, the `initialize` handshake, and account and model checks before any dispatch. Page 16 puts the Codex sign-in in the first-run diagnostic. Page 23 asks for a dedicated App Server profile without ambient credentials. Page 48 keeps human review available when the agent is unavailable.

**What F11 does not do.** F11 connects and diagnoses only. It never starts a thread or turn and never sends project material. Agent analysis stays **Unavailable** until F12 verifies the execution restrictions. Conversation, tasks and forms arrive in F13–F15.

## Proposed interface

The following sample uses fictional values.

```text
Settings

Codex connection                                  Connected
Codex CLI         0.179.0 · tested with this release
Profile           Dedicated ResearchScribe profile
                  Your personal Codex settings, plugins and history are not used.
Account           Signed in with ChatGPT · Plus plan
Models            12 available · default "Sample model"
Last checked      10:15
Agent analysis    Unavailable until execution restrictions are verified

Checking contacts OpenAI for account and model details. No project material is sent.

[Check again]                                      [Sign out]
```

The status reads **Not checked**, **Checking…**, **Connected**, **Signed out**, **Sign-in pending**, **Codex not found**, **Version not tested**, **Codex did not respond** or **Connection lost**. Each status carries a text explanation and one next action:

- **Signed out:** **Sign in with ChatGPT** opens the OpenAI sign-in page in a new browser tab. While the sign-in is pending, the section offers **Cancel sign-in** and updates when the sign-in completes.
- **Codex not found:** install guidance, and the optional `RESEARCHSCRIBE_CODEX_PATH` setting.
- **Version not tested:** the installed and tested versions, side by side. The check still runs so the diagnostic stays useful.
- **Connection lost** and **Codex did not respond:** **Reconnect**.

Status changes are announced politely. Focus stays on the control the researcher used, or moves to the status when that control leaves the page, as in F10. At phone width, the labels stack above their values. The rest of ResearchScribe works whatever the Codex state, so the welcome screen, projects, approvals and activity are unaffected.

## Proposed integration contract

| Surface | Behavior |
| --- | --- |
| Settings | Add the Codex connection section below Appearance and Startup, at both the application route `#/settings` and a project's Settings. |
| Process | Start `codex app-server --listen stdio://` only when the researcher selects **Check**, **Sign in** or **Reconnect**. Keep at most one child process. Stop it when ResearchScribe exits. Find the CLI through `RESEARCHSCRIBE_CODEX_PATH` or `PATH`, and run `codex --version` first. |
| Dedicated profile | Set `CODEX_HOME` to `<data dir>/codex/home` and the working directory to an empty `<data dir>/codex/work`, both owner-only. Pass a minimal environment. Write a minimal `config.toml` with no MCP servers or plugins. Never read or change `~/.codex`. Ask Codex to keep credentials in the OS keyring if the tested version supports that. Otherwise they stay in the owner-only profile directory. The implementation records which case applies. |
| Protocol | Newline-delimited JSON-RPC. Send `initialize` with `clientInfo` (`researchscribe` and its version), then `initialized`, once per process. The client may send only `initialize`, `initialized`, `account/read`, `account/login/start` (`chatgpt` type), `account/login/cancel`, `account/logout` and `model/list`. Any other outgoing method is a programming error and fails its test. Every request from the server, such as an approval or tool call, is declined. Allow 10 seconds for the handshake and each request. |
| Version | Record the tested CLI version, currently 0.179.0, together with the generated protocol schema checked by the contract tests. A different version reports **Version not tested**. |
| `GET /v1/agent/connection` | Return the status, CLI version and whether it was tested, account type and plan, model count and default display name, pending sign-in, last check time, and `agent_analysis: "unavailable"`. Use the existing local session. |
| `POST /v1/agent/connection/check` | Start the process if needed, run the handshake, `account/read` and `model/list`, and return the status. Repeating it is safe. Use the existing Origin and session checks. |
| `POST /v1/agent/connection/login` | Start a ChatGPT sign-in and return its `loginId` and `authUrl`. The browser opens the URL. Cancel with `DELETE /v1/agent/connection/login/{login_id}`. Sign out with `POST /v1/agent/connection/logout`. API-key entry is out of scope, so no secret passes through ResearchScribe. |
| SQLite | Add one `agent_connection` row with the last check time, status, CLI version, account type, plan, model count and default model name. Store no email, token, user ID or raw protocol message. |
| Data boundary | F11 sends no project material and starts no thread or turn. Diagnostics redact paths and identifiers. Settings states what checking contacts. |
| Recovery | Report a crash or closed stream as **Connection lost**. Reconnect starts a new process and handshake. A storage failure keeps the existing storage message. An expired session gets relaunch guidance. |

## Acceptance and researcher walkthrough

1. Launch with `RESEARCHSCRIBE_CODEX_PATH` pointing at a missing file. Settings shows **Codex not found** with guidance. Projects, approvals and activity still work.
2. Launch normally with a new data directory and select **Check**. Expect **Signed out** in the dedicated profile, the CLI version marked tested, and **Agent analysis · Unavailable**. Confirm that `~/.codex` is unchanged.
3. Select **Sign in with ChatGPT** and complete the sign-in yourself in the new tab. Expect **Connected**, your plan type and the available models. Cancel a second, pending sign-in and confirm the status returns to its previous value.
4. Restart ResearchScribe and select **Check again**. The dedicated profile keeps the sign-in. Sign out and expect **Signed out**.
5. End the Codex process while Settings is open. Expect **Connection lost**. Select **Reconnect** and expect the earlier status to return.
6. At desktop and phone widths, operate every action with the keyboard. Each status is understandable from its text, and focus stays in place or moves to the status.

Automated checks will use a scripted stand-in App Server. It records every method the client sends, answers the handshake, account and model calls, sends an unexpected approval request, and can stall or exit. The checks cover the method allowlist, declined server requests, timeouts, version mismatch, crash recovery, profile isolation and the stored fields. They make no network calls. The live walkthrough uses the installed Codex CLI with your own sign-in. I don't enter credentials.
