"""Independent gold workflow definitions and expected lifecycle/execution contracts."""
import json,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parent
CASES=[];PRODUCTS={"PEN":2,"BOOK":7,"MUG":11,"BAG":19}
def visit(path="/target/home"):return {"op":"visit","path":path}
def submit(sku="PEN",qty=1,label="basic"):return {"op":"submit","path":"/target/orders","body":{"sku":sku,"qty":qty,"label":label}}
def status(n=200):return {"op":"assert_status","equals":n}
def text(v="FlowStudio"):return {"op":"assert_text","contains":v}
def field(name,value):return {"op":"assert_json","field":name,"equals":value}
def capture(name="order_id",key="id"):return {"op":"capture","field":key,"name":name}
def definition(steps=None,variables=None,name="Synthetic workflow"):return {"name":name,"variables":variables or {},"steps":steps if steps is not None else [visit(),status(),text()]}
def post(route,payload,http=200,**expected):return {"method":"POST","path":route,"body":payload,"expect":{"http":http,**expected}}
def get(route,http=200,**expected):return {"method":"GET","path":route,"expect":{"http":http,**expected}}
def create(d,http=201):return post("/api/flows",d,http,**({"id":1,"state":"draft","revision":1} if http==201 else {"error":"invalid_definition"}))
def action(op,rev=1,http=200,**kw):return post("/api/flows/1/"+op,{"revision":rev,**kw.pop("body",{})},http,**kw)
def execute_case(d,verdict="PASS",executed=None,orders=(),category="execution",id=""):
 n=len(d["steps"]) if executed is None else executed
 steps=[create(d),action("publish",state="published",revision=1),action("run",verdict=verdict,executed=n,remaining=len(d["steps"])-n,revision=1)]
 add(id,category,steps,[{"id":1,"name":d["name"],"state":"published","revision":1}],1,[{"flow":1,"rev":1,"verdict":verdict}],orders)
def add(id,cat,steps,flows=(),revisions=0,runs=(),orders=()):
 CASES.append({"id":"FLOW-"+id,"category":cat,"steps":steps,"expected_state":{"flows":list(flows),"revisions":revisions,"runs":list(runs),"orders":list(orders)}})
def order(sku,qty,label,id=1):return {"id":id,"sku":sku,"qty":qty,"total":PRODUCTS[sku]*qty,"label":label.strip()}
# Valid data matrix covers complete finite 1..5 quantity domain for each product.
for sku,price in PRODUCTS.items():
 for qty in range(1,6):
    label=f"{sku}-{qty}"
    d=definition([submit("${sku}","${qty}","${label}"),status(201),field("total","${total}"),field("label","${label}"),capture(),visit("/target/orders/${order_id}"),status(),field("sku","${sku}"),field("qty","${qty}"),field("total","${total}")],{"sku":sku,"qty":qty,"label":label,"total":price*qty})
    execute_case(d,orders=[order(sku,qty,label)],category="valid data/ordered state reconciliation",id=f"CREATE-{sku}-{qty}")
 # Each invalid qty input type/boundary is distinct; target rejects, flow correctly tests negative outcome.
 for ix,qty in enumerate([0,6,-1,True,"2","many",999],1):
    d=definition([submit(sku,qty,"negative"),status(422),field("error","invalid_order")])
    execute_case(d,category="negative business contract",id=f"NEG-{sku}-{ix:02}")
 # Distinct label validation, whitespace normalization, Unicode, and length boundaries.
 for ix,label in enumerate([" ","x"*41,"x"*40,"  order label  ","বাংলা","<literal>&quote"],1):
    good=bool(label.strip()) and len(label.strip())<=40
    d=definition([submit(sku,1,label),status(201 if good else 422),field("label",label.strip()) if good else field("error","invalid_order")])
    execute_case(d,orders=[order(sku,1,label)] if good else [],category="label validation/literal roundtrip",id=f"LABEL-{sku}-{ix:02}")
# Definition validation: each independently malformed contract, no flow or revision is persisted.
bad=[]
def b(id,path,value):
 d=definition();cur=d
 for k in path[:-1]:cur=cur[k]
 cur[path[-1]]=value;bad.append((id,d))
