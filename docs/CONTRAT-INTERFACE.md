# Contrat d'interface DEV ↔ DATA

SAÉ 3.01 « Climat & Cultures », équipe 9.


## 1. Grain retenu : commune ET région

On stocke les données à l'échelle de la **commune** — c'est ce
que demande l'énoncé et c'est la granularité naturelle de l'API
Open-Meteo. Mais on permet aussi une vue par **région** pour
comparer les territoires entre eux.

Concrètement : la base ne change pas, on ajoute simplement une
colonne `id_region` dans `Dim_Commune`. L'agrégation par région
se fait ensuite par une requête SQL sur les communes de référence
appartenant à cette région — pas besoin de stocker quoi que ce
soit de plus.

**Ce que ça change pour chaque pôle :**
- **DATA** : ajouter `id_region` (code région INSEE sur 2 chiffres)
  dans `Dim_Commune` et écrire la requête d'agrégation.
- **DEV** : prévoir dans l'IHM un double point d'entrée —
  recherche par commune ou sélection par région.

La clé principale reste le **code INSEE commune sur 5 caractères**
dans toute la base et tous les échanges.

---

## 2. Format d'échange des séries

DEV fournit à DATA les séries climatiques brutes issues de l'API,
au format suivant — un fichier CSV par commune et par horizon,
les deux modèles dedans.

```
id_commune;date;id_horizon;id_modele;t_min;t_max;t_moy;precip
51454;2049-03-01;PROJ_2041_2050;MRI_AGCM3_2_S;-3.1;2.0;-0.6;6.20
```

| Champ | Type | Règle |
|---|---|---|
| `id_commune` | texte, 5 caractères | code INSEE, **zéro initial conservé** — `05023` et jamais `5023` |
| `date` | ISO 8601 | format `AAAA-MM-JJ`, jamais le format français |
| `id_horizon` | texte | `REF_2011_2020` ou `PROJ_2041_2050`, clés de `Dim_Temps` |
| `id_modele` | texte | `MRI_AGCM3_2_S` ou `CMCC_CM2_VHR4`, clés de `Dim_Modele` |
| `t_min`, `t_max`, `t_moy` | décimal | degrés Celsius, séparateur **point** |
| `precip` | décimal | millimètres par jour |

Quelques règles importantes à ne pas oublier :
- Séparateur **point-virgule**, encodage **UTF-8**.
- Une valeur manquante = **case vide**, jamais un zéro.
  Zéro degré est une température réelle, pas une absence de mesure.
- Le champ `elevation` renvoyé par l'API est transmis à DATA
  séparément — il sert à vérifier l'altitude dans `Dim_Commune`.
- **L'ET0 n'est pas dans les séries.** C'est DATA qui l'estime
  via la méthode Hargreaves à partir de `t_min` et `t_max`.
  DEV n'a pas à la calculer.

Un exemple complet est disponible dans
`data/test/series-reims-2049-complete.csv`.

---

## 3. Qui fait quoi

