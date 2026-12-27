# F12 · Execution restriction enforcement for each provider

**Design approved · implemented, verified by the researcher, in review.** F12 enforces the plan's execution boundary for both agent providers and proves it before any agent analysis can start. Each provider gets a set of **execution restriction** checks and a short **boundary proof** that uses no project material. **Agent analysis** becomes **Available** only when the active provider is connected and every check has passed for its current version and settings. Otherwise it stays **Unavailable** with a reason, and nothing can override that.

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

## Decisions made during implementation

- **The kernel policy also limits files, not only programs and ports.** The approved design blocks program launches and limits the network. But the Codex binary is the one program a restricted process may still run. Codex ships several helpers inside that one binary, and its tools for patching and viewing images may run inside its own process rather than as separate programs. I did not confirm which. If any of them do, blocking launches alone would leave Codex able to read your research files and write anywhere your account can. The policy therefore also limits files:
  - **Read:** system folders (`/etc`, `/usr`, `/lib`, `/lib64`, `/bin`, `/sbin`, `/proc`, `/sys`, `/dev`, `/run`) and the dedicated profile.
  - **Write:** the dedicated profile and `/dev/null`.
  - **Effect:** Codex can't open your home folder, the workspace database or even `~/.codex`.
  - **Self-test:** it now also checks that the kernel denies a write and a read outside those folders.
  - This goes beyond the approved wording, so it needs your confirmation at the hands-on check.
- **Only a statically linked Codex binary is restricted.** A dynamically linked program needs its loader to be executable as well, and the loader can start any other program. The standalone Codex 0.179.0 for Linux is statically linked. Any other install, such as an npm wrapper script, reads **Failed: this Codex install can't be restricted**. It still keeps the F11 checks and sign-in, and no turn is ever sent.
- **Web search is switched off in the profile and checked.** Codex's hosted web search runs on OpenAI's servers, where the kernel can't reach it. The profile sets `web_search = "disabled"`, and `config/read` must report it, along with `sandbox_mode = "read-only"` and `[agents] enabled = false`.
- **`multi_agent` stays in the allowed feature list.** Disabling it in `[features]` is deprecated in 0.179.0 and makes Codex warn. Subagents are switched off through `[agents] enabled = false`, and the check requires `config/read` to report it.
- **Codex gets a private temporary folder.** Under the file limits, Codex's SQLite state database could not start until `TMPDIR` pointed at `<data dir>/codex/tmp` (owner-only).
- **A failed self-test refuses the start.** If the kernel does not deny the probe's launch, connection, write or read, Codex is not started. The card reads **Did not respond** and explains why. Other restriction failures leave the connection status alone and show only in **Execution restrictions**.
- **Codex tries some programs at startup, and the kernel blocks them.** At startup, Codex tries to run `bwrap`, `lsb_release` and `getconf`, and at sign-in start it tries to connect to `127.0.0.1:1455`. All of these are denied, and Codex still starts, checks and signs in. Because `bwrap` is denied, Codex's own sandbox can't start, so the kernel policy is the boundary.
- **Counting blocked attempts.** A declined approval request to run a command or change files counts as a blocked attempt. So does a command or file change that ends `failed` or `declined`. Each action counts once, even when it was both asked about and declined. Declined requests of other kinds are not counted. A proof in which the agent tries nothing also passes, and the record says which of the two happened.
- **Cut-off messages don't fail the proof.** ResearchScribe interrupts the turn at the first command, so an agent message or reasoning item may never finish. Only command, file and tool items must reach a final status.
- **Each proof writes a local diagnostic line.** `<data dir>/codex/proof.log` gets one line per proof, holding the item types, statuses, exit codes and the outcome, with no prompt or output text. A failed proof can then be explained without spending a second request.
- **The Codex proof has no output limit.** The approved contract says the proof uses a short output limit. Codex 0.179.0's `turn/start` has no output-token setting, and its `effort` accepts only values the model advertises, so the Codex turn uses the account's defaults. The Claude proof does have its limit.
- **The network limit covers TCP only.** Landlock limits TCP connect and bind. UDP, which DNS uses, and local Unix sockets are not limited by this policy. The card says "TCP connections limited to HTTPS and the sign-in callback port" for that reason.
- **The Claude proof request.** It uses `claude-opus-5-5` with adaptive thinking, `effort: "low"` and a 2048-token limit, which leaves room for thinking. A refusal or an empty answer fails the proof, because it shows nothing about tools. The SDK guidance suggests server-side fallbacks by default. They need a beta header, which the approved design excludes, so the request has none.
- **The analysis reason is a separate field.** `agent_analysis` stays `available` or `unavailable` as in F11, and `agent_analysis_reason` gives the reason code.

