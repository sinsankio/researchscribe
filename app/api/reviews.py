from pathlib import Path
import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, StringConstraints, model_validator

from app.domain import reviews


class DecisionInput(BaseModel):
    action: Literal["approve", "request_changes"]
    feedback: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""

    @model_validator(mode="after")
    def require_change_feedback(self):
        if self.action == "request_changes" and not self.feedback:
            raise ValueError("Feedback is required when requesting changes")
        return self


def review_routes(directory: Path, require_session):
    router = APIRouter(prefix="/v1", dependencies=[Depends(require_session)])

    @router.get("/projects/{project_id}/reviews")
    def list_project_reviews(project_id: str):
        try:
            return reviews.list_reviews(directory, project_id)
        except reviews.ReviewNotFound:
            raise HTTPException(404, "project_not_found") from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None

    @router.get("/projects/{project_id}/reviews/{review_id}")
    def review_details(project_id: str, review_id: str, response: Response):
        try:
            detail, etag = reviews.get_review(directory, project_id, review_id)
        except reviews.ReviewNotFound:
            raise HTTPException(404, "review_not_found") from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None
        response.headers["ETag"] = etag
        return detail

    @router.get("/projects/{project_id}/reviews/{review_id}/revisions")
    def revision_list(project_id: str, review_id: str):
        try:
            return reviews.list_revisions(directory, project_id, review_id)
        except reviews.ReviewNotFound:
            raise HTTPException(404, "review_not_found") from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None

    @router.get("/projects/{project_id}/reviews/{review_id}/revisions/{revision}")
    def revision_details(project_id: str, review_id: str, revision: int):
        try:
            return reviews.get_revision(directory, project_id, review_id, revision)
        except reviews.ReviewNotFound:
            raise HTTPException(404, "revision_not_found") from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None

    @router.post("/reviews/{review_id}/decisions", status_code=201)
    def decide(
        review_id: str, payload: DecisionInput,
        idempotency_key: Annotated[str, Header(min_length=1, max_length=128)],
        if_match: Annotated[str | None, Header()] = None,
    ):
        if if_match is None:
            raise HTTPException(428, "review_revision_required")
        try:
            return reviews.record_decision(
                directory, review_id=review_id, expected=if_match, request_key=idempotency_key,
                action=payload.action, feedback=payload.feedback,
            )
        except reviews.ReviewNotFound:
            raise HTTPException(404, "review_not_found") from None
        except reviews.StaleReview:
            raise HTTPException(412, "review_changed") from None
        except reviews.DecisionConflict as error:
            raise HTTPException(409, str(error)) from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None

    return router
