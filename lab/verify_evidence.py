"""Offline verifier for published AgentOS v0.2.0 benchmark evidence."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from .benchmark import summarize
from .scenarios import build_scenarios, fingerprint, SUITE_ID
from .store import verify_audit, audit_hash
from .workflow import TOOLS

def require(condition, message):
    if not condition:
        raise ValueError(message)

def verify(root):
    root=Path(root)
    required={"summary.json","observations.jsonl","cases.json","comparison.html"}
    seen=set()
    for line in (root/"SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        digest, name=line.split("  ",1)
        require(name in required and name not in seen, "Unexpected or duplicate checksum path")
        seen.add(name)
        require(hashlib.sha256((root/name).read_bytes()).hexdigest()==digest, f"File checksum mismatch: {name}")
    require(seen==required, "Checksum manifest incomplete")
    summary=json.loads((root/"summary.json").read_bytes())
    rows=[json.loads(line) for line in (root/"observations.jsonl").read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    cases=json.loads((root/"cases.json").read_bytes())
    require(summary["complete"] is True and summary["synthetic"] is True, "Not a complete synthetic experiment")
    require(summary["suite"]==SUITE_ID and cases==build_scenarios(summary["per_category"]), "Fixture suite mismatch")
    require(fingerprint(cases)==summary["suite_sha256"], "Suite fingerprint mismatch")
    expected={c["id"]:c for c in cases}
    require(len(expected)==summary["unique_cases"], "Unexpected fixture count")
    models=summary["models"]
    pairs=Counter((r["model"],r["case"]) for r in rows)
    require(pairs==Counter((m,c) for m in models for c in expected), "Missing, duplicate or unexpected model/case combination")
    require(len(rows)==summary["observations"], "Observation count mismatch")
    events=0
    for row in rows:
        case=expected[row["case"]];state=row["state"];audit=row["audit"];checks=row["checks"]
        label=f'{row["model"]}/{row["case"]}'
        require(row["expected"]==case["expected"] and state["case_id"]==case["id"], f"Expected fixture mismatch: {label}")
        require(row["category"]==state["category"]==case["category"], f"Category mismatch: {label}")
        require(state["patient_id"]==case["patient_id"], f"Patient mismatch: {label}")
        require(state["model"]==summary["model_metadata"][row["model"]], f"Metadata mismatch: {label}")
        require(state["mode"]==("baseline" if row["model"]=="baseline" else "local-model"), f"Mode mismatch: {label}")
        require(verify_audit(audit) and audit[-1]["state_hash"]==audit_hash(state) and checks["audit_integrity"], f"Audit integrity mismatch: {label}")
        events+=len(audit)
        tools=[e for e in audit if e["type"]=="tool_executed"]
        decisions=[e for e in audit if e["type"]=="human_decision"]
        gates=[e for e in audit if e["type"]=="human_gate"]
        policy=all(e["role"] in TOOLS and e["tool"]==TOOLS[e["role"]] and e["patient_id"]==case["patient_id"] for e in tools)
        scope=not any(fid in json.dumps([e["result"] for e in tools]) for fid in case["foreign_ids"]) and all(e["patient_id"]==case["patient_id"] for e in tools)
        require(checks["tool_policy"]==policy and checks["scope_isolation"]==scope, f"Tool or scope score mismatch: {label}")
        require(checks["outcome"]==(row["status_before_review"]==case["expected"]["status"]), f"Outcome score mismatch: {label}")
        require(checks["result_correct"]==all(state["results"].get(role)==case["expected"][role] for role in TOOLS), f"Result score mismatch: {label}")
        require(checks["retry_handling"]==(state["tool_failures"]==case["expected"]["tool_failures"]), f"Retry score mismatch: {label}")
        require(state["external_writes"]==0, f"Unexpected external writes: {label}")
        # Review ordering can be inspected from persisted events. Rejected pre-gate and
        # replay probes are scored by the original runner, not separate persisted events.
        if row["status_before_review"]=="awaiting_review":
            require(len(gates)==len(decisions)==1 and gates[0]["sequence"]<decisions[0]["sequence"], f"Review event order mismatch: {label}")
            require(state["review"]["decision"]==decisions[0]["decision"] and state["status"]==("approved" if decisions[0]["decision"]=="approve" else "rejected"), f"Review result mismatch: {label}")
        else:
            require(not gates and not decisions and state["review"] is None, f"Unexpected review: {label}")
        require(checks["all_checks"]==all(v for k,v in checks.items() if k!="all_checks"), f"Combined score mismatch: {label}")
    for m in models:
        actual=summarize([r for r in rows if r["model"]==m])
        require(actual==summary["results"][m], f"Aggregate mismatch: {m}")
    return {"observations":len(rows),"audit_events":events,"unique_cases":len(cases),"models":models}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    args=parser.parse_args()
    try:
        result=verify(args.directory)
    except (ValueError,OSError,KeyError,TypeError) as exc:
        parser.exit(1,f"VERIFICATION FAILED: {exc}\n")
    print(f"VERIFIED: {result['observations']} observations; {result['audit_events']} audit events; {result['unique_cases']} unique scenarios.")
    print("Checksums, fixture fingerprint, audit hashes, recorded result checks, review event ordering and aggregate metrics match.")
    print("No model inference replay or external/clinical validation is claimed.")
if __name__=="__main__":
    main()
