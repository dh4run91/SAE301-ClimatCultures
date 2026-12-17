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
| `controle_seuils.py` | contrôle de cohérence des seuils (CSV et SQL sur dix cultures, module pour le MVP), à la racine |
| `exporter_communes.py` | export des séries climatiques des 16 communes sur les 2 horizons : 32 fichiers dans `data/export/`, à la racine |
| `qualite.py` | contrôle des valeurs présentes mais impossibles, par exemple une température minimale supérieure à la maximale, à la racine |
| `decalage.py` | décalage des zones de culture entre 2011-2020 et 2041-2050 : produit `livrables/decalage-zones-2050.csv`, et `sql/05` avec `--sql`, à la racine |
| `restitution.py` | restitution du sprint 1 lue en base, écrite dans `docs/restitution-sprint1.md`, à la racine |
| `comparer_faits.py` | comparaison de `sql/05` avec sa version commitée, dates neutralisées, à la racine |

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
10 cultures, 2 horizons, 2 modèles, 17 fenêtres de calcul et 1600 faits dans
`Fact_Indicateur`.

## Lancer les tests

```
python test/test_indicateurs.py
python -m unittest discover -s test -p test_dev.py
python -m unittest discover -s test -p "test_api*.py"
```

Sortie attendue : un bilan `N / N tests reussis`, les deux nombres égaux. La
seconde suite (application et client de `dev/`, demande Flask) et la suite
API doivent finir par `OK`. Le test `test_non_valide` simule une culture non
prise en charge, indépendamment des cultures disponibles (#113). Les suites
se relancent après chaque fusion.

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

### Produire le livrable du décalage des zones

```
python exporter_communes.py
python decalage.py
python decalage.py --sql
```

`exporter_communes.py` appelle l'API et écrit les 32 séries (16 communes, 2
horizons) dans `data/export/`, dossier non versionné. Un fichier déjà
présent est conservé : la commande se relance sans refaire les appels.

`decalage.py` lit ces 32 fichiers, écarte au passage les valeurs impossibles
avec `qualite.py`, et écrit `livrables/decalage-zones-2050.csv`. Avec
`--sql`, il régénère aussi `sql/05-insertion-faits.sql` ; il refuse si une
commune n'a pas ses deux exports, pour ne pas écrire un fichier incomplet.

`qualite.py` n'a pas de commande : il est appelé par `decalage.py`.

### Vérifier que les faits n'ont pas bougé

```
python comparer_faits.py
python comparer_faits.py origin/main
```

Régénérer `sql/05` un autre jour change toutes ses dates, donc un `git diff`
signale tout le fichier. `comparer_faits.py` remplace les dates par un
marqueur avant de comparer à la version commitée (`HEAD` par défaut, ou la
référence indiquée), et dit si les faits eux-mêmes ont changé.

### Régénérer la restitution

```
python restitution.py
```

À lancer après chargement de la base (`sql/01` à `sql/05`). Il lit la vue
`V_Fourchette_Region` et le détail par modèle, et réécrit
`docs/restitution-sprint1.md`, consultable sans base de données.

## Changer un seuil

Les seuils de chaque culture sont écrits à trois endroits. Les modifier tous
les trois, dans cet ordre :

1. `data/referentiel-cultures-v2.csv`, le référentiel sourcé ;
2. `sql/02-insertion-dimensions.sql`, qui remplit `Dim_Culture`, lue par
   l'application ;
3. le dictionnaire `CULTURES` de `indicateurs.py`, lu par le calcul des faits.
   Il ne porte que les quatre cultures du MVP : pour les six autres, seuls le
   CSV et le SQL sont à modifier.

Avant de committer :

```
python controle_seuils.py
```

Après avoir rechargé la base :

```
python controle_seuils.py --base
```

La première commande compare, sans base de données, les huit colonnes de
seuils des dix cultures entre le CSV et le SQL, et ajoute le module pour les
quatre cultures du MVP. Une culture présente dans une source et absente d'une
autre est un écart. La seconde ajoute la table `Dim_Culture` pour les dix
cultures et détecte une modification faite à la main dans phpMyAdmin.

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
