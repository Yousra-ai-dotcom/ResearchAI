from .models import ResearchReport

def markdown(report: ResearchReport) -> str:
    out=[f"# {report.title}", f"Question : {report.question}", f"Mode : {report.mode} · Moteur : {report.engine} · Profondeur : {report.depth}",""]
    for sec in report.sections:
        out.append("## "+sec.title)
        for p in sec.paragraphs:
            out.append(p.text+" "+" ".join(f"[{sid}]" for sid in p.source_ids))
            out.append("")
    out+=["## Sources"]+[f"- [{s.id}] {s.title} — {s.url}" for s in report.sources]
    out+=["","## Limites"]+["- "+w for w in report.warnings+report.gaps]
    out+=["","## Indicateurs (structurels)"]+[f"- {k}: {v}" for k,v in report.metrics.model_dump().items()]
    return "\n".join(out)+"\n"
