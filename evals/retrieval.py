"""Small labeled, synthetic retrieval test. Real embeddings only with --semantic."""
import argparse
import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from researchai.config import Settings
from researchai.documents import DocumentIndex
from researchai.models import Query

CORPUS={
    "maintenance.txt":"La maintenance prédictive surveille vibrations et température pour détecter les anomalies de machines avant la panne.",
    "rag.txt":"Le RAG récupère des passages documentaires à partir d'un index pour fournir un contexte au modèle de génération.",
    "vision.txt":"Un réseau convolutif extrait des caractéristiques visuelles pour classifier des images et détecter des objets.",
    "energie.txt":"Une batterie lithium stocke l'énergie électrique. La charge et la décharge sont contrôlées par un système de gestion.",
}
CASES=[
    ("Comment détecter une panne par vibrations ?", "maintenance.txt"),
    ("Quel rôle joue un index dans le RAG ?", "rag.txt"),
    ("Comment classifier les images par réseau convolutif ?", "vision.txt"),
    ("Quelle énergie stocke une batterie lithium ?", "energie.txt"),
    ("Comment la température sert à la maintenance prédictive ?", "maintenance.txt"),
    ("Pourquoi récupérer des passages documentaires ?", "rag.txt"),
]
def evaluate(semantic=False):
    with TemporaryDirectory() as directory:
        settings=replace(Settings.from_env(),db_path=str(Path(directory)/"eval.sqlite"))
        index=DocumentIndex(settings)
        for name,text in CORPUS.items():index.ingest(name,text.encode(),semantic)
        outputs={}
        for strategy in (["lexical","semantic","hybrid"] if semantic else ["lexical"]):
            cases=[]
            for i,(question,target) in enumerate(CASES,1):
                t=perf_counter()
                result,warnings=index.search(Query(id=f"Q{i}",text=question),strategy=strategy,limit=3)
                filenames=[s.title for s in result]
                rank=filenames.index(target)+1 if target in filenames else None
                cases.append({"question":question,"expected":target,"retrieved":filenames,"rank":rank,
                              "duration_ms":round((perf_counter()-t)*1000,2),"warnings":warnings})
            outputs[strategy]={"cases":len(cases),"hit_at_1":round(sum(c["rank"]==1 for c in cases)/len(cases),3),
                               "hit_at_3":round(sum(c["rank"] is not None for c in cases)/len(cases),3),
                               "mrr_at_3":round(sum(1/c["rank"] if c["rank"] else 0 for c in cases)/len(cases),3),
                               "results":cases}
        return {"limitation":"Tiny synthetic corpus; retrieval only, not a measure of factuality or generalization.",
                "embedding_model":settings.embedding_model if semantic else None,"strategies":outputs}
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--semantic",action="store_true",help="Requires the actual local Ollama embedding model")
    args=parser.parse_args()
    print(json.dumps(evaluate(args.semantic),ensure_ascii=False,indent=2))
