# API REST — v1

Base : http://127.0.0.1:8000/api
Swagger : http://127.0.0.1:8000/docs

| Méthode | Route | Action |
|---|---|---|
| GET | /health | Version, moteur et configuration live (pas un test réseau) |
| POST | /research | Lance une recherche (202) |
| GET | /research?q=&status=&limit= | Liste filtrée |
| GET | /research/{id} | Job complet et rapport |
| GET | /research/{id}/events?after=0 | Journal persisté |
| GET | /research/{id}/stream?after=0 | SSE stage / terminal |
| POST | /research/{id}/cancel | Demande d'annulation |
| PATCH | /research/{id}/pin | Épinglage |
| DELETE | /research/{id} | Supprime un job terminal |
| GET | /research/{id}/export/md | Exporte Markdown |
| GET | /research/{id}/export/json | Exporte JSON |
| GET | /stats | Statistiques agrégées |

## Exemple

```bash
curl -X POST http://127.0.0.1:8000/api/research \
  -H 'Content-Type: application/json' \
  -d '{"question":"Quelle est la différence entre RAG et agents IA ?","mode":"demo","depth":"standard","language":"fr","focus":"general"}'
```

La réponse contient un identifiant de job. Remplace ID par cette valeur.

```bash
curl http://127.0.0.1:8000/api/research/ID
curl -N http://127.0.0.1:8000/api/research/ID/stream
curl -OJ http://127.0.0.1:8000/api/research/ID/export/md
```

Les événements SSE `stage` contiennent id, at, stage, status, detail et duration_ms. Le client conserve le dernier ID et peut demander les événements suivants. `terminal` annonce un statut final.

## Erreurs
422 : validation ; 404 : job absent ; 409 : opération incompatible avec le statut ; 429 : trop de recherches ; 503 : configuration/moteur indisponible. Les erreurs de fournisseur après acceptation du job apparaissent dans son statut `failed`, son champ `error` et son journal.