**DEV s'occupe des séries** : appel à l'API Open-Meteo Climate
(https://climate-api.open-meteo.com/v1/climate, sans clé),
mise en forme au format ci-dessus, gestion du quota et du cache.

**DATA s'occupe des faits** : calcul des indicateurs à partir
des séries, alimentation de `Fact_Indicateur`, référentiel
des seuils agronomiques et des fenêtres de calcul.

Pour être clair sur ce que chaque pôle ne fait pas :
- DATA ne stocke pas les séries brutes — seuls les indicateurs
  calculés vont en base.
- DEV ne touche pas aux seuils agronomiques ni aux fenêtres
  de calcul — ça vient entièrement du référentiel DATA.

Tant que le client API de DEV n'est pas prêt, DATA travaille
sur le jeu de test dans `data/test/` — c'est tout l'intérêt
d'avoir fixé ce format dès maintenant.

---

## 4. Conventions à respecter des deux côtés

Quelques pièges qui arrivent souvent en intégration et qu'on
évite en les écrivant ici :

**Noms de tables** : toujours avec les majuscules —
`Dim_Commune`, `Fact_Indicateur`, `Fenetre_Calcul`. MySQL sous
Windows ne fait pas la différence entre majuscules et minuscules,
mais AlwaysData (Linux) si. Une requête qui marche en local peut
planter en production pour cette seule raison.

**Code INSEE** : toujours stocké en texte, jamais en entier.
Convertir en nombre fait disparaître le zéro initial des
départements 01 à 09.

**Coordonnées** : l'API Géo renvoie les coordonnées dans l'ordre
`[longitude, latitude]`, c'est l'inverse d'Open-Meteo.
Toujours vérifier le sens avant un appel.

**Dates** : format ISO (`AAAA-MM-JJ`) partout — dans les fichiers,
dans la base, dans les URL d'API.

---

## 5. Intégration au jalon 3 (S48)

La fiche de parcours prévoit qu'en S48 DEV intègre le module
de calcul de DATA et que l'application affiche un vrai indicateur.
On pose la question maintenant pour que personne ne la découvre
en S48.

DATA expose deux fonctions dans `indicateurs.py` :

```python
indicateurs_culture(serie, id_culture, latitude_deg, avertir=True)
verdict(serie, id_culture, latitude_deg)
```

**`indicateurs_culture`** renvoie une **liste de quadruplets
`(indicateur, valeur, unite, nb_annees)`**, un par indicateur, dans
l'ordre d'affichage :

| Élément | Contenu |
|---|---|
| `indicateur` | nom de l'indicateur : `gdd`, `gel`, `gel_dormance`, `echaudage`, `stress_thermique`, `bilan_hydrique`, `precipitations`, `et0_hargreaves`. Seuls ceux qui ont une fenêtre pour la culture sont renvoyés. |
| `valeur` | moyenne de l'indicateur calculé année par année, arrondie à 0,1. Pour une fenêtre qui traverse le 31 décembre, « année » veut dire campagne complète (par exemple novembre 2049 à février 2050) ; une campagne tronquée au début ou à la fin de la série est écartée. `None` si aucune année n'est calculable. |
| `unite` | `degres-jours`, `jours` ou `mm` |
| `nb_annees` | nombre d'années moyennées. `0` quand `valeur` vaut `None`. |

**Attention, le module et la base diffèrent.** Ce tableau décrit le retour
du **module**. Dans la **base**, `faits.py` écrit `valeur` à `NULL` **et
`nb_annees` à `NULL`** (pas 0) pour tout fait non calculable, c'est-à-dire
dès que le module renvoie `valeur` à `None`. Une requête sur
`Fact_Indicateur` renvoie donc `NULL` dans `nb_annees`, là où le module
renverrait `0`.

`avertir=True` émet les avertissements sur les fenêtres (fenêtre à cheval
sur deux années, mois absents de la série). Passer `False` pour ne pas les
répéter.

**`verdict`** renvoie un couple `(gdd, "viable")` ou
`(gdd, "insuffisant")`, en comparant les degrés-jours aux degrés-jours
nécessaires à maturité. Il renvoie `(None, None)` si la culture n'a pas de
fenêtre de degrés-jours ou si les degrés-jours ne sont pas calculables.

**Affichage d'une valeur absente.** Une `valeur` à `NULL` en base (ou
`None` renvoyé par le module) s'affiche **« non calculable »**. Jamais 0,
jamais une case vide. Zéro est un résultat réel ; `NULL` veut dire que
l'indicateur n'a pas pu être calculé. Exemple dans la base actuelle : le
`gel_dormance` de la vigne. Sa fenêtre (novembre à février) se moyenne par
campagne complète, et la série de test, 2049 seule, n'en contient aucune.
Sur une série de plusieurs années, il se calcule.

**Données manquantes : deux contrôles se superposent.** Une série peut
avoir des jours sans valeur. Deux règles décident alors si l'indicateur est
calculable.

| Ordre | Règle | Où | L'indicateur vaut `None` si |
|---|---|---|---|
| 1 | `COUVERTURE_MIN = 0.8` | `indicateurs.py`, pôle DATA | moins de 80 % des jours de la fenêtre sont renseignés |
| 2 | `proteger_manquants` | `dev/analyse.py`, pôle DEV | un seul jour de la fenêtre a un champ requis vide |

Le contrôle DEV s'applique après celui de DATA. Il est plus strict, donc
c'est lui qui fait foi dans l'application. Dans l'application,
`COUVERTURE_MIN` n'a plus d'effet.

Le seuil de 80 % est un choix d'équipe, plus strict que l'OMM en volume.
WMO-No. 1203 (2017), section 4.4.1, écarte une valeur mensuelle à partir de
11 jours manquants, soit environ 68 % de couverture sur un mois de 31 jours.
Le commentaire au-dessus de `COUVERTURE_MIN` dans `indicateurs.py` donne les
limites de cette règle.