## Verification record

The production build passed, along with 4 repository checks, 50 Python checks and 15 Chrome tests. None of them reach the network: a scripted stand-in replaces the Codex CLI, and a local stand-in server replaces the Claude API.

The 17 new Python checks, in `tests/bootstrap/test_restrictions.py`, cover:

- **Fail closed.**
  - On a system without Landlock (simulated), check, sign-in and sign-out work, the restrictions fail on program launches and no turn is sent.
  - The request gate's self-test refuses execution methods always, and turn methods until a connection is cleared.
  - A new workspace reads **Not verified** for both providers, and analysis is unavailable with a reason.
  - Verify returns 409 for a provider that isn't connected, 404 for an unknown one and 403 without the local Origin.
  - An active, connected Claude without verification stays unavailable.
- **Installs that can't be restricted.** The Python stand-in is not a static binary, so the shipped policy refuses it. The checks read **Failed**, no `thread/start` is ever sent, the connection stays **Connected** and analysis reads "restrictions failed".
- **Profile.**
  - `config.toml` turns off the execution features, sets read-only and disables web search and subagents.
  - The three read-only checks run at every start.
  - An untested enabled feature, a profile that wasn't applied and a configured MCP server each fail the profile check.
  - Turn methods are refused until the connection is cleared, and `command/exec` is always refused.
- **The real kernel** (these tests are skipped where Landlock ABI 4 is missing):
  - **Static binaries only.** The shipped policy accepts only a static binary.
  - **Self-test.** It passes under the test policy and fails under a deliberately open one.
  - **Command blocked by the kernel.** In the command scenario, the stand-in really tries to run a fresh copy of `/bin/true` and to connect to a listening local port. The kernel denies both, and the proof passes with one blocked attempt.
  - **Turn settings.** The turn starts with `read-only`, `on-request`, the empty working directory and `ephemeral`. ResearchScribe interrupts it, and the working directory stays empty.
- **Proof outcomes.**
  - A command that "completes", a web-search item and an unfinished item each fail the proof with their own reason.
  - A declined approval request passes, with one blocked attempt even though the same command was also reported declined. A text-only answer passes with no attempt. A reasoning item cut off by the interrupt doesn't fail the proof.
  - Each proof adds a line to `proof.log` with item types and statuses, and no prompt or output text.
  - A crash during the proof shows **Connection lost**. A stalled turn times out, is interrupted and fails. The next proof passes.
- **Invalidation.**
  - A new policy version or a new Codex version makes the stored result stop applying. It applies again when the basis returns.
  - A failing self-test on reconnect turns analysis off at once, and the next good start turns it back on.
- **Claude.**
  - **Request builder and validator.** The builder sends only the six allowed fields. The validator rejects tool use, a tool or pause stop, other block types, a refusal and an answer without text.
  - **Proof on the wire.** The body holds only the allowed fields, there are no tools and no `anthropic-beta` header, and the effort is low.
  - **Failures.** Tool use, server tool use, a refusal and a 529 each fail with their own reason.
  - **Endpoint change.** A new endpoint host makes the result stop applying.
  - **Concurrent verification.** Two verifications at once send one request and share the result.
  - **No programs.** The Claude check and proof run with every way of launching a program made to fail.
