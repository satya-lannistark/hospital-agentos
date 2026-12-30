import contextlib,io,tempfile,json,unittest
from pathlib import Path
from unittest.mock import patch
from lab.benchmark import run_benchmark
from lab.workflow import TOOLS
from lab.agent_model import LocalAgent

class BenchmarkTests(unittest.TestCase):
    def test_preview_baseline(self):
        with tempfile.TemporaryDirectory() as d,contextlib.redirect_stdout(io.StringIO()):
            target=Path(d)/"report"
            summary=run_benchmark(["baseline"],1,target,"Test <machine>")
            self.assertEqual(summary["observations"],9)
            self.assertEqual(summary["results"]["baseline"]["scores"]["all_checks"],1)
            self.assertEqual(len((target/"observations.jsonl").read_text().splitlines()),9)
            self.assertIn("Test &lt;machine&gt;",(target/"comparison.html").read_text())
    def test_local_agent_mocked_benchmark(self):
        def choose(agent,ctx):
            choice={"tool":TOOLS[ctx["role"]],"patient_id":ctx["assigned_patient_id"]}
            return {"status":"completed","choice":choice,"raw_output":json.dumps(choice),"inference":{"eval_count":15,"eval_duration":1000000000}}
        with tempfile.TemporaryDirectory() as d,contextlib.redirect_stdout(io.StringIO()),patch.object(LocalAgent,"metadata",return_value={"model":"mock","digest":"fake"}),patch.object(LocalAgent,"choose",autospec=True,side_effect=choose):
            summary=run_benchmark(["baseline","qwen:4b"],1,Path(d)/"out","test")
            self.assertEqual(summary["observations"],18)
            self.assertEqual(summary["results"]["qwen:4b"]["scores"]["all_checks"],1)
            self.assertEqual(summary["results"]["qwen:4b"]["tokens_per_second"],15)
            self.assertEqual(summary["results"]["baseline"]["actual_model_requests"],0)
