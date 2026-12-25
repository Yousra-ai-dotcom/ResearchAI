import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from importlib.util import find_spec
from researchai.models import ResearchRequest, Source, SupportQuote
from researchai.config import Settings
from researchai.providers import Providers, merge_sources
from researchai.agents import PlanDraft, QueryDraft, VerifyDraft, WriteDraft, EvidenceDraft, SectionDraft, ParagraphDraft
from researchai.workflow import execute, Cancelled
from researchai.export import markdown

class FakeLive(Providers):
    """Simulate two search rounds; includes an invalid evidence citation."""
    def __init__(self,settings):
        super().__init__(settings); self.search_rounds=0;self.verifications=0
    def search_many(self,queries,request):
        self.search_rounds+=1
        return [Source(title="Source "+str(self.search_rounds),
                    url="https://example.org/"+str(self.search_rounds),domain="example.org",
                    snippet="Relevant evidence "+str(self.search_rounds),query_ids=[q.id for q in queries])]
    def model(self,instructions,payload,schema):
        if schema is PlanDraft:
            return PlanDraft(queries=[QueryDraft(text="RAG research",purpose="Find evidence")])
        if schema is VerifyDraft:
            self.verifications+=1
            return VerifyDraft(evidence=[EvidenceDraft(claim="Evidence",supports=[SupportQuote(source_id="S1",quote="Relevant evidence 1")]),EvidenceDraft(claim="Fake",supports=[SupportQuote(source_id="S99",quote="Relevant evidence 99")])],
                gaps=["Missing comparison"] if self.verifications==1 else [],
                follow_up=[QueryDraft(text="RAG comparison",purpose="Fill gap")] if self.verifications==1 else [])
        if schema is WriteDraft:
            return WriteDraft(title="Report",sections=[SectionDraft(title="Section",paragraphs=[ParagraphDraft(evidence_id="E99")])])
        raise AssertionError("Unexpected schema")

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.settings=Settings(db_path=str(Path(self.temp.name)/"db.sqlite"),engine="native")
    def tearDown(self):self.temp.cleanup()

    def test_demo_grounded(self):
        events=[]
        report=execute(ResearchRequest(question="Comment RAG et agents IA se complètent-ils ?"),self.settings,emit=lambda *args:events.append(args))
        self.assertGreaterEqual(len(report.sources),3)
        self.assertTrue(report.evidence)
        self.assertEqual(report.metrics.citation_coverage_pct,100)
        self.assertEqual(report.engine,"native")
        self.assertEqual(report.metrics.iterations,1)
        self.assertTrue(any(e[0]=="quality" for e in events))
        known={s.id for s in report.sources}
        self.assertTrue(all(set(p.source_ids)<=known for sec in report.sections for p in sec.paragraphs))

    def test_demo_refuses_out_of_scope(self):
        report=execute(ResearchRequest(question="Comment préparer une soupe de lentilles ?"),self.settings)
        self.assertEqual(report.sources,[])
        self.assertEqual(report.evidence,[])
        self.assertEqual(report.metrics.citation_coverage_pct,0)
        self.assertIn("insuffisantes",report.sections[0].title)

    def test_academic_english(self):
        report=execute(ResearchRequest(question="How do agents and RAG work?",focus="academic",language="en"),self.settings)
        self.assertTrue(report.sources)
        self.assertTrue(all(s.kind=="paper" for s in report.sources))
        self.assertEqual(report.sections[0].title,"Documented findings")

    def test_live_refinement_with_invalid_citations(self):
        provider=FakeLive(self.settings)
        report=execute(ResearchRequest(question="What is RAG?",mode="live",depth="deep",language="en"),self.settings,providers=provider)
        self.assertEqual(provider.search_rounds,2)
        self.assertEqual(report.metrics.iterations,2)
        self.assertEqual(len(report.queries),2)
        self.assertEqual(len(report.evidence),1)
        self.assertIn("Invalid citations",report.warnings[-1])
        self.assertNotIn("S99",markdown(report))
        self.assertIn("[S1]",markdown(report))

    def test_quick_budget_stops_refinement(self):
        provider=FakeLive(self.settings)
        report=execute(ResearchRequest(question="What is retrieval augmented generation?",mode="live",depth="quick"),self.settings,providers=provider)
        self.assertEqual(provider.search_rounds,1)
        self.assertEqual(report.metrics.iterations,1)

    def test_dedupe_preserves_query_ids(self):
        s=Source(title="a",url="https://example.org/page#one",snippet="evidence",query_ids=["Q1"])
        other=Source(title="b",url="https://example.org/page#two",snippet="other",query_ids=["Q2"])
        result=merge_sources([], [s,other])
        self.assertEqual(len(result),1)
        self.assertEqual(result[0].query_ids,["Q1","Q2"])

    def test_cancelled(self):
        with self.assertRaises(Cancelled):
            execute(ResearchRequest(question="Explain the RAG architecture"),self.settings,cancelled=lambda:True)

    @unittest.skipUnless(find_spec("langgraph") is not None,"Optional LangGraph dependency not installed")
    def test_langgraph_live_loop(self):
        settings=Settings(db_path=self.settings.db_path,engine="langgraph")
        result=execute(ResearchRequest(question="What is RAG?",mode="live",depth="deep"),settings,providers=FakeLive(settings))
        self.assertEqual(result.engine,"langgraph")
        self.assertEqual(result.metrics.iterations,2)
        self.assertEqual(len(result.evidence),1)

if __name__=="__main__":unittest.main()
