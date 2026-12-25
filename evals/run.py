"""Evaluate the demo corpus boundary and structural citation integrity.

This is not a semantic factuality benchmark, and should not be presented as one.
"""
import json
from pathlib import Path
from statistics import mean
from researchai.config import Settings
from researchai.models import ResearchRequest
from researchai.workflow import execute

def evaluate():
    cases=json.loads(Path(__file__).with_name("questions.json").read_text(encoding="utf-8"))
    results=[]
    for case in cases:
        request=ResearchRequest(question=case["question"],language=case.get("language","fr"))
        report=execute(request,Settings(db_path="unused.sqlite3",engine="native"))
        source_ids={s.id for s in report.sources}
        citation_ids={sid for sec in report.sections for p in sec.paragraphs for sid in p.source_ids}
        results.append({
          "question":case["question"],"expected_evidence":case["expect_evidence"],
          "has_evidence":bool(report.evidence),"boundary_pass":bool(report.evidence)==case["expect_evidence"],
          "valid_citations":citation_ids<=source_ids,
          "citation_coverage_pct":report.metrics.citation_coverage_pct,"duration_ms":report.metrics.duration_ms,
        })
    data={"cases":len(results),"boundary_pass_count":sum(r["boundary_pass"] for r in results),
          "citation_integrity_count":sum(r["valid_citations"] for r in results),
          "mean_duration_ms":round(mean(r["duration_ms"] for r in results),2),
          "limitation":"Small hand-selected demo test set only; not a factual-accuracy or live-provider benchmark.",
          "results":results}
    return data

if __name__=="__main__":
    r=evaluate()
    print(json.dumps(r,ensure_ascii=False,indent=2))
    if r["boundary_pass_count"]!=r["cases"] or r["citation_integrity_count"]!=r["cases"]:raise SystemExit(1)
