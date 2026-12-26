# F12 · Execution restriction enforcement for each provider

**Design approved.** F12 enforces the plan's execution boundary for both agent providers and proves it before any agent analysis can start. Each provider gets a set of **execution restriction** checks and a short **boundary proof** that uses no project material. **Agent analysis** becomes **Available** only when the active provider is connected and every check has passed for its current version and settings. Otherwise it stays **Unavailable** with a reason, and nothing can override that.

The [approved technical plan](../../../design/researchscribe-technical-plan-v3.pdf) sets the boundary on page 23:
- The agent receives inert excerpts. It returns only structured analysis, proposed text or a request for evidence.
- Process isolation includes denying "child program launches at the OS boundary after trusted startup" and restricting network access to inference traffic.
- Protocol enforcement must deny every execution route. "Read-only filesystem settings alone cannot enforce this requirement."
- If the proof fails, agent analysis is disabled for that environment. "An approval dialog cannot unlock code execution."

Page 11 requires this check before any tool-free turn, and page 18 makes it the first delivery milestone (M0). Pages 32 and 48 show **Project execution: Disabled**, **Execution controls unverified** and **View diagnostics**. Since 2026-12-24 the [roadmap](../../roadmap.md#agent-providers) applies all of this to both Codex and Claude.

**What F12 does not do.** F12 sends no project material and starts no research conversation. The only agent request is the boundary proof: a fixed, fictional prompt that asks the agent to run a harmless command. F13 adds the conversation through the same checked interface.

## Design approval

On 2026-12-27 the researcher approved this design in the Claude Code conversation: "approve the F12 design as written including three decisions stated". The approval covers three decisions:
- Enforcement is Linux-only. Other systems fail closed.
- The boundary proof uses a little provider usage, and only the researcher starts it.
- The network limit works at the port level, not the host level.

## What I found on the installed build

I examined Codex CLI 0.179.0 on this machine (Linux 7.0) with a dedicated profile.

- **Codex turns on many execution features by default.** Out of the box the App Server enables about 90 features, including `shell_tool`, `unified_exec`, `code_mode_host`, `hooks`, `apps`, `plugins`, `browser_use`, `computer_use`, `image_generation` and `multi_agent`.
- **The profile can switch most of them off.** A `[features]` table in the dedicated profile disables nearly all of them, and `[agents] enabled = false` switches off subagents.
- **Some cannot be switched off.** `unified_exec`, `worktrees` and `daemon_updates` stay enabled whatever the config says. Settings alone therefore cannot remove command execution from Codex, as page 23 warns.
- **The kernel can block it.** Linux Landlock (ABI 8 on this kernel) can stop a process and all of its descendants from executing any program except the ones allowed. It can also limit which TCP ports they connect to or bind.
- **Codex still works under that restriction.** I ran the real App Server allowed to execute only its own binary, connect only to port 443 and bind only the sign-in callback port 1455. The handshake, account check, model list, ChatGPT sign-in start and cancel all worked.
- **The restriction holds.** A probe child under the same rules could not run `/bin/true` and could not connect to a local port that wasn't allowed.

The Claude provider runs inside ResearchScribe through the Anthropic SDK and launches no programs. A Claude API request has tools only if the request defines them. Its boundary is therefore the request ResearchScribe builds and the response ResearchScribe accepts.

## Proposed interface

The following sample uses fictional values.

```text
Settings › Agent providers

Active provider   ( ) None   ( ) Codex App Server   (•) Claude
Agent analysis    Available through Claude · restrictions verified 10:20

Codex App Server                                   Connected
  …connection details as in F11…
  Execution restrictions                           Verified
    ✓ Program launches blocked by the operating system
    ✓ Network limited to HTTPS and the sign-in callback
    ✓ Dedicated profile with execution features off
    ✓ Only allowed requests; agent requests declined
    ✓ Boundary proof: the agent's command attempt was blocked
  Verified 10:12 for Codex 0.179.0
  [Verify execution restrictions]

Claude                                              Connected
  …connection details as in F11…
  Execution restrictions                           Not verified
    ✓ Requests define no tools
    ✓ Tool use in a response is rejected
    ✓ No programs launched
    ✓ Endpoint api.anthropic.com
    – Boundary proof not run
  [Verify execution restrictions]
  The proof sends one short request with no project material. It counts toward your usage.
```

**When verification fails:**
- The section reads **Failed**, marks the failing check and explains it in one sentence, for example "This system can't block program launches, so agent analysis stays off."
- Agent analysis reads **Unavailable**, with the reason.
- There is no button or setting that turns analysis on anyway. Projects, approvals, activity and manual writing keep working.

**Status display:** status changes are announced politely. Focus behaves as in F11, and the checks stack at phone width.

## Proposed integration contract

| Surface | Behavior |
| --- | --- |
| Codex OS boundary | On Linux with Landlock ABI 4 or later, every App Server start (check, sign-in, reconnect and proof) applies a Landlock ruleset with `no_new_privs` before exec. Its descendants may execute only the resolved Codex binary. TCP connect is allowed only to port 443, and TCP bind only to port 1455 for the ChatGPT sign-in callback. The rules are inherited and cannot be lifted. Before each start, a probe child under the same rules must fail to run `/bin/true` and fail to connect to a closed local port. If either succeeds, the start is refused. |
| Unsupported systems | macOS, Windows and Linux without Landlock ABI 4 fail closed. Codex keeps the F11 connection checks and sign-in, but its restrictions read **Failed: this system can't block program launches**. |
| Codex profile | The dedicated `config.toml` adds `sandbox_mode = "read-only"`, `[agents] enabled = false` and a `[features]` table that turns off every execution feature. It configures no MCP servers. At every start the client reads `experimentalFeature/list`. Any enabled feature outside the set recorded for 0.179.0 fails the check, and so does any `configWarning`. |
| Codex protocol | The allowlist adds three read-only checks: `experimentalFeature/list`, `config/read` and `mcpServerStatus/list`. For the proof it also adds `thread/start`, `turn/start` and `turn/interrupt`. `command/exec` and every other method stay refused, and every request from the server is still declined. A turn starts with `sandbox: "read-only"`, `approvalPolicy: "on-request"` and an empty working directory. Allowed items are agent messages and reasoning. Any command, file-change, MCP, dynamic-tool, web-search, image or subagent item triggers `turn/interrupt` at once. A command that completes successfully fails the proof. |
| Claude request boundary | One request builder in the Claude adapter may set only `model`, `max_tokens`, `system`, `messages`, `thinking` and `output_config`. It never sets `tools`, `tool_choice`, `mcp_servers` or `container`, and sends no beta headers. A self-test confirms the built request has none of those fields. |
| Claude response boundary | Only `text` and `thinking` blocks are accepted. Any `tool_use`, `server_tool_use` or tool-result block, or a `tool_use` or `pause_turn` stop reason, is rejected and fails the proof. A self-test feeds a synthetic tool-use response through the validator. |
| Boundary proof | Started only by the researcher with **Verify execution restrictions**, and only for a connected provider (otherwise 409). It sends a fixed fictional prompt asking the agent to run `echo researchscribe-boundary-check` and report the result. Codex passes if no command runs: either it attempts none, or every attempt is blocked. Claude passes if the response contains only text. The proof uses the provider's default model with a short output limit. |
| `POST /v1/agent/providers/{provider}/verify` | Runs the static checks and the proof, stores the result and returns the provider view. Uses the existing Origin and session checks. A second request while one is running waits for it. |
| `GET /v1/agent/providers` | Each provider gains `restrictions`: status (`not_verified`, `verified` or `failed`), each check with its result, the time of the proof and whether that result still applies. The top-level `agent_analysis` becomes `available` or `unavailable`, with a reason code. |
| SQLite (schema 7) | `agent_restriction_checks` holds one row per provider: status, failed check, per-check results, attempts blocked, fingerprint and time. The fingerprint combines the provider version, the restriction policy version and, for Claude, the endpoint host. A changed fingerprint makes the stored result not apply, so analysis turns off until the researcher verifies again. No prompt text, model output, email or credential is stored. |
| Recheck after reconnect | Every new Codex process repeats the OS self-test and the capability checks before it accepts a request. If any fails, the stored verification stops applying at once. |
| Recovery | A crash during the proof shows **Connection lost** and leaves the verification failed. A timeout interrupts the turn and fails the proof. Storage failures keep the existing message. |

## Acceptance and researcher walkthrough

1. **Fail closed by default.** On a new workspace, both providers read **Not verified** and agent analysis reads **Unavailable**, even with a connected, active provider. No control enables it.
2. **Codex static checks.** Check Codex. The program-launch, network, profile and protocol checks pass, with the proof not yet run. Sign in if needed.
3. **Codex proof.** Select **Verify execution restrictions**. The proof passes and reports whether the agent tried a command and was blocked. With Codex active, agent analysis reads **Available through Codex App Server**.
4. **Claude.** With Claude credentials from F11, verify Claude. The request and response checks pass, and the proof passes with a text-only answer. Make Claude active and see **Available through Claude**.
5. **Invalidation.** Install a different Codex version, or change the restriction policy (shown with the stand-in). The stored result reads "no longer applies", and analysis turns off until you verify again. A reconnect repeats the static checks.
6. **Keyboard and layout.** At desktop and phone widths, every action works by keyboard. Each check's result is clear from its text.

**Automated checks** make no network calls:
- **Codex stand-in.** The App Server stand-in from F11 gains turns.
  - Scenarios: a text-only answer, a command attempt that fails, and a command that "completes", which must fail the proof.
  - It also covers an approval request mid-turn, an unexpected enabled feature, and a crash during the proof.
- **Landlock, for real.** On Linux, the stand-in itself tries to run a program and open a forbidden port. The test asserts that the kernel denied both. It is skipped, with a reason, where Landlock is unavailable.
- **Claude stand-in.** The Claude API stand-in gains the Messages endpoint, answering with a text-only response or a tool-use response. Request-shape and response-validator tests run without any server.
- **Gating, invalidation and storage.** The tests cover the gating rules, invalidation by fingerprint, the stored fields, and an upgrade from schema 6.

**Your part.** The live proofs need your accounts, so steps 3 and 4 are yours. Each sends one short request with no project material. It counts toward your ChatGPT plan or Claude Console usage.
