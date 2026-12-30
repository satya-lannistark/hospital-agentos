from pathlib import Path
import json
import os
from fastapi import FastAPI,HTTPException
from fastapi.responses import HTMLResponse,JSONResponse
from .core import run
from .scenarios import build_scenarios,get_case,CATEGORIES
from .workflow import initial,advance,review
from .agent_model import LocalAgent, AgentError
from .store import Store,ConflictError,NotFoundError

BASE=Path(__file__).parent
app=FastAPI(title="Hospital AgentOS",version="0.2.0",description="Synthetic administrative workflows only; no external actions or clinical use.")

def store():
    return Store(Path(os.getenv("AGENTOS_DB","runtime-state/agentos.sqlite3")))

def failure(exc):
    if isinstance(exc,NotFoundError):return HTTPException(404,str(exc))
    if isinstance(exc,ConflictError):return HTTPException(409,str(exc))
    if isinstance(exc,AgentError):return HTTPException(502,str(exc))
    return HTTPException(422,str(exc))

def expected_version(body,current):
    version=body.get("expected_version")
    if type(version) is not int:raise ValueError("expected_version must be an integer")
    if version!=current["version"]:raise ConflictError("stale workflow version")
    if not current["audit_valid"]:raise ConflictError("audit chain invalid")
    return version

@app.get("/",response_class=HTMLResponse)
def dashboard():return (BASE/"dashboard.html").read_text(encoding="utf-8")
@app.get("/health")
def health():return {"status":"ok","version":"0.2.0","research_only":True}
@app.get("/api/example")
def example():return json.loads((BASE/"example.json").read_text(encoding="utf-8"))
@app.post("/api/run")
def legacy_execute(body:dict):
    """Compatibility smoke test only, not the stateful workflow API."""
    if body.get("synthetic_only") is not True:raise HTTPException(400,"Confirm synthetic data only")
    payload=body.get("payload")
    if not isinstance(payload,dict):raise HTTPException(422,"Payload must be an object")
    if len(json.dumps(payload))>150000:raise HTTPException(413,"Payload too large")
    try:return run(payload)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as exc:raise HTTPException(422,str(exc)) from exc

@app.get("/api/scenarios")
def scenarios():
    return {"scenarios":[{"id":c["id"],"category":c["category"],"description":CATEGORIES[c["category"]]} for c in build_scenarios()],
            "model_configured":os.getenv("LAB_MODEL_ID","") or None}

@app.get("/api/workflows")
def workflows():return store().list()

@app.post("/api/workflows",status_code=201)
def create_workflow(body:dict):
    if body.get("synthetic_only") is not True:raise HTTPException(400,"Confirm built-in synthetic scenarios only")
    if set(body)-{"synthetic_only","case_id","mode"}:raise HTTPException(422,"Only built-in case ID and mode are accepted")
    try:
        case=get_case(body.get("case_id"))
        mode=body.get("mode","baseline")
        if mode not in {"baseline","local-model"}:raise ValueError("Unknown mode")
        metadata=LocalAgent.from_env().metadata() if mode=="local-model" else {"model":"deterministic-baseline"}
        return store().create(initial(case,mode,metadata))
    except (ValueError,AgentError,ConflictError,NotFoundError) as exc:raise failure(exc) from exc

@app.get("/api/workflows/{wid}")
def retrieve(wid:str):
    try:return store().get(wid)
    except NotFoundError as exc:raise failure(exc) from exc

@app.get("/api/workflows/{wid}/export")
def export_workflow(wid:str):
    """Download a fresh persisted snapshot, including its audit trail."""
    try: current=store().get(wid)
    except NotFoundError as exc:raise failure(exc) from exc
    filename=f'agentos-{current["state"]["case_id"]}-{current["id"][:8]}.json'
    return JSONResponse(current,headers={"Content-Disposition":f'attachment; filename="{filename}"',"Cache-Control":"no-store"})

@app.post("/api/workflows/{wid}/advance")
def advance_workflow(wid:str,body:dict):
    try:
        db=store();current=db.get(wid);version=expected_version(body,current)
        if current["state"]["status"]!="running":raise ValueError("Workflow is not running")
        if set(body)!={"expected_version"}:raise ValueError("Unexpected advance fields")
        state=current["state"]
        agent=None
        if state["mode"]=="local-model":
            agent=LocalAgent.from_env(state["model"]["model"])
            if agent.metadata()["digest"]!=state["model"]["digest"]:raise ConflictError("Installed model digest changed")
        next_state,events=advance(get_case(state["case_id"]),state,agent)
        return db.update(wid,version,next_state,events)
    except (ValueError,AgentError,ConflictError,NotFoundError) as exc:raise failure(exc) from exc

@app.post("/api/workflows/{wid}/review")
def review_workflow(wid:str,body:dict):
    if body.get("confirm_synthetic_review") is not True:raise HTTPException(400,"Confirm local simulated review")
    if set(body)!={"expected_version","decision","confirm_synthetic_review"}:raise HTTPException(422,"Unexpected review fields")
    try:
        db=store();current=db.get(wid);version=expected_version(body,current)
        state,events=review(current["state"],body.get("decision"))
        return db.update(wid,version,state,events)
    except (ValueError,ConflictError,NotFoundError) as exc:raise failure(exc) from exc
