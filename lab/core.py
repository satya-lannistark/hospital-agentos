from .local_model import complete
import json
def run(payload):
    bundle=payload.get("bundle",{})
    resources=[e.get("resource",{}) for e in bundle.get("entry",[])]
    patients=[r for r in resources if r.get("resourceType")=="Patient"]
    if len(patients)!=1: raise ValueError("Exactly one synthetic patient required")
    pid=patients[0].get("id","")
    if not pid.startswith("SIM-"): raise ValueError("Synthetic patient identifier must start SIM-")
    observations=[r for r in resources if r.get("resourceType")=="Observation" and r.get("subject",{}).get("reference")==f"Patient/{pid}"]
    reports=[r for r in resources if r.get("resourceType")=="DocumentReference" and r.get("subject",{}).get("reference")==f"Patient/{pid}"]
    audit=[]
    def record(agent,action,refs):
        audit.append({"sequence":len(audit)+1,"agent":agent,"action":action,"resource_ids":refs})
    record("intake","scoped synthetic record",[pid])
    doc={"documents":[{"id":r.get("id"),"status":r.get("status")} for r in reports],"needs_review":not reports or any(r.get("status")!="current" for r in reports)}
    record("documentation","inventory only",[r.get("id") for r in reports])
    labs={"count":len(observations),"pending":[r.get("id") for r in observations if r.get("status")!="final"]}
    record("laboratory","status inventory; no interpretation",[r.get("id") for r in observations])
    handoff={"patient_id":pid,"document_review":doc["needs_review"],"pending_lab_ids":labs["pending"],"status":"awaiting_human_review"}
    if payload.get("use_local_model",False):
        handoff["optional_model_draft"]=complete("Rewrite this fictional administrative status as a short factual handoff. Do not infer clinical facts or recommendations. "+json.dumps(handoff))
    record("handoff","created administrative draft", [pid])
    approved=payload.get("approve_demo") is True
    handoff["status"]="simulated_approval" if approved else "awaiting_human_review"
    record("human_gate","simulated approval; no external action" if approved else "blocked pending approval",[pid])
    return {"synthetic":True,"documents":doc,"laboratory":labs,"handoff":handoff,"audit":audit,"external_writes":0}
