from dataclasses import dataclass
from pathlib import Path
import os

def load_dotenv(path: Path = Path(".env")):
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k, v = s.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

@dataclass(frozen=True)
class Settings:
    db_path: str
    tavily_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = ""
    engine: str = "auto"
    embedding_model: str = "bge-m3"
    vector_backend: str = "auto"
    max_active_jobs: int = 2
    max_queued_jobs: int = 12

    @classmethod
    def from_env(cls):
        load_dotenv()
        return cls(
            db_path=os.getenv("RESEARCHAI_DB", "data/researchai.sqlite3"),
            tavily_key=os.getenv("TAVILY_API_KEY", ""),
            ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/"),
            llm_model=os.getenv("LLM_MODEL", ""),
            embedding_model=os.getenv("EMBEDDING_MODEL", "bge-m3"),
            vector_backend=os.getenv("RESEARCHAI_VECTOR_BACKEND", "auto"),
            engine=os.getenv("RESEARCHAI_ENGINE", "auto"),
        )

    @property
    def live_configured(self):
        return bool(self.tavily_key and self.llm_model)
