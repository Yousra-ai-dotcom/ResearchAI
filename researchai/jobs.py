from concurrent.futures import ThreadPoolExecutor
import logging
from .models import ResearchRequest
from .providers import ProviderError
from .workflow import execute, Cancelled

log=logging.getLogger(__name__)

class Jobs:
    def __init__(self,store,settings,provider_factory=None):
        self.store=store
        self.settings=settings
        self.provider_factory=provider_factory
        self.pool=ThreadPoolExecutor(max_workers=settings.max_active_jobs,thread_name_prefix="research")

    def submit(self, request):
        job_id=self.store.create(request,self.settings.max_queued_jobs)
        self.pool.submit(self.run,job_id,request)
        return job_id

    def run(self,job_id,request):
        if not self.store.running(job_id):
            return
        try:
            report=execute(request,self.settings,providers=self.provider_factory(self.settings) if self.provider_factory else None,
                emit=lambda stage,status,detail,duration:self.store.event(job_id,stage,status,detail,duration),
                cancelled=lambda:self.store.is_cancelled(job_id))
            self.store.finish(job_id,"completed",report=report)
        except Cancelled:
            self.store.finish(job_id,"cancelled")
        except ProviderError as exc:
            self.store.event(job_id,"system","failed",str(exc))
            self.store.finish(job_id,"failed",error=str(exc))
        except Exception:
            log.exception("Workflow failed")
            self.store.event(job_id,"system","failed","Erreur interne durant la recherche.")
            self.store.finish(job_id,"failed",error="Erreur interne. Consulte les logs du serveur.")

    def close(self):
        self.pool.shutdown(wait=True,cancel_futures=False)
