# ResearchAI

**Assistant de recherche multi-agents avec preuves et citations traçables**  
Projet personnel d'AI Engineering — Yousra Ameur. **Version 3.0.0**.

ResearchAI transforme une question en un rapport structuré, avec un plan de recherche, une collecte de sources, une revue des preuves, des citations cliquables et un journal des agents. Le projet inclut API, interface, stockage, orchestration, tests, benchmark démo, Docker et CI.

> Le mode **démo** fonctionne sans clé API, sans LLM et sans Internet après installation des dépendances. Le mode **live** utilise Tavily et un modèle local Ollama. C'est une application locale complète, pas un service public authentifié ni une garantie de vérité factuelle.

## Démarrage rapide sur Mac (M1/M2/M3)

1. Décompresse l'archive, ouvre le dossier `ResearchAI-Complete` dans VS Code.
2. Ouvre son terminal et exécute :

```bash
python3 --version  # Python 3.10+, 3.11 ou 3.12 recommandé
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
python -m uvicorn researchai.main:app --reload
```

3. Ouvre **http://127.0.0.1:8000** dans ton navigateur. Le mode démo est immédiatement utilisable.
4. Pour explorer l'API, ouvre **http://127.0.0.1:8000/docs**.

Sur Windows : utilise `.venv\Scripts\Activate.ps1` dans PowerShell et `Copy-Item .env.example .env`.

Option sans LangGraph (si installation difficile) : `pip install -r requirements-base.txt` puis `RESEARCHAI_ENGINE=native` dans `.env`. Les mêmes étapes et limites de recherche sont exécutées par le moteur Python natif.

## Nouveautés V3 — RAG documentaire
- Bibliothèque locale PDF, TXT, DOCX ; passage cité et page PDF conservée.
- Extraction, chunking, embeddings Ollama (bge-m3), index persistant SQLite et FAISS exact optionnel.
- Trois stratégies de recherche documentaire : lexicale, sémantique, fusion hybride.
- Quatre modes : démonstration, web, documents, web + documents. Le mode extractif ne requiert aucun LLM ni service payant.
- Import, prévisualisation, vectorisation et suppression des documents dans l'interface.
- Évaluation de récupération annotée (Hit@1, Hit@3, MRR@3).

Pour mettre à jour une V2 et lancer le RAG, suivre [le guide V3](docs/V3.md).

## Nouveautés V2

- Classement hybride : score de recherche, recouvrement lexical et type de domaine ; sélection de sources diversifiées.
- Vérification textuelle des extraits originaux et attribution explicite au document. Le score de pertinence n'est pas un score de fiabilité.
- Le Writer organise les affirmations du Verifier ; le backend conserve leur texte, calcule les références et limite chaque preuve à deux sources.
- Budget de requêtes et de sources adapté à la profondeur, refinements conditionnels, conservation des résultats des recherches qui réussissent.
- Mesures de temps cumulées par agent, appels réseau, extraits acceptés, sources examinées et citations par paragraphe.
- Compatibilité des anciens rapports SQLite et prise en compte de Python 3.10.

Voir [notes de version et protocole de comparaison](docs/V2.md). La traçabilité ne constitue pas une preuve d'exactitude : le lien sémantique entre un extrait et une affirmation demande une évaluation indépendante.

## Fonctionnalités

- Interface responsive avec thème clair/sombre, cinq vues : recherche, bibliothèque, historique, statistiques, configuration.
- Trois profondeurs : rapide (1 itération max.), standard (2), approfondie (3).
- Rapports français ou anglais, recherche générale ou sources académiques.
- Quatre nœuds spécialisés : Planner, Researcher, Verifier, Writer ; boucle de reformulation bornée en live.
- Recherche parallèle en mode live, déduplication des URL, preuves reliées aux sources réelles.
- Suivi du pipeline par Server-Sent Events (et repli sur polling), journal persisté.
- Historique SQLite avec filtre, épinglage, suppression et annulation coopérative.
- Citations structurées cliquables, export Markdown et JSON, copie, impression PDF via le navigateur.
- Indicateurs structurels : nombre de sources, preuves, domaines, couverture des citations, latence et itérations.
- Swagger, tests unitaires et d'intégration, évaluation reproductible du corpus démo, Docker/Compose, GitHub Actions.

