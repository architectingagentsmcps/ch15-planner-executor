from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import Field, JsonValue

from .capabilities import LessonID
from .corpus import PilotError
from .lab_contracts import Operation, execute, validate_operation
from .schemas import StrictModel


class PlanIn(StrictModel):
    goal: Literal["understand", "practise", "subnet"] = "practise"
    document_id: LessonID = "network-access-vlans"
    cidr: str = Field(default="192.0.2.70/26", min_length=3, max_length=43)
    allow_draft_preview: bool = Field(default=False, strict=True)
    max_steps: int = Field(default=3, strict=True, ge=1, le=3)
    max_calls: int = Field(default=3, strict=True, ge=0, le=3)
    repair_once: bool = Field(default=False, strict=True)
    fixture: Literal["base", "wrong-order", "unknown-tool", "too-many", "invalid-argument"] = "base"


class PlanOut(StrictModel):
    status: Literal["completed", "denied", "failed"]
    reason_code: str
    proposed: list[Operation]
    events: list[str]
    calls: int = Field(ge=0, le=3)
    repairs: int = Field(ge=0, le=1)
    results: list[dict[str, JsonValue]]
    qualification: str = ("Actual LangGraph, deterministic candidate plans and one bounded order repair; "
                          "not LLM reflection, durable checkpointing or unrestricted planning.")


class PlanState(TypedDict):
    request: PlanIn
    proposed: list[Operation]
    events: list[str]
    index: int
    calls: int
    repairs: int
    status: str
    reason_code: str
    results: list[dict]
    next_node: str


def verify_plan_output(store, request, output):
    if output.calls > request.max_calls or output.repairs > int(request.repair_once):
        raise PilotError("PLANNER_OUTPUT_INVALID")
    if output.status == "denied":
        if output.calls or output.results:
            raise PilotError("PLANNER_OUTPUT_INVALID")
        return output
    if len(output.proposed) > request.max_steps:
        raise PilotError("PLANNER_OUTPUT_INVALID")
    expected_names = {"understand": ["read_lesson"], "practise": ["read_lesson", "list_practice"],
                      "subnet": ["calculate_ipv4"]}[request.goal]
    if [operation.name for operation in output.proposed] != expected_names:
        raise PilotError("PLANNER_OUTPUT_INVALID")
    for operation in output.proposed:
        expected_arguments = ({"cidr": request.cidr} if operation.name == "calculate_ipv4"
                              else {"document_id": request.document_id})
        if operation.arguments != expected_arguments:
            raise PilotError("PLANNER_OUTPUT_INVALID")
    if output.status == "completed" and not (
            output.calls == len(output.proposed) == len(output.results)):
        raise PilotError("PLANNER_OUTPUT_INVALID")
    if output.status == "failed" and output.calls != len(output.results) + 1:
        raise PilotError("PLANNER_OUTPUT_INVALID")
    for operation, result in zip(output.proposed, output.results):
        from .lab_contracts import verify_result
        verify_result(store, operation, result)
    return output


async def run_plan(store, tools, request):
    def propose(state):
        read = Operation(name="read_lesson", arguments={"document_id": request.document_id})
        practice = Operation(name="list_practice", arguments={"document_id": request.document_id})
        plan = [Operation(name="calculate_ipv4", arguments={"cidr": request.cidr})] if (
            request.goal == "subnet") else [read] if request.goal == "understand" else [read, practice]
        if request.fixture == "wrong-order":
            plan = [practice, read]
        elif request.fixture == "unknown-tool":
            plan = [Operation(name="write_router", arguments={})]
        elif request.fixture == "too-many":
            plan = [read, practice, read, practice]
        elif request.fixture == "invalid-argument":
            plan = [Operation(name="read_lesson", arguments={"document_id": "unknown"})]
        return {"proposed": plan, "events": ["candidate-proposed"]}

    def validate(state):
        reason = None
        plan = state["proposed"]
        if not request.allow_draft_preview:
            reason = "DRAFT_PREVIEW_APPROVAL_REQUIRED"
        elif request.goal != "practise" and request.fixture != "base":
            reason = "FIXTURE_REQUIRES_PRACTISE_GOAL"
        elif len(plan) > request.max_steps:
            reason = "PLAN_STEP_BUDGET_EXHAUSTED"
        elif len(plan) > request.max_calls:
            reason = "PLAN_CALL_BUDGET_EXHAUSTED"
        else:
            try:
                for operation in plan:
                    validate_operation(operation)
            except PilotError as exc:
                reason = exc.code
        if reason is None and request.goal == "practise" and [op.name for op in plan] != [
                "read_lesson", "list_practice"]:
            reason = "READ_BEFORE_PRACTICE_REQUIRED"
        repair = (reason == "READ_BEFORE_PRACTICE_REQUIRED" and request.repair_once
                  and state["repairs"] == 0)
        return {"events": state["events"] + ["plan-validated"],
                "status": "denied" if reason else "completed",
                "reason_code": reason or "PLAN_ADMITTED",
                "next_node": "repair" if repair else "finish" if reason else "execute"}

    def repair(state):
        return {"proposed": sorted(state["proposed"], key=lambda op: op.name != "read_lesson"),
                "repairs": 1, "events": state["events"] + ["one-order-repair"]}

    async def step(state):
        if state["calls"] >= request.max_calls:
            return {"status": "denied", "reason_code": "EXECUTION_CALL_BUDGET_EXHAUSTED",
                    "next_node": "finish", "events": state["events"] + ["execution-denied"]}
        operation = state["proposed"][state["index"]]
        calls = state["calls"] + 1
        events = state["events"] + [operation.name + ":admitted", operation.name + ":dispatched"]
        try:
            result = await execute(store, tools, operation)
        except PilotError as exc:
            return {"calls": calls, "events": events + [operation.name + ":failed"],
                    "status": "failed", "reason_code": exc.code, "next_node": "finish"}
        index = state["index"] + 1
        return {"calls": calls, "index": index, "results": state["results"] + [result],
                "events": events + [operation.name + ":verified"],
                "status": "completed", "reason_code": "PLAN_EXECUTED_AND_VERIFIED",
                "next_node": "execute" if index < len(state["proposed"]) else "finish"}

    def finish(state):
        return {"events": state["events"] + ["finished"]}

    builder = StateGraph(PlanState)
    for name, node in (("propose", propose), ("validate", validate), ("repair", repair),
                       ("execute", step), ("finish", finish)):
        builder.add_node(name, node)
    builder.add_edge(START, "propose")
    builder.add_edge("propose", "validate")
    builder.add_conditional_edges("validate", lambda state: state["next_node"],
                                  {"repair": "repair", "execute": "execute", "finish": "finish"})
    builder.add_edge("repair", "validate")
    builder.add_conditional_edges("execute", lambda state: state["next_node"],
                                  {"execute": "execute", "finish": "finish"})
    builder.add_edge("finish", END)
    graph = builder.compile()
    final = await graph.ainvoke({"request": request, "proposed": [], "events": [],
                                "index": 0, "calls": 0, "repairs": 0, "status": "denied",
                                "reason_code": "NOT_STARTED", "results": [], "next_node": "propose"},
                               config={"recursion_limit": 32})
    return PlanOut.model_validate({key: final[key] for key in (
        "status", "reason_code", "proposed", "events", "calls", "repairs", "results")})
