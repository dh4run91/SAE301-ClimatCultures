# Export des résultats d'une analyse (#144)

Deux exports, sans compte :

- page Évaluation, bouton « Télécharger les résultats (CSV) » : l'analyse affichée ;
- page Analyse régionale, lien « Télécharger <culture> en CSV » : toutes les communes de la région affichée, pour la culture détaillée.

## Fonctionnement

- Route `POST /evaluation/export` (commune et culture, comme `/evaluation`). Elle refait l'analyse, servie par le cache après l'affichage de la page, et reprend les mêmes erreurs : 400, 404, 422, 503 avec `Retry-After`. Une erreur donne la page d'erreur habituelle, jamais un fichier vide.
- Code : `dev/export.py` (génération), `analyse_demandee()` dans `app.py` (validation et analyse partagées avec `/evaluation`).
- Nom du fichier : `climagricole-<commune>-<culture>.csv`, en minuscules sans accent.
- Export régional : `GET /analyse-regionale/export?region=…&culture=…`, mêmes filtres et mêmes erreurs que la page (400, 503). Lecture seule en base, aucun appel Open-Meteo. Fichier `climagricole-region-<région>-<culture>.csv`, avec les deux périodes et les deux modèles pour chaque commune. Les communes sans résultat gardent leurs lignes « non calculable ».

## Contenu

Une ligne par indicateur, période (2011–2020 ou 2041–2050) et modèle climatique, soit 4 lignes par indicateur (et par commune pour l'export régional). Un fait dont l'unité ne correspond pas à l'indicateur est traité comme non calculable, comme sur la page.

| Colonne | Contenu |
|---|---|
| `commune`, `code_insee`, `region` | la commune |
| `culture`, `code_culture` | la culture |
| `periode`, `modele_climatique` | période et modèle du contrat |
| `indicateur`, `code_indicateur`, `valeur`, `unite`, `nombre_annees` | le résultat |
| `statut` | `calculé` ou `non calculable` |
| `fenetre`, `seuil_maturite` | fenêtre agricole ; seuil de maturité (GDD seulement) |
| `source` | Open-Meteo Climate API (CC BY 4.0), calculs du pôle DATA, simulations et non prévisions |

Un résultat non calculable garde sa ligne, avec `valeur` et `nombre_annees` vides et le statut `non calculable`. Il n'est jamais remplacé par 0.

## Format

UTF-8 avec BOM, séparateur `;`, virgule décimale, lignes terminées par CRLF, sans séparateur de milliers : c'est ce qu'Excel et LibreOffice attendent en français. Pour Python ou R : `sep=';'`, `decimal=','`, `encoding='utf-8-sig'`.

## Sécurité

- Les cellules de texte qui commencent par `=`, `+`, `-`, `@` sont précédées d'une apostrophe, pour qu'un tableur ne les exécute pas comme une formule. Les nombres, négatifs compris, ne sont pas touchés.
- Le nom de fichier ne contient que `a-z`, `0-9` et `-`.
- La réponse est `Cache-Control: no-store`. Aucune donnée personnelle ni secret n'y figure.

## Vérifié

- `test/test_export.py` : 18 tests (en-têtes, colonnes, non calculables, modèle absent, unité incohérente, virgule décimale, injection de formule, nom de fichier, erreurs, bouton, export régional).
- Téléchargement dans un vrai navigateur : nom proposé correct, la page reste affichée.
- Ouverture dans LibreOffice, séparateur `;` et UTF-8 : les valeurs sont des nombres (1120,5 ; −12,5), les accents sont corrects, les cellules vides le restent.

## Limites

- **Excel non testé** : aucune installation disponible pour les essais. Le format suit ce qu'Excel français attend.
- **Zéro initial du code INSEE** : un tableur lit `05023` comme un nombre et affiche `5023` (Briançon, communes de l'Ain, etc.). Les données du fichier sont justes ; à l'import, il faut choisir « Texte » pour la colonne `code_insee`.
- **Export régional** : une seule culture à la fois, celle de « Culture détaillée ». L'horizon choisi sur la page ne filtre pas le fichier : les deux périodes y sont.
- L'export refait l'analyse : si une autre analyse est en cours, il répond 503 et il faut réessayer.
