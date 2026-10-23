"""One Temporal worker container; activities perform the actual native MCP reads."""

import asyncio
import os

from temporalio import activity
from temporalio.client import Client
from temporalio.exceptions import ApplicationError
from temporalio.worker import Worker

from .corpus import PilotError
from .lab_contracts import Operation, execute
from .mcp_client import RemoteTools
from .pack_models import PackIn
from .pack_workflow import StudyPack
from .store import default_store


@activity.defn
async def collect_part(value: dict) -> dict:
    request = PackIn.model_validate({k: v for k, v in value["request"].items()
                                     if k != "corpus_sha256"})
    if not request.allow_draft_preview or request.max_tasks < 3:
        raise ApplicationError("Admission denied", type="ACTIVITY_ADMISSION_DENIED", non_retryable=True)
    kind = value["kind"]
    if kind not in ("explanation", "practice", "calculation"):
        raise ApplicationError("Unknown part", type="UNKNOWN_PART", non_retryable=True)
    if kind == "practice" and request.fixture == "practice-fails":
        raise ApplicationError("Controlled fixture", type="PRACTICE_FIXTURE_FAILED", non_retryable=True)
    store = default_store()
    if store.snapshot()["metadata"]["corpus_sha256"] != value["request"]["corpus_sha256"]:
        raise ApplicationError("Source revision changed", type="SOURCE_REVISION_CHANGED", non_retryable=True)
    await asyncio.sleep(request.delay_ms / 1000)
    operation = Operation(
        name={"explanation": "read_lesson", "practice": "list_practice", "calculation": "calculate_ipv4"}[kind],
        arguments={"cidr": request.cidr} if kind == "calculation" else {"document_id": request.document_id})
    try:
        return await execute(store, RemoteTools(), operation)
    except PilotError as exc:
        raise ApplicationError("Capability failed", type=exc.code, non_retryable=True) from exc


async def main():
    client = await Client.connect(os.environ.get("TEMPORAL_ADDRESS", "temporal:7233"))
    async with Worker(client, task_queue="ccna-study-packs", workflows=[StudyPack],
                      activities=[collect_part], max_concurrent_activities=3):
        async def health(reader, writer):
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\nConnection: close\r\n\r\nready")
            await writer.drain()
            writer.close()
            await writer.wait_closed()
        server = await asyncio.start_server(health, "0.0.0.0", 8007)
        async with server:
            await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
