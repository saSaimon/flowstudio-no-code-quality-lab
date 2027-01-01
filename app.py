"""Independent no-code declarative workflow service and synthetic HTTP target."""
import json,re,sqlite3,threading,urllib.request,urllib.error,urllib.parse,html
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from contextlib import contextmanager
from pathlib import Path
PRODUCTS={"PEN":2,"BOOK":7,"MUG":11,"BAG":19}
OPS={"visit":{"op","path"},"submit":{"op","path","body"},"assert_status":{"op","equals"},"assert_text":{"op","contains"},"assert_json":{"op","field","equals"},"capture":{"op","field","name"}}
VAR=re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
NAME=re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,29}$")
def dbconnect(path):
    db=sqlite3.connect(path);db.row_factory=sqlite3.Row;return db
def reset(path):
    with dbconnect(path) as db:
        db.executescript("DROP TABLE IF EXISTS flows; DROP TABLE IF EXISTS revisions; DROP TABLE IF EXISTS runs; DROP TABLE IF EXISTS orders; CREATE TABLE flows(id INTEGER PRIMARY KEY,name TEXT,state TEXT,revision INTEGER); CREATE TABLE revisions(flow INTEGER,rev INTEGER,definition TEXT,PRIMARY KEY(flow,rev)); CREATE TABLE runs(id INTEGER PRIMARY KEY,flow INTEGER,rev INTEGER,result TEXT); CREATE TABLE orders(id INTEGER PRIMARY KEY,sku TEXT,qty INTEGER,total INTEGER,label TEXT);")
def target_path(path,op):
    if not isinstance(path,str) or not path.startswith("/target/") or "?" in path or "#" in path or "\\" in path or ".." in path:return False
    if op=="submit":return path=="/target/orders"
    return bool(re.fullmatch(r"/target/(catalog|orders/[A-Za-z0-9_${}]+|home)",path))
def valid_definition(d):
    if not isinstance(d,dict) or set(d)!={"name","variables","steps"}:return False
    if not isinstance(d["name"],str) or not 1<=len(d["name"].strip())<=60:return False
    if not isinstance(d["variables"],dict) or len(d["variables"])>12:return False
    known=set()
    for k,v in d["variables"].items():
        if not isinstance(k,str) or not NAME.fullmatch(k) or type(v) not in (str,int,bool) or isinstance(v,str) and len(v)>120:return False
        known.add(k)
    steps=d["steps"]
    if not isinstance(steps,list) or not 1<=len(steps)<=16:return False
    response=False;assertions=0
    def refs(value):
        if isinstance(value,str):return set(VAR.findall(value))
        if isinstance(value,dict):return set().union(*(refs(v) for v in value.values())) if value else set()
        return set()
    for s in steps:
        if not isinstance(s,dict) or not isinstance(s.get("op"),str) or s["op"] not in OPS or set(s)!=OPS[s["op"]]:return False
        op=s["op"]
        if not refs(s)<=known:return False
        if op in ("visit","submit"):
            if not target_path(s["path"],op):return False
            if op=="submit" and (not isinstance(s["body"],dict) or set(s["body"])!={"sku","qty","label"} or any(type(v) not in (str,int,bool) for v in s["body"].values())):return False
            response=True
        elif not response:return False
        if op=="assert_status":
            if type(s["equals"]) is not int or not 100<=s["equals"]<=599:return False
            assertions+=1
        if op=="assert_text":
            if not isinstance(s["contains"],str) or not s["contains"]:return False
            assertions+=1
        if op in ("assert_json","capture"):
            if not isinstance(s["field"],str) or not NAME.fullmatch(s["field"]):return False
            if op=="assert_json":
                if type(s["equals"]) not in (str,int,bool):return False
                assertions+=1
            else:
                if not isinstance(s["name"],str) or not NAME.fullmatch(s["name"]) or s["name"] in known:return False
                known.add(s["name"])
    return assertions>0