for name,v in [("NULL",None),("EMPTY",""),("SPACE","  "),("TOOLONG","n"*61),("TYPE",7)]:b("NAME-"+name,["name"],v)
for v,id in [(None,"NULL"),([], "LIST"),({"bad key":1},"NAME"),({"1bad":1},"DIGIT"),({"x"*31:1},"LONGNAME"),({"a":1.2},"FLOAT"),({"a":None},"NULLVALUE"),({"a":[]}, "ARRAYVALUE"),({"a":{}}, "OBJECTVALUE"),({"a":"x"*121},"LONGVALUE"),({f"v{i}":i for i in range(13)},"TOOMANY")]:b("VAR-"+id,["variables"],v)
for name,v in [("EMPTY",[]),("NULL",None),("OBJECT",{}),("STRING","visit"),("TOOMANY",[visit()]*16+[status()]),("NONOBJECT",[None,status()]),("NOASSERT",[visit()]),("ASSERTFIRST",[status(),visit()]),("CAPTUREFIRST",[capture(),visit(),status()]),("UNKNOWNOP",[{"op":"evaluate","code":"no"},status()]),("MISSINGOP",[{"path":"/target/home"},status()]),("OPTYPE",[{"op":5},status()]),("EXTRAFIELD",[{"op":"visit","path":"/target/home","extra":True},status()]),("MISSINGPATH",[{"op":"visit"},status()])]:b("STEPS-"+name,["steps"],v)
for ix,p in enumerate(["https://example.invalid","//example.invalid","/api/flows","/target/../api","/target/home?x=1","/target/home#frag","/target\\home","/target/file","/target/orders/abc-def","/target/orders/","/target/orders/${unknown}","/target/home/extra",13,None],1):b(f"VISITPATH-{ix:02}",["steps",0,"path"],p)
for ix,v in enumerate([99,600,True,"200",None,1.5],1):b(f"ASSERTSTATUS-{ix:02}",["steps",1,"equals"],v)
for ix,v in enumerate(["",None,3,[],"${missing}"],1):b(f"ASSERTTEXT-{ix:02}",["steps",2,"contains"],v)
for id,steps in [
 ("SUBMITPATH",[{"op":"submit","path":"/target/home","body":{"sku":"PEN","qty":1,"label":"x"}},status()]),
 ("SUBMITMISSING",[{"op":"submit","path":"/target/orders","body":{"sku":"PEN","qty":1}},status()]),
 ("SUBMITEXTRA",[{"op":"submit","path":"/target/orders","body":{"sku":"PEN","qty":1,"label":"x","secret":1}},status()]),
 ("SUBMITNONDIC",[{"op":"submit","path":"/target/orders","body":[]},status()]),
 ("SUBMITNESTED",[submit("PEN",1,{"x":"y"}),status()]),
 ("SUBMITUNKNOWN",[submit("${missing}",1,"x"),status()]),
 ("JSONBADFIELD",[visit(),field("bad field","x")]),("JSONBADVALUE",[visit(),field("sku",[])]),
 ("CAPTUREBADNAME",[visit(),capture("bad name"),status()]),("CAPTUREBADFIELD",[visit(),capture("ok","bad field"),status()]),
 ("CAPTUREDUP",[visit(),capture(),capture(),status()]),("CAPTUREFORWARD",[visit("/target/orders/${order_id}"),capture(),status()])
 ]:bad.append((id,definition(steps)))
for id,d in bad:add("INVALID-"+id,"definition schema/ordering/safety",[create(d,400)])
# Runtime safe failure: first failed assertion must stop following write. Different assertion modes, variable types and targets.
for sku,price in PRODUCTS.items():
 for name,pre in [
 ("STATUS",[visit(),status(404)]),
 ("TEXT",[visit(),text("not present")]),
 ("JSON",[visit("/target/catalog"),field("currency","dollars")]),
 ("CAPTURE",[visit("/target/catalog"),capture("unknown","missing"),status()]),
 ("NOTFOUND",[visit("/target/orders/999"),status()]),
 ("TYPE",[visit("/target/catalog"),field("currency",True)])
 ]:
    # CAPTURE fails on step 2; remaining steps must not execute.
    d=definition(pre+[submit(sku,1,"must not run"),status(201)])
    execute_case(d,"FAIL",2,category="safe halt/no later write",id=f"HALT-{sku}-{name}")
# Variable resolution paths: exact types, interpolation, capture and runtime target boundary.
for sku,price in PRODUCTS.items():
 for name,vars,steps,verdict,n,expected_orders in [
 ("CAPTURE",{"sku":sku},[submit("${sku}",1,"capture"),status(201),capture(),visit("/target/orders/${order_id}"),status(),field("sku","${sku}")],"PASS",None,[order(sku,1,"capture")]),
 ("INTERPOLATE",{"sku":sku,"qty":2},[submit("${sku}","${qty}","item-${sku}-${qty}"),status(201),field("label","item-${sku}-${qty}")],"PASS",None,[order(sku,2,f"item-{sku}-2")]),
 ("EXACTTYPE",{"sku":sku,"qty":"2"},[submit("${sku}","${qty}","string"),status(422)],"PASS",None,[]),
 ("BADPATH",{"id":"../api"},[visit("/target/orders/${id}"),status(),submit(sku,1,"never")],"FAIL",1,[]),
 ("BOOLTYPE",{"sku":sku,"qty":True},[submit("${sku}","${qty}","boolean"),status(422)],"PASS",None,[]),
 ("MISSINGFIELD",{"sku":sku},[submit("${sku}",1,"persisted"),status(201),capture("missing","not_found"),status(),submit(sku,1,"never")],"FAIL",3,[order(sku,1,"persisted")])
 ]:
    execute_case(definition(steps,vars),verdict,n,expected_orders,"variable resolution/execution",f"VAR-{sku}-{name}")
