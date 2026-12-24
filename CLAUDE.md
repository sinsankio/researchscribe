@AGENTS.md

# Claude Code in ResearchScribe

`AGENTS.md` above is the workflow and the single source of its rules. This file adds only what is specific to Claude Code. Codex can still run the same loop from `AGENTS.md`.

## Skills for each step

| Step | Skill |
| --- | --- |
| Propose the next feature and stop for design approval | `feature-propose` |
| Implement, verify, record evidence and open the PR | `feature-deliver` |
| Merge after final approval and record the checkpoint | `feature-checkpoint` |

## Checks

```sh
uv sync --locked
npm --prefix web ci
npm --prefix web run build
python3 -m unittest discover -s tests/repository -v
uv run python -m unittest discover -s tests/bootstrap -v
npm --prefix web exec -- playwright test web/tests/launch.spec.ts
```

Run the browser suite only after the build. Install Chromium once with `npm --prefix web exec -- playwright install chromium`, or set `CHROME_CHANNEL=chrome` to use the installed Chrome.

## Evidence

- Feature records and screenshots live in `docs/development/features/FNN/`.
- Committed screenshots come from Playwright. Live walkthroughs use Chrome through Claude, with fictional data only, in a temporary `RESEARCHSCRIBE_DATA_DIR`. Record what you observed and what you did not cover.
- `tests/bootstrap/seed_review_workspace.py <empty dir>` creates a fictional review workspace.

## Approval and merge

- Design approval and final approval must be explicit statements from the researcher. From F10 onward, ask for them as PR comments. A passing PR or CI status is never approval.
- Never merge, push to main or rewrite shared history without the researcher's explicit final approval. `.claude/settings.json` asks before push, PR creation, merge and reset.
- `gh` must act as `sinsankio`, the repository owner. Check with `gh auth status` before pushing.
- F11–F15 keep the approved Codex App Server integration for the shipped research agent. Moving development to Claude Code does not change that scope.