def resolve(v,values):
    if isinstance(v,dict):return {k:resolve(x,values) for k,x in v.items()}
    if isinstance(v,str):
        full=VAR.fullmatch(v)
        if full:return values[full.group(1)]
        return VAR.sub(lambda m:str(values[m.group(1)]),v)
    return v
def execute(base,definition):
    values=definition["variables"].copy();last=None;traces=[]
    for i,s in enumerate(definition["steps"],1):
        op=s["op"];actual=None;expected=None;ok=True;reason=""
        try:
            if op in ("visit","submit"):
                path=resolve(s["path"],values)
                if not target_path(path,op):raise ValueError("resolved path not allowed")
                body=json.dumps(resolve(s["body"],values)).encode() if op=="submit" else None
                req=urllib.request.Request(base+path,data=body,headers={"Content-Type":"application/json"})
                try:r=urllib.request.urlopen(req,timeout=3)
                except urllib.error.HTTPError as e:r=e
                with r:
                    text=r.read().decode();status=r.status
                try:payload=json.loads(text)
                except ValueError:payload=None
                last={"status":status,"text":text,"payload":payload}
                actual={"path":path,"status":status,"body":payload if payload is not None else text}
            elif op=="assert_status":expected=s["equals"];actual=last["status"];ok=actual==expected
            elif op=="assert_text":expected=resolve(s["contains"],values);actual=last["text"];ok=isinstance(expected,str) and expected in actual
            elif op=="assert_json":expected=resolve(s["equals"],values);actual=(last["payload"] or {}).get(s["field"]);ok=type(actual)==type(expected) and actual==expected
            elif op=="capture":
                value=(last["payload"] or {}).get(s["field"])
                if type(value) not in (str,int,bool):raise ValueError("capture missing or unsupported")
                values[s["name"]]=value;actual={"name":s["name"],"value":value}
        except (ValueError,KeyError,TypeError,OSError) as e:ok=False;reason=type(e).__name__+": "+str(e)
        traces.append({"step":i,"op":op,"expected":expected,"actual":actual,"status":"PASS" if ok else "FAIL","reason":reason or ("assertion mismatch" if not ok else "")})
        if not ok:return {"verdict":"FAIL","executed":i,"trace":traces,"remaining":len(definition["steps"])-i}
    return {"verdict":"PASS","executed":len(traces),"trace":traces,"remaining":0}
