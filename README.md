# ResearchScribe

*Your research, thoughtfully documented.*

ResearchScribe is a planned local-first web application for turning research evidence into a thesis or paper with researcher approval for every phase and section. The proposed modular monolith pairs a FastAPI backend with a React interface and SQLite storage.

## Project documents

- [Approved technical proposal](docs/design/researchscribe-technical-plan-v3.pdf)
- [Workflow diagram](docs/design/researchscribe-system-map-v3.png)
- [UI handoff with 22 illustrated screens](docs/design/researchscribe-ui-handoff-v3.zip)
- [Feature roadmap and current status](docs/development/roadmap.md)
- [F00 initialization and manual verification](docs/development/features/F00/README.md)
- [Development workflow](AGENTS.md)

The current checkpoint covers the repository foundation. Application launch and its first browser screen belong to F01. To check the foundation locally, run `python3 -m unittest discover -s tests/repository -v` from this directory.
