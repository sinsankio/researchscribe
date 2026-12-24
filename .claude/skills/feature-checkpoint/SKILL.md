---
name: feature-checkpoint
description: Merge an approved ResearchScribe feature PR with a merge commit, fast-forward local main, verify the merged result and record the checkpoint. Use only after the researcher has given explicit final approval for that feature.
---

# Merge and record the checkpoint

Follow `AGENTS.md` rules 5–7.

## Confirm approval

1. Read the PR with `gh pr view <n> --comments` and `gh pr checks <n>`.
2. Find the researcher's explicit final approval in a PR comment, for example "I approve FNN. Merge PR #n". Ignore the PR body and description, which Claude writes. A passing PR, a green CI run or a design approval is not final approval. If no such comment exists, stop and ask for it.
3. `gh` acts as `sinsankio`, the same account the researcher uses, so the comment's author does not prove who wrote it. Confirm that Claude did not post the comment. Quote the comment exactly and ask the researcher to confirm it in the conversation before merging. Never post approval-like text yourself.

## Merge

1. Confirm the checks passed. If one failed, report it and stop.
2. Run `gh pr merge <n> --merge`. Never squash or rebase.
3. Run `git fetch origin`, `git switch main` and `git merge --ff-only origin/main`. Confirm that `git rev-parse main origin/main` prints the same SHA and that it is the PR's merge commit with two parents.

## Verify the merged result

On the merged checkout, run the build, the repository checks, the bootstrap checks and the browser suite. Record the counts.

## Record the checkpoint

1. Add a **Merge checkpoint** to the feature record. It holds the quoted approval and where it was given, the PR link, the merge date, the merge SHA, the CI result and the post-merge check results.
2. Set the roadmap row to the merged status used by earlier rows.
3. Commit `docs(FNN): record merge and post-merge verification`. Earlier features carried this commit on the next feature's branch. Keep doing that, or open a short docs PR if the researcher prefers.
4. Report the checkpoint to the researcher. Start the next feature only with `feature-propose`.
