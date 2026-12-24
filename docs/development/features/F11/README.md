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