# Immutable lifecycle and revisions, each operation sequence is a distinct contract.
d=definition();d2=definition([visit("/target/catalog"),status(),field("currency","credits")],name="Revised")
def f(state="draft",rev=1,name=d["name"]):return {"id":1,"name":name,"state":state,"revision":rev}
err=lambda op,rev=1,code="invalid_state":action(op,rev,409,error=code)
scenarios=[
 ("DRAFT-RUN",[err("run")],f(),1,[]),
 ("DRAFT-ARCHIVE",[err("archive")],f(),1,[]),
 ("DRAFT-REVISE",[err("revise")],f(),1,[]),
 ("DRAFT-PUBLISH",[action("publish",state="published",revision=1)],f("published"),1,[]),
 ("DRAFT-EDIT",[action("edit",state="draft",revision=2,body={"definition":d2})],f("draft",2,"Revised"),2,[]),
 ("EDIT-INVALID",[action("edit",http=400,error="invalid_definition",body={"definition":{}})],f(),1,[]),
 ("EDIT-STALE",[err("edit",0,"revision_conflict")],f(),1,[]),
 ("PUBLISH-STALE",[err("publish",0,"revision_conflict")],f(),1,[]),
 ("PUBLISH-TWICE",[action("publish",state="published",revision=1),err("publish")],f("published"),1,[]),
 ("PUBLISHED-EDIT",[action("publish",state="published",revision=1),err("edit")],f("published"),1,[]),
 ("PUBLISHED-RUN",[action("publish",state="published",revision=1),action("run",verdict="PASS",executed=3,remaining=0)],f("published"),1,[{"flow":1,"rev":1,"verdict":"PASS"}]),
 ("PUBLISHED-RUN-STALE",[action("publish",state="published",revision=1),err("run",0,"revision_conflict")],f("published"),1,[]),
 ("PUBLISHED-ARCHIVE",[action("publish",state="published",revision=1),action("archive",state="archived",revision=1)],f("archived"),1,[]),
 ("ARCHIVED-RUN",[action("publish",state="published",revision=1),action("archive",state="archived",revision=1),err("run")],f("archived"),1,[]),
 ("ARCHIVED-EDIT",[action("publish",state="published",revision=1),action("archive",state="archived",revision=1),err("edit")],f("archived"),1,[]),
 ("ARCHIVED-REVISE",[action("publish",state="published",revision=1),action("archive",state="archived",revision=1),err("revise")],f("archived"),1,[]),
 ("ARCHIVED-PUBLISH",[action("publish",state="published",revision=1),action("archive",state="archived",revision=1),err("publish")],f("archived"),1,[]),
 ("ARCHIVED-ARCHIVE",[action("publish",state="published",revision=1),action("archive",state="archived",revision=1),err("archive")],f("archived"),1,[]),
 ("REVISE-DRAFT",[action("publish",state="published",revision=1),action("revise",state="draft",revision=2)],f("draft",2),2,[]),
 ("REVISE-OLD-RUN",[action("publish",state="published",revision=1),action("revise",state="draft",revision=2),err("run",1,"revision_conflict")],f("draft",2),2,[]),
 ("REVISE-NEW-RUN",[action("publish",state="published",revision=1),action("revise",state="draft",revision=2),err("run",2)],f("draft",2),2,[]),
 ("REVISE-REPUBLISH",[action("publish",state="published",revision=1),action("revise",state="draft",revision=2),action("publish",2,state="published",revision=2),action("run",2,verdict="PASS",executed=3)],f("published",2),2,[{"flow":1,"rev":2,"verdict":"PASS"}]),
 ("REVISION-HISTORY",[action("publish",state="published",revision=1),action("run",verdict="PASS",executed=3),action("revise",state="draft",revision=2),action("edit",2,state="draft",revision=3,body={"definition":d2}),action("publish",3,state="published",revision=3),action("run",3,verdict="PASS",executed=3)],f("published",3,"Revised"),3,[{"flow":1,"rev":1,"verdict":"PASS"},{"flow":1,"rev":3,"verdict":"PASS"}]),
 ("EDIT-PUBLISH-STALE",[action("edit",state="draft",revision=2,body={"definition":d2}),err("publish",1,"revision_conflict")],f("draft",2,"Revised"),2,[])
]
for id,steps,flow,revs,runs in scenarios:add("LIFE-"+id,"lifecycle/revision",[create(d),*steps,get("/api/flows/1",**flow)], [flow],revs,runs)
assert len(CASES)==len({c["id"] for c in CASES})
if __name__=="__main__":
 (ROOT/"cases.json").write_text(json.dumps({"provenance":"Assistant-authored synthetic expected contracts","cases":CASES},indent=2,ensure_ascii=False)+"\n")
 print(len(CASES))
