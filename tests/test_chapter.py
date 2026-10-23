import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient
import pytest

from pilot.api import create_app
from pilot.capabilities import lesson, lesson_result
from pilot.chapter import SPEC
from pilot.core import compare
from pilot.lab_contracts import FACTS, QUESTIONS, Operation
from pilot.network_math import subnet
from pilot.planning import PlanIn, run_plan, verify_plan_output
from pilot.routing import ROLES, RouteIn, SpecialistOut, route, specialist_app
from pilot.store import Store


class Tools:
    def __init__(self, store):
        self.store, self.calls, self.corrupt = store, 0, False
    async def call(self, name, arguments):
        self.calls += 1
        if name == "calculate_ipv4":
            value = {"status": "completed", "result": subnet(arguments["cidr"])}
            if self.corrupt:
                value["result"]["usable_hosts"] += 1
        else:
            value = lesson_result(self.store, arguments["document_id"], name == "list_practice")
            if self.corrupt:
                value["text"] += " forged"
        return value
    async def respond(self, role, document_id):
        from pilot.corpus import PilotError
        if document_id not in ROLES[role]:
            raise PilotError("SPECIALIST_SCOPE_DENIED")
        self.calls += 1
        source = lesson(self.store, document_id)
        quote = FACTS[document_id]
        start = source["text"].find(quote)
        return SpecialistOut(role=role, document_id=document_id, quote=quote,
                             source_sha256=source["source_sha256"], start=start,
                             end=start+len(quote)).model_dump()
    async def execute(self, request):
        return await run_plan(self.store, self, request)


@pytest.fixture
def lab(tmp_path):
    store = Store("sqlite:///" + str(tmp_path / "fourth.sqlite"))
    store.seed()
    tools = Tools(store)
    async def local(request):
        return await compare(**request.model_dump())
    with TestClient(create_app(store, local, tools)) as client:
        yield client, tools, store
    store.engine.dispose()


def test_identity_learning_and_seven_questions(lab):
    client, _, _ = lab
    assert client.get("/chapter").json()["number"] == SPEC.number
    content = client.get("/knowledge").json()
    assert len(content["questions"]) == 7 and "correct" not in content["questions"][0]
    assert content["sections"][-1]["id"] == "understanding"
    assert client.post("/understanding", json={
        "answers": [question.correct for question in SPEC.questions]}).json()["score"] == 7


@pytest.mark.skipif(SPEC.number != 13, reason="Routing chapter")
def test_routing_support_is_separate_from_topic_and_scope(lab):
    client, tools, _ = lab
    for question in QUESTIONS.values():
        result = client.post("/routing/answer", json={
            "question": question, "allow_draft_preview": True}).json()
        assert result["status"] == "completed" and result["calls"] == 1
    count = tools.calls
    for question, code in [("Compare VLAN and DHCP", "AMBIGUOUS_TOPIC"),
                            ("What is BGP?", "UNSUPPORTED_TOPIC"),
                            ("Do VLANs encrypt traffic?", "TOPIC_MATCH_IS_NOT_TASK_SUPPORT")]:
        value = client.post("/routing/answer", json={"question": question}).json()
        assert value["reason_code"] == code and value["calls"] == 0
    for body in ({}, {"allow_draft_preview": True, "max_calls": 0}):
        assert client.post("/routing/answer", json=body).json()["status"] == "denied"
    assert tools.calls == count
    result = client.post("/routing/answer", json={
        "allow_draft_preview": True, "fixture": "wrong-specialist"}).json()
    assert result["reason_code"] == "SPECIALIST_SCOPE_DENIED" and result["evidence"] is None


@pytest.mark.skipif(SPEC.number != 13, reason="Specialist boundary")
def test_specialist_enforces_own_scope_and_exact_reply(lab):
    _, tools, store = lab
    with TestClient(specialist_app("network", store, tools)) as client:
        assert client.post("/respond", json={
            "document_id": "dhcp-and-dns", "allow_draft_preview": True}).status_code == 403
        assert tools.calls == 0
        assert client.post("/respond", json={"document_id": "network-access-vlans"}).status_code == 422
        assert client.post("/respond", json={"document_id": "network-access-vlans",
                           "allow_draft_preview": True}).status_code == 200
        tools.corrupt = True
        assert client.post("/respond", json={"document_id": "network-access-vlans",
                           "allow_draft_preview": True}).status_code == 503


@pytest.mark.skipif(SPEC.number != 14, reason="Temporal admission")
def test_workflow_admission_before_client_start(lab):
    from pilot.api import create_app
    _, _, store = lab
    fake = SimpleNamespace(start_workflow=AsyncMock(return_value=SimpleNamespace(
        first_execution_run_id="unit-run")))
    with TestClient(create_app(store, feature_tools=fake)) as client:
        assert client.post("/packs", json={}).json()["status"] == "denied"
        assert client.post("/packs", json={
            "allow_draft_preview": True, "max_tasks": 2}).json()["reason_code"] == "TASK_BUDGET_EXHAUSTED"
        assert client.post("/packs", json={
            "allow_draft_preview": True, "cidr": "192.0.2.1/33"}).json()["reason_code"] == "INVALID_PACK_ARGUMENTS"
        fake.start_workflow.assert_not_awaited()
        assert client.post("/packs", json={"allow_draft_preview": True}).json()["status"] == "running"
        assert fake.start_workflow.await_count == 1
        args = fake.start_workflow.call_args
        assert args.kwargs["memo"]["request"]["corpus_sha256"] == store.snapshot()["metadata"]["corpus_sha256"]
        assert client.post("/packs", json={"allow_draft_preview": 1}).status_code == 422


