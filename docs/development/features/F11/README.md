# F11 · Agent provider connection management

**Design approved.** F11 adds **Agent providers** to Settings. ResearchScribe can reach an agent through the **Codex App Server** or through **Claude**, and the researcher chooses which one is active. Only one provider is active at a time, and either can be connected and checked whenever it is needed.

The [approved technical plan](../../../design/researchscribe-technical-plan-v3.pdf) defines the Codex client on pages 3 and 11: a stdio process, the `initialize` handshake, and account and model checks before any dispatch. On 2026-12-24 Sineth asked for Claude as a second provider. The plan's agent requirements now apply to both providers: checks before dispatch (page 11), the first-run diagnostic (page 16), the execution boundary (page 23) and recovery (page 48). The [roadmap](../../roadmap.md#agent-providers) records the decision.

**What F11 does not do.** F11 connects, diagnoses and selects a provider only. It never starts a turn, sends a prompt or sends project material. **Agent analysis** stays **Unavailable** for both providers until F12 verifies their execution restrictions. Conversation, tasks and forms arrive in F13–F15, through the same provider interface.

## Design approval

On 2026-12-24 the researcher approved this design in the Claude Code conversation: "I approve the F11 design, go ahead". The approval covers the Anthropic Python SDK for the Claude provider, which was presented with the design as the recommended choice.

## Provider choice for Claude

I propose the **Anthropic Python SDK** (`anthropic`, the Claude API) for the Claude provider.

- **No tools by default.** A Claude API request has no tools unless ResearchScribe defines them. That fits the plan's rule that the agent returns only structured analysis or proposed text, and it gives F12 a boundary it can prove.
- **Model listing.** The SDK lists models (`client.models.list()`), which supplies the model check that page 11 requires.
- **Structured outputs** (`output_config.format`) cover the typed proposals later features need.

The alternative is the **Claude Agent SDK** (`claude-agent-sdk`). It runs the Claude Code CLI as a subprocess with built-in Bash, Read, Write, Edit and web tools, much like the Codex process. Those tools would have to be removed and their absence proven, the same isolation work Codex needs. The SDK has no model listing either.

## Proposed interface

The following sample uses fictional values.

```text
Settings

Agent providers
Active provider   ( ) None   (•) Codex App Server   ( ) Claude
Agent analysis    Unavailable until execution restrictions are verified

Codex App Server                                   Connected
  Codex CLI       0.179.0 · tested with this release
  Profile         Dedicated ResearchScribe profile. Your personal Codex settings are not used.
  Account         Signed in with ChatGPT · Plus plan
  Models          12 available · default "Sample model"
  Last checked    10:15
  [Check again]  [Sign out]

Claude                                              Signed out
  Claude API      Anthropic Python SDK
  Credentials     None found. Run `ant auth login`, or set ANTHROPIC_API_KEY before launching.
  Last checked    10:16
  [Check again]

Checking contacts the provider for account and model details. No project material is sent.
```

**Choosing the active provider:**
- A provider can be made active only after its latest check succeeded. **None** is always available.
- Changing the provider affects no project data.
- Agent features in later releases use whichever provider is active when they start.

**Provider status:**
- Each provider shows one of these statuses, with a text explanation and one next action: **Not checked**, **Checking…**, **Connected**, **Signed out**, **Sign-in pending**, **Not installed**, **Version not tested**, **Did not respond** or **Connection lost**.
- **Codex sign-in:** **Sign in with ChatGPT** opens the OpenAI sign-in page in a new tab. **Cancel sign-in** is available while it is pending.
- **Claude credentials:** ResearchScribe uses the credentials the Anthropic SDK already resolves, from an `ant auth login` profile (a Claude Console account) or `ANTHROPIC_API_KEY`. Settings shows which kind was found, never its value. Claude API requests bill that Console organization, which is separate from a claude.ai subscription.

**Keyboard and layout:** status changes are announced politely. Focus stays on the control that was used, or moves to the status when that control leaves the page. At phone width, the cards stack.

The rest of ResearchScribe works whatever the provider state.

## Proposed integration contract

