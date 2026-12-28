# Architecture & décisions techniques

## Flux de données
1. `POST /api/research` valide une question et insère un job dans SQLite. Le client reçoit l'identifiant avant l'exécution.
2. Le service Jobs exécute au maximum deux workflows simultanés et limite à douze les jobs non terminés.
3. Planner produit des requêtes avec des identifiants Q1… ; Researcher interroge les fournisseurs avec un contrat commun et déduplique les URL.
4. Le classement hybride sélectionne les sources à examiner. Verifier produit des affirmations E1… avec au plus deux extraits exacts reliés aux sources S1… ; le backend rejette les extraits absents et les IDs inconnus, et dérive les liens vers les requêtes.
5. En live, si une lacune matérielle subsiste, que le nombre de preuves ou leur couverture est insuffisant et qu'une requête différente est proposée, la branche refine relance la recherche. Le budget impose 1 à 3 itérations selon profondeur.
6. Writer organise les IDs de preuves dans des sections. Le backend insère les affirmations retenues et leurs références. Les IDs inconnus, répétés ou absents déclenchent un rapport de repli.
7. Les métriques et le rapport sont persistés. Les événements sont diffusés par SSE et rejouables après reconnexion.

## Interfaces et invariants
- `ResearchRequest` : question, mode, profondeur, langue, type de sources.
- `Query` : identifiant stable, texte de recherche, objectif.
- `Source` : URL HTTP(S), titre, extrait plafonné, origine, IDs de requêtes.
- `Evidence` : affirmation, références vers des sources connues.
- `ResearchReport` : sections, preuves, sources, plan, lacunes, métriques et limitations.
- Les jobs terminaux ne repassent pas en cours. La suppression est réservée aux jobs terminaux. Une annulation demandée avant la fin empêche d'enregistrer le rapport.
- Aucun texte externe n'est rendu en HTML ; le DOM utilise textContent. Les liens sont limités à HTTP et HTTPS.

## Choix
**Sélection hybride et traçabilité** : voir [V2.md](V2.md) pour les budgets, la vérification textuelle, la mesure des performances et les limites.

**LangGraph** : graphe explicite, transitions conditionnelles et état partagé. Le moteur natif conserve la même logique pour les installations minimales.

**FastAPI + Pydantic** : contrats typés, validation automatique, documentation OpenAPI.

**SQLite + ThreadPoolExecutor** : simplicité locale, historique durable, pas de Redis ni PostgreSQL à installer pour commencer. En production, préférer une file dédiée et PostgreSQL.

**HTML/CSS/JavaScript natifs** : aucune chaîne Node requise à l'exécution. Interface servie par le même serveur (pas de CORS permissif).

**Ollama + Tavily** : modèle local pour limiter la diffusion du contenu complet, moteur web externe pour la collecte réelle. Les secrets restent dans l'environnement serveur.

## Modèle de données

```mermaid
erDiagram
  JOBS ||--o{ EVENTS : contient
  JOBS {
    text id PK
    text question
    text request
    text status
    text created_at
    text updated_at
    text report
    text error
    integer pinned
    integer cancel_requested
  }
  EVENTS {
    integer id PK
    text job_id FK
    text at
    text stage
    text status
    text detail
    integer duration_ms
  }
```

## Métriques
- Source_count : nombre d'URL distinctes après déduplication.
- Cited_sources : nombre d'identifiants distincts utilisés par le rapport.
- Query_coverage_pct : proportion des requêtes associées à au moins une preuve retenue.
- Citation_coverage_pct : proportion des paragraphes avec une ou plusieurs citations valides selon le contrôle structurel.
- Duration_ms : temps du workflow, hors attente en file.
- Iterations : nombre de rondes de recherche.

Ces métriques ne sont pas des scores de confiance ni une preuve de factualité.

## Menaces et améliorations
Données externes non fiables, contenus malveillants, hallucinations et mauvaises citations : limitation du corps envoyé au modèle, contrats structurés et contrôles déterministes. Pas d'outil arbitraire ni de navigation vers les URL proposée par le modèle sur le serveur ; les liens ne sont ouverts que par l'utilisateur. Le serveur est local et ne doit pas être partagé sans authentification, isolation, quotas, limites de taille et supervision.

## V3 — Documents et RAG
Voir [V3.md](V3.md) pour le pipeline, les nouveaux modes, les tables documentaires et les limites.
