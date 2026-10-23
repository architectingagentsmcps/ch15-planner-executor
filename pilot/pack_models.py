from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field, JsonValue

from .capabilities import LessonID
from .schemas import StrictModel


class PackIn(StrictModel):
    request_id: UUID = Field(default_factory=uuid4)
    mode: Literal["sequential", "parallel"] = "sequential"
    document_id: LessonID = "network-access-vlans"
    cidr: str = Field(default="192.0.2.70/26", min_length=3, max_length=43)
    allow_draft_preview: bool = Field(default=False, strict=True)
    max_tasks: int = Field(default=3, strict=True, ge=0, le=3)
    delay_ms: int = Field(default=150, strict=True, ge=0, le=300)
    fixture: Literal["base", "practice-fails", "pause"] = "base"


class Part(StrictModel):
    kind: Literal["explanation", "practice", "calculation"]
    status: Literal["completed", "failed"]
    reason_code: str
    result: dict[str, JsonValue] | None = None


class PackOut(StrictModel):
    status: Literal["running", "completed", "partial", "failed", "denied"]
    reason_code: str
    workflow_id: str | None = None
    run_id: str | None = None
    replayed: bool = False
    mode: Literal["sequential", "parallel"] | None = None
    elapsed_ms: int | None = None
    activity_attempts: int | None = None
    parts: list[Part] = Field(default_factory=list)
    qualification: str = "Three actual activities; controlled delay, not a production latency benchmark."
