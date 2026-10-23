"""Actual deployed HTTP/MCP/Temporal/LangGraph acceptance, with retained adverse rows."""

from datetime import datetime, timezone
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
chapter = json.loads((ROOT / "chapter.json").read_text())
base = f"http://127.0.0.1:{chapter['port']}/api"


def api(path, body=None):
    with urlopen(Request(base + path, headers={"Content-Type": "application/json"},
                         data=json.dumps(body).encode() if body is not None else None),
                 timeout=20) as response:
        return json.load(response)


def wait_pack(key):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        result = api("/packs/" + key)
        if result["status"] != "running":
            return result
        time.sleep(0.2)
    raise AssertionError("Actual Temporal workflow did not finish within 60 seconds")


checks, artifacts = [], {}
number = chapter["number"]
if number == 13:
    questions = ["What is a VLAN?", "How many bits does an IPv4 address have?",
                 "How does a router choose a matching route?", "What can DHCP supply?",
                 "How does an ordered IPv4 ACL decide?", "Is JSON an authorization mechanism?"]
    for question in questions:
        result = api("/routing/answer", {"question": question, "allow_draft_preview": True})
        assert result["status"] == "completed" and result["calls"] == 1, result
        assert result["evidence"]["quote"] and result["evidence"]["source_sha256"]
    checks.append("six supported tasks traverse two actual scoped specialists and native MCP")
    for question, code in [("Compare VLAN and DHCP", "AMBIGUOUS_TOPIC"),
                            ("How do BGP communities work?", "UNSUPPORTED_TOPIC"),
                            ("Do VLANs encrypt?", "TOPIC_MATCH_IS_NOT_TASK_SUPPORT")]:
        result = api("/routing/answer", {"question": question})
        assert result["reason_code"] == code and result["calls"] == 0, result
    result = api("/routing/answer", {"allow_draft_preview": True, "fixture": "wrong-specialist"})
    assert result["reason_code"] == "SPECIALIST_SCOPE_DENIED" and result["evidence"] is None, result
    checks.append("ambiguity/task mismatch do not dispatch; actual wrong-specialist server denies scope")
elif number == 14:
    runs = []
    for mode in ("sequential", "parallel"):
        key = str(uuid4())
        body = {"request_id": key, "allow_draft_preview": True, "mode": mode}
        started = api("/packs", body)
        assert started["status"] == "running", started
        result = wait_pack(key)
        assert result["status"] == "completed" and result["activity_attempts"] == 3, result
        events = api(f"/packs/{key}/events")["events"]
        assert events.count("EVENT_TYPE_ACTIVITY_TASK_SCHEDULED") == 3, events
        assert events.count("EVENT_TYPE_ACTIVITY_TASK_COMPLETED") == 3, events
        repeated = api("/packs", body)
        assert repeated["replayed"] and repeated["workflow_id"] == started["workflow_id"]
        try:
            api("/packs", {**body, "delay_ms": 10})
        except HTTPError as exc:
            assert exc.code == 409
        else:
            raise AssertionError("Changed idempotent payload did not conflict")
        runs.append({"mode": mode, "request_id": key, "result": result, "events": events})
    assert [part["result"] for part in runs[0]["result"]["parts"]] == [
        part["result"] for part in runs[1]["result"]["parts"]]
    assert api("/packs", {"allow_draft_preview": True, "max_tasks": 2})["reason_code"] == "TASK_BUDGET_EXHAUSTED"
    key = str(uuid4())
    api("/packs", {"request_id": key, "allow_draft_preview": True, "fixture": "practice-fails",
                   "mode": "parallel"})
    partial = wait_pack(key)
    assert partial["status"] == "partial" and [row["status"] for row in partial["parts"]] == [
        "completed", "failed", "completed"], partial
    checks += ["actual sequential/parallel three-activity histories, identical verified task results",
               "same-key replay and changed-payload conflict; pre-start fan-out denial",
               "actual failed activity retains two verified parts and a visible partial outcome"]
    artifacts = {"comparisons": runs, "partial": partial}
else:
    base_request = {"allow_draft_preview": True}
    for extra, code in [({"fixture": "unknown-tool"}, "UNKNOWN_PLAN_TOOL"),
                         ({"fixture": "too-many"}, "PLAN_STEP_BUDGET_EXHAUSTED"),
                         ({"fixture": "invalid-argument"}, "INVALID_PLAN_ARGUMENTS"),
                         ({"max_calls": 1}, "PLAN_CALL_BUDGET_EXHAUSTED"),
                         ({"fixture": "wrong-order"}, "READ_BEFORE_PRACTICE_REQUIRED")]:
        result = api("/planning/execute", {**base_request, **extra})
        assert result["status"] == "denied" and result["reason_code"] == code and result["calls"] == 0, result
    repaired = api("/planning/execute", {**base_request, "fixture": "wrong-order", "repair_once": True})
    assert repaired["status"] == "completed" and repaired["repairs"] == 1 and repaired["calls"] == 2, repaired
    for goal, count in [("understand", 1), ("practise", 2), ("subnet", 1)]:
        result = api("/planning/execute", {**base_request, "goal": goal})
        assert result["status"] == "completed" and result["calls"] == count
    checks += ["actual separate LangGraph planner rejects invalid/oversized plans before native MCP dispatch",
               "same wrong-order candidate denied without repair and completed after one bounded repair",
               "all three retained goals execute and verify actual native MCP source/arithmetic results"]
    artifacts = {"repaired_plan": repaired}
out = ROOT / "docs/evidence/chapter-runtime.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps({"status": "passed", "chapter": number, "checks": checks,
                          "artifacts": artifacts, "recorded_at": datetime.now(timezone.utc).isoformat(),
                          "qualification": "Actual deterministic author-machine runtime; not production, "
                          "independent learner, live Azure or unrestricted semantic qualification"},
                         indent=2) + "\n")
print(json.dumps({"status": "passed", "chapter": number, "checks": len(checks)}))
