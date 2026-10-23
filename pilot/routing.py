from typing import Literal
import logging
import os
import re

from fastapi import FastAPI, HTTPException
import httpx
from pydantic import Field

from .capabilities import LessonID, lesson
from .corpus import PilotError
from .lab_contracts import FACTS, QUESTIONS, Operation, execute
from .mcp_client import RemoteTools
from .schemas import StrictModel
from .store import default_store


logger = logging.getLogger(__name__)
ROLES = {"network": {"ipv4-subnetting", "network-access-vlans", "routing-decisions"},
         "services": {"dhcp-and-dns", "access-control-lists", "rest-and-json"}}
TOPICS = {"ipv4-subnetting": {"ipv4", "subnet", "subnetting"},
          "network-access-vlans": {"vlan", "vlans"},
          "routing-decisions": {"route", "router", "routing"},
          "dhcp-and-dns": {"dhcp", "dns"}, "access-control-lists": {"acl", "acls"},
          "rest-and-json": {"json", "rest"}}


class SpecialistIn(StrictModel):
    document_id: LessonID
    allow_draft_preview: bool = Field(default=False, strict=True)


class SpecialistOut(StrictModel):
    role: Literal["network", "services"]
    document_id: LessonID
    source_sha256: str
    quote: str
    start: int
    end: int


def verify_specialist(store, role, document_id, reply):
    try:
        result = SpecialistOut.model_validate(reply)
    except ValueError as exc:
        raise PilotError("SPECIALIST_OUTPUT_INVALID") from exc
    source = lesson(store, document_id)
    quote = FACTS[document_id]
    start = source["text"].find(quote)
    if (start < 0 or result.role != role or document_id not in ROLES[role]
            or result.document_id != document_id or result.source_sha256 != source["source_sha256"]
            or result.quote != quote or result.start != start or result.end != start + len(quote)):
        raise PilotError("SPECIALIST_OUTPUT_INVALID")
    return result


def specialist_app(role, store=None, tools=None):
    app = FastAPI(title=f"{role} deterministic reference specialist")
    @app.get("/ready")
    def ready():
        (store or default_store()).snapshot()
        return {"status": "ready", "role": role}

    @app.post("/respond", response_model=SpecialistOut)
    async def respond(request: SpecialistIn):
        if not request.allow_draft_preview:
            raise HTTPException(422, "DRAFT_PREVIEW_APPROVAL_REQUIRED")
        if request.document_id not in ROLES[role]:
            raise HTTPException(403, "SPECIALIST_SCOPE_DENIED")
        database = store or default_store()
        try:
            result = await execute(database, tools or RemoteTools(), Operation(
                name="read_lesson", arguments={"document_id": request.document_id}))
            quote = FACTS[request.document_id]
            start = result["text"].find(quote)
            response = SpecialistOut(role=role, document_id=request.document_id,
                                     source_sha256=result["source_sha256"], quote=quote,
                                     start=start, end=start + len(quote))
            return verify_specialist(database, role, request.document_id, response.model_dump())
        except PilotError as exc:
            logger.error("Specialist request failed (%s)", exc.code)
            raise HTTPException(503, exc.code) from exc
    return app


class SpecialistClient:
    async def respond(self, role, document_id):
        url = os.environ.get(f"{role.upper()}_AGENT_URL", f"http://{role}-agent:8005")
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                response = await client.post(url + "/respond", json={
                    "document_id": document_id, "allow_draft_preview": True})
            if response.status_code == 403:
                raise PilotError("SPECIALIST_SCOPE_DENIED")
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as exc:
            raise PilotError("SPECIALIST_UNAVAILABLE") from exc
        except ValueError as exc:
            raise PilotError("SPECIALIST_OUTPUT_INVALID") from exc


class RouteIn(StrictModel):
    question: str = Field(default="What is a VLAN?", min_length=1, max_length=240)
    allow_draft_preview: bool = Field(default=False, strict=True)
    max_calls: int = Field(default=1, strict=True, ge=0, le=1)
    fixture: Literal["base", "wrong-specialist"] = "base"


class RouteOut(StrictModel):
    status: Literal["completed", "clarify", "abstained", "denied", "failed"]
    reason_code: str
    matches: list[str]
    role: str | None = None
    calls: int = Field(ge=0, le=1)
    trace: list[str]
    evidence: SpecialistOut | None = None
    qualification: str = "Keyword routing and six retained facts, not unrestricted tutoring."


async def route(store, client, request):
    normalize = lambda text: " ".join(text.casefold().strip().rstrip("?").split())
    retained = next((key for key, question in QUESTIONS.items()
                     if normalize(question) == normalize(request.question)), None)
    words = set(re.findall(r"[a-z0-9]+", request.question.casefold()))
    matches = [retained] if retained else sorted(key for key, terms in TOPICS.items() if words & terms)
    values = {"matches": matches, "calls": 0, "trace": ["classified"]}
    if len(matches) != 1:
        return RouteOut(status="clarify" if matches else "abstained",
                        reason_code="AMBIGUOUS_TOPIC" if matches else "UNSUPPORTED_TOPIC", **values)
    document_id = matches[0]
    role = next(role for role, ids in ROLES.items() if document_id in ids)
    if retained is None:
        return RouteOut(status="clarify", reason_code="TOPIC_MATCH_IS_NOT_TASK_SUPPORT",
                        role=role, **values)
    if not request.allow_draft_preview or request.max_calls == 0:
        return RouteOut(status="denied", reason_code="DRAFT_PREVIEW_APPROVAL_REQUIRED"
                        if not request.allow_draft_preview else "CALL_BUDGET_EXHAUSTED", role=role, **values)
    selected = ("services" if role == "network" else "network") if request.fixture != "base" else role
    values.update(role=selected, calls=1, trace=["classified", "admitted", "specialist-dispatched"])
    try:
        reply = await client.respond(selected, document_id)
        evidence = verify_specialist(store, selected, document_id, reply)
    except PilotError as exc:
        return RouteOut(status="failed", reason_code=exc.code, **values)
    values["trace"].append("source-verified")
    return RouteOut(status="completed", reason_code="RETAINED_TOPIC_FACT", evidence=evidence, **values)
