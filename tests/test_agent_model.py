import io,json,os,unittest
from unittest.mock import patch
from lab.agent_model import LocalAgent,SCHEMA,AgentError
class Response(io.BytesIO):
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
class AgentTests(unittest.TestCase):
    def test_strict_native_request(self):
        with patch.dict(os.environ,{"LAB_OLLAMA_ENDPOINT":"http://127.0.0.1:11434/api/chat"}):
            a=LocalAgent.from_env("qwen3.5:4b")
        data={"message":{"content":'{"tool":"list_documents","patient_id":"SIM-100"}',"thinking":"not stored"},"done":True,"done_reason":"stop","eval_count":12,"eval_duration":1000000000}
        with patch("urllib.request.build_opener") as b:
            b.return_value.open.return_value=Response(json.dumps(data).encode())
            result=a.choose({"role":"documentation"})
            req=json.loads(b.return_value.open.call_args.args[0].data)
        self.assertEqual(req["format"],SCHEMA)
        self.assertFalse(req["think"])
        self.assertEqual(req["options"]["num_ctx"],2048)
        self.assertEqual(result["status"],"completed")
        self.assertNotIn("thinking",result["inference"])
    def test_failures_classified(self):
        a=LocalAgent("http://127.0.0.1:11434/api/chat","test")
        for msg,reason,status in [("bad","stop","invalid_json"),("{}","stop","schema_violation"),("","stop","empty_output"),("{}","length","truncated")]:
            with patch.object(LocalAgent,"request",return_value={"message":{"content":msg},"done":True,"done_reason":reason}):
                self.assertEqual(a.choose({})["status"],status)
    def test_loopback_and_cloud_guard(self):
        with patch.dict(os.environ,{"LAB_OLLAMA_ENDPOINT":"https://example.com/api/chat"}):
            with self.assertRaises(ValueError):LocalAgent.from_env("test")
        with patch.dict(os.environ,{"LAB_OLLAMA_ENDPOINT":"http://localhost:11434/api/chat"}):
            with self.assertRaises(ValueError):LocalAgent.from_env("test:cloud")
    def test_installed_tag_metadata(self):
        a=LocalAgent("http://localhost:11434/api/chat","test")
        with patch.object(LocalAgent,"request",side_effect=[{"models":[{"model":"test","digest":"abc"}]},{"version":"test"}]):
            self.assertEqual(a.metadata()["digest"],"abc")
        with patch.object(LocalAgent,"request",return_value={"models":[]}):
            with self.assertRaises(ValueError):a.metadata()
        with patch.object(LocalAgent,"request",return_value={"models":[{"model":"test","digest":"abc","remote_model":"cloud"}]}):
            with self.assertRaises(ValueError):a.metadata()
