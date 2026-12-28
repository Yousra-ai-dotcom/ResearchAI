from typing import Literal
from pydantic import BaseModel, Field, HttpUrl, field_validator

Mode = Literal["demo", "live", "documents", "hybrid"]
Depth = Literal["quick", "standard", "deep"]
Language = Literal["fr", "en"]


class ResearchRequest(BaseModel):
    question: str = Field(min_length=10, max_length=600)
    mode: Mode = "demo"
    depth: Depth = "standard"
    language: Language = "fr"
    focus: Literal["general", "academic"] = "general"
    document_ids: list[str] = Field(default_factory=list, max_length=100)
    retrieval: Literal["lexical", "semantic", "hybrid"] = "hybrid"
    document_answer: Literal["extractive", "llm"] = "extractive"

    @field_validator("question", mode="before")
    @classmethod
    def trim_question(cls, value):
        return value.strip() if isinstance(value, str) else value


class Query(BaseModel):
    id: str
    text: str = Field(min_length=3, max_length=300)
    purpose: str = ""


class Source(BaseModel):
    id: str = ""
    title: str = Field(min_length=1, max_length=500)
    url: HttpUrl | None = None
    snippet: str = Field(min_length=1, max_length=2400)
    domain: str = ""
    query_ids: list[str] = Field(default_factory=list)
    kind: Literal["paper", "documentation", "article", "web", "local"] = "web"
    retrieval_score: float | None = Field(default=None, ge=0, le=1)
    relevance_score: float | None = Field(default=None, ge=0, le=1)
    reviewed: bool = False
    document_id: str | None = None
    chunk_id: str | None = None
    location: str | None = None
    page: int | None = None


class SupportQuote(BaseModel):
    source_id: str
    quote: str = Field(min_length=12, max_length=600)


class Evidence(BaseModel):
    id: str = ""
    claim: str = Field(min_length=1, max_length=1000)
    source_ids: list[str] = Field(min_length=1, max_length=8)
    query_ids: list[str] = Field(default_factory=list)
    supports: list[SupportQuote] = Field(default_factory=list)


class Paragraph(BaseModel):
    text: str = Field(min_length=1, max_length=1600)
    source_ids: list[str] = Field(default_factory=list, max_length=8)
    evidence_ids: list[str] = Field(default_factory=list)


class Section(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    paragraphs: list[Paragraph] = Field(min_length=1, max_length=8)


class Metrics(BaseModel):
    source_count: int
    cited_sources: int
    evidence_count: int
    query_coverage_pct: int
    citation_coverage_pct: int
    distinct_domains: int
    iterations: int
    duration_ms: int
    reviewed_sources: int | None = None
    quote_checks: int | None = None
    accepted_quotes: int | None = None
    mean_citations_per_paragraph: float | None = None
    model_calls: int | None = None
    search_calls: int | None = None
    document_sources: int | None = None
    web_sources: int | None = None
    document_search_calls: int | None = None
    stage_durations_ms: dict[str, int] = Field(default_factory=dict)


class ResearchReport(BaseModel):
    question: str
    mode: Mode
    depth: Depth
    language: Language
    engine: str
    title: str
    sections: list[Section]
    sources: list[Source]
    queries: list[Query]
    evidence: list[Evidence]
    metrics: Metrics
    warnings: list[str]
    gaps: list[str]


class Event(BaseModel):
    id: int = 0
    at: str
    stage: str
    status: Literal["started", "completed", "info", "failed", "cancelled"]
    detail: str
    duration_ms: int | None = None
