# Jeu de séries de test

SAÉ 3.01 « Climat & Cultures », équipe 9, pôle DATA. Jalon 2.

## Ce que contient ce dossier

| Fichier | Contenu |
|---|---|
| `series-reims-2049-complete.csv` | Reims, année 2049, les deux modèles. 730 lignes |
| `series-reims-mars-2049.csv` | Extrait de mars 2049, 62 lignes, vérifiable à la main |
| `series-reims-2049-mars-valeurs-manquantes.csv` | Mars 2049, les deux modèles, cinq cases vidées chez MRI. 62 lignes |
| `series-reims-2049-ete-sans-gel.csv` | Juin à août 2049, les deux modèles, sans aucune case vide. 184 lignes |
| `series-reims-2049-mars-corrompue.csv` | Mars 2049, les deux modèles, sept altérations chez MRI : des valeurs présentes mais fausses. 62 lignes |
| `series-reims-2011-2020-reference.csv` | Reims, 2011 à 2020, horizon `REF_2011_2020`, les deux modèles. 7 306 lignes |
| `series-reims-2041-2050-projection.csv` | Reims, 2041 à 2050, horizon `PROJ_2041_2050`, les deux modèles. 7 304 lignes |
| `README.md` | Les valeurs attendues et comment les contrôler |

Les données sont réelles : elles proviennent de l'API Open-Meteo Climate,
interrogée le 30 septembre 2026 sur le centroïde de Reims (49.2535 / 4.0551).
La maille renvoyée est centrée sur 49.30 / 4.00, à 93 mètres d'altitude.

## Format

C'est le format du contrat d'interface DEV vers DATA.

```
id_commune;date;id_horizon;id_modele;t_min;t_max;t_moy;precip
51454;2049-03-01;PROJ_2041_2050;MRI_AGCM3_2_S;-3.1;2.0;-0.6;6.20
```

| Champ | Type | Règle |
|---|---|---|
| `id_commune` | texte, 5 caractères | code INSEE, zéro initial conservé |
| `date` | ISO 8601 | `AAAA-MM-JJ`, jamais le format français |
| `id_horizon` | texte | clé de `Dim_Temps` |
| `id_modele` | texte | clé de `Dim_Modele` |
| `t_min`, `t_max`, `t_moy` | décimal | degrés Celsius, séparateur point |
| `precip` | décimal | millimètres par jour |

Séparateur point-virgule, encodage UTF-8, une valeur manquante se note par
une case vide et jamais par un zéro.

## Pourquoi mars 2049

L'extrait court n'est pas choisi au hasard. Mars 2049 contient quatre jours
sous zéro degré chez MRI, dont **un seul** sous moins deux degrés. C'est donc
le mois qui démontre que le seuil change la réponse.

Jours sous zéro chez MRI_AGCM3_2_S :

| Date | t_min |
|---|---|
| 2049-03-01 | −3,1 °C |
| 2049-03-20 | −0,4 °C |
| 2049-03-21 | −0,7 °C |
| 2049-03-22 | −0,5 °C |

CMCC_CM2_VHR4 n'en compte aucun sur le même mois.

## Valeurs attendues, sur l'extrait de mars 2049

Ces valeurs testent les **formules**, pas les fenêtres de chaque culture.
Elles sont toutes calculées sur une même fenêtre, mars à mai : tout
l'extrait est donc retenu, et seul le seuil (ou la base) change d'une ligne
à l'autre.

Les cultures citées dans les tableaux indiquent d'où vient chaque seuil.
Elles ne veulent pas dire que le module applique ces calculs à ces dates : en
production, chaque culture a sa propre fenêtre (table `Fenetre_Calcul`). Le
gel du maïs, par exemple, y est compté en septembre et octobre.

### Jours de gel, selon le seuil

| Seuil | Culture concernée | MRI | CMCC |
|---|---|---|---|
| −4 °C | blé tendre, gel d'épi | **0** | **0** |
| −2 °C | vigne, débourrement | **1** | **0** |
| 0 °C | maïs, dégâts aux feuilles | **4** | **0** |

C'est le test le plus parlant du jeu. La même série, le même mois, trois
réponses différentes selon le seuil. Un programme qui renverrait le même
nombre pour les trois serait faux.

### Degrés-jours, selon la base et le plafond

