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
- [Claude Code development setup](CLAUDE.md)

## Launch the local workspace

Use Python 3.12 or newer, uv and Node 22.12 or newer. From the repository root run:

```sh
uv sync --locked
npm --prefix web ci
npm --prefix web run build
uv run researchscribe
```

The launcher opens the welcome screen in your browser. For a terminal-only launch use `uv run researchscribe --no-browser` and open the printed one-time link. Refresh the welcome page to reuse your session. Ctrl+C stops the server. Start it again for a fresh session.

Application storage defaults to `~/.local/share/researchscribe`. Set `RESEARCHSCRIBE_DATA_DIR` to choose another application data directory. If storage is unavailable, correct write access or the directory location and select Retry. Restart the launcher after changing the environment variable.

Name a study and choose **Connect an ongoing project** or **Begin with a question**, then select **Create project**. **Open saved project** lets you reopen a local project after restarting. Projects begin with **No folder selected**. See the [F02 walkthrough](docs/development/features/F02/README.md) for test steps.

The project dashboard shows the saved starting point, creation date and research access. To switch studies, select **Open saved project** in the workspace rail, or under **Menu** on smaller screens. **Create another project** returns to the welcome form. See the [F03 dashboard walkthrough](docs/development/features/F03/README.md) and [F04 navigation walkthrough](docs/development/features/F04/README.md).

Open **Settings** from the welcome screen or workspace menu to choose an appearance and control whether launch opens the browser. Save changes to apply appearance immediately and startup behavior on the next launch. See the [F05 settings walkthrough](docs/development/features/F05/README.md).

See the [F01 feature record and walkthrough](docs/development/features/F01/README.md) for review steps. Run the foundation checks with `python3 -m unittest discover -s tests/repository -v` and the launch checks with `uv run python -m unittest discover -s tests/bootstrap -v`. For browser checks, build the UI, run `npm --prefix web exec -- playwright install chromium`, then `npm --prefix web exec -- playwright test web/tests/launch.spec.ts`.

From a project dashboard, select **Initialize workflow** to save the seven-phase plan for that project. The dashboard shows its saved phase order and the next setup step. See the [F06 workflow walkthrough](docs/development/features/F06/README.md).

Select **Phases** in project navigation or **View phases** on the initialized workflow to see the sequence, prerequisites, and what each phase covers. See the [F07 phase walkthrough](docs/development/features/F07/README.md).

Open **Approvals** in a project to view submitted reviews and their decisions. Projects without submitted candidates show an empty inbox. See the [F08 sample workspace and walkthrough](docs/development/features/F08/README.md).

Open **Revision history** from an approval to inspect earlier saved revisions and compare their review material. See the [F09 walkthrough](docs/development/features/F09/README.md).

Open **Activity** in a project to see its status summary and a timeline of saved changes, newest first. The timeline updates while the view is open and reconnects after an interruption. **Load older activity** pages back through earlier entries. Projects saved before this upgrade begin with **Activity recording began with this upgrade**. See the [F10 walkthrough](docs/development/features/F10/README.md).

Under **Settings › Agent providers**, check the **Codex App Server** and **Claude**, then choose one as the **Active provider**. Only a provider whose latest check succeeded can be made active. Codex runs with its own profile under the data directory, never `~/.codex`. Select **Sign in with ChatGPT** and finish on the page it links to. Set `RESEARCHSCRIBE_CODEX_PATH` to use a Codex CLI that isn't on `PATH`. Claude uses the credentials the Anthropic SDK already finds: run `ant auth login`, or set `ANTHROPIC_API_KEY` before launching. ResearchScribe never asks for a key. Claude API requests bill your Claude Console organization. A check sends no project material. See the [F11 walkthrough](docs/development/features/F11/README.md).

Agent analysis stays **Unavailable** until the active provider's **Execution restrictions** are verified, and no setting overrides that. Select **Verify execution restrictions** on a connected provider. The boundary proof sends one short, fictional request with no project material, and it counts toward your ChatGPT plan or Claude Console usage. For Codex, ResearchScribe needs Linux with Landlock (kernel 6.7 or later) and the standalone, statically linked Codex binary. On other systems Codex can still be checked and signed in, but its restrictions read **Failed**. Verification stops applying when the Codex version, the Anthropic SDK version, the Claude endpoint or the restriction policy changes, and you verify again. See the [F12 walkthrough](docs/development/features/F12/README.md).
