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
