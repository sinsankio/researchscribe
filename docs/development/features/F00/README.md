# F00 · Repository and development infrastructure

**Baseline** · The researcher approved the proposal and feature-by-feature process and requested initialization at `/home/sinsankio/self/research-scribe`. The remote is `sinsankio/researchscribe`. The initial commit on main contains the license. The feature branch is `feature/F00-project-root`.

**Scope** · Preserve that history, place revision 3 of the proposal and UI handoff in the project, establish the module directories, and provide a feature tracker, contribution instructions, PR template, and automated repository check.

## Manual acceptance walkthrough

1. Open the root README and follow the links to the proposal, diagram and UI handoff. Verify the ResearchScribe name and the approved tagline.
2. Open the roadmap. Check that F00 is awaiting review and that F01 through F63 are listed in sequence.
3. Review AGENTS.md and the PR template. Confirm that each feature requires design approval, manual verification and final approval before merge.
4. Run `python3 -m unittest discover -s tests/repository -v`. Expect three passing checks for links, feature sequence and the handoff archive.
5. Inspect the PR against main. Review the file layout, the license inherited from the base, and the Actions result. Record approval or request changes on the PR.

## Decision record

Repository initialization was authorized. Researcher acceptance of the completed foundation is pending. Record the final approval, merge commit and post-merge check when available. F01 design review follows successful completion of F00.
