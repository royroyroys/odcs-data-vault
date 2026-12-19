from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(UTC)


class RunStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    REVIEW_REQUIRED = "review_required"
    FAILED = "failed"


class RunRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    kind: str
    environment: str
    pipeline: str | None = None
    policy: str | None = None
    status: RunStatus = RunStatus.RUNNING
    started_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime | None = None
    message: str | None = None

    def finish(self, status: RunStatus, message: str | None = None) -> RunRecord:
        return self.model_copy(
            update={"status": status, "finished_at": utc_now(), "message": message}
        )
