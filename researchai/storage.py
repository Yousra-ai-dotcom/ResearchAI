"""SQLite store for single-process local or self-hosted deployments."""
import sqlite3
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from contextlib import contextmanager
from .models import ResearchRequest, ResearchReport

TERMINAL = {"completed", "failed", "cancelled"}

def now():
    return datetime.now(timezone.utc).isoformat()

class Store:
    def __init__(self,path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True,exist_ok=True)
        with self.conn() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS jobs(
                    id TEXT PRIMARY KEY, question TEXT NOT NULL, request TEXT NOT NULL,
                    status TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    report TEXT, error TEXT, pinned INTEGER NOT NULL DEFAULT 0, cancel_requested INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS events(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                    at TEXT NOT NULL, stage TEXT NOT NULL, status TEXT NOT NULL, detail TEXT NOT NULL, duration_ms INTEGER
                );
                CREATE INDEX IF NOT EXISTS idx_events_job ON events(job_id,id);
                CREATE INDEX IF NOT EXISTS idx_jobs_date ON jobs(created_at DESC);
            """)

    @contextmanager
    def conn(self):
        db = sqlite3.connect(self.path,timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
            db.commit()
        except:
            db.rollback()
            raise
        finally:
            db.close()

    def recover(self):
        with self.conn() as db:
            db.execute("UPDATE jobs SET status='failed', error=?,updated_at=? WHERE status IN ('queued','running')",
                       ("Recherche interrompue par un redémarrage du serveur.",now()))

    def create(self,request:ResearchRequest,max_queued: int):
        job_id = uuid4().hex
        stamp=now()
        with self.conn() as db:
            db.execute("BEGIN IMMEDIATE")
            count = db.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]
            if count>=max_queued:
                raise OverflowError("Trop de recherches en attente. Réessaie plus tard.")
            db.execute("INSERT INTO jobs(id,question,request,status,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                       (job_id,request.question,request.model_dump_json(),"queued",stamp,stamp))
        return job_id

    def get(self,job_id):
        with self.conn() as db:
            row=db.execute("SELECT * FROM jobs WHERE id=?",(job_id,)).fetchone()
        if row is None:return None
        d=dict(row); d["request"]=json.loads(d["request"]); d["report"]=json.loads(d["report"]) if d["report"] else None
        d["pinned"]=bool(d["pinned"]); d["cancel_requested"]=bool(d["cancel_requested"])
        return d

    def list(self,query="",status="",limit=100):
        conditions=[];args=[]
        if query:
            conditions.append("instr(lower(question),lower(?))>0");args.append(query)
        if status:
            conditions.append("status=?");args.append(status)
        where=" WHERE "+" AND ".join(conditions) if conditions else ""
        with self.conn() as db:
            rows=db.execute("SELECT id,question,request,status,created_at,updated_at,pinned,report FROM jobs"+where+
                " ORDER BY pinned DESC,created_at DESC LIMIT ?",[*args,limit]).fetchall()
        values=[]
        for row in rows:
            d=dict(row); report=json.loads(d.pop("report")) if d["report"] else None
            d.pop("report",None)
            d["metrics"]=report["metrics"] if report else None
            d["request"]=json.loads(d["request"]);d["pinned"]=bool(d["pinned"])
            values.append(d)
        return values

    def running(self,job_id):
        with self.conn() as db:
            return db.execute("UPDATE jobs SET status='running',updated_at=? WHERE id=? AND status='queued' AND cancel_requested=0",
                              (now(),job_id)).rowcount==1

    def event(self,job_id,stage,status,detail,duration_ms=None):
        with self.conn() as db:
            db.execute("INSERT INTO events(job_id,at,stage,status,detail,duration_ms) VALUES(?,?,?,?,?,?)",
                       (job_id,now(),stage,status,detail,duration_ms))
            db.execute("UPDATE jobs SET updated_at=? WHERE id=?",(now(),job_id))

    def events(self,job_id,after=0):
        with self.conn() as db:
            return [dict(r) for r in db.execute("SELECT id,at,stage,status,detail,duration_ms FROM events WHERE job_id=? AND id>? ORDER BY id",
                                                (job_id,after)).fetchall()]

    def finish(self,job_id,status,report:ResearchReport|None=None,error=None):
        with self.conn() as db:
            # Cancellation wins if requested before terminal transition.
            db.execute("UPDATE jobs SET status=CASE WHEN cancel_requested=1 THEN 'cancelled' ELSE ? END, "
                "report=CASE WHEN cancel_requested=1 THEN NULL ELSE ? END,error=CASE WHEN cancel_requested=1 THEN NULL ELSE ? END,updated_at=? "
                "WHERE id=? AND status IN ('queued','running')",
                (status,report.model_dump_json() if report else None,error,now(),job_id))

    def cancel(self,job_id):
        with self.conn() as db:
            db.execute("UPDATE jobs SET cancel_requested=1,status=CASE WHEN status='queued' THEN 'cancelled' ELSE status END,updated_at=? "
                       "WHERE id=? AND status IN ('queued','running')",(now(),job_id))
        return self.get(job_id)

    def is_cancelled(self,job_id):
        with self.conn() as db:
            row=db.execute("SELECT cancel_requested FROM jobs WHERE id=?",(job_id,)).fetchone()
        return row is None or bool(row[0])

    def pin(self,job_id,pinned):
        with self.conn() as db:db.execute("UPDATE jobs SET pinned=? WHERE id=?",(int(pinned),job_id))

    def delete(self,job_id):
        with self.conn() as db:
            return db.execute("DELETE FROM jobs WHERE id=? AND status NOT IN ('queued','running')",(job_id,)).rowcount==1

    def stats(self):
        with self.conn() as db:
            rows=db.execute("SELECT status,report FROM jobs").fetchall()
        counts={key:0 for key in ["queued","running","completed","failed","cancelled"]}
        reports=[]
        for r in rows:
            counts[r["status"]]+=1
            if r["report"]: reports.append(json.loads(r["report"]))
        return {
            "total":len(rows),"statuses":counts,"sources":sum(r["metrics"]["source_count"] for r in reports),
            "evidence":sum(r["metrics"]["evidence_count"] for r in reports),
            "mean_duration_ms":round(sum(r["metrics"]["duration_ms"] for r in reports)/max(1,len(reports))),
            "mean_citation_coverage_pct":round(sum(r["metrics"]["citation_coverage_pct"] for r in reports)/max(1,len(reports))),
            "demo":sum(r["mode"]=="demo" for r in reports),"live":sum(r["mode"]=="live" for r in reports),"documents":sum(r["mode"]=="documents" for r in reports),"hybrid":sum(r["mode"]=="hybrid" for r in reports),
        }