Les deux contrôles suivent le même principe : une valeur manquante ne vaut
jamais 0. Elle vaut `None` dans le module et `NULL` en base, et s'affiche
« non calculable ». Garder un seul contrôle, ou les deux, est une décision
d'équipe prévue au jalon 4.

**Valeurs présentes mais fausses : contrôle de qualité.** Une case pleine
peut être fausse : `t_min` plus grande que `t_max`, un `-999` de remplissage,
une série figée par un défaut de l'API. `qualite.py` contrôle chaque série
avant le calcul, dans `calculer_faits`. Il ne lit que `t_min`, `t_max` et
`precip` ; `t_moy` n'est pas contrôlée, parce que le module ne la lit pas.

| Règle | Seuil | Décision |
|---|---|---|
| `t_min` > `t_max` | | **écarte** les deux valeurs du jour (on ne sait pas laquelle est fausse) |
| Température impossible | hors de [−90 ; 60] °C | **écarte** la valeur |
| Pluie impossible | négative, ou au-dessus de 2 000 mm en un jour | **écarte** la valeur |
| Série constante | 5 jours de suite à `t_min` et `t_max` identiques | **écarte** les `t_min` et `t_max` de ces jours |
| Saut anormal | plus de 25 °C d'un jour au suivant, sur `t_min` ou `t_max` | **signale**, garde la valeur |

**Pourquoi écarter les uns et signaler l'autre.** Une valeur impossible est
fausse à coup sûr : la garder fausserait le calcul sans qu'on le voie. Un saut
de 25 °C est rare mais possible, et c'est précisément l'extrême qui compte
dans un indicateur de gel ou de stress : l'écarter le ferait disparaître.
Il est signalé sur la sortie d'erreur et listé par `python qualite.py
fichier.csv`.

**Une valeur écartée vaut `None`, jamais 0.** Le jour compte alors comme
manquant : le contrôle de couverture (80 %) s'applique ensuite. L'ordre est :
contrôle de qualité, puis couverture. Les seuils sont calibrés sur les séries
versionnées, qui ne déclenchent aucune anomalie (`data/test/README.md`). Ce
sont des choix d'équipe. Les familles de contrôles (valeur plausible, saut,
persistance, cohérence interne) sont celles des contrôles qualité
météorologiques usuels, par exemple Durre et al. (2010) pour GHCN-Daily et
Zahumenský (2004) pour l'OMM ; leurs seuils ne se transposent pas tels quels
à des données de modèle climatique.

**Limite connue.** `proteger_manquants` (`dev/analyse.py`) lit le CSV brut :
il ne voit pas les jours écartés par `qualite.py`. Dans l'application, un
jour écarté n'entre que dans le contrôle de couverture à 80 %, et pas dans la
règle « un seul jour manquant donne `None` ». Décision à prendre au jalon 4.

La question de savoir qui construit `serie` reste ouverte (issue #88).

---

## Validation

Ce contrat engage les deux pôles. Toute modification se fait
par une nouvelle version datée, annoncée aux six membres
de l'équipe.

| Version | Date | Modification |
|---|---|---|
| 1 | 02/11/2026 | version initiale (date citée dans `sql/02-insertion-dimensions.sql`) |
| 2 | 30/11/2026 | section 5 : signatures réelles des fonctions, format du retour, affichage d'une valeur `NULL` |
| 3 | 01/12/2026 | section 5 : les deux contrôles des données manquantes, leur ordre, celui qui fait foi |
| 4 | 03/12/2026 | section 5 (issue #102) : fenêtres à cheval sur le 31 décembre moyennées par campagne complète ; `nb_annees` à `NULL` en base pour tout fait non calculable |
| 5 | 07/12/2026 | section 5 : contrôle des valeurs présentes mais fausses (`qualite.py`), règles, seuils, décision écarter ou signaler, limite côté `proteger_manquants` |

| Équipier | Pôle | Date | Accord |
|---|---|---|---|
| Sabiledine BOUAFIA | | | |
| Remy CHAMBI LEBLANC | | | |
| Adrien CREPIEUX | | | |
| Sebastien MARDAUS | | | |
| Rakul PARIMELALAGAN | | | |
| Dharun SINOUVASSANE | | | |
