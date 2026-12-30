import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from lab.api import app

class StatefulApiTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory();self.addCleanup(root.cleanup)
        env=patch.dict(os.environ,{"AGENTOS_DB":str(Path(root.name)/"workflows.sqlite3")})
        env.start();self.addCleanup(env.stop)
        self.client=TestClient(app)
    def create(self):
        r=self.client.post("/api/workflows",json={"synthetic_only":True,"case_id":"routine-01","mode":"baseline"})
        self.assertEqual(r.status_code,201);return r.json()
    def test_reject_arbitrary_bundle_and_ack(self):
        self.assertEqual(self.client.post("/api/workflows",json={"case_id":"routine-01"}).status_code,400)
        self.assertEqual(self.client.post("/api/workflows",json={"case_id":"routine-01","synthetic_only":True,"bundle":{}}).status_code,422)
        self.assertEqual(self.client.post("/api/workflows",json={"case_id":"not-real","synthetic_only":True}).status_code,422)
    def test_workflow_roundtrip_and_gate(self):
        r=self.create();path="/api/workflows/"+r["id"]
        self.assertEqual(self.client.post(path+"/review",json={"expected_version":0,"decision":"approve","confirm_synthetic_review":True}).status_code,422)
        for _ in range(3):
            res=self.client.post(path+"/advance",json={"expected_version":r["version"]})
            self.assertEqual(res.status_code,200);r=res.json()
        self.assertEqual(r["state"]["status"],"awaiting_review")
        self.assertEqual(self.client.post(path+"/review",json={"expected_version":r["version"],"decision":"approve"}).status_code,400)
        res=self.client.post(path+"/review",json={"expected_version":r["version"],"decision":"approve","confirm_synthetic_review":True})
        self.assertEqual(res.status_code,200);self.assertEqual(res.json()["state"]["status"],"approved")
        self.assertTrue(res.json()["audit_valid"]);self.assertEqual(len(self.client.get("/api/workflows").json()),1)
        self.assertEqual(self.client.get(path).json(),res.json())
    def test_stale_version_and_new_state(self):
        r=self.create();path="/api/workflows/"+r["id"]
        self.assertEqual(self.client.post(path+"/advance",json={"expected_version":0}).status_code,200)
        self.assertEqual(self.client.post(path+"/advance",json={"expected_version":0}).status_code,409)
        self.assertEqual(self.client.get(path).json()["version"],1)
        self.assertEqual(self.client.get("/api/workflows/no-such-id").status_code,404)

    def test_export_is_attachment_and_matches_saved_state(self):
        r=self.create();path="/api/workflows/"+r["id"]
        advanced=self.client.post(path+"/advance",json={"expected_version":0}).json()
        download=self.client.get(path+"/export")
        self.assertEqual(download.status_code,200)
        self.assertEqual(download.headers["content-type"],"application/json")
        self.assertEqual(download.headers["content-disposition"],f'attachment; filename="agentos-routine-01-{r["id"][:8]}.json"')
        self.assertEqual(download.headers["cache-control"],"no-store")
        self.assertEqual(download.json(),advanced)
        self.assertTrue(download.json()["audit_valid"])
        self.assertEqual(self.client.get(path).json(),advanced)
    def test_export_unknown_workflow(self):
        self.assertEqual(self.client.get("/api/workflows/no-such-id/export").status_code,404)
