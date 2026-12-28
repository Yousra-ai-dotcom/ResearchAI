"""V3 document/RAG regression tests; embeddings and chat use deterministic fixtures."""
import time
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
from fastapi.testclient import TestClient
from researchai.config import Settings
from researchai.documents import DocumentIndex, DocumentError, DuplicateDocument, EmbeddingError, OllamaEmbedder, chunks, extract_units, cosine_scores, vector_engine
from researchai.main import create_app
from researchai.models import Query, Source, ResearchRequest, SupportQuote
from researchai.agents import PlanDraft, QueryDraft, VerifyDraft, EvidenceDraft, WriteDraft, SectionDraft, ParagraphDraft
from researchai.providers import Providers, merge_sources
from researchai.workflow import execute
from researchai.export import markdown

def fake_embed(texts):
    """Deterministic test fixture only, never used in the actual application."""
    return [[1.0,0.0] if any(w in t.lower() for w in ("batterie","accumulateur","lithium")) else [0.0,1.0] for t in texts]

class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.settings=Settings(db_path=str(Path(self.tmp.name)/"db.sqlite"),engine="native",llm_model="fake",tavily_key="fake")
        self.index=DocumentIndex(self.settings,embedder=fake_embed)
    def tearDown(self):self.tmp.cleanup()

    def test_text_index_and_duplicate_persistence(self):
        one=self.index.ingest("notes.txt",b"Le RAG utilise un index documentaire et des citations.")
        self.assertIsNone(one["model"])
        self.assertEqual(DocumentIndex(self.settings).list()[0]["id"],one["id"])
        with self.assertRaises(DuplicateDocument):self.index.ingest("copy.txt",b"Le RAG utilise un index documentaire et des citations.")
        self.assertEqual(self.index.passages(one["id"])[0]["location"],"Texte")
        self.assertTrue(self.index.delete(one["id"]))
        self.assertIsNone(self.index.passages(one["id"]))

    def test_chunk_boundaries(self):
        body=" ".join("mot"+str(i) for i in range(500))
        result=chunks([("Page 3",3,body)])
        self.assertGreater(len(result),1)
        self.assertTrue(all(p==3 and len(t)<=900 and t in body for _,p,t in result))
        self.assertTrue(set(result[0][2].split())&set(result[1][2].split()))

    def test_docx_paragraph_and_table(self):
        from docx import Document
        d=Document();d.add_paragraph("Une batterie stocke de l'énergie.");t=d.add_table(rows=1,cols=1);t.cell(0,0).text="Lithium"
        data=BytesIO();d.save(data)
        items=extract_units("notes.docx",data.getvalue())
        self.assertTrue(any("Paragraphes" in loc and page is None and "batterie" in text for loc,page,text in items))
        self.assertTrue(any("Tableau" in loc and "Lithium" in text for loc,page,text in items))

    def test_pdf_page_extract(self):
        from pypdf import PdfWriter
        from pypdf.generic import NameObject, DictionaryObject, DecodedStreamObject
        w=PdfWriter()
        for content in [b"Page one text",b"Battery lithium evidence"]:
            p=w.add_blank_page(width=300,height=300)
            font=DictionaryObject({NameObject("/Type"):NameObject("/Font"),NameObject("/Subtype"):NameObject("/Type1"),NameObject("/BaseFont"):NameObject("/Helvetica")})
            p[NameObject("/Resources")]=DictionaryObject({NameObject("/Font"):DictionaryObject({NameObject("/F1"):font})})
            stream=DecodedStreamObject();stream.set_data(b"BT /F1 12 Tf 20 200 Td ("+content+b") Tj ET")
            p[NameObject("/Contents")]=w._add_object(stream)
        data=BytesIO();w.write(data)
        doc=self.index.ingest("paper.pdf",data.getvalue())
        result,_=self.index.search(Query(id="Q1",text="Battery lithium"),[doc["id"]],"lexical")
        self.assertEqual(result[0].page,2)
        self.assertEqual(result[0].location,"Page 2")

    def test_semantic_and_selection(self):
        a=self.index.ingest("battery.txt","Le lithium alimente une batterie.".encode(),True)
        b=self.index.ingest("other.txt",b"Les planches de bois servent a fabriquer des meubles.",True)
        q=Query(id="Q1",text="accumulateur")
        result,warnings=self.index.search(q,strategy="semantic")
        self.assertEqual(result[0].document_id,a["id"])
        self.assertEqual(result[0].retrieval_score,1)
        self.assertEqual(warnings,[])
        results,_=self.index.search(Query(id="Q1",text="planches meubles"),[b["id"]],"lexical")
        self.assertEqual({s.document_id for s in results},{b["id"]})

    def test_hybrid_lexical_fallback_and_strict_semantic_error(self):
        self.index.ingest("notes.txt",b"Research AI uses retrieval and citation.")
        q=Query(id="Q1",text="research citation")
        result,warnings=self.index.search(q,strategy="hybrid")
        self.assertTrue(result and warnings)
        with self.assertRaises(EmbeddingError):self.index.search(q,strategy="semantic")

    def test_exact_vector_backend(self):
        rows=[("a",[1.,0.]),("b",[0.,1.])]
        expected={"a":1.,"b":0.}
        self.assertEqual(cosine_scores([1.,0.],rows,"python"),expected)
        if vector_engine("auto")=="faiss":
            self.assertEqual(cosine_scores([1.,0.],rows,"faiss"),expected)

    def test_reindex_lexical_document(self):
        doc=self.index.ingest("notes.txt",b"Battery and lithium.")
        self.assertIsNone(doc["model"])
        updated=self.index.embed_document(doc["id"])
        self.assertEqual(updated["model"],self.settings.embedding_model)
        results,_=self.index.search(Query(id="Q1",text="accumulateur"),strategy="semantic")
        self.assertEqual(results[0].document_id,doc["id"])

    def test_failed_embedding_does_not_commit(self):
        def failing(_):raise EmbeddingError("offline")
        index=DocumentIndex(self.settings,embedder=failing)
        with self.assertRaises(EmbeddingError):index.ingest("a.txt",b"Some document with useful text.",True)
        self.assertEqual(index.list(),[])

    def test_invalid_inputs(self):
        for name,data in [("evil.exe",b"whatever"),("empty.txt",b""),("broken.pdf",b"not pdf"),("data.txt",b"\xff"),("scan.txt",b"   ")]:
            with self.subTest(name=name):
                with self.assertRaises(DocumentError):self.index.ingest(name,data)
        self.assertEqual(self.index.list(),[])

    def test_document_only_report_has_no_calls_web_or_chat(self):
        doc=self.index.ingest("notes.txt",b"Battery lithium maintenance requires monitoring temperature and voltage.")
        req=ResearchRequest(question="Battery lithium maintenance",mode="documents",retrieval="lexical",document_ids=[doc["id"]])
        report=execute(req,self.settings)
        self.assertTrue(report.evidence)
        self.assertEqual(report.metrics.model_calls,0)
        self.assertEqual(report.metrics.search_calls,0)
        self.assertEqual(report.metrics.document_sources,1)
        self.assertEqual(report.metrics.document_search_calls,1)
        self.assertEqual(report.sources[0].document_id,doc["id"])
        self.assertIn("Texte (document "+doc["id"],markdown(report))
        self.assertIn("notes.txt",markdown(report))
        self.assertIsNone(report.sources[0].url)

    def test_ollama_embed_contract(self):
        client=Mock();client.__enter__=Mock(return_value=client);client.__exit__=Mock(return_value=False)
        client.post.return_value.json.return_value={"embeddings":[[3,4],[0,2]]}
        with patch("researchai.documents.httpx.Client",return_value=client):
            vectors=OllamaEmbedder(self.settings)(["a","b"])
        self.assertAlmostEqual(vectors[0][0],.6)
        self.assertEqual(client.post.call_args.args[0],"http://localhost:11434/api/embed")
        self.assertEqual(client.post.call_args.kwargs["json"]["input"],["a","b"])

    def test_hybrid_mixes_sources_and_no_doc_derived_web_query(self):
        self.index.ingest("secret.txt",b"Battery lithium maintenance private-marker requires thermal monitoring.")
        class Hybrid(Providers):
            def __init__(self,settings):
                super().__init__(settings);self.web=[]
            def web_search(self,q,request):
                self.web.append(q.text);return [Source(title="Web source",url="https://example.org/battery",domain="example.org",snippet="Battery lithium research reports thermal testing.",query_ids=[q.id])]
            def model(self,instructions,payload,schema):
                if schema is PlanDraft:return PlanDraft(queries=[QueryDraft(text="Battery lithium maintenance",purpose="Search")])
                if schema is VerifyDraft:
                    evidence=[EvidenceDraft(claim="Evidence "+s["id"],supports=[SupportQuote(source_id=s["id"],quote=s["snippet"])]) for s in payload["sources"]]
                    return VerifyDraft(evidence=evidence,gaps=["gap"],follow_up=[QueryDraft(text="private-marker should not leak",purpose="Gap")])
                if schema is WriteDraft:return WriteDraft(title="Hybrid",sections=[SectionDraft(title="Results",paragraphs=[ParagraphDraft(evidence_id=e["id"]) for e in payload["evidence"]])])
        p=Hybrid(self.settings)
        report=execute(ResearchRequest(question="Battery lithium maintenance",mode="hybrid",retrieval="lexical"),self.settings,p)
        self.assertEqual({s.kind for s in report.sources},{"web","local"})
        self.assertEqual(report.metrics.iterations,1)
        self.assertEqual(len(p.web),1)
        self.assertNotIn("private-marker",p.web[0])
        self.assertEqual(len(report.evidence),2)

    def test_merge_preserves_distinct_local_chunks(self):
        sources=[Source(title="notes",kind="local",document_id="d",chunk_id=c,snippet="Example text here") for c in ["c1","c2","c1"]]
        self.assertEqual(len(merge_sources([],sources)),2)

