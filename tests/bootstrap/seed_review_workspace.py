"""Create a fictional F08 walkthrough workspace in an empty directory."""

from pathlib import Path
import sys

from app.domain.projects import create_project
from app.domain.reviews import submit_candidate
from app.domain.workflows import initialize_workflow


def seed(directory: Path):
    if directory.exists() and any(directory.iterdir()):
        raise ValueError("Use an empty directory for the sample workspace")
    project = create_project(directory, "sample-orchard", "Orchard (sample)", "ongoing")
    create_project(directory, "sample-empty", "Empty project (sample)", "question")
    initialize_workflow(directory, project["id"])

    def candidate(target, phase, title, preview):
        return submit_candidate(
            directory, project_id=project["id"], target_key=target.lower(), target_label=target,
            phase_key=phase, title=title, preview=preview, inputs=("Fictional Orchard study brief",),
        )

    candidate("Thesis", "requirements", "Requirements brief (sample)",
              "Earlier version of the fictional Orchard thesis brief.")
    thesis_review = candidate("Thesis", "requirements", "Requirements brief (sample)",
                              "Fictional review. Scope the thesis to transfer across the two recorded conditions.")
    candidate("Paper", "requirements", "Paper brief (sample)",
              "Fictional review. Define the paper's audience and decide which result to report.")
    candidate("Thesis", "sources", "Source scope (sample)",
              "Fictional review. Inspect the listed source scope after requirements have been approved.")
    print(f"/#/projects/{project['id']}/approvals/{thesis_review}")


if __name__ == "__main__":
    seed(Path(sys.argv[1]))
