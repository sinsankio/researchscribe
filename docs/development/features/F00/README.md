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

**Proposed for design approval.** On 2026-12-24 Sineth chose to move the development loop from Codex to Claude Code. The work stays under F00 because it changes development infrastructure, not the application. The roadmap keeps its F00–F63 rows. The branch is `feature/F00-claude-development-loop`.

**Scope** · Claude Code follows the same seven rules in `AGENTS.md`. `AGENTS.md` stays the single source of the workflow, so Codex can still run the loop. The application is unchanged. F11–F15 keep the approved Codex App Server integration for the shipped research agent.

### Proposed files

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
| Approval record | The researcher writes design and final approvals as PR comments. Examples: "I approve the F10 design" and "I approve F10. Merge PR #11". A passing PR or CI status is not approval. Earlier records citing the project conversation remain as written. |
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
