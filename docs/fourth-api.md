# Routing, workflow and planner API contracts

The UI derives its inventory from `/api/openapi.json`. Locally hosted Swagger
is `/api/docs`. Fixed request models reject unknown fields and invalid bounds
with 422. Database/source/transport failures are explicit 503 `{"detail":"CODE"}`.
The common health, corpus, comparison and Knowledge Base APIs remain unchanged.

| Chapter | Method | Path after /api | Result |
|---|---|---|---|
| 13 | POST | /routing/answer | Completed retained fact, clarify, abstained, denied or explicit specialist failure |
| 14 | POST | /packs | Accepted durable workflow or pre-start denial; same key/different payload conflicts 409 |
| 14 | GET | /packs/{request_id} | Actual running/terminal state and source-verified parts; unknown UUID 404 |
| 14 | GET | /packs/{request_id}/events | Actual native Temporal event types, never raw history payloads |
| 15 | POST | /planning/execute | Actual bounded LangGraph execution or explicit denied/failed outcome |

## Routing

```json
{"question":"What is a VLAN?","allow_draft_preview":true,"max_calls":1,"fixture":"base"}
```

Six explicitly retained questions are supported. Unsupported topics abstain;
multi-topic ambiguity clarifies. A recognized topic with an unsupported task
also clarifies, rather than quoting an irrelevant fact. `wrong-specialist`
actually sends the request to the other service, which enforces its own scope.
The maximum specialist call allowance is one. Evidence retains source ID,
current SHA-256 and exact quote offsets. These reference services are not
production authenticated learner endpoints.

## Durable study packs

```json
{"request_id":"00000000-0000-4000-8000-000000000001","mode":"parallel",
 "document_id":"network-access-vlans","cidr":"192.0.2.70/26",
 "allow_draft_preview":true,"max_tasks":3,"delay_ms":150,"fixture":"base"}
```

Use a fresh UUID for each intended run; retain the original UUID/payload when
retrying an uncertain acknowledgement. Temporal workflow ID is
`study-pack-{request_id}`. Repeated identical requests reuse that execution;
changed payload conflicts. This narrow contract does not close every
accepted-but-reply-lost production case.

Modes share the exact explanation/practice/calculation workload. Below three
allowed tasks, or without preview approval, no workflow starts. `practice-fails`
actually fails one activity; the result is partial, not complete. `pause`
records a seven-second durable timer before activities for restart testing.
The explicit delay is 0–300 ms per activity, not network/provider performance.
Inspect native history and the actual Temporal UI on loopback port 8393.
Engine gRPC and PostgreSQL are not host-published.

## Planner/executor

```json
{"goal":"practise","document_id":"network-access-vlans",
 "allow_draft_preview":true,"max_steps":3,"max_calls":3,
 "fixture":"wrong-order","repair_once":true}
```

Goals: understand, practise, subnet. Fixtures: base, wrong-order, unknown-tool,
too-many, invalid-argument. Non-base fixtures require the practise goal.
The complete candidate is validated before dispatch. Repair may only reorder
the retained read/practice candidate once, never add permission or increase
allowances. Every step is checked against native MCP source/arithmetic results.
Already verified work and attempted-work events survive a later step failure.
The API independently matches returned operations and arguments to the requested
goal, lesson and CIDR; valid evidence for a different task is not accepted.
There is no claim of durable LangGraph checkpoints or unrestricted LLM planning.