@pytest.mark.skipif(SPEC.number != 14, reason="Replay-safe workflow structure")
def test_workflow_same_work_bounded_parallelism_and_partial_policy(lab, monkeypatch):
    from pilot import pack_workflow as module
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(module.workflow, "now", lambda: now)
    active, peak, names = 0, 0, []
    async def collect(name, value, **kwargs):
        nonlocal active, peak
        assert kwargs["retry_policy"].maximum_attempts == 1
        names.append(value["kind"]); active += 1; peak = max(peak, active)
        await asyncio.sleep(0.01)
        active -= 1
        return {"fixture": value["kind"]}
    monkeypatch.setattr(module.workflow, "execute_activity", collect)
    for mode, expected in [("sequential", 1), ("parallel", 3)]:
        peak = 0; names.clear()
        result = asyncio.run(module.StudyPack().run(
            {"allow_draft_preview": True, "max_tasks": 3, "mode": mode, "fixture": "base"}))
        assert result["status"] == "completed" and result["activity_attempts"] == 3
        assert names == ["explanation", "practice", "calculation"] and peak == expected
    class FailedActivity(Exception):
        cause = SimpleNamespace(type="PRACTICE_FIXTURE_FAILED")
    monkeypatch.setattr(module, "ActivityError", FailedActivity)
    async def failing(name, value, **kwargs):
        if value["kind"] == "practice":
            raise FailedActivity()
        return {"fixture": value["kind"]}
    monkeypatch.setattr(module.workflow, "execute_activity", failing)
    result = asyncio.run(module.StudyPack().run(
        {"allow_draft_preview": True, "max_tasks": 3, "mode": "parallel", "fixture": "base"}))
    assert result["status"] == "partial"
    assert [row["status"] for row in result["parts"]] == ["completed", "failed", "completed"]


@pytest.mark.skipif(SPEC.number != 15, reason="Actual LangGraph execution")
def test_plan_rejects_before_dispatch_and_repairs_only_once(lab):
    client, tools, _ = lab
    base = {"allow_draft_preview": True}
    for extra, reason in [
        ({"fixture": "unknown-tool"}, "UNKNOWN_PLAN_TOOL"),
        ({"fixture": "too-many"}, "PLAN_STEP_BUDGET_EXHAUSTED"),
        ({"fixture": "invalid-argument"}, "INVALID_PLAN_ARGUMENTS"),
        ({"max_steps": 1}, "PLAN_STEP_BUDGET_EXHAUSTED"),
        ({"max_calls": 1}, "PLAN_CALL_BUDGET_EXHAUSTED"),
        ({"fixture": "wrong-order"}, "READ_BEFORE_PRACTICE_REQUIRED")]:
        result = client.post("/planning/execute", json={**base, **extra}).json()
        assert result["reason_code"] == reason and result["calls"] == 0, result
    assert tools.calls == 0
    result = client.post("/planning/execute", json={
        **base, "fixture": "wrong-order", "repair_once": True}).json()
    assert result["status"] == "completed" and result["calls"] == 2 and result["repairs"] == 1
    assert result["events"].count("one-order-repair") == 1
    assert client.post("/planning/execute", json={
        **base, "fixture": "too-many", "repair_once": True}).json()["calls"] == 0


@pytest.mark.skipif(SPEC.number != 15, reason="Plan source and arithmetic contracts")
def test_plan_goals_and_invalid_outputs_remain_explicit(lab):
    client, tools, _ = lab
    for goal, calls in [("understand", 1), ("practise", 2), ("subnet", 1)]:
        result = client.post("/planning/execute", json={
            "goal": goal, "allow_draft_preview": True}).json()
        assert result["status"] == "completed" and result["calls"] == calls
    from pilot.corpus import PilotError
    for original, changed in [
        ({"goal": "understand"}, {"goal": "practise"}),
        ({"goal": "understand"}, {"document_id": "dhcp-and-dns"}),
        ({"goal": "subnet"}, {"cidr": "198.51.100.7/24"}),
    ]:
        request = PlanIn(allow_draft_preview=True, **original)
        output = asyncio.run(run_plan(lab[2], tools, request))
        with pytest.raises(PilotError, match="PLANNER_OUTPUT_INVALID"):
            verify_plan_output(lab[2], request.model_copy(update=changed), output)
    tools.corrupt = True
    value = client.post("/planning/execute", json={"allow_draft_preview": True}).json()
    assert value["status"] == "failed" and value["reason_code"] == "TOOL_OUTPUT_INVALID"
    assert value["calls"] == 1 and not value["results"]
    assert client.post("/planning/execute", json={"max_calls": True}).status_code == 422
