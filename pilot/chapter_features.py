import os

import httpx

from .capabilities import read_lesson, list_practice
from .corpus import PilotError
from .lab_support import initialize
from .network_math import calculate_ipv4
from .planning import PlanIn, PlanOut, verify_plan_output
from .schemas import ErrorOut


MCP_TOOLS = [read_lesson, list_practice, calculate_ipv4]


class PlannerClient:
    async def execute(self, request):
        try:
            async with httpx.AsyncClient(timeout=25) as client:
                response = await client.post(
                    os.environ.get("PLANNER_AGENT_URL", "http://planner-agent:8006") + "/execute",
                    json=request.model_dump())
                response.raise_for_status()
            return PlanOut.model_validate(response.json())
        except httpx.HTTPError as exc:
            raise PilotError("PLANNER_UNAVAILABLE") from exc
        except ValueError as exc:
            raise PilotError("PLANNER_OUTPUT_INVALID") from exc


def register(app, database, compare_handler, feature_tools):
    @app.post("/planning/execute", response_model=PlanOut, responses={503: {"model": ErrorOut}})
    async def execute(request: PlanIn):
        """Execute a validated bounded graph; repair never expands tool or step permissions."""
        output = await (feature_tools or PlannerClient()).execute(request)
        return verify_plan_output(database(), request, output)