def create_server(path):
    class H(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def send(self,status,payload,ctype="application/json"):
            body=(json.dumps(payload,ensure_ascii=False) if ctype=="application/json" else payload).encode()
            self.send_response(status);self.send_header("Content-Type",ctype+"; charset=utf-8");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
        def error(self,status,code):self.send(status,{"error":code})
        def body(self):
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=65536:raise ValueError()
            return json.loads(self.rfile.read(n))
        def do_GET(self):
            if self.path=="/":return self.send(200,Path(__file__).with_name("author.html").read_text(),"text/html")
            if self.path=="/target/home":return self.send(200,"<!doctype html><h1>FlowStudio synthetic shop</h1>","text/html")
            if self.path=="/target/catalog":return self.send(200,{"products":PRODUCTS,"currency":"credits"})
            match=re.fullmatch(r"/target/orders/(\d+)",self.path)
            if match:
                with dbconnect(path) as db:r=db.execute("SELECT * FROM orders WHERE id=?",(int(match[1]),)).fetchone()
                return self.send(200,dict(r)) if r else self.error(404,"not_found")
            match=re.fullmatch(r"/api/flows/(\d+)",self.path)
            if match:
                with dbconnect(path) as db:r=db.execute("SELECT * FROM flows WHERE id=?",(int(match[1]),)).fetchone()
                return self.send(200,dict(r)) if r else self.error(404,"not_found")
            return self.error(404,"not_found")
        def do_POST(self):
            try:d=self.body()
            except (ValueError,TypeError):return self.error(400,"invalid_json")
            if self.path=="/target/orders":
                if not isinstance(d,dict) or set(d)!={"sku","qty","label"} or not isinstance(d["sku"],str) or d["sku"] not in PRODUCTS or type(d["qty"]) is not int or not 1<=d["qty"]<=5 or not isinstance(d["label"],str) or not 1<=len(d["label"].strip())<=40:return self.error(422,"invalid_order")
                total=PRODUCTS[d["sku"]]*d["qty"]
                with dbconnect(path) as db:
                    cur=db.execute("INSERT INTO orders(sku,qty,total,label) VALUES (?,?,?,?)",(d["sku"],d["qty"],total,d["label"].strip()));id=cur.lastrowid
                return self.send(201,{"id":id,"sku":d["sku"],"qty":d["qty"],"total":total,"label":d["label"].strip()})
            if self.path=="/api/flows":
                if not valid_definition(d):return self.error(400,"invalid_definition")
                with dbconnect(path) as db:
                    id=db.execute("INSERT INTO flows(name,state,revision) VALUES (?,?,?)",(d["name"],"draft",1)).lastrowid
                    db.execute("INSERT INTO revisions VALUES (?,?,?)",(id,1,json.dumps(d)))
                return self.send(201,{"id":id,"state":"draft","revision":1})
            match=re.fullmatch(r"/api/flows/(\d+)/(edit|publish|revise|archive|run)",self.path)
            if not match:return self.error(404,"not_found")
            fid=int(match[1]);op=match[2]
            if not isinstance(d,dict) or type(d.get("revision")) is not int:return self.error(400,"invalid_revision")
            with dbconnect(path) as db:
                f=db.execute("SELECT * FROM flows WHERE id=?",(fid,)).fetchone()
                if not f:return self.error(404,"not_found")
                if d["revision"]!=f["revision"]:return self.error(409,"revision_conflict")
                rev=f["revision"];state=f["state"]
                allowed={"edit":"draft","publish":"draft","revise":"published","archive":"published","run":"published"}
                if state!=allowed[op]:return self.error(409,"invalid_state")
                if op=="edit":
                    new=d.get("definition")
                    if not valid_definition(new):return self.error(400,"invalid_definition")
                    rev+=1;db.execute("INSERT INTO revisions VALUES (?,?,?)",(fid,rev,json.dumps(new)));db.execute("UPDATE flows SET revision=?,name=? WHERE id=?",(rev,new["name"],fid))
                elif op=="publish":state="published";db.execute("UPDATE flows SET state=? WHERE id=?",(state,fid))
                elif op=="revise":
                    old=db.execute("SELECT definition FROM revisions WHERE flow=? AND rev=?",(fid,rev)).fetchone()[0];rev+=1;state="draft";db.execute("INSERT INTO revisions VALUES (?,?,?)",(fid,rev,old));db.execute("UPDATE flows SET state=?,revision=? WHERE id=?",(state,rev,fid))
                elif op=="archive":state="archived";db.execute("UPDATE flows SET state=? WHERE id=?",(state,fid))
                else:definition=json.loads(db.execute("SELECT definition FROM revisions WHERE flow=? AND rev=?",(fid,rev)).fetchone()[0])
            if op=="run":
                result=execute(f"http://127.0.0.1:{self.server.server_port}",definition)
                with dbconnect(path) as db:id=db.execute("INSERT INTO runs(flow,rev,result) VALUES (?,?,?)",(fid,rev,json.dumps(result))).lastrowid
                return self.send(200,{"run_id":id,"revision":rev,**result})
            return self.send(200,{"id":fid,"state":state,"revision":rev})
    return ThreadingHTTPServer(("127.0.0.1",0),H)
@contextmanager
def serve(path):
    server=create_server(path);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:yield f"http://127.0.0.1:{server.server_port}"
    finally:server.shutdown();server.server_close();thread.join(timeout=2)
