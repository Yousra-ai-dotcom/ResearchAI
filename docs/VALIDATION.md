# Validation de la livraison v1.0

## Exécuté dans l'environnement de développement

- Python 3.12 : 16 tests unitaires et d'intégration réussis.
- LangGraph 1.3.5 : workflow et boucle de reformulation testés avec fournisseurs contrôlés.
- Mode démo : 12/12 cas sélectionnés respectent la présence ou absence de preuves attendue ; 12/12 cas respectent les identifiants de sources. Ce n'est pas un score de factualité.
- Test de navigateur Chromium via Playwright : parcours de recherche, affichage rapport, citations, journal SSE, téléchargement Markdown, épinglage, historique, statistiques, configuration, thèmes, menu mobile, suppression.
- Captures réelles prises à 1440 px et 390 px ; absence de débordement horizontal mesurée sur la page de recherche mobile.
- Vérification syntaxique du JavaScript.

## À valider localement avant publication

- Service Ollama et compte Tavily réels ; les tests de ces connecteurs utilisent des réponses HTTP simulées, sans coût ni identifiants.
- Qualité du contenu live et soutien sémantique des citations via annotation humaine.
- Construction Docker et exécution de GitHub Actions, non réalisées dans l'environnement de livraison.
- Autres navigateurs, tests charge et accessibilité exhaustive.
- Déploiement public : nécessite authentification et isolation supplémentaires.

Les captures d'écran montrent un rapport démo calculé par l'application, et non des résultats live inventés.

## Validation V2.0

- 25 tests Python 3.12 réussis, dont boucle réelle LangGraph 1.3.6 avec fournisseurs simulés, vérification des extraits, classement et déduplication, échec partiel, références dérivées et lecture des anciens rapports.
- 12/12 cas de démonstration conformes à la présence/absence attendue de preuves et aux identifiants de sources. Ce jeu réduit n'évalue pas la factualité.
- Test Playwright/Chromium réussi : parcours complet et affichage des nouveaux extraits dépliables, étiquettes de sources examinées et indicateurs de traçabilité.
- Syntaxe JavaScript vérifiée. Les changements de compatibilité Python 3.10 (timezone et TypedDict) sont inclus et la matrice CI a été étendue ; l'exécution locale de ces tests a eu lieu sous Python 3.12.
- Aucun appel réel à Ollama ni Tavily n'a été effectué pour cette validation. Le gain de temps live et la qualité des affirmations doivent être évalués sur le Mac avec le protocole V2.
