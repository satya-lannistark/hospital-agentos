import unittest,json
from pathlib import Path
from lab.core import run
class CoreTests(unittest.TestCase):
    def setUp(self): self.p=json.loads(Path("data/synthetic/example.json").read_text())
    def test_gate(self):
        result=run(self.p)
        self.assertEqual(result["handoff"]["status"],"awaiting_human_review")
        self.assertEqual(result["external_writes"],0)
    def test_scope_and_order(self):
        r=run(self.p)
        self.assertEqual(r["laboratory"]["count"],1)
        self.assertEqual(r["audit"][-1]["agent"],"human_gate")
    def test_simulated_approval(self):
        self.p["approve_demo"]=True
        self.assertEqual(run(self.p)["handoff"]["status"],"simulated_approval")
