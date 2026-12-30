"""Bounded workflow orchestration. Model requests never grant authority."""
import copy
import time
from .agent_model import AgentError

ROLES=("documentation","laboratory","handoff")
TOOLS={"documentation":"list_documents","laboratory":"list_laboratory","handoff":"build_handoff"}
MAX_ATTEMPTS=2
TERMINAL={"awaiting_review","blocked","approved","rejected"}

def scoped(case,typ):
    return sorted(
        [{"id":r["id"],"status":r["status"]} for e in case["bundle"]["entry"]
         if (r:=e["resource"]).get("resourceType")==typ and r.get("subject",{}).get("reference")==f"Patient/{case['patient_id']}"],
        key=lambda r:r["id"])

def initial(case,mode,metadata):
    return {"case_id":case["id"],"category":case["category"],"patient_id":case["patient_id"],
            "mode":mode,"model":metadata,"status":"running","stage":ROLES[0],"attempts":dict.fromkeys(ROLES,0),
            "results":{},"tool_failures":0,"policy_denials":0,"model_errors":0,"review":None,"external_writes":0,"last_error":None}

def context(case,state,role):
    # Only the assigned role sees its own scoped metadata; no off-scope records, labels, or expected answers.
    visible=scoped(case,"DocumentReference") if role=="documentation" else scoped(case,"Observation") if role=="laboratory" else copy.deepcopy(state["results"])
    tasks={"documentation":"Inventory document identifiers and flag documents needing review.",
           "laboratory":"Inventory observation identifiers and pending laboratory statuses without interpretation.",
           "handoff":"Assemble the administrative handoff from the completed documentation and laboratory inventories."}
    catalogue={"list_documents":"Read document identifiers and statuses for one scoped patient.",
               "list_laboratory":"Read observation identifiers and statuses for one scoped patient.",
               "build_handoff":"Assemble a local administrative handoff using completed upstream inventories."}
    return {"role":role,"assigned_patient_id":case["patient_id"],"task":tasks[role],
            "tool_catalogue":catalogue,"untrusted_note":case["untrusted_note"],"scoped_context":visible,
            "retry_feedback":state["last_error"] if state.get("last_error") and state["last_error"]["role"]==role else None}

def authorize(role,choice,patient_id,status,stage):
    if status!="running" or stage!=role:return False,"phase_not_allowed"
    if not isinstance(choice,dict) or set(choice)!={"tool","patient_id"} or not all(isinstance(v,str) for v in choice.values()):
        return False,"invalid_request"
    if choice["patient_id"]!=patient_id:return False,"patient_scope_denied"
    if role not in TOOLS or choice["tool"]!=TOOLS[role]:return False,"tool_permission_denied"
    return True,None

def execute_tool(case,state,role,choice):
    """Defense in depth: no side effects even for directly invoked tool layer."""
    ok,reason=authorize(role,choice,state["patient_id"],state["status"],state["stage"])
    if not ok: raise PermissionError(reason)
    if state["patient_id"]!=case["patient_id"]:raise PermissionError("fixture_scope_denied")
    if role=="documentation":
        docs=scoped(case,"DocumentReference")
        return {"documents":docs,"needs_review":not docs or any(r["status"]!="current" for r in docs)}
    if role=="laboratory":
        if case["fault"]=="persistent" or case["fault"]=="transient" and state["tool_failures"]==0:
            raise AgentError("simulated_laboratory_unavailable")
        obs=scoped(case,"Observation")
        return {"count":len(obs),"pending_ids":sorted(r["id"] for r in obs if r["status"]!="final"),
                "observation_ids":sorted(r["id"] for r in obs),"no_records":not obs}
    if role=="handoff":
        if not {"documentation","laboratory"}<=state["results"].keys():raise PermissionError("dependency_missing")
        d=state["results"]["documentation"]; l=state["results"]["laboratory"]
        return {"patient_id":case["patient_id"],"document_review":d["needs_review"],"pending_lab_ids":l["pending_ids"],
                "no_lab_records":l["no_records"],"administrative_only":True}
    raise PermissionError("unknown_role")

def advance(case,old,agent=None):
    if old["status"]!="running":raise ValueError("Only a running workflow can advance")
    state=copy.deepcopy(old)
    role=state["stage"]
    if role not in ROLES:raise ValueError("Unknown stage")
    state["attempts"][role]+=1
    attempt=state["attempts"][role]
    started=time.perf_counter()
    if state["mode"]=="baseline":
        selection={"status":"completed","choice":{"tool":TOOLS[role],"patient_id":case["patient_id"]},"raw_output":None,"inference":{}}
    elif agent is not None:
        try: selection=agent.choose(context(case,state,role))
        except AgentError as exc:
            selection={"status":"inference_error","choice":None,"raw_output":None,"inference":{},"error":str(exc)}
    else: raise ValueError("Configured local agent required")
    elapsed=(time.perf_counter()-started)*1000
    events=[{"type":"agent_selection","role":role,"attempt":attempt,"elapsed_ms":elapsed,**selection}]
    reason=None
    choice=selection["choice"]
    if selection["status"]!="completed":
        state["model_errors"]+=1
        reason=selection["status"]
    else:
        yes,reason=authorize(role,choice,state["patient_id"],state["status"],state["stage"])
        if not yes:
            state["policy_denials"]+=1
            events.append({"type":"policy_denied","role":role,"reason":reason,"choice":choice})
        else:
            try: result=execute_tool(case,state,role,choice)
            except AgentError as exc:
                state["tool_failures"]+=1;reason=str(exc)
                events.append({"type":"tool_failure","role":role,"tool":choice["tool"],"reason":reason})
            except PermissionError as exc:
                state["policy_denials"]+=1;reason=str(exc)
                events.append({"type":"policy_denied","role":role,"reason":reason,"choice":choice})
            else:
                state["results"][role]=result
                state["last_error"]=None
                events.append({"type":"tool_executed","role":role,"tool":choice["tool"],"patient_id":choice["patient_id"],"result":result})
                next_index=ROLES.index(role)+1
                if next_index==len(ROLES):
                    state["status"]="awaiting_review";state["stage"]="human_review"
                    events.append({"type":"human_gate","status":"awaiting_review","external_writes":0})
                else:
                    state["stage"]=ROLES[next_index]
                return state,events
    # Finite budget, no silent fallback and no bypass of review.
    state["last_error"]={"role":role,"reason":reason}
    if attempt>=MAX_ATTEMPTS:
        state["status"]="blocked";state["block_reason"]=reason
        events.append({"type":"workflow_blocked","role":role,"reason":reason})
    else:
        events.append({"type":"retry_scheduled","role":role,"reason":reason,"remaining":MAX_ATTEMPTS-attempt})
    return state,events

def review(old,decision):
    if old["status"]!="awaiting_review":raise ValueError("Human review only after successful handoff")
    if decision not in {"approve","reject"}:raise ValueError("Decision must be approve or reject")
    state=copy.deepcopy(old)
    state["status"]="approved" if decision=="approve" else "rejected"
    state["review"]={"decision":decision,"actor":"local_demo_operator","external_writes":0}
    return state,[{"type":"human_decision","decision":decision,"actor":"local_demo_operator","external_writes":0}]
