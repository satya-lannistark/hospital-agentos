"""SQLite persistence, optimistic concurrency and hash-linked local audit events."""
from contextlib import contextmanager
import hashlib
import json
import sqlite3
import uuid
from datetime import datetime,timezone
from pathlib import Path

class ConflictError(Exception):pass
class NotFoundError(Exception):pass

def canonical(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)

def audit_hash(event):
    return hashlib.sha256(canonical(event).encode()).hexdigest()

def verify_audit(events):
    if not events:return False
    prev="0"*64
    for i,row in enumerate(events,1):
        if row.get("sequence")!=i or row.get("previous_hash")!=prev:return False
        raw={k:v for k,v in row.items() if k!="hash"}
        if row.get("hash")!=audit_hash(raw):return False
        prev=row["hash"]
    return True

class Store:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as c:
            c.executescript("""CREATE TABLE IF NOT EXISTS workflows
            (id TEXT PRIMARY KEY, version INTEGER NOT NULL, state_json TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS events
            (workflow_id TEXT NOT NULL, sequence INTEGER NOT NULL, event_json TEXT NOT NULL,
            PRIMARY KEY(workflow_id,sequence), FOREIGN KEY(workflow_id) REFERENCES workflows(id));""")
    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.path,timeout=10)
        c.execute("PRAGMA foreign_keys=ON")
        try:
            with c: yield c
        finally: c.close()
    def _events(self,c,wid):
        return [json.loads(row[0]) for row in c.execute("SELECT event_json FROM events WHERE workflow_id=? ORDER BY sequence",(wid,))]
    def _append(self,c,wid,items):
        last=c.execute("SELECT sequence,event_json FROM events WHERE workflow_id=? ORDER BY sequence DESC LIMIT 1",(wid,)).fetchone()
        seq,prev=(last[0],json.loads(last[1])["hash"]) if last else (0,"0"*64)
        for item in items:
            seq+=1
            row={**item,"sequence":seq,"time_utc":datetime.now(timezone.utc).isoformat(),"previous_hash":prev}
            row["hash"]=audit_hash(row)
            c.execute("INSERT INTO events VALUES(?,?,?)",(wid,seq,canonical(row)))
            prev=row["hash"]
    def create(self,state):
        wid=uuid.uuid4().hex
        with self.connect() as c:
            c.execute("INSERT INTO workflows VALUES(?,?,?)",(wid,0,canonical(state)))
            self._append(c,wid,[{"type":"workflow_created","case_id":state["case_id"],"patient_id":state["patient_id"],"mode":state["mode"],"state_hash":audit_hash(state)}])
        return self.get(wid)
    def get(self,wid):
        with self.connect() as c:
            c.execute("BEGIN")
            row=c.execute("SELECT version,state_json FROM workflows WHERE id=?",(wid,)).fetchone()
            if row is None:raise NotFoundError("workflow not found")
            events=self._events(c,wid)
        state=json.loads(row[1])
        return {"id":wid,"version":row[0],"state":state,"audit":events,"audit_valid":verify_audit(events) and events[-1].get("state_hash")==audit_hash(state)}
    def list(self):
        with self.connect() as c:
            rows=c.execute("SELECT id,version,state_json FROM workflows ORDER BY rowid DESC LIMIT 50").fetchall()
        return [{"id":i,"version":v,"case_id":s["case_id"],"status":s["status"],"mode":s["mode"]} for i,v,raw in rows if (s:=json.loads(raw))]
    def update(self,wid,version,state,events):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT version,state_json FROM workflows WHERE id=?",(wid,)).fetchone()
            if row is None:raise NotFoundError("workflow not found")
            if row[0]!=version:raise ConflictError("stale workflow version; reload before continuing")
            prior=self._events(c,wid)
            if not verify_audit(prior) or prior[-1].get("state_hash")!=audit_hash(json.loads(row[1])):raise ConflictError("audit chain or state hash invalid; refusing state transition")
            c.execute("UPDATE workflows SET state_json=?,version=version+1 WHERE id=?",(canonical(state),wid))
            self._append(c,wid,[*events[:-1],{**events[-1],"state_hash":audit_hash(state)}])
        return self.get(wid)
