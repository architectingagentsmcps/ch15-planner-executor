"""One planner/executor agent module/container, using an actual bounded LangGraph."""

import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .corpus import PilotError
from .mcp_client import RemoteTools
from .planning import PlanIn, PlanOut, run_plan
from .store import default_store


app = FastAPI(title="Bounded LangGraph planner/executor")
logger = logging.getLogger(__name__)


@app.exception_handler(PilotError)
async def failure(request, exc):
    logger.error("Planner source failure (%s)", exc.code)
    return JSONResponse(status_code=503, content={"detail": exc.code})


@app.get("/ready")
def ready():
    default_store().snapshot()
    return {"status": "ready", "engine": "langgraph"}


@app.post("/execute", response_model=PlanOut)
async def execute(request: PlanIn):
    return await run_plan(default_store(), RemoteTools(), request)
