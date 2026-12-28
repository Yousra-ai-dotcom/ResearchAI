# Roadmap du portfolio

## v1.0 — livrée
Workflow natif et LangGraph, boucle de recherche, connecteurs live, interface professionnelle, historiques, traces, exports, tests, benchmark de démonstration, Docker/CI.

## Validation personnelle (avant de publier)
- Configurer Ollama + Tavily sur le Mac.
- Exécuter 20 à 50 questions réelles dans plusieurs domaines. Lire les sources originales et annoter le soutien de chaque affirmation.
- Comparer avec un baseline à un seul appel LLM, mesurer pertinence, refus corrects, précision des citations, latences p50/p95, nombre d'appels et coûts.
- Documenter le modèle, les versions, le corpus et les erreurs. Ne pas assimiler les indicateurs structurels à la vérité.
- Lancer Docker et la CI GitHub sur ton propre compte.

## v2 — qualité et performance
Classement des sources, extraits exacts, citations dérivées des preuves, budgets de recherche, métriques cumulées et compatibilité des rapports V1.

## v3 — RAG documentaire
Import PDF/TXT/DOCX, chunking, embeddings, recherche lexicale, vectorielle et hybride, bibliothèque locale, mode extractif ou LLM, benchmark de récupération. FAISS optionnel.

## v4 — Évaluation avancée
Évaluation sémantique, annotations humaines, baseline, agents de contradiction et observabilité.

## v5 — Production
PostgreSQL, isolation multi-utilisateurs, file Redis/Celery, quotas, authentification, déploiement sécurisé et export PDF côté serveur.

## Présentation pour le portfolio
Un assistant de recherche multi-agents qui combine planification, collecte documentaire, revue des preuves, synthèse et contrôle structurel des citations. Le pipeline LangGraph peut reformuler la recherche dans un budget borné. Le backend FastAPI expose des traces en temps réel et persiste les résultats dans SQLite.
