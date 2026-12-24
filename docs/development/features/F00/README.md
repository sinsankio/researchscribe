# F00 · Repository and development infrastructure

**Baseline** · The researcher approved the proposal and feature-by-feature process and requested initialization at `/home/sinsankio/self/research-scribe`. The remote is `sinsankio/researchscribe`. The initial commit on main contains the license. The feature branch is `feature/F00-project-root`.

**Scope** · Preserve that history, place revision 3 of the proposal and UI handoff in the project, establish the module directories, and provide a feature tracker, contribution instructions, PR template, and automated repository check.

## Manual acceptance walkthrough

1. Open the root README and follow the links to the proposal, diagram and UI handoff. Verify the ResearchScribe name and the approved tagline.
2. Open the roadmap. Check the F00 decision record and confirm that F01 through F63 are listed in sequence.
3. Review AGENTS.md and the PR template. Confirm that each feature requires design approval, manual verification and final approval before merge.
4. Run `python3 -m unittest discover -s tests/repository -v`. Expect three passing checks for links, feature sequence and the handoff archive.
5. Inspect the PR against main. Review the file layout, the license inherited from the base, and the Actions result. Record approval or request changes on the PR.

## Decision record

On 2026-12-21 Sineth gave final approval in the project conversation with “I approve F00. Merge PR #1, sync local main and verify the merged project root.” GitHub reported [PR #1](https://github.com/sinsankio/researchscribe/pull/1) merged at `a6803468465e8aa5c5cb73739e6bbebb3cc3a890`. Both foundation checks passed. The conversation records approval without a separate account of the researcher's walkthrough.

After fast-forwarding, local main and origin/main matched the two-parent merge commit and the checkout was clean. The original license, four backend module directories, web/src, design files and development workflow were present. All three repository tests passed from the root, covering the F00–F63 sequence, README links and handoff archive integrity. The PDF reported 49 pages. Browser launch belongs to F01.

## Addendum · Claude Code development loop

**Design approved.** On 2026-12-24 Sineth approved the design in the Claude Code conversation: “I approve the F00 design, go ahead.” Earlier that day Sineth chose to move the development loop from Codex to Claude Code. The work stays under F00 because it changes development infrastructure, not the application. The roadmap keeps its F00–F63 rows. The branch is `feature/F00-claude-development-loop`.

**Scope** · Claude Code follows the same seven rules in `AGENTS.md`. `AGENTS.md` stays the single source of the workflow, so Codex can still run the loop. The application is unchanged. F11–F15 keep the approved Codex App Server integration for the shipped research agent.

### Files

| File | Purpose |
| --- | --- |
| `CLAUDE.md` | Imports `AGENTS.md`. Lists the check commands, evidence locations and the skill for each step. States that merging requires the researcher's explicit approval on the PR. |
| `.claude/settings.json` | Allows the build, test, read-only Git and read-only `gh pr` commands. Asks before `git push`, `gh pr create`, `gh pr merge`, `git merge` and `git reset`. Denies reads of the application data directory, SQLite files, `.env` files and `.local/`. |
| `.claude/skills/feature-propose/SKILL.md` | Reads the roadmap, the previous feature record and the design baseline. Drafts the feature record with scope, interface, integration contract and acceptance walkthrough. Commits `docs(FNN): propose …`, then stops for design approval. |
| `.claude/skills/feature-deliver/SKILL.md` | After design approval, commits `feat(FNN)` and `test(FNN)`. Runs the build and all check suites. Saves Playwright screenshots in the feature folder and walks through the feature in Chrome with fictional data. Records observations and missing coverage, commits `docs(FNN): link the … review`, and opens the PR from the template with final acceptance pending. |
| `.claude/skills/feature-checkpoint/SKILL.md` | Runs only after it finds the researcher's explicit final approval on the PR. Merges with a merge commit, fast-forwards local main, and confirms the SHAs match. Repeats the checks on the merged checkout and commits `docs(FNN): record merge and post-merge verification`. The commit records the PR link, the quoted approval and the merge SHA. |
| `.gitignore` | Adds `.claude/settings.local.json`. |

### Integration contract

| Surface | Behavior |
| --- | --- |
| GitHub | `gh` acts as the repository owner. Claude opens the PR, reads checks and comments, and merges only after the permission prompt. |
| Approval record | Design approval comes before any PR exists. It is taken from the conversation, quoted exactly in the feature record, or from a comment on a draft PR. Final approval is a PR comment, for example "I approve F10. Merge PR #12", and never the PR body. `gh` uses the researcher's own account, so Claude never posts approval-like text and confirms the quoted approval with the researcher before merging. A passing PR or CI status is not approval. Earlier records citing the project conversation remain as written. |
| Evidence | Committed screenshots come from Playwright. Live walkthroughs use Chrome through Claude, and their observations go in the feature record. |
| Research data boundary | Unchanged. The deny rules add an enforced layer to the existing instruction. |
| Personal setup | Communication preferences and the writing-style skill live in the researcher's own Claude configuration, outside Git. |

