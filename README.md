# SAE301-ClimatCultures

**Application déployée : https://saeclimatcultures.alwaysdata.net/**

SAÉ 3.01 « Climat & Cultures », BUT Informatique, IUT Créteil-Vitry, équipe 9.

Application qui croise des projections climatiques avec des seuils
agronomiques, pour dire quelles cultures restent viables dans une commune
française à l'horizon 2050.

## Organisation du dépôt

| Dossier | Contenu |
|---|---|
| `data/` | données de référence : référentiel des cultures, communes, audit des sources |
| `data/test/` | jeu de séries climatiques de test, avec ses valeurs attendues |
| `sql/` | les cinq scripts de la base |
| `test/` | la suite de tests du module de calcul |
| `docs/` | documents du projet : analyse, conception, RGPD, journal IA, contrat d'interface |
| `docs/maquettes/` | maquettes des écrans |
| `dev/` | travail du pôle DEV : client API, plan de tests, jeu de test du client |
| `livrables/` | archives des jalons rendus et captures de preuve |
| `indicateurs.py` | module de calcul des indicateurs, à la racine |
| `controle_seuils.py` | contrôle de cohérence des seuils (CSV, SQL, module), à la racine |

Règle de nommage pour les documents et les données : pas d'espace, pas
d'accent, pas de trait de soulignement. Des traits d'union, et la casse déjà
en place dans chaque dossier. Les fichiers Python gardent le trait de
soulignement : un nom de module avec un trait d'union ne peut pas être
importé.

## Charger la base

Créer d'abord une base vide en utf8mb4 : aucun script ne contient
`CREATE DATABASE` ni `USE`.

L'ordre n'est pas interchangeable :

1. `sql/01-creation-base.sql`
2. `sql/02-insertion-dimensions.sql`
3. `sql/03-tables-rgpd.sql`
4. `sql/04-agregation-region.sql`
5. `sql/05-insertion-faits.sql`

Comptages attendus après chargement : 16 communes réparties sur 10 régions,
10 cultures, 2 horizons, 2 modèles, 17 fenêtres de calcul et 26 faits dans
`Fact_Indicateur`.

## Lancer les tests

```
python test/test_indicateurs.py
python -m unittest discover -s test -p test_dev.py
python -m unittest discover -s test -p "test_api*.py"
```

Sortie attendue : un bilan `N / N tests reussis`, les deux nombres égaux. La
seconde suite (application et client de `dev/`, demande Flask) doit finir par
`OK`. Elle est actuellement en échec sur `test_non_valide` (503 au lieu de
422), voir l’issue #113. Les suites se relancent après chaque fusion.

Le premier fichier a son propre lanceur : pytest n'est pas nécessaire, il n'y a rien
à installer. `pytest test/` échoue à la collecte à cause de
`test/test_cle.py`, un script qui vérifie la clé API et non un test
unitaire.

Ce lanceur n'attrape que les `AssertionError`. Un run qui ne finit pas par
un bilan est un run à ne pas commiter, quelle qu'en soit la raison.

## Lancer le module

```
python indicateurs.py
python indicateurs.py <fichier>
```

Sans argument, il traite `data/test/series-reims-2049-complete.csv`. Avec un
argument, le fichier indiqué.

`indicateurs.py` n'utilise que la bibliothèque standard : `csv`, `json`,
`math`, `os`, `sys`, `datetime`.

## Changer un seuil

Les seuils de chaque culture sont écrits à trois endroits. Les modifier tous
les trois, dans cet ordre :

1. `data/referentiel-cultures-v2.csv`, le référentiel sourcé ;
2. `sql/02-insertion-dimensions.sql`, qui remplit `Dim_Culture`, lue par
   l'application ;
3. le dictionnaire `CULTURES` de `indicateurs.py`, lu par le calcul des faits.

Avant de committer :

```
python controle_seuils.py
```

Après avoir rechargé la base :

```
python controle_seuils.py --base
```

La première commande compare les trois fichiers, sans base de données. La
seconde ajoute la table `Dim_Culture` et détecte une modification faite à la
main dans phpMyAdmin.

`--base` contrôle la base que désigne `.env`, donc la base locale depuis un
poste. Pour contrôler la base déployée, il faut lancer la commande sur
AlwaysData en SSH, ou recharger `sql/02` et comparer sur place. Le plan
gratuit interdit toute connexion MySQL distante.

La duplication est assumée : si le calcul lisait ses seuils en base, les
tests ne pourraient plus tourner sans une base MySQL, que n'a pas un
correcteur qui clone le dépôt.


## Source des données

Données issues de l'API Open-Meteo Climate,
`https://climate-api.open-meteo.com/v1/climate`, sans clé. Projections CMIP6
descendues à environ 10 km, de 1950 à 2050. Licence CC BY 4.0, attribution
obligatoire.

Deux modèles retenus : `MRI_AGCM3_2_S` et `CMCC_CM2_VHR4`.

Ce sont des projections, pas des prévisions.

## J4 — Robustesse API (#99)

Voir [la procédure de tests, mesures et préchauffage](docs/robustesse-api-j4.md).


## Authentification (issue sécurité)

Pour activer les comptes, exécuter `sql/03-tables-rgpd.sql` après la création
des tables de référence. Renseigner `FLASK_SECRET_KEY` dans `.env` avec une
clé aléatoire longue (ne jamais la committer). Les mots de passe sont stockés
sous forme d'empreinte Werkzeug, les requêtes SQL utilisent des paramètres,
et les sessions sont enregistrées dans `Session_Visiteur` avec une expiration
de 30 jours. Les codes INSEE restent des chaînes de cinq chiffres.
