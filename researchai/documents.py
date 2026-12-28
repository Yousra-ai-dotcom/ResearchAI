"""Bounded local document ingestion and persisted vector/lexical retrieval."""
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import re
import sqlite3
import uuid
from zipfile import ZipFile, BadZipFile
import httpx
from .quality import normalize, keywords
from .models import Source

MAX_BYTES=10*1024*1024
MAX_CHUNKS=500
MAX_LIBRARY_CHUNKS=4000
MAX_PAGES=250
MAX_TEXT=400_000
BATCH=16

class DocumentError(ValueError): pass
class EmbeddingError(RuntimeError): pass
class DuplicateDocument(DocumentError): pass

def clean_name(name):
    name=Path(name.replace("\\","/")).name.strip()
    if not name or len(name)>200 or any(ord(c)<32 for c in name):
        raise DocumentError("Nom de fichier invalide.")
    if Path(name).suffix.lower() not in {".pdf",".txt",".docx"}:
        raise DocumentError("Formats autorisés : PDF, TXT, DOCX.")
    return name

def extract_units(name, content):
    """Return normalized textual units with genuine PDF page or DOCX paragraph labels."""
    if not content or len(content)>MAX_BYTES:raise DocumentError("Fichier vide ou supérieur à 10 Mo.")
    ext=Path(clean_name(name)).suffix.lower()
    try:
        if ext==".txt":
            units=[("Texte",None,content.decode("utf-8-sig"))]
        elif ext==".pdf":
            from pypdf import PdfReader
            reader=PdfReader(BytesIO(content))
            if reader.is_encrypted:raise DocumentError("PDF chiffré non pris en charge.")
            if len(reader.pages)>MAX_PAGES:raise DocumentError("PDF limité à 250 pages.")
            units=[]; size=0
            for i,page in enumerate(reader.pages,1):
                value=page.extract_text() or ""
                size+=len(value)
                if size>MAX_TEXT:raise DocumentError("Document trop volumineux après extraction.")
                units.append((f"Page {i}",i,value))
        else:
            from docx import Document
            with ZipFile(BytesIO(content)) as z:
                entries=z.infolist()
                if len(entries)>2000 or sum(i.file_size for i in entries)>30*1024*1024:
                    raise DocumentError("DOCX trop volumineux après décompression.")
            document=Document(BytesIO(content))
            units=[]
            # DOCX layout depends on the reader; do not invent page numbers.
            buffer=[]; start=0
            for i,p in enumerate(document.paragraphs,1):
                if not p.text.strip():continue
                if not buffer:start=i
                buffer.append(p.text)
                if sum(len(t) for t in buffer)>=700:
                    units.append((f"Paragraphes {start}–{i}",None,"\n".join(buffer)));buffer=[]
            if buffer:units.append((f"Paragraphes {start}–{len(document.paragraphs)}",None,"\n".join(buffer)))
            for i,table in enumerate(document.tables,1):
                rows=[" | ".join(cell.text for cell in row.cells) for row in table.rows]
                units.append((f"Tableau {i}",None,"\n".join(rows)))
    except DocumentError:raise
    except Exception as exc:
        raise DocumentError("Lecture impossible. Vérifie le format et l'intégrité du document.") from exc
    units=[(loc,page,normalize(t)) for loc,page,t in units if normalize(t)]
    if sum(len(t) for _,_,t in units)>MAX_TEXT:raise DocumentError("Document trop volumineux après extraction.")
    if not units:raise DocumentError("Aucun texte extractible. Les PDF scannés nécessitent un OCR externe.")
    return units