| Surface | Behavior |
| --- | --- |
| Provider interface | Add `app/adapters/agents/` with one `AgentProvider` interface. F11 needs `check()`, `status()` and `close()`. Each provider adds its own sign-in actions. Later features extend the interface, not the providers' callers. |
| Codex process | Start `codex app-server --listen stdio://` only when the researcher selects **Check**, **Sign in** or **Reconnect**. Keep at most one child process and stop it when ResearchScribe exits. Find the CLI through `RESEARCHSCRIBE_CODEX_PATH` or `PATH`, and run `codex --version` first. |
| Codex profile | Set `CODEX_HOME` to `<data dir>/codex/home` and use an empty working directory `<data dir>/codex/work`, both owner-only. Pass a minimal environment and write a minimal `config.toml` with no MCP servers or plugins. Never read or change `~/.codex`. Use the OS keyring for credentials if the tested version supports it, and record which storage applies. |
| Codex protocol | Newline-delimited JSON-RPC. Send `initialize` with `clientInfo`, then `initialized`, once per process. The client may send only `initialize`, `initialized`, `account/read`, `account/login/start` (`chatgpt`), `account/login/cancel`, `account/logout` and `model/list`. Every request from the server is declined. Each request has a 10-second limit. The tested CLI version, currently 0.179.0, is recorded with its generated protocol schema. |
| Claude client | Add the `anthropic` dependency. Check by constructing the default client and calling `models.list()`, which spends no tokens. Report credential problems from the SDK's typed errors: authentication, permission, connection and rate limit. Record the SDK version and whether `claude-opus-5-5`, the default model for later features, is listed. Send no Messages request in F11. |
| `GET /v1/agent/providers` | Return the active provider, its revision, `agent_analysis: "unavailable"`, and for each provider its status, version, account summary, model count, default model and last check. Uses the existing local session. |
| `POST /v1/agent/providers/{provider}/check` | Run that provider's check and return its status. Repeating it is safe. Uses the existing Origin and session checks. |
| `PUT /v1/agent/active-provider` | Body `{"provider": "codex" \| "claude" \| null}` with `If-Match`, like application settings. Return 409 `provider_unavailable` if the latest check did not succeed, and 412 for a stale revision. |
| Codex sign-in | `POST /v1/agent/providers/codex/login` returns `loginId` and `authUrl`. Cancel with `DELETE .../login/{login_id}`. Sign out with `POST .../logout`. ResearchScribe has no API-key form for either provider, so no secret passes through it. |
| SQLite | Add `agent_settings` (one row: active provider and revision) and `agent_provider_checks` (one row per provider: status, version, account kind, plan, model count, default model, check time). Store no email, token, key, user ID or raw protocol message. |
| Data boundary | F11 sends no project material and starts no turn with either provider. Diagnostics redact paths, identifiers and credential sources. Settings states what a check contacts. |
| Recovery | A Codex crash or closed stream reports **Connection lost**, and **Reconnect** starts a new process. Claude network failures report **Did not respond**, with a retry. An active provider that later fails a check stays selected but is shown as unavailable. A storage failure keeps the existing storage message. An expired session gets relaunch guidance. |

## Acceptance and researcher walkthrough

1. **No providers available.** Launch with `RESEARCHSCRIBE_CODEX_PATH` pointing at a missing file and no Claude credentials. Both providers report a clear status: Codex **Not installed**, Claude **Signed out**. Only **None** can be selected. Projects, approvals and activity still work.
2. **Codex.** Launch normally with a new data directory and check Codex. Expect **Signed out** in the dedicated profile and the CLI version marked tested. Sign in with ChatGPT yourself and expect **Connected**, your plan and the models. Confirm that `~/.codex` is unchanged. Cancel a second sign-in, then sign out.
3. **Claude.** Run `ant auth login` yourself, or set `ANTHROPIC_API_KEY`, then check Claude. Expect **Connected**, the credential kind, the model count and whether `claude-opus-5-5` is available. Remove the credential, check again, and expect **Signed out** with guidance.
4. **Switching.** Make Codex active, then Claude, then None. Each change takes effect after a reload and a restart. Try to activate a provider whose check failed and expect the change to be refused with a reason. Save from a stale second tab and expect a reload prompt.
5. **Recovery.** End the Codex process while Settings is open and expect **Connection lost**, then **Reconnect**. Restart ResearchScribe, confirm the Codex sign-in persists in its dedicated profile, and confirm the active provider is restored.
6. **Keyboard and layout.** At desktop and phone widths, operate every action with the keyboard. Each status is understandable from its text, and focus stays in place or moves to the status.

