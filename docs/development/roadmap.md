# Development roadmap

The researcher approved the ResearchScribe proposal and the feature-by-feature development plan. F00 covers the repository foundation. F01–F63 follow in order. Each feature has its own branch, PR, design approval and final acceptance. Update the rows and linked feature records as decisions occur.

## Agent providers

On 2026-12-24 Sineth asked for a second source of intelligence. ResearchScribe will reach an agent through either the Codex App Server or Claude, with one provider active at a time. Every agent-backed feature must work through both.

The approved technical plan remains the design baseline. Its Codex-specific requirements now apply to both providers: the handshake and checks before dispatch (page 11), the execution boundary (page 23) and the recovery behavior (page 48).

The roadmap keeps its F00–F63 rows. F11–F15 now build a provider-neutral agent layer:

- F11 connects and selects a provider.
- F12 enforces the execution restrictions for each provider.
- F13–F15 build on the shared interface.

The agent-backed features in F27–F45 and F50–F57 call the active provider through that interface. Their acceptance includes a run with each provider, or a recorded reason why one provider was not exercised.

| ID | Stage | Feature | Status |
| --- | --- | --- | --- |
| F00 | Infrastructure | [Repository and development infrastructure](features/F00/README.md) | Approved and merged |
| F01 | Application foundation | [Application bootstrap and launch](features/F01/README.md) | Approved and merged |
| F02 | Application foundation | [Research project creation](features/F02/README.md) | Approved and merged |
| F03 | Application foundation | [Project dashboard](features/F03/README.md) | Approved and merged |
| F04 | Application foundation | [Workspace navigation](features/F04/README.md) | Approved and merged |
| F05 | Application foundation | [Application settings](features/F05/README.md) | Approved and merged |
| F06 | Workflow and approval management | [Workflow initialization](features/F06/README.md) | Merged and verified |
| F07 | Workflow and approval management | [Phase management](features/F07/README.md) | Merged and verified |
| F08 | Workflow and approval management | [Approval management](features/F08/README.md) | Merged and verified |
| F09 | Workflow and approval management | [Revision history](features/F09/README.md) | Merged and verified |
| F10 | Workflow and approval management | [Activity and progress monitoring](features/F10/README.md) | Merged and verified |
| F11 | Agent provider integration | [Agent provider connection management (Codex and Claude)](features/F11/README.md) | Merged and verified |
| F12 | Agent provider integration | [Execution restriction enforcement for each provider](features/F12/README.md) | In review · [PR #14](https://github.com/sinsankio/researchscribe/pull/14) |
| F13 | Agent provider integration | Conversational workspace through the active provider | Locked |
| F14 | Agent provider integration | Provider-neutral agent task management | Locked |
| F15 | Agent provider integration | Dynamic conversational forms | Locked |
| F16 | Document requirements and configuration | Document target selection | Locked |
| F17 | Document requirements and configuration | Research brief management | Locked |
| F18 | Document requirements and configuration | Template ingestion | Locked |
| F19 | Document requirements and configuration | Rules and regulations management | Locked |
| F20 | Document requirements and configuration | Document structure configuration | Locked |
| F21 | Research source management | Project root connection | Locked |
| F22 | Research source management | File and folder ingestion | Locked |
| F23 | Research source management | Source inventory | Locked |
| F24 | Research source management | Zotero integration | Locked |
| F25 | Research source management | GitHub integration | Locked |
| F26 | Research source management | Source refresh and synchronization | Locked |
| F27 | Research project understanding | Static codebase analysis | Locked |
| F28 | Research project understanding | Research findings extraction | Locked |
| F29 | Research project understanding | Existing manuscript analysis | Locked |
| F30 | Research project understanding | Research objective alignment | Locked |
| F31 | Research project understanding | Research progress assessment | Locked |
| F32 | Research project understanding | Research gap and future direction analysis | Locked |
| F33 | Research project understanding | Researcher action management | Locked |
| F34 | Deep research | Research search protocol | Locked |
| F35 | Deep research | Scholarly publication discovery | Locked |
| F36 | Deep research | Citation expansion and deduplication | Locked |
| F37 | Deep research | Publication screening | Locked |
| F38 | Deep research | Literature evidence extraction | Locked |
| F39 | Deep research | Comparative literature analysis | Locked |
| F40 | Deep research | Literature review generation | Locked |
| F41 | Document planning and authoring | Evidence-based document planning | Locked |
| F42 | Document planning and authoring | Section generation | Locked |
| F43 | Document planning and authoring | Document editor | Locked |
| F44 | Document planning and authoring | Section review and approval | Locked |
| F45 | Document planning and authoring | Chapter and manuscript assembly | Locked |
| F46 | Document production | LaTeX MCP integration | Locked |
| F47 | Document production | Document rendering and preview | Locked |
| F48 | Document production | Figure and illustration management | Locked |
| F49 | Document production | Citation and bibliography management | Locked |
| F50 | Writing quality and academic integrity | Grammar and language checking | Locked |
| F51 | Writing quality and academic integrity | Consistency checking | Locked |
| F52 | Writing quality and academic integrity | Reference verification | Locked |
| F53 | Writing quality and academic integrity | Journal fit assessment | Locked |
| F54 | Writing quality and academic integrity | Similarity and plagiarism review | Locked |
| F55 | Writing quality and academic integrity | AI detection integration | Locked |
| F56 | Writing quality and academic integrity | Document compliance verification | Locked |
| F57 | Finalization and delivery | Final manuscript review | Locked |
| F58 | Finalization and delivery | Document export | Locked |
| F59 | Finalization and delivery | Release management | Locked |
| F60 | Reusability and operational readiness | Reusable workflow templates | Locked |
| F61 | Reusability and operational readiness | Project backup and restoration | Locked |
| F62 | Reusability and operational readiness | Application packaging and installation | Locked |
| F63 | Reusability and operational readiness | End-to-end workflow validation | Locked |
