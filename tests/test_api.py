import time
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from fastapi.testclient import TestClient
from researchai.config import Settings
from researchai.main import create_app
from researchai.models import ResearchRequest
from researchai.storage import Store

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.settings=Settings(db_path=str(Path(self.temp.name)/"research.db"),engine="native")
        self.app=create_app(self.settings)
        self.client=TestClient(self.app);self.client.__enter__()
    def tearDown(self):
        self.client.__exit__(None,None,None)
        self.temp.cleanup()
    def start(self,question="Comparer le RAG et les agents IA"):
        result=self.client.post("/api/research",json={"question":question})
        self.assertEqual(result.status_code,202,result.text)
        return result.json()["id"]
    def wait(self,id):
        for _ in range(100):
            job=self.client.get("/api/research/"+id).json()
            if job["status"] in {"completed","failed","cancelled"}:return job
            time.sleep(.03)
        self.fail("Job did not complete")
    def test_health_frontend(self):
        h=self.client.get("/api/health")
        self.assertEqual(h.json()["engine"],"native")
        self.assertFalse(h.json()["live_configured"])
        self.assertIn("ResearchAI",self.client.get("/").text)
        self.assertEqual(self.client.get("/app.js").status_code,200)
        self.assertEqual(self.client.get("/styles.css").status_code,200)
        self.assertIn("default-src",self.client.get("/").headers["Content-Security-Policy"])
    def test_lifecycle_history_events_exports_stats_pin_delete(self):
        id=self.start();job=self.wait(id)
        self.assertEqual(job["status"],"completed",job)
        self.assertGreater(job["report"]["metrics"]["source_count"],0)
        events=self.client.get(f"/api/research/{id}/events").json()["events"]
        self.assertGreaterEqual(len(events),8)
        self.assertEqual(events[0]["stage"],"planner")
        self.assertEqual(self.client.get(f"/api/research/{id}/events?after={events[-1]['id']}").json()["events"],[])
        stream=self.client.get(f"/api/research/{id}/stream").text
        self.assertIn("event: stage",stream)
        self.assertIn("event: terminal",stream)
        md=self.client.get(f"/api/research/{id}/export/md")
        self.assertTrue(md.headers["content-disposition"].startswith("attachment;"))
        self.assertIn("## Sources",md.text)
        self.assertEqual(self.client.get(f"/api/research/{id}/export/json").json()["question"],job["question"])
        self.assertEqual(self.client.patch(f"/api/research/{id}/pin",json={"pinned":True}).status_code,200)
        self.assertTrue(self.client.get(f"/api/research/{id}").json()["pinned"])
        self.assertEqual(len(self.client.get("/api/research?q=RAG&status=completed").json()["items"]),1)
        self.assertEqual(self.client.get("/api/stats").json()["statuses"]["completed"],1)
        self.assertEqual(self.client.delete(f"/api/research/{id}").status_code,204)
        self.assertEqual(self.client.get(f"/api/research/{id}").status_code,404)
    def test_invalid_request_and_missing_live(self):
        self.assertEqual(self.client.post("/api/research",json={"question":"           "}).status_code,422)
        self.assertEqual(self.client.post("/api/research",json={"question":"A valid question about AI","mode":"live"}).status_code,503)
    def test_restart_recovery_and_queued_cancel(self):
        store=Store(self.settings.db_path)
        q=ResearchRequest(question="A valid question about AI")
        one=store.create(q,5)
        two=store.create(q,5)
        self.assertEqual(store.cancel(one)["status"],"cancelled")
        self.assertFalse(store.running(one))
        self.assertTrue(store.running(two))
        store.recover()
        self.assertEqual(store.get(two)["status"],"failed")
    def test_queue_bound_and_delete_active(self):
        store=Store(self.settings.db_path);q=ResearchRequest(question="A valid question about AI")
        one=store.create(q,1)
        with self.assertRaises(OverflowError):store.create(q,1)
        self.assertFalse(store.delete(one))
        store.cancel(one)
        self.assertTrue(store.delete(one))

if __name__=="__main__":unittest.main()