**Automated checks** make no network calls:
- **Codex:** a scripted stand-in App Server records every method the client sends and answers the handshake, account and model calls. It also sends an unexpected approval request and can stall or exit.
- **Claude:** a local stand-in HTTP server answers the models endpoint, serves authentication and connection failures, and records that no Messages request was made.
- **Coverage:** the method allowlist, declined server requests, timeouts, version mismatch, crash recovery, profile isolation, credential handling, active-provider rules and the stored fields.

The live walkthrough uses the installed Codex CLI and your own Claude credentials. You sign in to both yourself, and I don't enter credentials.

## Decisions made during implementation

- **Codex credentials are kept in a file, not the keyring.** The design said to use the OS keyring if the tested version supports it. Codex 0.179.0 accepts `cli_auth_credentials_store = "keyring"` or `"auto"`, but I could not confirm that its keyring entries are separate for each `CODEX_HOME`. The binary even contains the message "shared direct-keyring storage lacks cross-home coordination". It concerns MCP OAuth tokens, but it points the same way. If they are not, the dedicated profile could read or overwrite your personal Codex sign-in. ResearchScribe therefore writes `cli_auth_credentials_store = "file"`. The credentials stay inside `<data dir>/codex/home`, which only your account can read. Settings says so on the Codex card.
- **"Version not tested" cannot be activated.** An untested Codex version is reported with its version number. ResearchScribe does not start its App Server, so it can't be made active until a tested version is installed.
- **Sign-in opens through a link.** The ChatGPT sign-in page opens from a link on the card, not a pop-up, so the browser's pop-up blocker can't stop it. Only `https://` addresses are shown.
- **Runtime states are not stored.** Checking, a pending sign-in and a lost connection exist only while ResearchScribe runs, layered over the last stored check. A restart ends a pending sign-in.
- **Profile settings are checked.** If Codex reports that it rejected the generated profile settings, the check fails with **Did not respond** instead of running on defaults.

## Verification record

The production build passed, along with 4 repository checks, 33 Python checks and 14 Chrome tests. None of them reach the network: a scripted stand-in replaces the Codex CLI, and a local stand-in server replaces the Claude API.

The 11 new Python checks cover:

- **Session and origin.** Every endpoint needs the local session. Writes need the local Origin. An unknown provider returns 404. Opening Settings starts no Codex process.
- **Codex profile and protocol.**
  - The child process runs in `<data dir>/codex/work` with `HOME` and `CODEX_HOME` set to the dedicated profile, and only `PATH`, `HOME`, `CODEX_HOME` and `LANG` passed through.
  - The profile folders are owner-only, and `config.toml` selects file credentials.
  - The client sends `initialize`, then `initialized`, and nothing outside the allowlist. A model list spread over two pages is counted in full.
  - Sending `command/exec` or `thread/start` is refused before anything is written.
- **Declined server requests.** An approval request from the server gets a JSON-RPC error, and the check still completes.
- **Sign-in.**
  - A completed ChatGPT sign-in shows **Connected** with the plan. The stand-in's email address and user ID never reach storage or the API.
  - The sign-in survives a restart through the dedicated profile. Sign-out returns to **Signed out**.
  - Cancel works, and a wrong sign-in ID returns 404. A failed sign-in is reported, and the provider can't be activated.
- **Codex failures.**
  - A stalled request times out, and the process is stopped.
  - A crash during a check, and a process killed between checks, both show **Connection lost**. The next check reconnects.
  - Rejected profile settings, an untested version (0.180.0) and a missing CLI are each reported. A missing CLI also refuses sign-in.
- **Shutdown.** Stopping the app stops the Codex child.
- **Claude.**
  - With no credentials, no HTTP request is made.
  - An API key, read from `ANTHROPIC_API_KEY`, is sent as `x-api-key`. An auth token, read from `ANTHROPIC_AUTH_TOKEN`, is sent as a bearer token.
  - A missing `ANTHROPIC_PROFILE` is reported without exposing paths.
  - The check reports the model count and whether `claude-opus-5-5` is listed.
  - 401, 403, 429, 529 and an unreachable service each map to their own status.
  - No Messages request is ever sent, and the key never reaches storage or the API.
