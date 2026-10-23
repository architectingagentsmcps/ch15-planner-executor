# Chapter 15 — Plan, Admit, Execute, Verify

Run an actual bounded LangGraph; reject invalid plans and measure one deterministic order repair.

Standalone local project: `ch15-planner-executor`. No earlier chapter or shared authoring
directory is required at runtime.

## Run with Docker Compose

```bash
cp .env.example .env
# Replace POSTGRES_PASSWORD with a fresh local value.
docker compose up --build -d --wait --wait-timeout 240
docker compose ps -a
```

UI: <http://127.0.0.1:8294> — choose **Chapter lab**.
Swagger: <http://127.0.0.1:8294/api/docs>.
Chapter 14 additionally runs the **actual Temporal UI** at
<http://127.0.0.1:8393>. Its engine stores workflow/visibility data in separate
PostgreSQL databases on this chapter's PostgreSQL service.

Only the UI and Chapter 14's Temporal UI are loopback-published. Database,
gRPC, API, agents, MCP and worker stay private. Each actual agent and MCP server
has its own Python module/container:

- Chapter 13: `network_agent.py`, `services_agent.py`, plus the common
  `study_agent.py` and `course_mcp.py`.
- Chapter 14: common study agent/MCP plus a separate `workflow_worker.py`,
  actual Temporal server and UI. Activities, not workflow replay, perform I/O.
- Chapter 15: `planner_agent.py` runs an actual bounded LangGraph; common
  study agent/MCP preserve the same comparison baseline.

The seed is an expected successful one-shot. Python services use the locked
Python 3.12 image. Dependency installation is not evidence of framework use:
only Chapter 14 executes Temporal and only Chapter 15 executes LangGraph here.

For an existing rehearsal volume, reuse its original private credentials:

```bash
docker compose --env-file /absolute/private/ccna-ch15.env up -d
docker compose --env-file /absolute/private/ccna-ch15.env stop
```

Stop retains PostgreSQL and workflow history. Do not replace the password
against an existing volume or delete another project's volumes/networks.
Keep secrets outside Git, logs, query strings and screenshots.

## Learn and verify

Follow [the current workshop and ADRs](docs/fourth-workshop.md) and
[actual API contracts](docs/fourth-api.md). The UI includes ingested sources,
API inventory, working Swagger, specific concept flashcards, architecture,
formulas, models, code, tools, glossary and seven original formative questions.
Abbreviations remain collapsed and the understanding check is last.

```bash
python3 scripts/verify_runtime.py
python3 scripts/verify_chapter.py
docker run --rm -e PYTHONPATH=/app \
  -v "$PWD/tests:/app/tests:ro" \
  -v "$PWD/requirements.txt:/app/requirements.txt:ro" \
  ccna-ch15-python:0.1.0 \
  python -m pytest -q -p no:cacheprovider /app/tests
cd frontend
npm ci
npm run build
CHROME_PATH=/absolute/path/to/chrome npm run test:e2e
```

Actual acceptance reports: `docs/evidence/`. Stable chapter screenshots:
`screenshots/`, including actual Temporal history in Chapter 14.
`chapter-source-manifest.json` protects generated source from unnoticed drift;
it is not an adversarial signing system.

## Boundaries

Original partial **CCNA v1.1 author-draft** teaching data, not official Cisco
courseware, exam dumps, full objective coverage or independently reviewed material.
Explicitly approve preview before using draft evidence. No real-device writes.

Routing supports six retained facts, not arbitrary questions sharing a keyword.
Specialists are bounded deterministic reference services, not autonomous model
reasoning. Chapter 14's explicit teaching delay and tiny workload are not
production speedup evidence. Partial packs retain failed rows. Chapter 15's
single repair is deterministic ordering, not LLM reflection; its in-memory
graph is not durable checkpointing.

`PROPOSAL_MODE=azure` opts into the **shared comparison proposer** only.
Configure `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_DEPLOYMENT`,
`AZURE_OPENAI_API_KEY` and `AZURE_OPENAI_API_VERSION`. Provider/configuration
errors are explicit, never a silent deterministic fallback. This does not
deploy the application to Azure or qualify live Azure behavior.

Production learner IAM, encryption, quotas, migrations, worker/version
rollouts, broader recovery/scale, independent learner/device review and release
approval remain open. An engine's successful replay is not a production sign-off.

## Repository names and existing Docker data

Repository folders use `chNN-...` names. Run Docker Compose from this repository.
The explicit `name:` in `compose.yaml` intentionally stays unchanged when the
folder is renamed, preserving existing containers, networks and PostgreSQL
volumes. Keep the same private environment file and project name when reusing
data; a different `-p` selects a separate project and its resources.
