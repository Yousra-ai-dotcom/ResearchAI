"""Offline regression tests for V2 provenance, ranking and failure handling."""
import unittest
from researchai.agents import EvidenceDraft, Writer, WriteDraft, SectionDraft, ParagraphDraft
from researchai.config import Settings
from researchai.models import Query, Source, SupportQuote, Evidence, ResearchRequest, ResearchReport
from researchai.providers import Providers, ProviderError, merge_sources
from researchai.quality import exact_support, rank_sources, select_sources, validate_evidence, source_kind
from researchai.workflow import execute
from researchai.export import markdown
from evals.compare import compare


class QualityTests(unittest.TestCase):
    def source(self, id="S1", domain="arxiv.org", title="RAG evaluation", snippet="Retrieval improves access to external evidence.", query_ids=None, score=.8):
        return Source(id=id,url=f"https://{domain}/{id}",domain=domain,title=title,snippet=snippet,
                      query_ids=["Q1"] if query_ids is None else query_ids,retrieval_score=score,
                      kind=source_kind(f"https://{domain}/{id}"))

    def test_quote_exact_normalization(self):
        self.assertTrue(exact_support("Retrieval  improves access", "Retrieval\nimproves access to external evidence."))
        self.assertFalse(exact_support("Retrieval improves accuracy", "Retrieval improves access to external evidence."))
        self.assertFalse(exact_support("external evidence", "Retrieval improves access to external evidence."))

    def test_quote_wrong_source_and_invention_are_rejected(self):
        sources=[self.source(),self.source("S2","example.com",snippet="This source reviews agent orchestration.")]
        drafts=[
            EvidenceDraft(claim="A documented claim",supports=[SupportQuote(source_id="S1",quote="Retrieval improves access")]),
            EvidenceDraft(claim="Wrong attribution",supports=[SupportQuote(source_id="S2",quote="Retrieval improves access")]),
            EvidenceDraft(claim="Invented quote",supports=[SupportQuote(source_id="S1",quote="The model guarantees truth")]),
            EvidenceDraft(claim="Unknown source",supports=[SupportQuote(source_id="S99",quote="Retrieval improves access")]),
        ]
        evidence,attempted,accepted=validate_evidence(drafts,sources)
        self.assertEqual((attempted,accepted),(4,1))
        self.assertEqual(len(evidence),1)
        self.assertEqual(evidence[0].id,"E1")
        self.assertEqual(evidence[0].source_ids,["S1"])
        self.assertEqual(evidence[0].query_ids,["Q1"])

    def test_rank_select_and_domain_boundary(self):
        sources=[self.source("S1"),self.source("S2"),self.source("S3","aclanthology.org",query_ids=["Q2"],score=.79),
                 self.source("S4","spam.example",title="Unrelated",snippet="Unrelated text on shopping.",score=.2)]
        queries=[Query(id="Q1",text="RAG evaluation"),Query(id="Q2",text="Retrieval evidence")]
        ranked=rank_sources("RAG evaluation",queries,sources,academic=True)
        self.assertEqual(ranked[-1].id,"S4")
        selected=select_sources(ranked,2)
        self.assertEqual(len({s.domain for s in selected}),2)
        self.assertEqual({qid for s in selected for qid in s.query_ids},{"Q1","Q2"})
        self.assertEqual(source_kind("https://arxiv.org.invalid/paper"),"web")

    def test_tracking_dedup_preserves_relevant_parameters(self):
        source=self.source()
        a=source.model_copy(update={"url":"https://arxiv.org/view?id=1&utm_source=example"})
        b=source.model_copy(update={"url":"https://arxiv.org/view?utm_campaign=a&id=1#section","query_ids":["Q2"]})
        c=source.model_copy(update={"url":"https://arxiv.org/view?id=2"})
        merged=merge_sources([],[a,b,c])
        self.assertEqual(len(merged),2)
        self.assertEqual(merged[0].query_ids,["Q1","Q2"])

    def test_writer_derives_citations_and_keeps_claim(self):
        class Model(Providers):
            def model(self,instructions,payload,schema):
                return WriteDraft(title="Report",sections=[SectionDraft(title="Findings",paragraphs=[ParagraphDraft(evidence_id="E1")])])
        p=Model(Settings(db_path=":memory:"))
        evidence=[Evidence(id="E1",claim="The checked claim.",source_ids=["S2"])]
        title,sections,fallback=Writer(p).run(ResearchRequest(question="What is RAG evaluation?",mode="live"),evidence,[])
        self.assertFalse(fallback)
        self.assertEqual(sections[0].paragraphs[0].text,"The checked claim.")
        self.assertEqual(sections[0].paragraphs[0].source_ids,["S2"])

    def test_partial_search_failure_keeps_success(self):
        class Partial(Providers):
            def web_search(self,query,request):
                if query.id=="Q1":raise ProviderError("Search failed")
                return [Source(url="https://example.org/paper",title="Paper",snippet="Some actual evidence",query_ids=[query.id])]
        p=Partial(Settings(db_path=":memory:"))
        request=ResearchRequest(question="What is RAG evaluation?",mode="live")
        queries=[Query(id="Q1",text="RAG first"),Query(id="Q2",text="RAG second")]
        self.assertEqual(len(p.search_many(queries,request)),1)
        self.assertEqual(p.drain_warnings(),["Q1: Search failed"])
        with self.assertRaises(ProviderError):p.search_many(queries[:1],request)

    def test_old_reports_load_and_export(self):
        report=execute(ResearchRequest(question="Comment fonctionne le RAG ?"),Settings(db_path=":memory:",engine="native"))
        data=report.model_dump(mode="json")
        for src in data["sources"]:
            for key in ("retrieval_score","relevance_score","reviewed"):src.pop(key)
        for item in data["evidence"]:
            for key in ("id","supports"):item.pop(key)
        for section in data["sections"]:
            for para in section["paragraphs"]:para.pop("evidence_ids")
        for key in ("reviewed_sources","quote_checks","accepted_quotes","mean_citations_per_paragraph","model_calls","search_calls","stage_durations_ms"):
            data["metrics"].pop(key)
        old=ResearchReport.model_validate(data)
        self.assertIsNone(old.metrics.quote_checks)
        self.assertIn("Sources",markdown(old))

    def test_comparison(self):
        report=execute(ResearchRequest(question="Comment fonctionne le RAG ?"),Settings(db_path=":memory:",engine="native"))
        self.assertEqual(compare(report,report)["metrics"]["evidence_count"]["v2"],len(report.evidence))
        with self.assertRaises(ValueError):compare(report,report.model_copy(update={"depth":"quick"}))

    def test_demo_telemetry_and_supports(self):
        report=execute(ResearchRequest(question="Comment fonctionne le RAG ?"),Settings(db_path=":memory:",engine="native"))
        self.assertEqual(report.metrics.model_calls,0)
        self.assertEqual(report.metrics.search_calls,0)
        self.assertEqual(report.metrics.reviewed_sources,len(report.sources))
        self.assertEqual(report.metrics.quote_checks,report.metrics.accepted_quotes)
        self.assertIn("verifier",report.metrics.stage_durations_ms)
        self.assertIn("Extraits justificatifs",markdown(report))
        self.assertTrue(all(len(p.source_ids)<=2 for s in report.sections for p in s.paragraphs))

if __name__=="__main__":unittest.main()