- **Active provider.**
  - Saving needs `If-Match`. A stale revision returns 412, and a provider whose check did not succeed returns 409.
  - The choice survives a restart. A provider that later fails stays selected and is reported as unavailable.
- **Upgrade.** A schema 5 workspace upgrades to 6 and keeps its projects.

The two new Chrome tests cover:

- **Desktop.**
  - Check, ChatGPT sign-in through the link, and **Connected**. When the sign-in button leaves the page, focus moves to the card's status line. When the sign-in completes while **Cancel sign-in** has focus, the status region announces "Codex App Server: Connected." and focus moves to the status line.
  - Activating Codex, then Claude.
  - A stale second tab, which gets the reload prompt.
  - A killed Codex process, which shows **Connection lost** and then **Reconnect**.
  - A restart that keeps the choice.
  - Claude credentials rejected later, while Claude stays the active provider and is reported as unavailable.
- **Phone width, keyboard only.** With no Codex CLI and no Claude credentials, both cards explain what to do. Focus stays on the button that was used, only **None** can be selected, the cards stack and nothing scrolls sideways.

The existing Settings test now targets the settings form's own status and alerts, because the page has a second status region.

In a Chrome walkthrough with the real Codex CLI 0.179.0 and a temporary workspace:

- **Codex check.** **Signed out** in the dedicated profile, "0.179.0 · tested with this release", and 12 models with the default "GPT-6.3-Astra".
- **Claude check.** **Signed out** with the `ant auth login` guidance. This machine has no Anthropic credentials and no `ant` CLI.
- **Sign-in.** **Sign in with ChatGPT** showed **Sign-in pending** and a link to `auth.openai.com/oauth/authorize`. I did not open it. **Cancel sign-in** returned to **Signed out**.
- **`~/.codex` isolation.**
  - The child process's environment held only the dedicated `CODEX_HOME`. It had 22 files open in the dedicated profile.
  - Its one open file under `~/.codex` was the Codex installation's own `bwrap` helper.
  - `~/.codex` log and model-cache files changed during the walkthrough. Your Codex desktop app, VS Code extension and app-server daemon were running at the same time and each writes there, so timestamps alone could not show which process made the change.
  - To settle it, I traced a real check, sign-in start, cancel and sign-out with `strace -f`, covering file opens, creates, renames, links, unlinks, truncations and new directories in ResearchScribe and the Codex child. Of 3,844 traced calls, none touched `~/.codex` and 153 touched the dedicated profile.
- **Layout fix.** The walkthrough showed the two cards cramped side by side inside the 640 px Settings column. They now stack.

Screenshots: [both providers connected, Claude active](providers-connected-desktop.png) · [Codex sign-in pending](sign-in-pending-desktop.png) · [phone width, dark](providers-connected-phone-dark.png). Playwright captured them with the stand-in Codex CLI and a stand-in Claude API, so all values are fictional.

**Coverage limits:**
- I did not complete a real ChatGPT or Claude sign-in. That needs your own accounts, so steps 2 and 3 of the walkthrough are yours.
- A real Claude API check (Console credentials, model list) has not run on this machine.
- Codex's real behavior after a sign-in, and its credential file in the dedicated profile, are verified only through the stand-in.
- Physical phone and screen-reader testing were outside this verification.
- When the data directory is under `/tmp`, Codex writes a harmless warning about helper binaries to `<data dir>/codex/app-server.log`.

## Researcher verification before the pull request

On 2026-12-24 the researcher checked F11 hands-on on three local servers: no providers available, the real Codex CLI with a temporary workspace, and stand-ins with fictional data. Afterwards the researcher wrote in the Claude Code conversation: "verified F11, push it and open the PR". This authorizes the pull request. It is not final approval to merge.

## Repeatable researcher walkthrough

**Warning:** the F11 migration (schema 6) is one-way. Use temporary data directories, and don't point this branch at `~/.local/share/researchscribe` until F11 is merged.

