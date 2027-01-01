"""Verify evidence against original gold manifest, case IDs and actual trace counts."""
import json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
m=(ROOT/"cases.json").read_bytes();manifest=json.loads(m)["cases"];report=json.loads((ROOT/"evidence/report.json").read_text());s=report["summary"];rows=report["cases"]
assert s["manifest_sha256"]==hashlib.sha256(m).hexdigest()
assert len(rows)==len(manifest)==211 and {r["id"] for r in rows}=={r["id"] for r in manifest}
assert all(r["actual_steps"] and r["actual_state"] and r["verdict"]=="PASS" and not r["issues"] for r in rows)
assert sum(len(r["actual_steps"]) for r in rows)==s["outer_http_requests"]
assert sum(len(r["actual_state"]["persisted_runs"]) for r in rows)==s["workflow_runs"]
assert sum(x["result"]["executed"] for r in rows for x in r["actual_state"]["persisted_runs"])==s["workflow_step_executions"]
browser=json.loads((ROOT/"evidence/browser/browser-report.json").read_text());assert browser["summary"]["passed"]==len(browser["cases"])==5
assert all((ROOT/"evidence/browser"/r["screenshot"]).is_file() for r in browser["cases"])
print(json.dumps({"unique_core_contracts":211,"core_passed":211,"actual_browser_smoke":5,"verified_ids":True,"manifest_sha256":s["manifest_sha256"],"trace_counts_recomputed":True},indent=2))