| Base | Plafond | Culture | MRI | CMCC |
|---|---|---|---|---|
| 0 | aucun | blé tendre | **218,6** | **291,5** |
| 6 | 30 | maïs | **53,5** | **105,8** |
| 10 | aucun | vigne | **7,7** | **24,3** |

### Cumul de précipitations

| | MRI | CMCC |
|---|---|---|
| mars 2049 | **72,6 mm** | **80,3 mm** |

## Cas limites

Quatre cas limites sont couverts : la canicule, aucun jour sous le seuil
de gel, la valeur manquante et la fenêtre que la série ne couvre pas.

### La canicule

Couverte par les 16 et 28 jours au-dessus de 30 °C sur l'année complète
(voir plus bas, chiffres cités dans le SQL).

### Aucun jour sous le seuil de gel

Aucune donnée inventée : CMCC_CM2_VHR4 ne compte **aucun** jour à −4 °C ou
moins sur toute l'année 2049. Ce n'est pas une année sans gel : son minimum
est −2,5 °C, donc à −2 °C il compte un jour. Le résultat dépend du seuil
autant que du modèle.

| Seuil | MRI | CMCC |
|---|---|---|
| −4 °C, année entière | 4 | **0** |
| −2 °C, année entière | 8 | 1 |
| 0 °C, année entière | 28 | 11 |

Le gel compte en strict : un jour est compté si `t_min` est **strictement
inférieur** au seuil. Chez MRI, deux jours valent exactement un seuil : le
12 février (−2,0 °C) et le 23 février (−4,0 °C). Ils comptaient avant le
changement d'opérateur (issue #75), d'où 9 et 5 jours en comptage « inférieur
ou égal » ; ils ne comptent plus, d'où 8 et 4. À 0 °C aucun jour ne tombe
pile, et chez CMCC aucun non plus : ces valeurs ne changent pas.

Le module doit renvoyer l'entier `0`, pas `None`. Zéro jour sous le seuil
est une mesure réelle. `None` voudrait dire « non calculable », et finirait en
`NULL` dans `Fact_Indicateur`.

### La valeur manquante

`series-reims-2049-mars-valeurs-manquantes.csv` reprend les 62 lignes de mars
2049, les deux modèles. Les valeurs présentes sont celles de l'export ; cinq
cases ont été vidées, toutes chez MRI :

| Date | Champ vidé | Valeur d'origine | Cas couvert |
|---|---|---|---|
| 2049-03-01 | `t_max` | 2,0 | `t_max` vide, `t_min` valide et sous zéro (−3,1) |
| 2049-03-03 | `t_min` | 0,4 | `t_min` vide, qui ne doit pas devenir 0 |
| 2049-03-04 | `t_min` | 0,4 | idem |
| 2049-03-05 | `t_max` | 10,3 | `t_max` vide, `t_min` valide au-dessus de zéro |
| 2049-03-07 | `precip` | 19,16 | pluie vide sur un jour aux deux températures |

CMCC_CM2_VHR4 n'a aucune case vide dans ce fichier : c'est le témoin.

Une ligne n'est écartée que si `t_min` et `t_max` manquent toutes les deux.
Ce n'est le cas d'aucune ligne ici. Chaque indicateur ne lit que ce dont il a
besoin : le gel lit `t_min`, l'échaudage lit `t_max`, les degrés-jours et
l'ET0 ont besoin des deux et sautent le jour s'il en manque une.

| Contrôle (MRI, mars) | Attendu | Pourquoi | Nature |
|---|---|---|---|
| `precip` du 7 mars | **None** | une case vide ne devient jamais 0 | contrat, définitif |
| `t_min` des 3 et 4 mars | **None** | idem | contrat, définitif |
| jours lus | **31** | aucune ligne n'a ses deux températures vides | sans contrôle de couverture |
| gel à −2 °C | **1** | le 1er mars garde sa `t_min` de −3,1 | sans contrôle de couverture |
| gel à 0 °C | **4** | les 3 et 4 mars ne comptent pas, faute de `t_min` | sans contrôle de couverture |
| cumul de pluie | **53,4 mm** | 72,6 − 19,16 | sans contrôle de couverture |
| degrés-jours base 0 | **203,4** | 218,6 moins les 1er, 3, 4 et 5 mars, sautés | sans contrôle de couverture |
| gel à 0 °C chez CMCC | **0** | témoin sans lacune | contrat, définitif |