From the repository root on `feature/F11-agent-provider-connections`, after `uv sync --locked` and `npm --prefix web run build`:

1. **No providers available.**

   ```sh
   RESEARCHSCRIBE_DATA_DIR=$(mktemp -d) RESEARCHSCRIBE_CODEX_PATH=/nonexistent/codex HOME=$(mktemp -d) \
     env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN -u ANTHROPIC_PROFILE ./.venv/bin/researchscribe --no-browser
   ```

   Open the printed link, then **Settings**, and check both providers. Expect Codex **Not installed** and Claude **Signed out** with guidance. Only **None** can be selected. Stop the server with Ctrl+C.

2. **Codex.** Note the times on your personal sign-in first: `stat -c '%y %n' ~/.codex/auth.json ~/.codex/config.toml`. Then launch normally with a new data directory: `export RESEARCHSCRIBE_DATA_DIR=$(mktemp -d); uv run researchscribe`.
   - Check Codex. Expect **Signed out** and "0.179.0 · tested with this release".
   - Select **Sign in with ChatGPT**, then open the link and sign in yourself. The card turns **Connected** and shows your plan.
   - Run the same `stat` again. Both times should be unchanged.
   - Start a second sign-in after **Sign out**, then **Cancel sign-in**.

3. **Claude.**
   - **Install `ant`.** It is not installed on this machine. The Linux command is at https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart. It uses `sudo`, so run it in your own terminal.
   - **Sign in.** Run `ant auth login` in your own terminal and approve in the browser tab it opens. Don't paste codes or keys into the Claude Code chat. Alternatively, export `ANTHROPIC_API_KEY` and relaunch ResearchScribe.
   - **Before you sign in:** if Claude Code warns that its own `/login` is about to expire or has ended, run `/login` first. Otherwise Claude Code can switch to this Console sign-in without asking and bill that organization.
   - **Check Claude.** Expect **Connected**, the credential kind, the model count and whether `claude-opus-5-5` is listed. The check is free; it only lists models.
   - **Remove the credential.** Run `ant auth logout`, or unset the key and relaunch. Check again and expect **Signed out**.

4. **Switching.** Make Codex active, then Claude, then **None**. Reload and restart in between; the choice is kept. A provider whose check failed can't be selected. Open Settings in a second tab, change the provider in the first, then choose in the second. Expect "Agent provider settings changed in another tab" and **Load current settings**.

5. **Recovery.** With Codex checked and Settings open, stop ResearchScribe's own Codex child without touching your personal Codex processes:

   ```sh
   for p in $(pgrep -f 'app-server --listen stdio://'); do
     tr '\0' '\n' < /proc/$p/environ | grep -qx "CODEX_HOME=$RESEARCHSCRIBE_DATA_DIR/codex/home" && kill $p
   done
   ```

   Reload Settings. Expect **Connection lost**, then select **Reconnect**. Restart ResearchScribe and check Codex. The sign-in from step 2 is still there in the dedicated profile, and the active provider is restored.

6. **Keyboard and layout.** At desktop width and at about 390 px, use Tab and Enter for every action. Each status reads clearly as text. Focus stays on the button you used, or moves to the card's status line when that button disappears.

Delete the temporary data directories afterwards. Step 2 leaves your ChatGPT credentials in `<data dir>/codex/home`.

## Merge checkpoint

Sineth gave final approval in the Claude Code conversation on 2026-12-24: “PR #13 is accepted, merge it.” Before that, Sineth tested the feature on three local servers I launched (no providers, the real Codex CLI, and stand-ins with fictional data). Sineth then asked for the PR: “verified F11, push it and open the PR”. When I read the PR, it had no comments or reviews, so the conversation is the approval reference.

GitHub shows that `sinsankio` merged [PR #13](https://github.com/sinsankio/researchscribe/pull/13) on 2026-12-24 at 10:47:34 UTC as `12efa44b8fb6d60cd9d1d2371fbe2da710780fc4`. It is a two-parent merge commit of main `ecf62d7` and the branch head `6fa1edc`. Claude did not run the merge. All four GitHub checks passed on the final head.

Local main was fast-forwarded to the same commit and matched origin/main. On the merged checkout, the production build, 4 repository checks, 33 Python checks and 14 Chrome tests passed.
