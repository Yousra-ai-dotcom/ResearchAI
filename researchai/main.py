import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import StreamingResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from . import __version__
from .config import Settings
from .models import ResearchRequest, ResearchReport
from .storage import Store, TERMINAL
from .jobs import Jobs
from .workflow import engine_name
from .export import markdown

class Pin(BaseModel):
    pinned:bool

def create_app(settings=None,provider_factory=None):
    settings=settings or Settings.from_env()
    @asynccontextmanager
    async def lifespan(app):
        app.state.store=Store(settings.db_path)
        app.state.store.recover()
        app.state.jobs=Jobs(app.state.store,settings,provider_factory)
        yield
        await asyncio.to_thread(app.state.jobs.close)

    app=FastAPI(title="ResearchAI",version=__version__,lifespan=lifespan,
                description="Source-grounded multi-agent research workspace.")

    @app.middleware("http")
    async def headers(request,call_next):
        response=await call_next(request)
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["X-Frame-Options"]="DENY"
        if not request.url.path.startswith(("/docs","/redoc")):
            response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"]="no-store"
        return response

    def store():return app.state.store
    def get(job_id):
        job=store().get(job_id)
        if job is None: raise HTTPException(404,"Recherche introuvable.")
        return job

    @app.get("/api/health")
    def health():
        try: engine=engine_name(settings)
        except (RuntimeError,ValueError): engine="unavailable"
        return {"status":"ok","version":__version__,"engine":engine,"live_configured":settings.live_configured,
                "model":settings.llm_model or None,"demo":True,"storage":"SQLite","max_active_jobs":settings.max_active_jobs}

    @app.post("/api/research",status_code=202)
    def start(data:ResearchRequest):
        if data.mode=="live" and not settings.live_configured:
            raise HTTPException(503,"Mode live non configuré. Renseigne .env sur le serveur.")
        try:
            engine_name(settings)
            job_id=app.state.jobs.submit(data)
        except OverflowError as exc:raise HTTPException(429,str(exc))
        except (ValueError,RuntimeError) as exc:raise HTTPException(503,str(exc))
        return {"id":job_id,"status":"queued"}

    @app.get("/api/research")
    def history(q:str=Query("",max_length=200),status:Literal["","queued","running","completed","failed","cancelled"]="",limit:int=Query(100,ge=1,le=300)):
        return {"items":store().list(q,status,limit)}

    @app.get("/api/stats")
    def stats():return store().stats()

    @app.get("/api/research/{job_id}")
    def detail(job_id:str):return get(job_id)

    @app.get("/api/research/{job_id}/events")
    def events(job_id:str,after:int=Query(0,ge=0)):
        get(job_id)
        return {"events":store().events(job_id,after)}

    @app.get("/api/research/{job_id}/stream")
    async def stream(job_id:str,request:Request,after:int=Query(0,ge=0)):
        await asyncio.to_thread(get,job_id)
        async def generate():
            cursor=after
            # A reconnect uses the last observed persisted event id.
            while not await request.is_disconnected():
                events=await asyncio.to_thread(store().events,job_id,cursor)
                for event in events:
                    cursor=event["id"]
                    yield "id: "+str(cursor)+"\nevent: stage\ndata: "+json.dumps(event,ensure_ascii=False)+"\n\n"
                job=await asyncio.to_thread(store().get,job_id)
                if job is None or job["status"] in TERMINAL:
                    # Flush events that could arrive between the first read and terminal transition.
                    for event in await asyncio.to_thread(store().events,job_id,cursor):
                        cursor=event["id"]
                        yield "id: "+str(cursor)+"\nevent: stage\ndata: "+json.dumps(event,ensure_ascii=False)+"\n\n"
                    yield "event: terminal\ndata: "+json.dumps({"status":job["status"] if job else "deleted"})+"\n\n"
                    break
                yield ": heartbeat\n\n"
                await asyncio.sleep(.5)
        return StreamingResponse(generate(),media_type="text/event-stream",headers={"X-Accel-Buffering":"no","Cache-Control":"no-cache"})

    @app.post("/api/research/{job_id}/cancel")
    def cancel(job_id:str):
        get(job_id)
        return store().cancel(job_id)

    @app.patch("/api/research/{job_id}/pin")
    def pin(job_id:str,data:Pin):
        get(job_id);store().pin(job_id,data.pinned);return {"pinned":data.pinned}

    @app.delete("/api/research/{job_id}",status_code=204)
    def delete(job_id:str):
        get(job_id)
        if not store().delete(job_id):raise HTTPException(409,"Annule la recherche avant de la supprimer.")
        return Response(status_code=204)

    @app.get("/api/research/{job_id}/export/{format}")
    def export(job_id:str,format:Literal["md","json"]):
        job=get(job_id)
        if not job["report"]:raise HTTPException(409,"Aucun rapport disponible.")
        report=ResearchReport.model_validate(job["report"])
        content=markdown(report) if format=="md" else report.model_dump_json(indent=2)
        return Response(content,media_type="text/markdown" if format=="md" else "application/json",
                        headers={"Content-Disposition":f'attachment; filename="researchai-{job_id[:8]}.{format}"'})

    app.mount("/",StaticFiles(directory=Path(__file__).resolve().parents[1]/"static",html=True),name="frontend")
    return app

app=create_app()