## Démo et live : différences

| | Démo | Live |
|---|---|---|
| Sources | Sept références locales (agents, RAG, LLM, LoRA, Transformer) | Tavily, accès web réel |
| Planificateur | Déterministe | Ollama, JSON structuré (question directe en rapide) |
| Vérificateur | Restitution d'extraits sélectionnés | Revue de pertinence par modèle avec contrôle exact des extraits et filtrage des IDs |
| Rédacteur | Synthèse déterministe du corpus | Organisation des affirmations retenues ; références dérivées par le backend |
| Itérations | Une seule passe | Jusqu'à 1, 2 ou 3 selon profondeur et lacunes matérielles |
| Internet / identifiants | Non (après installation) | Clé Tavily et Ollama disponible |

Un sujet hors corpus peut ne donner aucune preuve. Ne pas confondre une absence de résultat démo avec une absence de preuve sur Internet.

## Activer le modèle réel

Télécharge Ollama depuis [ollama.com](https://ollama.com) et démarre l'application. Choisis un modèle installé qui accepte les sorties structurées. Par exemple, un petit Qwen sur Mac Apple Silicon :

```bash
ollama pull qwen2.5:3b
ollama list
```

Un modèle de taille supérieure peut améliorer la synthèse mais exige plus de mémoire et de temps. Prends en compte ta RAM et les modèles effectivement disponibles. Crée une clé [Tavily](https://tavily.com) et renseigne le fichier privé `.env` :

```dotenv
OLLAMA_BASE_URL=http://localhost:11434
LLM_MODEL=qwen2.5:3b
TAVILY_API_KEY=ta_cle_privee
RESEARCHAI_ENGINE=auto
RESEARCHAI_DB=data/researchai.sqlite3
```

Redémarre FastAPI. Sélectionne « Web + LLM local » dans la page Recherche. La page Configuration indique quand les variables sont renseignées ; elle ne garantit pas leur validité. Si la recherche échoue, vérifie `ollama list`, le service Ollama, la connexion, la clé et les quotas Tavily.

**Confidentialité :** les requêtes dérivées de ta question sont envoyées à Tavily ; les extraits et la question sont envoyés au serveur Ollama (local par défaut). Les recherches et rapports sont enregistrés sur disque. N'inclus pas de données sensibles dans le mode live et ne publie jamais `.env`.

## Aperçus de l’interface

![Espace de recherche](docs/screenshots/workspace.png)

![Rapport avec preuves](docs/screenshots/rapport.png)

Captures de la V1 (illustratives ; la V2 ajoute le classement et la traçabilité, la V3 la bibliothèque documentaire). Les captures supplémentaires (sources, historique, statistiques, thème sombre et mobile) sont dans `docs/screenshots/`.

## Architecture

```mermaid
flowchart TD
    UI["Interface web"] --> API["FastAPI"]
    API --> J["File de jobs / threads bornés"]
    J --> P["Planner — plan JSON"]
    P --> R["Researcher — recherche parallèle"]
    R --> V["Verifier — preuves + lacunes"]
    V --> D{"Lacunes et budget restant ?"}
    D -->|Oui| A["Affinement des requêtes"]
    A --> R
    D -->|Non| W["Writer — sections rédigées"]
    W --> C["Contrôle structurel des références"]
    C --> DB[("SQLite : rapports / événements")]
    J --> DB
    DB --> API
    API -->|SSE| UI
    P -.-> L["Ollama"]
    V -.-> L
    W -.-> L
    R -.-> S["Corpus local / Tavily"]
```

LangGraph est le moteur privilégié si installé ; une implémentation native est disponible avec les mêmes nœuds. Les agents n'ont pas accès à des actions arbitraires : seuls les connecteurs et transitions définis dans le code sont autorisés.

## Structure des fichiers

```
ResearchAI-Complete/
├── researchai/
│   ├── main.py              # Routes API et sécurité HTTP
│   ├── models.py            # Schémas Pydantic
│   ├── config.py            # Paramètres d'environnement
│   ├── corpus.py            # Références de démonstration bilingues
│   ├── providers.py         # Ollama, Tavily, déduplication
│   ├── agents.py            # Planner, Verifier, Writer
│   ├── workflow.py          # LangGraph + moteur natif et métriques
│   ├── storage.py           # SQLite, événements et historique
│   ├── jobs.py              # Exécution asynchrone bornée
│   └── export.py            # Format Markdown
├── static/                  # Interface HTML/CSS/JavaScript
├── tests/                   # Unitaires + intégration API
├── evals/                   # Questions et évaluation démo
├── docs/                    # Conception, API, captures d'écran
├── .github/workflows/ci.yml # CI
├── .env.example
├── requirements*.txt
├── Dockerfile
├── compose.yaml
└── Makefile
```

Voir [architecture détaillée](docs/ARCHITECTURE.md), [contrat API](docs/API.md) et [roadmap](docs/ROADMAP.md).

## Tests et évaluation

```bash
python -m unittest discover -s tests -v
python -m evals.run
node --check static/app.js
```

Test navigateur facultatif (Node.js requis) :

```bash
npm ci
npx playwright install chromium
npm run test:ui
```

Le script lance son propre serveur sur le port 8765 et utilise une base temporaire. Il teste le parcours rapport, citations, export, historique, statistiques, configuration, thèmes, mobile et suppression.

Les tests ne consomment aucune clé : l'intégration live est simulée dans les tests, avec des résultats contrôlés, des lacunes, des citations erronées et une boucle conditionnelle. Le jeu démo mesure uniquement les cas prévus et la présence d'identifiants valides. Voir `evals/demo-results.json`. Les durées arrondies à 0 ms ne signifient pas « instantané ».

## Docker

Docker Compose construit le backend, sert le frontend et conserve SQLite dans un volume.

```bash
docker compose up --build
```

Ouvre http://127.0.0.1:8000. Pour le mode live, garde Ollama sur l'hôte et utilise la variable `DOCKER_OLLAMA_BASE_URL` dans `.env` si nécessaire. Le service Docker doit pouvoir joindre l'endpoint Ollama ; selon l'OS/configuration il peut être nécessaire d'autoriser explicitement cet accès. Ne l'expose pas publiquement. Le port de l'application est limité à localhost dans Compose.

```bash
docker compose down       # garde les données
# docker compose down -v  # détruit le volume intentionnellement
```

Ne lance qu'un processus serveur par base SQLite avec ce runner local. Pour la production multi-utilisateur, passer à une file de tâches distribuée, un SGBD serveur, une authentification et des quotas.

## Limites et risques

- Les citations pointent vers des sources collectées et retenues, mais ne prouvent pas qu'une affirmation est vraie. Le contrôle est structurel, pas une validation factuelle indépendante.
- La pertinence sémantique dépend du modèle et des extraits. Les sources peuvent être erronées, incomplètes ou contenir des prompt injections. Les agents traitent ces extraits comme données, sans exécuter de commandes, mais aucune protection n'est absolue.
- Le mode live nécessite un modèle compatible avec JSON et une clé Tavily. Les services réels ne sont pas exercés par les tests automatisés.
- L'application est conçue pour un usage local : pas de comptes, ni d'isolation multi-utilisateur, ni de sécurité de service public. Les données locales ne sont pas chiffrées.
- Annulation coopérative : un appel réseau déjà en cours peut attendre son timeout. Le redémarrage marque les recherches interrompues comme échouées.
- Pas de comparaison scientifique live avec un agent unique à ce stade. Les chiffres du jeu démo ne doivent pas être présentés comme un benchmark de véracité.

## Références techniques

- [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/use-graph-api)
- [Ollama API](https://docs.ollama.com/api/chat)
- [Tavily Search API](https://docs.tavily.com/documentation/api-reference/endpoint/search)
- [FastAPI](https://fastapi.tiangolo.com/)

Le corpus de démonstration contient des résumés originaux et liens vers les travaux de recherche et documentations cités, visibles dans l'interface. Choisir une licence avant de publier le dépôt.
