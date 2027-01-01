"""Actual HTTP contract execution with independent SQLite state checks."""
import argparse,csv,hashlib,json,tempfile,time,urllib.request,urllib.error
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
from app import serve,reset,dbconnect
ROOT=Path(__file__).resolve().parent
def request(url,s):
    payload=json.dumps(s["body"],ensure_ascii=False).encode() if "body" in s else None
    start=time.perf_counter()
    try:
        try:r=urllib.request.urlopen(urllib.request.Request(url+s["path"],data=payload,method=s["method"],headers={"Content-Type":"application/json"}),timeout=8)
        except urllib.error.HTTPError as e:r=e
        with r:out={"http":r.status,**json.loads(r.read())}
    except (OSError,ValueError) as e:out={"http":0,"transport_error":type(e).__name__}
    out["latency_ms"]=round((time.perf_counter()-start)*1000,2);return out
def snapshot(db):
    with dbconnect(db) as c:
        return {"flows":[dict(r) for r in c.execute("SELECT * FROM flows ORDER BY id")],"revisions":c.execute("SELECT COUNT(*) FROM revisions").fetchone()[0],"runs":[{"flow":r["flow"],"rev":r["rev"],"verdict":json.loads(r["result"])["verdict"]} for r in c.execute("SELECT * FROM runs ORDER BY id")],"orders":[dict(r) for r in c.execute("SELECT * FROM orders ORDER BY id")],
                "revision_history":[{"flow":r["flow"],"rev":r["rev"],"definition":json.loads(r["definition"])} for r in c.execute("SELECT * FROM revisions ORDER BY flow,rev")],"persisted_runs":[{"id":r["id"],"flow":r["flow"],"rev":r["rev"],"result":json.loads(r["result"])} for r in c.execute("SELECT * FROM runs ORDER BY id")]}
def compare(expected,actual,prefix):return [{"check":prefix+"."+k,"expected":v,"actual":actual.get(k)} for k,v in expected.items() if actual.get(k)!=v]
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,default=ROOT/"runs/latest");a=p.parse_args()
    manifest=(ROOT/"cases.json").read_bytes();cases=json.loads(manifest)["cases"];assert len(cases)==len({c["id"] for c in cases})==211
    rows=[];start=time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="flowstudio-") as temp:
        db=Path(temp)/"state.sqlite";reset(db)
        with serve(db) as url:
            for c in cases:
                reset(db);actual=[];issues=[]
                for i,s in enumerate(c["steps"],1):
                    result=request(url,s);actual.append(result);issues+=compare(s["expect"],result,f"step{i}")
                    if "verdict" in result:
                        trace=result.get("trace",[]);count=result.get("executed")
                        if len(trace)!=count or [t["step"] for t in trace]!=list(range(1,len(trace)+1)):
                            issues.append({"check":f"step{i}.trace_order","expected":"contiguous executed steps","actual":trace})
                        expected_statuses=["PASS"]*len(trace)
                        if result["verdict"]=="FAIL" and trace:expected_statuses[-1]="FAIL"
                        if [t["status"] for t in trace]!=expected_statuses:issues.append({"check":f"step{i}.trace_verdict","expected":expected_statuses,"actual":trace})
                state=snapshot(db);issues+=compare(c["expected_state"],state,"persisted")
                # Independent expected revision content from accepted authored lifecycle commands.
                revisions=[];current=None
                for expected_step in c["steps"]:
                    expected_response=expected_step["expect"]
                    route=expected_step["path"]
                    if expected_response["http"]==201 and route=="/api/flows":
                        current=expected_step["body"];revisions.append({"flow":1,"rev":1,"definition":current})
                    elif expected_response["http"]==200 and route.endswith("/edit"):
                        current=expected_step["body"]["definition"];revisions.append({"flow":1,"rev":expected_response["revision"],"definition":current})
                    elif expected_response["http"]==200 and route.endswith("/revise"):
                        revisions.append({"flow":1,"rev":expected_response["revision"],"definition":current})
                issues+=compare({"revision_history":revisions},state,"persisted")
                # Independently compare immutable persisted run result against actual response evidence.
                actual_runs=[{k:r[k] for k in ("verdict","executed","remaining","trace")} for r in actual if "trace" in r]
                persisted=[r["result"] for r in state["persisted_runs"]]
                if actual_runs!=persisted:issues.append({"check":"persisted.run_trace","expected":actual_runs,"actual":persisted})
                rows.append({**c,"actual_steps":actual,"actual_state":state,"issues":issues,"verdict":"FAIL" if issues else "PASS"})
    counts=Counter(r["verdict"] for r in rows);groups={}
    for r in rows:groups.setdefault(r["category"],Counter())[r["verdict"]]+=1
    summary={"timestamp_utc":datetime.now(timezone.utc).isoformat(),"manifest_sha256":hashlib.sha256(manifest).hexdigest(),"unique_cases":len(rows),"passed":counts["PASS"],"failed":counts["FAIL"],"gate":"PASS" if not counts["FAIL"] else "BLOCKED","outer_http_requests":sum(len(r["actual_steps"]) for r in rows),"workflow_runs":sum(len(r["actual_state"]["persisted_runs"]) for r in rows),"workflow_step_executions":sum(x["result"]["executed"] for r in rows for x in r["actual_state"]["persisted_runs"]),"target_http_requests":sum(t["op"] in ("visit","submit") and isinstance(t.get("actual"),dict) and "status" in t["actual"] for r in rows for x in r["actual_state"]["persisted_runs"] for t in x["result"]["trace"]),"expected_failed_workflow_runs":sum(x["verdict"]=="FAIL" for r in rows for x in r["expected_state"]["runs"]),"duration_s":round(time.perf_counter()-start,3),"by_category":groups}
    a.output.mkdir(parents=True,exist_ok=True);(a.output/"report.json").write_text(json.dumps({"summary":summary,"cases":rows},indent=2,ensure_ascii=False)+"\n")
    with (a.output/"report.csv").open("w",encoding="utf-8-sig",newline="") as f:
        keys=["id","category","verdict","steps","actual_steps","expected_state","actual_state","issues"];w=csv.writer(f);w.writerow(keys)
        for r in rows:w.writerow([r[k] if k in keys[:3] else json.dumps(r[k],ensure_ascii=False) for k in keys])
    print(json.dumps(summary,indent=2));return 1 if counts["FAIL"] else 0
if __name__=="__main__":raise SystemExit(main())