def chunks(units, size=900, overlap=120):
    """Chunk within units, with word-boundary splitting and bounded overlap."""
    out=[]
    for location,page,body in units:
        start=0
        while start<len(body):
            end=min(start+size,len(body))
            if end<len(body):
                boundary=body.rfind(" ",start+size//2,end)
                if boundary>start:end=boundary
            part=body[start:end].strip()
            if part:out.append((location,page,part))
            if len(out)>MAX_CHUNKS:raise DocumentError("Document limité à 500 passages.")
            if end==len(body):break
            next_start=max(start+1,end-overlap)
            boundary=body.find(" ",next_start,end)
            start=boundary+1 if boundary!=-1 else next_start
    return out

def unit_vector(values):
    if not isinstance(values,list) or not values or len(values)>4096 or any(not isinstance(v,(int,float)) or not math.isfinite(v) for v in values):
        raise EmbeddingError("Vecteur d'embedding invalide.")
    norm=math.sqrt(sum(v*v for v in values))
    if not norm or not math.isfinite(norm):raise EmbeddingError("Vecteur d'embedding nul ou invalide.")
    return [v/norm for v in values]

def vector_engine(config="auto"):
    if config not in {"auto","python","faiss"}:raise EmbeddingError("RESEARCHAI_VECTOR_BACKEND doit être auto, python ou faiss.")
    if config=="python":return "python"
    try:
        import faiss
        import numpy
        return "faiss"
    except (ImportError,OSError):
        if config=="faiss":raise EmbeddingError("FAISS indisponible. Installe requirements-faiss.txt ou choisis python.")
        return "python"

def cosine_scores(query, rows, config="auto"):
    """Exact inner product on normalized vectors; optional FAISS FlatIP, no external service."""
    if not rows:return {}
    engine=vector_engine(config)
    if engine=="faiss":
        import faiss
        import numpy as np
        matrix=np.ascontiguousarray([v for _,v in rows],dtype=np.float32)
        index=faiss.IndexFlatIP(len(query));index.add(matrix)
        distances,positions=index.search(np.ascontiguousarray([query],dtype=np.float32),len(rows))
        return {rows[int(i)][0]:max(0.,min(1.,float(d))) for d,i in zip(distances[0],positions[0]) if i>=0}
    return {key:max(0.,min(1.,sum(a*b for a,b in zip(query,v)))) for key,v in rows}

class OllamaEmbedder:
    def __init__(self,settings):self.settings=settings
    def __call__(self,texts):
        vectors=[]
        try:
            with httpx.Client(timeout=httpx.Timeout(120,connect=5)) as client:
                for i in range(0,len(texts),BATCH):
                    batch=texts[i:i+BATCH]
                    r=client.post(self.settings.ollama_base_url+"/api/embed",json={"model":self.settings.embedding_model,"input":batch,"truncate":False})
                    r.raise_for_status()
                    data=r.json()["embeddings"]
                    if len(data)!=len(batch):raise EmbeddingError("Nombre de vecteurs inattendu.")
                    vectors.extend(unit_vector(v) for v in data)
        except (httpx.HTTPError,KeyError,TypeError,ValueError) as exc:
            raise EmbeddingError("Embeddings indisponibles. Démarre Ollama et installe le modèle configuré.") from exc
        return vectors

class DocumentIndex:
    def __init__(self,settings,embedder=None):
        self.settings=settings
        self.embedder=embedder or OllamaEmbedder(settings)
        self.path=settings.db_path
        Path(self.path).parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS documents(
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, fingerprint TEXT NOT NULL UNIQUE,
                    size INTEGER NOT NULL, model TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS document_chunks(
                    id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    ordinal INTEGER NOT NULL, location TEXT NOT NULL, page INTEGER, text TEXT NOT NULL,
                    vector TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_doc_chunks ON document_chunks(document_id);
            """)
    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path,timeout=15)
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:yield db
        finally:db.close()
    def list(self):
        with self.connect() as db:
            rows=db.execute("""SELECT d.id,d.name,d.size,d.model,d.created_at,COUNT(c.id) AS chunks
                 FROM documents d JOIN document_chunks c ON c.document_id=d.id GROUP BY d.id ORDER BY created_at DESC,d.id""").fetchall()
        return [dict(r) for r in rows]
    def ingest(self,name,content,semantic=False):
        name=clean_name(name)
        if not content or len(content)>MAX_BYTES:raise DocumentError("Fichier vide ou supérieur à 10 Mo.")
        fingerprint=sha256(content).hexdigest()
        with self.connect() as db:
            if db.execute("SELECT 1 FROM documents WHERE fingerprint=?",(fingerprint,)).fetchone():raise DuplicateDocument("Ce contenu est déjà indexé.")
        parts=chunks(extract_units(name,content))
        with self.connect() as db:
            if db.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0]+len(parts)>MAX_LIBRARY_CHUNKS:
                raise DocumentError("Bibliothèque limitée à 4 000 passages. Supprime un document.")
        model=self.settings.embedding_model if semantic else None
        vectors=[None]*len(parts)
        if semantic:
            vectors=[unit_vector(v) for v in self.embedder([p[2] for p in parts])]
            if len(vectors)!=len(parts) or len({len(v) for v in vectors})!=1:raise EmbeddingError("Dimensions d'embeddings incompatibles.")
        doc_id=uuid.uuid4().hex
        try:
            with self.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0]+len(parts)>MAX_LIBRARY_CHUNKS:
                    raise DocumentError("Bibliothèque limitée à 4 000 passages. Supprime un document.")
                db.execute("INSERT INTO documents(id,name,fingerprint,size,model) VALUES(?,?,?,?,?)",(doc_id,name,fingerprint,len(content),model))
                db.executemany("INSERT INTO document_chunks VALUES(?,?,?,?,?,?,?)",[
                    (uuid.uuid4().hex,doc_id,i,location,page,body,json.dumps(vector) if vector is not None else None)
                    for i,((location,page,body),vector) in enumerate(zip(parts,vectors),1)])
        except sqlite3.IntegrityError as exc:raise DuplicateDocument("Ce contenu est déjà indexé.") from exc
        return next(d for d in self.list() if d["id"]==doc_id)
    def embed_document(self,doc_id):
        # Rebuild vectors directly from persisted passages (no original file needed).
        rows=self._rows([doc_id])
        if not rows:raise DocumentError("Document introuvable.")
        vectors=[unit_vector(v) for v in self.embedder([r["text"] for r in rows])]
        if len(vectors)!=len(rows) or len({len(v) for v in vectors})!=1:raise EmbeddingError("Dimensions d'embeddings incompatibles.")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM documents WHERE id=?",(doc_id,)).fetchone():raise DocumentError("Document supprimé pendant l'indexation.")
            db.executemany("UPDATE document_chunks SET vector=? WHERE id=?",[(json.dumps(v),r["id"]) for r,v in zip(rows,vectors)])
            db.execute("UPDATE documents SET model=? WHERE id=?",(self.settings.embedding_model,doc_id))
        return next(d for d in self.list() if d["id"]==doc_id)
    def delete(self,doc_id):
        with self.connect() as db:return bool(db.execute("DELETE FROM documents WHERE id=?",(doc_id,)).rowcount)
    def passages(self,doc_id,limit=20,offset=0):
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM documents WHERE id=?",(doc_id,)).fetchone():return None
            rows=db.execute("SELECT id,ordinal,location,page,text FROM document_chunks WHERE document_id=? ORDER BY ordinal LIMIT ? OFFSET ?",(doc_id,limit,offset)).fetchall()
        return [dict(r) for r in rows]
    def _rows(self,ids):
        if len(ids)>100:raise DocumentError("Sélection trop grande.")
        with self.connect() as db:
            sql="SELECT c.*,d.name,d.model FROM document_chunks c JOIN documents d ON c.document_id=d.id"
            if ids:sql+=" WHERE d.id IN ("+",".join("?" for _ in ids)+")"
            return [dict(r) for r in db.execute(sql,ids)]
    def search(self,query,ids=(),strategy="hybrid",limit=6):
        rows=self._rows(ids)
        if not rows:return [],[]
        warnings=[]
        qwords=keywords(query.text)
        vectors=[r for r in rows if r["model"]==self.settings.embedding_model and r["vector"]]
        vector_scores={}
        if strategy!="lexical":
            if vectors:
                try:
                    qvec=unit_vector(self.embedder([query.text])[0])
                    compatible=[]
                    for r in vectors:
                        v=json.loads(r["vector"])
                        if len(v)==len(qvec):compatible.append((r["id"],v))
                    vector_scores=cosine_scores(qvec,compatible,self.settings.vector_backend)
                    if not vector_scores:raise EmbeddingError("Dimensions incompatibles : réindexation nécessaire.")
                except (EmbeddingError,IndexError) as exc:
                    if strategy=="semantic":raise EmbeddingError(str(exc)) from exc
                    warnings.append("Embeddings indisponibles : recherche lexicale utilisée.")
            elif strategy=="semantic":
                raise EmbeddingError("Aucun passage indexé avec le modèle d'embeddings courant.")
            if len(vector_scores)<len(rows) and strategy=="hybrid":
                warnings.append("Les passages sans embeddings compatibles sont évalués lexicalement.")
        # Lexical IDF-weighted coverage; vector similarity is not a reliability score.
        texts=[keywords(r["text"]) for r in rows]
        df=Counter(w for words in texts for w in words if w in qwords)
        weights={w:1+math.log((len(rows)+1)/(df[w]+1)) for w in qwords}
        total=sum(weights.values()) or 1
        scored=[]
        for r,words in zip(rows,texts):
            lexical=sum(weights[w] for w in qwords&words)/total
            semantic=vector_scores.get(r["id"])
            if strategy=="semantic":
                if semantic is None:continue
                score=semantic
            elif strategy=="hybrid" and semantic is not None:score=.55*semantic+.45*lexical
            else:score=lexical
            if score<=0 or (lexical==0 and (semantic is None or semantic<.35)):continue
            scored.append((score,r))
        scored.sort(key=lambda pair:(-pair[0],pair[1]["id"]))
        sources=[]
        for score,r in scored[:limit]:
            sources.append(Source(title=r["name"],url=None,snippet=r["text"],domain=r["name"],kind="local",
                query_ids=[query.id],retrieval_score=round(score,4),document_id=r["document_id"],chunk_id=r["id"],location=r["location"],page=r["page"]))
        return sources,warnings
