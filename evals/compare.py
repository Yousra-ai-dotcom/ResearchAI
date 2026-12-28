"""Compare two exported reports without claiming factual accuracy."""
import argparse
import json
from pathlib import Path
from researchai.models import ResearchReport

def compare(before: ResearchReport, after: ResearchReport):
    keys=("question","mode","depth","language","engine")
    mismatches=[k for k in keys if getattr(before,k)!=getattr(after,k)]
    if mismatches:
        raise ValueError("Rapports non comparables (différences : "+", ".join(mismatches)+")")
    def mean_citations(r):
        paragraphs=[p for s in r.sections for p in s.paragraphs]
        return round(sum(len(p.source_ids) for p in paragraphs)/max(1,len(paragraphs)),2)
    fields=("document_sources","web_sources","document_search_calls","source_count","reviewed_sources","evidence_count","cited_sources","citation_coverage_pct",
            "query_coverage_pct","duration_ms","iterations","model_calls","search_calls","quote_checks","accepted_quotes")
    rows={k:{"v1":getattr(before.metrics,k),"v2":getattr(after.metrics,k)} for k in fields}
    rows["mean_citations_per_paragraph"]={"v1":mean_citations(before),"v2":mean_citations(after)}
    return {"question":before.question,"mode":before.mode,"depth":before.depth,"engine":before.engine,
            "metrics":rows,"duration_change_pct":round(100*(after.metrics.duration_ms-before.metrics.duration_ms)/before.metrics.duration_ms,2)
                if before.metrics.duration_ms else None,
            "limitation":"Comparer plusieurs essais avec le même modèle, les mêmes paramètres et conditions. Les indicateurs ne mesurent pas la vérité factuelle."}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before",type=Path)
    parser.add_argument("after",type=Path)
    args=parser.parse_args()
    try:
        result=compare(ResearchReport.model_validate_json(args.before.read_text()),ResearchReport.model_validate_json(args.after.read_text()))
    except (OSError,ValueError) as exc:
        parser.exit(2,f"Comparaison impossible : {exc}\n")
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