Avant la correction du module, une seule température vide faisait jeter la
ligne entière. On lisait alors 27 jours, 0 jour de gel à −2 °C, 3 à 0 °C et
37,5 mm de pluie : les quatre lignes incomplètes emportaient 15,89 mm avec
elles, et le seul jour sous −2 °C disparaissait sans signal.

Les lignes « contrat » sont vérifiées par `test_valeur_manquante_jamais_lue_comme_zero`,
`test_precipitation_vide_ignoree_dans_le_cumul`, `test_tmax_vide_tmin_valide_compte_pour_le_gel`,
`test_tmin_vide_jamais_lue_comme_zero` et `test_modele_sans_lacune_intact`.
Les lignes « sans contrôle de couverture » sont vérifiées par
`test_sans_controle_les_lacunes_restent_ignorees` : c'est ce que donne le module
quand on n'appelle pas la couverture (`couverture_min` absent).

### Le contrôle de couverture

Chaque indicateur accepte un paramètre `couverture_min`, entre 0 et 1. Si la
part de jours renseignés dans la fenêtre passe **sous** ce seuil, il renvoie
`None` (non calculable, jamais 0). Dans `indicateurs_culture`, le seuil vient
de `COUVERTURE_MIN`, défini une seule fois dans `indicateurs.py`.

Parts renseignées du fichier à lacunes (MRI, mars, 31 jours) :

| Donnée | Jours renseignés | Part | Indicateurs concernés |
|---|---|---|---|
| `t_min` | 29 sur 31 | 93,5 % | gel |
| `t_max` | 29 sur 31 | 93,5 % | échaudage, stress thermique |
| `precip` | 30 sur 31 | 96,8 % | cumul de pluie, pluie du bilan |
| `t_min` et `t_max` | 27 sur 31 | 87,1 % | degrés-jours, ET0 du bilan |

CMCC n'a aucune case vide : toutes les parts valent 100 %.

| Contrôle (MRI, mars) | `couverture_min` | Attendu |
|---|---|---|
| cumul de pluie | 0,95 | **53,4 mm** |
| cumul de pluie | 0,97 | **None** |
| gel à −2 °C | 0,90 | **1** |
| gel à −2 °C | 0,95 | **None** |
| degrés-jours base 0 | 0,80 | **203,4** |
| degrés-jours base 0 | 0,90 | **None** |
| bilan hydrique | 0,80 | calculé, pluie **53,4 mm** |
| bilan hydrique | 0,90 | **(None, None, None)** |

Un jour sans aucune température n'est plus jeté par le lecteur : il reste
dans la série avec `None`, pour qu'on puisse compter ce qui manque.

Limite : un jour absent du fichier (ligne manquante) n'est pas compté comme
manquant. Seules les cases vides le sont.

Le seuil `COUVERTURE_MIN` est provisoire, à confirmer ou à assumer comme choix
d'équipe (voir l'issue).

### Les valeurs présentes mais fausses

Le contrôle de couverture repère les cases vides. `qualite.py` repère les
cases pleines qui ne peuvent pas être vraies. Il écarte ce qui est impossible
(la valeur devient `None`, jamais 0) et signale seulement ce qui est
suspect.

