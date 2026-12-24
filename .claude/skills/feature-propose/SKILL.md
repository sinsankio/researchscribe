---
name: feature-propose
description: Propose the next ResearchScribe roadmap feature for design approval. Use when the researcher asks for the next feature, a feature plan or a design proposal. Drafts the feature record and stops before any implementation.
---

# Propose a feature

Follow `AGENTS.md` rule 1. This skill ends at a proposal. It never implements.

## Before drafting

1. Run `git fetch origin` and confirm local `main` equals `origin/main`. If the previous feature has no recorded merge checkpoint, stop and run `feature-checkpoint` first.
2. Read `docs/development/roadmap.md` and pick the first row that is not merged. Confirm that only one feature is open.
3. Read the previous feature record in `docs/development/features/` for conventions, decisions and the current interface.
4. Read the parts of `docs/design/researchscribe-technical-plan-v3.pdf` and `docs/design/researchscribe-ui-handoff-v3.zip` that cover this feature. Cite page numbers.
5. Read the code the feature will extend so the contract matches real routes, tables and components.

## Branch

Branch `feature/FNN-short-name` from the synced `main`.

## Feature record

Write `docs/development/features/FNN/README.md` in the voice of the earlier records: plain prose, short paragraphs, fictional sample data. Include these sections:

- `# FNN · Feature name`, then the **Proposed for design approval.** status line with a summary and links to the design baseline.
- **Proposed interface**, with a text mockup when the feature has a visible screen. Label the sample data as fictional.
- **Proposed integration contract**: a table of routes, API endpoints, SQLite changes, payload rules, and recovery and ownership behavior.
- **Acceptance and researcher walkthrough**: numbered steps the researcher can repeat, with what they should see.

Keep the research data boundary. The shipped agent gets approved read-only excerpts and cannot run research code. Credentials, private reasoning and manuscript bodies stay out of stored payloads.

## Record and stop

1. Set the roadmap row to `Awaiting design approval` and link the record from that row.
2. Run `python3 -m unittest discover -s tests/repository -v`.
3. Commit `docs(FNN): propose <summary>`.
4. Present the scope, interface, contract and acceptance criteria to the researcher. Ask for explicit design approval. If a PR is open, ask for it as a PR comment.
5. Wait. Do not write application code until the researcher approves.
