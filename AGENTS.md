# Working on ResearchScribe

Read the roadmap and the current feature record before starting work. Use the approved proposal and UI handoff under docs/design as the design baseline.

1. Work on one feature at a time. Present its scope, interface, integration contract and acceptance criteria for explicit design approval before implementing it.
2. Branch from synchronized main. Deliver the applicable backend, frontend, persistence, integrations, error handling, tests and usage documentation in that feature.
3. Make incremental local Conventional Commits with the feature ID. Open one remote pull request per feature. Apply review fixes to the same branch.
4. Exercise the feature manually through the actual interface and record what was observed. Record automated checks and disclose missing coverage. Supply a repeatable researcher walkthrough.
5. Wait for the researcher's manual verification and explicit final approval before merging. Approval of the plan or design does not grant completion approval.
6. Use a remote merge commit, then fast-forward local main to the same commit. Verify the merged result and record the checkpoint before starting the next feature.
7. Preserve feedback, test evidence, the PR link, approval reference and merge SHA in the development history. A PR or CI status alone cannot represent researcher approval.

## Research data boundary

Development tooling may build and test this application. The shipped research agent receives approved, read-only project excerpts and cannot execute research code. If an experiment is needed, explain the steps and expected evidence for the researcher to return. Keep private research material, credentials, local databases and working data out of Git.