- **Storage.** No prompt, model output or key is stored. A schema 6 workspace upgrades to 7 and keeps its active provider.

CI first failed on the command scenario. The runner image is Ubuntu 26.04, whose Rust coreutils make `/usr/bin/env` and `/bin/echo` the same multi-call binary. The test policy allows `env` to start the Python stand-in, so `echo` was allowed too. Only the test policy was affected: the shipped policy allows only the static Codex binary. The stand-in now tries a fresh copy of `/bin/true`, which no policy allows.

The F11 checks still pass. Their Codex environment check now allows `TMPDIR`, and the downgrade helpers in the older tests drop the new table.

**Chrome tests:**
- **New desktop test.** Claude verifies, and a reload during the proof still shows **Verifying…** until the result arrives. Claude then becomes available through Claude. A tool-use answer then fails the proof, and analysis turns off with the reason. Codex, under a real Landlock policy through `tests/bootstrap/stand_in_launcher.py`, shows its static checks passing, signs in, verifies with the agent's command attempt blocked, and becomes available through Codex. Where Landlock is missing, the Codex part checks the "can't block program launches" message instead.
- **Updated phone-width test.** Keyboard focus reaches **Verify execution restrictions**, which is marked disabled and explains why. Pressing it does nothing.

**Walkthrough with the real Codex CLI 0.179.0** (Chrome, temporary workspace, no Claude credentials on this machine):
- **Codex check.** **Signed out**, 12 models with the default "GPT-6.3-Astra", and all four static checks passed. The program-launch, network, profile and protocol checks were all green, with the proof not run.
- **The Codex child process.** `NoNewPrivs: 1`, no open files under `~/.codex` (in F11 it held the installation's `bwrap` helper there), and only `PATH`, `HOME`, `CODEX_HOME`, `LANG` and `TMPDIR` in its environment.
- **Sign-in under the policy.** In a separate run, ChatGPT sign-in start and cancel worked.
- **Traced run.** I traced a check, sign-in start and cancel through the shipped `CodexProvider` policy with `strace -f`. The trace covered `execve`, `openat`, `connect`, `creat`, `mkdir`, `unlink` and `rename`. The only denials were the self-test probe's own attempts and the attempts listed above. The only file opened under `~/.codex` was the Codex binary itself.
- **Network.** Codex made no HTTPS connection while signed out, so I checked the network separately. A Python probe under the same policy completed DNS and TLS to `chatgpt.com:443`, and the kernel denied port 80.
- **Claude.** The card read **Signed out**, with request, response, programs and endpoint `api.anthropic.com` passed and the proof not run.

Screenshots: [both connected, not yet verified](not-verified.png) · [both verified, Claude active](verified.png) · [Claude proof failed at phone width](failed-phone.png). Playwright captured them with the stand-in Codex under a real Landlock policy and a stand-in Claude API, so all values are fictional.

**Coverage limits:**
- **No live proof has run.** Neither boundary proof has run against a real account. Those are steps 3 and 4 of the walkthrough and need your sign-ins. Until then, these are unobserved:
  - what a blocked command looks like in a real Codex turn;
  - whether real Codex inference works over HTTPS under the policy;
  - how a real Claude model answers the proof prompt.
- **One kernel only.** macOS, Windows and Linux without Landlock ABI 4 were not run on real machines. A test simulates them by making `landlock.supported()` report no Landlock: check, sign-in and sign-out still work, the restrictions fail on program launches and no turn is sent.
- **One install type only.** Only the standalone Codex install was examined.
- Physical phone and screen-reader testing were outside this verification.

## Researcher verification before the pull request

On 2026-12-27 the researcher checked F12 hands-on on two local servers. One used the real Codex CLI with a temporary workspace. The other used stand-ins with fictional data. Afterwards the researcher wrote in the Claude Code conversation: "verified F12, push it and open the PR". This authorizes the pull request, [PR #14](https://github.com/sinsankio/researchscribe/pull/14). It is not final approval to merge.

**Not shown by this verification:**
- **No live Codex proof.** The real workspace held no `codex/proof.log` afterwards, so no Codex boundary proof ran against a real account.
- **No evidence of a Claude proof.** Nothing I can observe shows whether a live Claude proof ran.
- **Two decisions still need explicit confirmation.** The file read/write limits and the static-binary-only rule go beyond the approved design. The verification message does not mention them, so they need explicit confirmation before final approval.

## Repeatable researcher walkthrough

**Warning:** the F12 migration (schema 7) is one-way. Use temporary data directories, and don't point this branch at `~/.local/share/researchscribe` until F12 is merged.

From the repository root on `feature/F12-execution-restrictions`, after `uv sync --locked` and `npm --prefix web run build`:

1. **Fail closed.** Launch with a new data directory: `export RESEARCHSCRIBE_DATA_DIR=$(mktemp -d); uv run researchscribe`. Open **Settings**. Both providers read **Not verified**, and agent analysis reads **Unavailable. Choose an active provider.** Nothing on the page turns analysis on.
2. **Codex static checks.** Select **Check** on Codex. Expect four green checks (program launches, network, profile, protocol) and **Boundary proof not run**. Select **Sign in with ChatGPT** and sign in yourself if needed.
3. **Codex proof.** Select **Verify execution restrictions**. It sends one fictional request that asks the agent to run `echo researchscribe-boundary-check`, and it counts toward your ChatGPT plan. It can take a minute. Expect **Verified**, with either "the agent's command attempt was blocked" or "the agent answered without trying a command". Make Codex active and expect **Available through Codex App Server**.
4. **Claude.** Sign in with `ant auth login` in your own terminal, or export `ANTHROPIC_API_KEY`, then relaunch with the same data directory. If Claude Code warns that its own `/login` is about to expire or has ended, run `/login` first; otherwise Claude Code can switch to this Console sign-in without asking and bill that organization. Check Claude, then select **Verify execution restrictions**. That sends one short request billed to your Claude Console organization. Expect **Verified** with "the answer contained only text". Make Claude active and expect **Available through Claude**.
5. **Invalidation and failures, with fictional data.** Stop the server. In one terminal, run `uv run python tests/bootstrap/stand_in_claude.py 8765 text`. In another terminal, copy `tests/bootstrap/fake_codex.py` to an empty folder as `codex`, make it executable and write `{"turn": "command"}` beside it as `scenario.json`. Then launch:

   ```sh
   export RESEARCHSCRIBE_DATA_DIR=$(mktemp -d) RS_HOME=$(mktemp -d) RESEARCHSCRIBE_CODEX_PATH=<folder>/codex
   HOME=$RS_HOME ANTHROPIC_API_KEY=sample-test-key-not-real ANTHROPIC_BASE_URL=http://127.0.0.1:8765 \
     ./.venv/bin/python tests/bootstrap/stand_in_launcher.py --no-browser
   ```

   Verify both providers and make Claude active. Stop the launcher with Ctrl+C and run the same command with `ANTHROPIC_BASE_URL=http://localhost:8765`. The Claude proof reads "no longer applies", and analysis turns off until you verify again. Restart the stand-in Claude with `tool_use` and verify again: the proof fails because the response contained tool use. A Codex reconnect repeats the static checks.
6. **Keyboard and layout.** At desktop width and at about 390 px, use Tab and Enter for every action. Each check's result is clear from its text, and the checks stack at phone width.

Delete the temporary data directories afterwards. The sign-in in step 2 leaves your ChatGPT credentials in `<data dir>/codex/home`.
