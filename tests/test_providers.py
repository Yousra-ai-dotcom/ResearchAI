import unittest
from unittest.mock import patch
import httpx
from researchai.config import Settings
from researchai.models import ResearchRequest, Query
from researchai.providers import Providers, ProviderError
from researchai.agents import PlanDraft

class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.settings=Settings(db_path="/tmp/unused",tavily_key="fake-test-key",llm_model="test-model")
        self.p=Providers(self.settings)

    @patch("researchai.providers.httpx.Client")
    def test_tavily_contract_and_validation(self,client):
        response=client.return_value.__enter__.return_value.post.return_value
        response.json.return_value={"results":[{"title":"Paper","url":"https://arxiv.org/abs/test","content":"Supporting evidence.","score":0.92},
                                               {"title":"Invalid","url":"javascript:alert(1)","content":"not safe"}]}
        results=self.p.web_search(Query(id="Q1",text="AI research"),ResearchRequest(question="Some question about AI",mode="live",focus="academic"))
        self.assertEqual(len(results),1)
        self.assertEqual(results[0].query_ids,["Q1"])
        self.assertEqual(results[0].kind,"paper")
        self.assertEqual(results[0].retrieval_score,0.92)
        self.assertEqual(self.p.search_calls,1)
        args, kwargs=client.return_value.__enter__.return_value.post.call_args
        self.assertEqual(args[0],"https://api.tavily.com/search")
        self.assertIn("arxiv.org",kwargs["json"]["include_domains"])
        self.assertEqual(kwargs["headers"]["Authorization"],"Bearer fake-test-key")

    @patch("researchai.providers.httpx.Client")
    def test_ollama_structured_response(self,client):
        response=client.return_value.__enter__.return_value.post.return_value
        response.json.return_value={"message":{"content":'{"queries":[{"text":"RAG architecture","purpose":"Review"}]}'}}
        plan=self.p.model("Plan",{"question":"Explain RAG"},PlanDraft)
        self.assertEqual(plan.queries[0].text,"RAG architecture")
        self.assertEqual(self.p.model_calls,1)
        args, kwargs=client.return_value.__enter__.return_value.post.call_args
        self.assertTrue(args[0].endswith("/api/chat"))
        self.assertEqual(kwargs["json"]["model"],"test-model")
        self.assertFalse(kwargs["json"]["stream"])
        self.assertIn("properties",kwargs["json"]["format"])

    @patch("researchai.providers.httpx.Client")
    def test_provider_errors_are_sanitized(self,client):
        client.return_value.__enter__.return_value.post.side_effect=httpx.ConnectError("fake-test-key internal detail")
        with self.assertRaises(ProviderError) as ctx:
            self.p.web_search(Query(id="Q1",text="AI research"),ResearchRequest(question="Some question about AI",mode="live"))
        self.assertNotIn("fake-test-key",str(ctx.exception))

if __name__=="__main__":unittest.main()