`series-reims-2049-mars-corrompue.csv` reprend les 62 lignes de mars 2049.
CMCC est intact. Chez MRI, neuf jours ont été modifiés, d'où sept anomalies
(le 17 mars valait déjà 5,0 / 10,2, il n'a pas été touché) :

| Jour | Champ modifié | Valeur d'origine | Valeur écrite | Anomalie détectée | Décision |
|---|---|---|---|---|---|
| 2049-03-04 | `t_min` | 0,4 | 11,4 | `t_min` > `t_max` (8,4) | écarte `t_min` et `t_max` |
| 2049-03-09 | `t_max` | 15,1 | 99,9 | hors de [−90 ; 60] | écarte `t_max` |
| 2049-03-12 | `t_min` | 6,1 | −999,0 | hors de [−90 ; 60] | écarte `t_min` |
| 2049-03-15 | `precip` | 0,00 | −5,00 | pluie négative | écarte `precip` |
| 2049-03-17 au 21 | `t_min`, `t_max` | variables | 5,0 / 10,2 | 5 jours identiques de suite | écarte les 5 jours |
| 2049-03-28 | `t_max` | 14,9 | 45,0 | saut de 11,0 à 45,0, puis de 45,0 à 15,8 | signale deux sauts, garde la valeur |

Les seuils sont calibrés sur les trois séries complètes (2011-2020,
2041-2050 et 2049), qui ne déclenchent aucune anomalie :

| Mesure sur les séries propres | Maximum observé | Seuil retenu |
|---|---|---|
| Écart d'un jour au suivant, `t_min` ou `t_max` | 17,2 °C (`t_max`, MRI, du 16 au 17 août 2041, de 40,0 à 22,8) | signalé au-delà de **25 °C** |
| Jours de suite à `t_min` et `t_max` identiques | 2 | écartés à partir de **5** |
| Températures | −11,2 °C à 43,0 °C | écartées hors de **[−90 ; 60]** |
| Pluie d'un jour | 83,7 mm | écartée hors de **[0 ; 2 000]** |

Ce sont des choix d'équipe, avec de la marge sur les données propres : une
série réelle plus extrême que les nôtres pourrait demander de les revoir.

Ce qui se vérifie à la main sur ce fichier :

```bash
python qualite.py data/test/series-reims-2049-mars-corrompue.csv
```

Le script liste sept anomalies pour MRI, zéro pour CMCC, et rend le code 1.
Sur un fichier propre, il rend 0.

Effet sur les indicateurs, mars 2049, MRI, jours avec `t_min` < 0 °C :
**3** sans contrôle (1er mars, le −999 du 12 mars, 22 mars) et **2** avec
(le −999 est écarté). La couverture de `t_min` passe de 100 % à **77,4 %**
(24 jours sur 31), donc sous les 80 % : avec `couverture_min = 0.8`, le gel
vaut `None`. Les jours écartés comptent comme des jours manquants.

### La fenêtre que la série ne couvre pas

`series-reims-2049-ete-sans-gel.csv` contient juin, juillet et août 2049,
les deux modèles, sans case vide. Calculé sur la fenêtre mars à mai, le gel
vaut **0** et le module émet un avertissement de fenêtre non couverte. Le
zéro seul ne suffit pas : c'est l'avertissement qui dit qu'il ne mesure
rien. Vérifié par `test_fenetre_vide_zero_et_avertissement`.

Ces valeurs ont été recalculées par un comptage `awk` indépendant du
module, et concordent.

### Un jour posé exactement sur le seuil

Les séries réelles ne contiennent presque aucun jour à la valeur exacte d'un
seuil, donc elles ne montrent pas le sens de la comparaison. Ce cas est testé
sur des séries minimales aux valeurs choisies à la main, pas sur ce jeu :

| Test | Valeurs | Strict | Large |
|---|---|---|---|
| `test_gel_jour_pose_sur_le_seuil` | t_min −4,1 / −4,0 / −3,9 / 0,0, seuil −4,0 | 1 jour (`<`) | 2 jours (`<=`) |
| `test_stress_jour_pose_sur_le_seuil` | t_max 34,9 / 35,0 / 35,1, seuil 35,0 | 1 jour (`>`) | 2 jours (`>=`) |

`test_operateurs_des_cultures_dans_indicateurs_culture` vérifie que chaque
culture applique l'opérateur de son référentiel au bord de son seuil, et
`test_operateur_inconnu_leve_une_erreur` qu'un sens inconnu ou vide n'est
jamais remplacé en silence. Un opérateur « indetermine » (la source ne dit
pas le sens) est compté en strict, par convention du cours et non d'après une
source.

## Référence 2011-2020 contre projection 2041-2050

Deux séries de dix ans permettent de comparer les deux horizons de
`Dim_Temps` sur des données versionnées. Elles ont été exportées le
3 décembre 2026 avec `dev/client_openmeteo.py`, au même point (49.2535 /
4.0551), donc dans la même maille, dont l'API renvoie l'altitude : 104 m.

| Série | Lignes de données | Jours par modèle | Cases vides |
|---|---|---|---|
| référence 2011-2020 | 7 306 | 3 653 (trois 29 février : 2012, 2016, 2020) | 0 |
| projection 2041-2050 | 7 304 | 3 652 (deux 29 février : 2044, 2048) | 0 |

**Pourquoi ne pas réutiliser les séries de 2049.** Elles ont été exportées le
30 septembre. Le 3 décembre, le même appel (même point, même année) renvoie
des valeurs légèrement différentes : le 1er janvier 2049, MRI donne 2,7 / 6,3 / 4,2
contre 2,9 / 6,4 / 4,3 dans le fichier versionné, et une altitude de 104 m
contre 93 m annoncés en septembre. Comparer la référence d'aujourd'hui à
une projection de septembre mélangerait deux états de l'API. Les séries
de 2049 restent inchangées : toutes les valeurs de ce README en dépendent.

**Calcul des valeurs attendues.** Elles ont été recalculées à part, avec un
script qui n'importe pas `indicateurs.py`, puis comparées au module : elles
concordent, au dixième près (voir l'arrondi plus bas). Les seuils et les
fenêtres sont ceux de `FENETRES` et `CULTURES`.

### Moyennes sur dix ans, maïs et vigne

| Indicateur | Fenêtre | Référence MRI | Référence CMCC | Projection MRI | Projection CMCC |
|---|---|---|---|---|---|
| Maïs, degrés-jours (base 6, plafond 30) | avril à octobre | **1 954,5** | **2 031,6** | **2 226,0** | **2 365,5** |
| Maïs, jours de gel (< 0 °C) | septembre-octobre | **0,0** | **0,1** | **0,2** | **0,0** |
| Maïs, jours de stress (t_max ≥ 35 °C) | juillet-août | **2,2** | **1,1** | **2,9** | **4,3** |
| Maïs, précipitations | avril à octobre | **421,8 mm** | **406,2 mm** | **420,7 mm** | **403,7 mm** |
| Vigne, degrés-jours (base 10) | avril à septembre | **1 120,5** | **1 211,8** | **1 332,1** | **1 481,2** |
| Vigne, jours de gel (< −2 °C) | mars à mai | **1,1** | **2,9** | **0,7** | **0,4** |
| Vigne, jours de stress (t_max ≥ 35 °C) | juillet-août | **2,2** | **1,1** | **2,9** | **4,3** |
| Vigne, gel de dormance (< −8 °C) | novembre à février | **1,4** (9 campagnes) | **0,3** (9) | **0,6** (9) | **0,0** (9) |

Chaque valeur est la moyenne de dix années, sauf le gel de dormance (neuf
campagnes complètes : la dernière, qui commence en novembre 2020 ou 2050, n'a
ni janvier ni février). Lire l'écart : la projection compte environ 270 à 335
degrés-jours de plus pour le maïs et 210 à 270 de plus pour la vigne, et moins
de jours de gel de printemps pour la vigne. Les jours de stress sont plus
nombreux en projection. Le résultat est cohérent avec le réchauffement.

Les deux modèles ne vont pas dans le même sens partout : le gel de printemps de la
vigne vaut 1,1 chez MRI et 2,9 chez CMCC en référence, mais le stress du maïs
va de 2,2 (MRI) à 1,1 (CMCC). C'est pour cela que l'application affiche une
fourchette entre modèles et non une valeur unique.

### Gel de printemps de la vigne, année par année (référence)

Nombre de jours sous −2 °C de mars à mai, 2011 à 2020 :

| Modèle | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 |
|---|---|---|---|---|---|---|---|---|---|---|
| MRI | 3 | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 1 |
| CMCC | 0 | 4 | 1 | 2 | 1 | 10 | 9 | 0 | 2 | 0 |

Vérification à la main pour 2014 chez MRI (6 jours, du 9 au 14 mars, entre
−5,5 et −3,9 °C) :

```bash
awk -F';' '$4=="MRI_AGCM3_2_S" && $2>="2014-03-01" && $2<="2014-05-31" && $5<-2 {print $2, $5}' \
    data/test/series-reims-2011-2020-reference.csv
```

Pour CMCC en 2016, la même commande avec `$4=="CMCC_CM2_VHR4"` et les dates de
2016 donne 10 lignes.

### Un arrondi à connaître

Le module arrondit chaque année au dixième, puis la moyenne. Sur les
degrés-jours et la pluie, la dernière décimale peut donc bouger de 0,1 par
rapport à une moyenne sans arrondi intermédiaire. Cas concernés : maïs CMCC
en référence, 2 031,645 sans arrondi donnent 2 031,6 ici (le module renvoie
2 031,7), et 406,16 mm donnent 406,2 (le module renvoie 406,1). Les tests
acceptent 0,1 d'écart sur ces deux indicateurs et sont exacts sur les
comptages de jours.

### Reproduire l'export

Le client `dev/client_openmeteo.py` n'écrit jamais dans `data/test/` : ces
fichiers sont des preuves versionnées, un export lancé par mégarde ne doit pas
les remplacer. Il écrit dans `data/export/` (dossier ignoré par Git) et refuse
de remplacer un fichier qui existe déjà, sauf avec `ecraser=True`.

Depuis la racine, avec l'environnement virtuel activé :

```bash
python3 -c "import sys; sys.path.insert(0,'dev'); from client_openmeteo import exporter_series_csv as e; print(e('51454', 49.2535, 4.0551, '2011-01-01', '2020-12-31', 'REF_2011_2020', 'data/export/series-reims-2011-2020-reference.csv'))"
python3 -c "import sys; sys.path.insert(0,'dev'); from client_openmeteo import exporter_series_csv as e; print(e('51454', 49.2535, 4.0551, '2041-01-01', '2050-12-31', 'PROJ_2041_2050', 'data/export/series-reims-2041-2050-projection.csv'))"
```

Pour remplacer les fichiers versionnés, comparer d'abord le nouvel export à
l'ancien (altitude du fichier `.elevation.json`, premières lignes), puis
copier à la main :

```bash
cp data/export/series-reims-2011-2020-reference.csv data/test/
cp data/export/series-reims-2041-2050-projection.csv data/test/
```

Un nouvel export peut donner des valeurs légèrement différentes si l'API a
changé : dans ce cas, il faut refaire les deux séries le même jour et
recalculer les valeurs de la section précédente.

## Comment vérifier à la main

Ouvrez `series-reims-mars-2049.csv` dans un tableur, filtrez sur un modèle.

**Les jours de gel** se comptent directement : combien de lignes ont `t_min`
strictement inférieur au seuil. Quatre lignes sous zéro chez MRI, une seule sous
moins deux.

**Les degrés-jours** se calculent ligne à ligne :

```
contribution du jour = max( (t_min + min(t_max, plafond)) / 2 - base , 0 )
```

Pour le 1er mars chez MRI, base 10 : `(-3,1 + 2,0) / 2 - 10 = -10,55`, donc
une contribution de zéro. Une journée froide ne retire jamais de degrés-jours.

Pour le 7 mars chez MRI, `t_min = 4,3` et `t_max = 13,7`, base 10 :
`(4,3 + 13,7) / 2 - 10 = -1`, encore zéro.

Pour le 9 mars, `t_min = 6,7` et `t_max = 15,1` : `(6,7 + 15,1) / 2 - 10 = 0,9`.
Celui-là compte.

La somme des 31 contributions donne 7,7.

## Reproduire avec le module

Les valeurs ci-dessus se vérifient automatiquement, depuis la racine du
projet :

```
python test/test_indicateurs.py
```

Le script appelle les fonctions du module avec la fenêtre mars à mai et
compare chaque résultat aux tableaux de ce fichier. Il contrôle aussi les
chiffres cités dans les commentaires SQL (28 et 11 jours de gel sur
l'année, dont 22 en janvier-février chez MRI). Les fonctions doivent
retrouver exactement ces valeurs. Si elles en donnent d'autres, c'est le
module qui a tort, pas le jeu de test.

La commande suivante, elle, applique les vraies fenêtres de chaque culture
sur l'année complète. Elle ne réaffiche donc pas les tableaux ci-dessus :

```
python indicateurs.py data/test/series-reims-2049-complete.csv
```

Sur l'extrait de mars seul, la plupart des fenêtres ne sont pas couvertes.
Le module le signale par un avertissement, et les verdicts affichés n'ont
alors pas de sens.

## Deux limites assumées

**Une seule année.** Un horizon se moyenne sur dix ans. Ce jeu sert à
valider les formules, pas à produire un résultat publiable. Les indicateurs
qui portent sur une fenêtre à cheval sur deux années, comme les degrés-jours
du blé d'octobre à juillet ou le gel de la vigne en dormance de novembre à
février, ne sont pas calculables ici : le module émet un avertissement dans
ce cas.

**Les modèles sous-estiment le gel.** D'environ un facteur deux, parce que
les séries sont corrigées sur les moyennes et adoucissent les nuits froides.
Ces comptages servent à comparer deux horizons entre eux, jamais à annoncer
un nombre de jours de gel en valeur absolue.
