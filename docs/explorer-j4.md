# J4 — Explorer (#136)

## Décision cartographique

L'issue #136 prévoyait initialement Leaflet. Le moteur retenu est **MapLibre GL JS** (version 5.24.0 épinglée), pour son rendu vectoriel WebGL, ses couches dynamiques et la possibilité d'étendre la carte sans multiplier les marqueurs HTML. Il ne garantit pas à lui seul une meilleure performance sur chaque machine. Un moteur SVG local constitue donc une alternative fonctionnelle, accessible sans WebGL ni téléchargement supplémentaire. Le mode comparatif utilise SVG pour éviter deux contextes GPU. L'utilisateur peut choisir le mode léger.

La page reprend la maquette Explorer (vert sombre, accent citron, trois panneaux) et le template commun. Les documents historiques et maquettes ne sont pas réécrits : cette note trace le changement de décision.

## Installation et déploiement

Depuis la racine du dépôt, avec l'environnement Python habituel du projet :

```sh
python scripts/installer_explorer.py
python app.py
```

Ouvrir `/explorer`. L'installateur, facultatif pour le mode SVG, télécharge les fichiers JS, CSS et la licence de MapLibre ainsi que les contours administratifs simplifiés. Il utilise uniquement la bibliothèque standard, n'accède pas à la BDD, à Open-Meteo ni au `.env`. En cas de problème réseau, le fond géographique local et SVG restent utilisables. `--sans-contours` installe uniquement MapLibre. Le navigateur n'appelle aucun CDN. Sur AlwaysData, déployer les ressources statiques installées avec leurs licences, ou lancer l'installateur depuis le dépôt déployé. Aucun changement de dépendances Flask, de schéma SQL ou de configuration WSGI nécessaire.

## Architecture et données

- `dev/explorer.py` : Blueprint, page et endpoint GET `/explorer/donnees?culture=...`.
- `dev/explorer_repository.py` : six SELECT groupés et paramétrés sur les dimensions, fenêtres et faits existants. Une connexion fermée même en cas d'erreur. Aucun INSERT, UPDATE, DELETE, migration, calcul climatique ni appel Open-Meteo. Lecture limitée à 1 000 communes ; au-delà, adapter la stratégie à des requêtes spatiales paginées.
- `templates/explorer.html` et `static/css/explorer.css` : interface isolée. `app.py` enregistre le Blueprint ; `templates/base.html` ajoute le lien et des blocs de personnalisation.
- `static/js/explorer-data.js` : calcul de la restitution (fourchettes, écarts appariés par modèle, couverture, légende) ; `explorer-map.js` : rendus WebGL/SVG ; `explorer.js` : filtres, sélection, chargement et panneaux.
- Les coordonnées sont celles des communes du référentiel ; l'altitude n'est pas nécessairement celle de la maille. Les contours administratifs servent au repérage et ne constituent pas une interpolation climatique.
- La carte charge les faits existants de la culture sélectionnée, sans déclencher d'analyse. Le référentiel livré comporte 16 communes de référence, deux modèles et les horizons 2011–2020 et 2041–2050. Les filtres sont construits depuis les dimensions. Une analyse détaillée est accessible depuis la sélection d'une commune.
- Le centre de la fourchette sert à la couleur ; les bornes et valeurs individuelles sont affichées. L'évolution est calculée modèle par modèle avant agrégation. Un résultat manquant n'est jamais remplacé par zéro. Une couverture partielle est signalée ; aucune classification de viabilité régionale n'est déduite des couleurs. Les températures/précipitations brutes ne sont pas ajoutées artificiellement : elles relèvent de la page Données climatiques (#137).

## Performances

Pas de tuiles externes, satellite, relief 3D ou rafale d'appels climatiques. Fond vectoriel local simplifié, un seul contexte WebGL, ratio de pixels plafonné, préférence GPU basse consommation, mode SVG si WebGL est indisponible ou trop coûteux. Requêtes annulables et cache navigateur en mémoire de 60 secondes par culture. Aucune persistance de données utilisateur. Le rendu peut être basculé manuellement en mode léger ; les performances sur une machine ancienne doivent être mesurées en conditions réelles.

## Tests et recette

```sh
python -m unittest discover -s test -p "test_explorer*.py" -v
node test/test_explorer_frontend.js
```

Les tests de dépôt rejouent les dimensions et faits SQL livrés en SQLite temporaire ; les tests Flask utilisent des mocks. Vérifier également sur MySQL réel : chargement, recherche de Briançon (05023), filtres, données absentes, comparaison, mode léger, zoom, navigation vers l'analyse, mobile, retour sur les autres pages. Vérifier l'installation MapLibre et le rendu GPU sur une machine modeste. Aucun test ne doit modifier la base de production.

## Sources et licences

- MapLibre GL JS : https://maplibre.org/maplibre-gl-js/docs/ ; https://github.com/maplibre/maplibre-gl-js (licence fournie par l'installateur).
- Fond Natural Earth (domaine public), contours optionnels IGN/INSEE (Licence Ouverte) : voir `static/geo/README.md`.
- Indicateurs et projections : données du projet, issues du calcul DATA à partir d'Open-Meteo Climate. Voir les documents méthodologiques existants.