class DocumentApiTests(unittest.TestCase):
    def test_upload_search_delete_and_export_survives(self):
        with TemporaryDirectory() as tmp,TestClient(create_app(Settings(db_path=str(Path(tmp)/"db.sqlite"),engine="native"))) as client:
            req={"question":"Battery lithium quality testing","mode":"documents","retrieval":"lexical"}
            self.assertEqual(client.post("/api/research",json=req).status_code,409)
            payload=b"Battery lithium quality testing checks voltage, temperature and resistance."
            r=client.post("/api/documents?filename=notes.txt",content=payload,headers={"Content-Type":"application/octet-stream"})
            self.assertEqual(r.status_code,201,r.text)
            doc=r.json()["id"]
            self.assertEqual(client.get("/api/documents").json()["total_chunks"],1)
            self.assertEqual(client.get(f"/api/documents/{doc}/passages").status_code,200)
            req["document_ids"]=[doc]
            job=client.post("/api/research",json=req).json()["id"]
            for _ in range(100):
                data=client.get(f"/api/research/{job}").json()
                if data["status"] in {"completed","failed"}:break
                time.sleep(.03)
            self.assertEqual(data["status"],"completed",data)
            self.assertEqual(client.delete(f"/api/documents/{doc}").status_code,204)
            self.assertEqual(client.get(f"/api/documents/{doc}/passages").status_code,404)
            self.assertIn("notes.txt",client.get(f"/api/research/{job}/export/md").text)
            self.assertEqual(client.get("/api/stats").json()["documents"],1)

if __name__=="__main__":unittest.main()
