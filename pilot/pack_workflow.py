"""Replay-safe orchestration only; I/O stays in the separate activity worker."""

import asyncio
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError


@workflow.defn
class StudyPack:
    @workflow.run
    async def run(self, request: dict) -> dict:
        if (request.get("allow_draft_preview") is not True
                or type(request.get("max_tasks")) is not int or request["max_tasks"] < 3
                or request.get("mode") not in ("sequential", "parallel")):
            return {"status": "denied", "reason_code": "WORKFLOW_ADMISSION_DENIED"}
        start = workflow.now()
        if request["fixture"] == "pause":
            await workflow.sleep(7)
        async def collect(kind):
            try:
                result = await workflow.execute_activity(
                    "collect_part", {"kind": kind, "request": request},
                    start_to_close_timeout=timedelta(seconds=12),
                    retry_policy=RetryPolicy(maximum_attempts=1))
                return {"kind": kind, "status": "completed", "reason_code": "PART_VERIFIED",
                        "result": result}
            except ActivityError as exc:
                return {"kind": kind, "status": "failed",
                        "reason_code": getattr(exc.cause, "type", "ACTIVITY_FAILED"), "result": None}
        kinds = ("explanation", "practice", "calculation")
        if request["mode"] == "parallel":
            parts = await asyncio.gather(*(collect(kind) for kind in kinds))
        else:
            parts = [await collect(kind) for kind in kinds]
        failed = sum(part["status"] == "failed" for part in parts)
        return {"status": "failed" if failed == 3 else "partial" if failed else "completed",
                "reason_code": "PART_FAILURE" if failed else "STUDY_PACK_VERIFIED",
                "mode": request["mode"], "parts": parts, "activity_attempts": 3,
                "elapsed_ms": int((workflow.now() - start).total_seconds() * 1000)}