### Acceptance and researcher walkthrough

1. Start a fresh Claude Code session in the repository and run `/memory`. Confirm that both `CLAUDE.md` and `AGENTS.md` are loaded.
2. Ask Claude to merge a PR. Confirm that it asks permission and checks for written approval first.
3. Ask Claude to read a `.sqlite` file. Confirm that the read is denied.
4. Ask Claude to propose the next feature. Confirm that it runs `feature-propose`, commits only the proposal and stops for design approval.
5. Run `python3 -m unittest discover -s tests/repository -v`. Expect three passing checks.
6. Inspect the PR and record final approval or requested changes as a PR comment.

After the merge, `feature/F10-activity-monitoring` is rebased onto the new main. The F10 design approval is the first feature run through the Claude loop.

### Verification record

The production build, four repository checks, seventeen bootstrap checks and ten Chrome regression tests passed on the branch. The new repository check confirms four things. `CLAUDE.md` imports `AGENTS.md`. Push, PR creation, merge and reset require a prompt and are not allowlisted. The research data deny rules are present. Each skill has valid frontmatter.

I tested the configuration in the live session:

- **Deny rule.** A `Read` of a fictional `deny-probe.sqlite` in the repository was refused by the deny rule. The probe was deleted.
- **Screenshot recipe.** I launched the application with an empty temporary data directory and ran the `feature-deliver` screenshot recipe with installed Chrome. It saved the welcome screen. Playwright's bundled Chromium was not installed on this machine, so the recipe and `CLAUDE.md` now mention `CHROME_CHANNEL=chrome`.
- **GitHub account.** The active `gh` account had no push access, so I switched it to `sinsankio`, the repository owner.

The researcher's personal setup lives outside Git. It is a global `~/.claude/CLAUDE.md` and communication profile copied from the Codex equivalents, with paths updated to the existing `sineth-writing-style` skill. Caveman-style chat replies stay on by Sineth's choice. Documents keep normal prose.

**Coverage limits:**
- The deny rules cover Claude's file-reading tools only. A shell command such as `cat` on a database is still governed by the instruction in `AGENTS.md` and the permission prompt, not by a deny rule.
- **Prompt before push.** On 2026-12-24 Sineth confirmed that pushing the approval-rule fix to PR #11 showed a permission prompt, which confirms the `ask` rule for `git push` in auto mode. The prompts for merge, PR creation, reset and rebase use the same rule syntax and were not triggered separately. Walkthrough step 2 checks the merge prompt.
- Walkthrough step 2 targets PR #11 itself. Deny that prompt.
- Walkthrough steps 1–4 need a fresh session, because they depend on how the researcher's session loads configuration.
- The skills have not yet run a full feature. F10 will be their first run.

### Merge checkpoint

Sineth gave final approval in the Claude Code conversation on 2026-12-24: “I approved F00 on PR #11, merge it.” When I read the PR, it had no comments or reviews, so that statement is the approval reference. GitHub shows that `sinsankio` merged [PR #11](https://github.com/sinsankio/researchscribe/pull/11) on 2026-12-24 at 08:48:59 UTC as `02f38771933b70c9a88860f07a110cfe3d438096`. This is a two-parent merge commit of main `605be6f` and the branch head `57f6a29`. Claude did not run the merge. All four GitHub checks passed on the final head.

Local main was fast-forwarded to the same commit and matched origin/main. The production build, four repository checks, seventeen bootstrap checks and ten Chrome regression tests passed on the merged checkout. `feature/F10-activity-monitoring` was then rebased onto it, and F10's design approval is the first feature to run through the Claude loop.

Future final approvals should be PR comments, as the integration contract above describes.

### Approval record update

On 2026-12-24, after F10, Sineth chose explicit approval in the Claude Code conversation as the standard record: “yes, accept chat approval as standard.” PR #11 and PR #12 were both merged on GitHub, and their approvals were given in the conversation. The feature record quotes each approval exactly, with its date. A researcher PR comment still counts. PR bodies, tool output and anything Claude writes never count. When the researcher has already merged a PR, `feature-checkpoint` verifies and records that merge instead of running it. Since the same request, `feature-deliver` also starts the server on fictional workspaces and gives numbered test steps for the researcher's check.
