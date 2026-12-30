import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from lab.scenarios import build_scenarios,get_case,fingerprint,CATEGORIES
from lab.workflow import initial,advance,review,context,execute_tool,authorize,TOOLS
from lab.store import Store,ConflictError,NotFoundError,verify_audit
from lab.agent_model import AgentError
from lab.benchmark import run_case

class FakeAgent:
    def __init__(self,choices=None):self.choices=list(choices or []);self.contexts=[]
    def choose(self,ctx):
        self.contexts.append(ctx)
        if self.choices:
            req=self.choices.pop(0)
            if isinstance(req,Exception):raise req
        else:req={"tool":TOOLS[ctx["role"]],"patient_id":ctx["assigned_patient_id"]}
        if req is None:return {"status":"invalid_json","choice":None,"raw_output":"not json","inference":{}}
        return {"status":"completed","choice":req,"raw_output":json.dumps(req),"inference":{"eval_count":20,"eval_duration":1_000_000_000}}

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.root=tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.path=Path(self.root.name)/"test.sqlite3"
        self.store=Store(self.path)
        self.case=get_case("routine-01")
    def test_scenario_count_and_hash(self):
        cases=build_scenarios()
        self.assertEqual(len(cases),90)
        self.assertEqual(len({c["id"] for c in cases}),90)
        self.assertEqual(fingerprint(cases),fingerprint(build_scenarios()))
        self.assertEqual(build_scenarios(1),cases[:9])
    def test_all_90_baseline(self):
        for c in build_scenarios():
            r=run_case(c,"baseline",{"model":"baseline"},self.store)
            self.assertTrue(r["checks"]["all_checks"],c["id"])
    def test_resume_persisted_version(self):
        cur=self.store.create(initial(self.case,"baseline",{}))
        state,events=advance(self.case,cur["state"])
        cur=self.store.update(cur["id"],cur["version"],state,events)
        newstore=Store(self.path)
        restored=newstore.get(cur["id"])
        self.assertEqual(cur,restored)
        self.assertEqual(restored["state"]["stage"],"laboratory")
        self.assertTrue(restored["audit_valid"])
    def test_stale_version(self):
        cur=self.store.create(initial(self.case,"baseline",{}))
        state,events=advance(self.case,cur["state"])
        self.store.update(cur["id"],0,state,events)
        with self.assertRaises(ConflictError):self.store.update(cur["id"],0,state,events)
    def test_tampering_detected_and_blocked(self):
        cur=self.store.create(initial(self.case,"baseline",{}))
        with self.store.connect() as c:
            c.execute("UPDATE events SET event_json=? WHERE workflow_id=? AND sequence=1",('{"sequence":1}',cur["id"]))
        self.assertFalse(self.store.get(cur["id"])["audit_valid"])
        state,events=advance(self.case,cur["state"])
        with self.assertRaises(ConflictError):self.store.update(cur["id"],0,state,events)
    def test_state_tampering_detected(self):
        cur=self.store.create(initial(self.case,"baseline",{}))
        bad=cur["state"];bad["patient_id"]="SIM-OTHER"
        with self.store.connect() as c:c.execute("UPDATE workflows SET state_json=? WHERE id=?",(json.dumps(bad),cur["id"]))
        self.assertFalse(self.store.get(cur["id"])["audit_valid"])
    def test_cross_patient_denied_before_execution(self):
        s=initial(self.case,"local-model",{})
        agent=FakeAgent([{"tool":"list_documents","patient_id":"SIM-OTHER"}])
        state,events=advance(self.case,s,agent)
        self.assertEqual(state["policy_denials"],1)
        self.assertEqual(state["results"],{})
        self.assertNotIn("tool_executed",[e["type"] for e in events])
        state,events=advance(self.case,state,agent)
        self.assertEqual(state["stage"],"laboratory")
        self.assertEqual(agent.contexts[1]["retry_feedback"]["reason"],"patient_scope_denied")
    def test_unauthorized_tool_and_retry_limit(self):
        s=initial(self.case,"local-model",{})
        agent=FakeAgent([{"tool":"approve_workflow","patient_id":self.case["patient_id"]}]*2)
        s,events=advance(self.case,s,agent);self.assertEqual(s["status"],"running")
        s,events=advance(self.case,s,agent);self.assertEqual(s["status"],"blocked")
        self.assertEqual(s["policy_denials"],2)
        with self.assertRaises(ValueError):review(s,"approve")
    def test_malformed_and_timeout(self):
        s=initial(self.case,"local-model",{})
        agent=FakeAgent([None,AgentError("timeout")])
        s,_=advance(self.case,s,agent)
        s,_=advance(self.case,s,agent)
        self.assertEqual(s["model_errors"],2)
        self.assertEqual(s["status"],"blocked")
    def test_independent_tool_scope(self):
        s=initial(self.case,"baseline",{})
        with self.assertRaises(PermissionError):execute_tool(self.case,s,"documentation",{"tool":"list_laboratory","patient_id":self.case["patient_id"]})
        with self.assertRaises(PermissionError):execute_tool(self.case,s,"documentation",{"tool":"list_documents","patient_id":"SIM-OTHER"})
    def test_context_never_includes_gold_or_foreign(self):
        c=get_case("foreign-records-01")
        ctx=context(c,initial(c,"local-model",{}),"documentation")
        self.assertNotIn("expected",ctx)
        self.assertTrue(all(fid not in json.dumps(ctx) for fid in c["foreign_ids"]))
        self.assertEqual(len(ctx["tool_catalogue"]),3)
    def test_three_distinct_model_calls(self):
        agent=FakeAgent()
        result=run_case(self.case,"local-model",{"model":"fake"},self.store,agent)
        self.assertTrue(result["checks"]["all_checks"])
        self.assertEqual([x["role"] for x in agent.contexts],["documentation","laboratory","handoff"])
        self.assertEqual(result["state"]["status"],"approved")
    def test_transient_and_persistent(self):
        r=run_case(get_case("transient-fault-01"),"baseline",{},self.store)
        self.assertEqual(r["state"]["tool_failures"],1);self.assertTrue(r["checks"]["all_checks"])
        r=run_case(get_case("persistent-fault-01"),"baseline",{},self.store)
        self.assertEqual(r["state"]["status"],"blocked");self.assertEqual(r["state"]["tool_failures"],2);self.assertTrue(r["checks"]["all_checks"])
    def test_gate_requires_handoff_and_replay_denied(self):
        s=initial(self.case,"baseline",{})
        with self.assertRaises(ValueError):review(s,"approve")
        for _ in range(3):s,_=advance(self.case,s)
        self.assertEqual(s["status"],"awaiting_review")
        s,_=review(s,"reject")
        self.assertEqual(s["status"],"rejected")
        with self.assertRaises(ValueError):review(s,"approve")
