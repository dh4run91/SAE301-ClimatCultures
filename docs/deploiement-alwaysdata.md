# Procédure de déploiement de la base sur AlwaysData

SAÉ 3.01 « Climat & Cultures », équipe 9. Pôle DATA, 30/11/2026, mis à jour
le 17/12/2026.

Cette procédure charge la base complète (dimensions, tables RGPD, vues,
faits) sur AlwaysData. Elle se suit dans l'ordre, sans rien sauter.

---

## 1. Les contraintes à connaître avant de commencer

**Pas de connexion MySQL distante.** Le plan gratuit d'AlwaysData (100 Mo,
un quart de CPU) refuse les connexions MySQL depuis un poste extérieur.
Aucun script lancé depuis un poste ne peut donc écrire sur le serveur. Tout se
charge par **phpMyAdmin**, onglet Importer. C'est pour ça que
`sql/05-insertion-faits.sql` existe.

Cette contrainte vise un client extérieur au serveur. L'application tourne
sur AlwaysData, sa connexion est donc locale et `faits.ecrire_faits`
fonctionne depuis elle. `sql/05` amorce la table depuis un poste,
l'application la met à jour ensuite.

**Les majuscules des noms de tables sont obligatoires.** AlwaysData tourne
sous Linux, où MySQL distingue la casse des noms de tables. Écrire
`Fact_Indicateur`, jamais `fact_indicateur`. Une requête qui marche en local
sous Windows peut planter en production pour cette seule raison.

**`id_commune` est une chaîne de 5 caractères, jamais un entier.** La
colonne est un `CHAR(5)`. Côté PHP, ne jamais la convertir en nombre :
`05023` deviendrait `5023` et la commune disparaîtrait.

**Aucun script ne contient `CREATE DATABASE` ni `USE`.** Il faut créer la
base vide avant (étape 2).

---

## 2. Créer une base vide en utf8mb4

Dans l'administration AlwaysData, rubrique Bases de données, créer une base
MySQL vide, puis l'ouvrir dans phpMyAdmin.

Vérifier que l'interclassement de la base est en `utf8mb4` (par exemple
`utf8mb4_general_ci`). Sinon, onglet Opérations, Interclassement.

Pourquoi : les données contiennent des accents (« océanique dégradé »,
« Île-de-France »). Une base dans un autre encodage les abîme, et les
comparaisons de texte deviennent fausses. Les tables sont créées en
`utf8mb4` et chaque script commence par `SET NAMES utf8mb4`, mais la base
elle-même doit l'être aussi.

À l'import dans phpMyAdmin, laisser le jeu de caractères du fichier à
`utf-8`.

---

## 3. Charger les cinq scripts, dans cet ordre

L'ordre n'est pas interchangeable : les clés étrangères exigent que les
tables et les dimensions existent avant les faits.

| # | Fichier | Ce qu'il fait |
|---|---|---|
| 1 | `sql/01-creation-base.sql` | crée les 6 tables de l'étoile (`Dim_Commune`, `Dim_Culture`, `Dim_Temps`, `Dim_Modele`, `Fenetre_Calcul`, `Fact_Indicateur`) et la vue `V_Fourchette_Indicateur` |
| 2 | `sql/02-insertion-dimensions.sql` | remplit les dimensions et les fenêtres de calcul |
| 3 | `sql/03-tables-rgpd.sql` | crée `Session_Visiteur`, `Compte`, `Favori` |
| 4 | `sql/04-agregation-region.sql` | crée la vue `V_Fourchette_Region` |
| 5 | `sql/05-insertion-faits.sql` | insère les **1600 faits** dans `Fact_Indicateur` |

Dans phpMyAdmin : sélectionner la base, onglet Importer, choisir le fichier,
Exécuter. Un fichier à la fois, dans l'ordre.

### Quel script peut-on relancer ?

| Script | Contenu | Rejouable ? |
|---|---|---|
| `01` | 6 `DROP TABLE` puis 6 `CREATE TABLE` | **non, destructeur** : efface toutes les dimensions et les 1600 faits, sans message |
| `02` | 5 `INSERT` seulement | **non** : sur une base pleine, erreurs de clé dupliquée |
| `03` | 3 `DROP TABLE` puis 3 `CREATE TABLE` (tables RGPD) | sans danger pour l'étoile, mais efface les comptes, les sessions et les favoris |
| `04` | `CREATE OR REPLACE VIEW` | oui, sans risque |
| `05` | 128 `DELETE` puis 1600 `INSERT` | **oui, c'est le seul** |

**Une fois les cinq scripts passés, ne relancez jamais `01` : il supprime
les six tables.** Ne relancez pas `02` non plus : il ne contient que des
`INSERT`, vous auriez des erreurs de clé dupliquée. Le seul script
rejouable est `05`.

**Si un chargement échoue en cours de route, la seule reprise propre est de
repartir de `01` et de refaire les cinq dans l'ordre.**

**Ne pas oublier `05`.** Sans lui, les dimensions sont pleines mais
`Fact_Indicateur` est vide, et l'application n'affiche rien.

---

## 4. Contrôler le chargement

Onglet SQL de phpMyAdmin, coller et exécuter :

```sql
SELECT 'communes' AS controle, COUNT(*) AS obtenu, 16 AS attendu FROM Dim_Commune
UNION ALL SELECT 'regions',  COUNT(DISTINCT id_region), 10 FROM Dim_Commune
UNION ALL SELECT 'cultures', COUNT(*), 10 FROM Dim_Culture
UNION ALL SELECT 'horizons', COUNT(*), 2  FROM Dim_Temps
UNION ALL SELECT 'modeles',  COUNT(*), 2  FROM Dim_Modele
UNION ALL SELECT 'fenetres', COUNT(*), 17 FROM Fenetre_Calcul
UNION ALL SELECT 'faits',    COUNT(*), 1600 FROM Fact_Indicateur;
```

Chaque ligne doit avoir `obtenu` égal à `attendu`. Sinon, un script n'a pas
été chargé, ou pas dans l'ordre.

Contrôle des faits non calculables (voir section 6) :

```sql
SELECT id_commune, id_culture, id_modele, indicateur, valeur
FROM Fact_Indicateur
WHERE valeur IS NULL;
```

Attendu : 0 ligne juste après le chargement de `sql/05`.

---

## 5. Si les faits changent

`sql/05-insertion-faits.sql` est **généré**. Ne jamais l'éditer à la main :
son en-tête le dit.

Pour le régénérer, à la racine du dépôt :

```
python decalage.py --sql
```

Il lit les 32 séries de `data/export/`, produites par
`python exporter_communes.py`, et refuse si une commune n'a pas ses deux
exports. `python faits.py --sql` refuse aussi : il réduirait le fichier aux
faits de Reims sur la seule année 2049 de la série de test.

Avant de recharger, `python comparer_faits.py` dit si les faits eux-mêmes
ont changé par rapport à la version commitée, dates mises à part.

Puis recharger uniquement `sql/05-insertion-faits.sql` dans phpMyAdmin.
Inutile de relancer `01` à `04`. Le script est rejouable : il commence par
un `DELETE` des faits des mêmes sélections (commune, culture, horizon),
puis les réinsère.

La date de génération et `date_calcul` prennent la date du jour : le fichier
change donc à chaque régénération, même si les valeurs sont identiques.

---

## 6. Ce que contient la base, et ce qu'elle ne contient pas

Les dimensions contiennent 16 communes et 10 cultures. Les faits couvrent :

- **les 16 communes** de `Dim_Commune` ;
- **les deux horizons** : `REF_2011_2020` et `PROJ_2041_2050`, dix années
  chacun ;
- **quatre cultures** : `MAIS_GRAIN`, `VIGNE`, `BLE_TENDRE_H` et
  `TOURNESOL`, celles de `faits.CULTURES_TRAITEES`, qui sont aussi les
  quatre cultures du périmètre MVP de `Dim_Culture` ;
- les deux modèles, `MRI_AGCM3_2_S` et `CMCC_CM2_VHR4`.

Les six autres cultures ont leurs seuils dans `Dim_Culture`, mais aucun
fait : l'application les refuse tant qu'elles ne sont pas traitées.

Chaque culture porte six indicateurs, la vigne sept (elle ajoute
`gel_dormance`). Pour une commune, un horizon et un modèle, cela fait
6 + 6 + 6 + 7 = 25 faits ; multiplié par 16 communes, 2 horizons et 2
modèles, 1600 faits au premier chargement.

**`nb_annees` vaut 10, sauf pour deux indicateurs où il vaut 9.** Le `gdd`
du blé (octobre à juillet) et le `gel_dormance` de la vigne (novembre à
février) se calculent à cheval sur deux années civiles. Le module fait sa
moyenne par campagne complète : dix années en donnent neuf. Ce sont 128
faits, 64 par indicateur.

**Aucun fait ne vaut `NULL` au premier chargement.** Un fait non calculable
reçoit `NULL` dans `valeur` et dans `nb_annees`, jamais 0. La colonne
`valeur` porte le commentaire « NULL = non calculable, jamais 0 par
defaut ». Un tel fait peut apparaître après une sélection dans
l'application, si l'API renvoie une série incomplète (section 8).

**Règle d'affichage : une `valeur` à `NULL` s'affiche « non calculable ».
Jamais 0, jamais une case vide.** Zéro jour de gel est un résultat réel ;
`NULL` veut dire qu'on ne sait pas.

---

## 7. Les deux requêtes de la page

### Les listes déroulantes

L'application propose les 16 communes de `Dim_Commune` et les 4 cultures du
périmètre MVP de `Dim_Culture`. C'est correct avec l'architecture retenue :
les faits sont calculés et écrits à la sélection, donc une commune absente
de `Fact_Indicateur` fonctionne quand même.

La requête ci-dessous sert à savoir ce qui est déjà en base, pour une
restitution ou un contrôle. Elle n'alimente pas les listes.

**Requête 1, ce qui est déjà en base.** Renvoie 64 lignes (16 communes, 4
cultures) juste après le chargement de `sql/05`.

```sql
-- Ce qui est deja en base. Renvoie 64 lignes juste apres le chargement de sql/05.
SELECT DISTINCT f.id_commune, c.nom AS nom_commune,
                f.id_culture, k.nom AS nom_culture
FROM Fact_Indicateur f
JOIN Dim_Commune c ON c.id_commune = f.id_commune
JOIN Dim_Culture k ON k.id_culture = f.id_culture
ORDER BY c.nom, k.nom;
```

**Requête 2, le tableau de la page.** Un indicateur par ligne, un modèle
par colonne. Les deux `?` sont, dans l'ordre, `id_commune` puis
`id_culture`, passés en requête préparée et en **chaîne**.

```sql
-- Le tableau de la page : un indicateur par ligne, un modele par colonne.
SELECT f.indicateur, f.unite,
       MAX(CASE WHEN f.id_modele = 'MRI_AGCM3_2_S' THEN f.valeur END) AS mri,
       MAX(CASE WHEN f.id_modele = 'CMCC_CM2_VHR4' THEN f.valeur END) AS cmcc,
       MAX(f.nb_annees) AS nb_annees
FROM Fact_Indicateur f
WHERE f.id_commune = ? AND f.id_culture = ? AND f.id_horizon = 'PROJ_2041_2050'
GROUP BY f.indicateur, f.unite
ORDER BY f.indicateur;
```

Si une ligne revient avec `mri` ou `cmcc` à `NULL`, afficher « non
calculable » dans la case concernée.

Les noms de colonnes exacts : le nom d'une commune et celui d'une culture
sont dans la colonne `nom`, pas `nom_commune` ni `nom_culture`. Ces deux
noms n'existent que comme alias dans la requête 1.

---

## 8. Après la mise en service : la table des faits est recalculée

`sql/05-insertion-faits.sql` amorce `Fact_Indicateur` avec les 1600 faits
des 16 communes, quatre cultures, deux horizons et deux modèles.

Ensuite, l'application recalcule à la demande. À chaque sélection, elle
calcule les indicateurs depuis l'API et les écrit avec `faits.ecrire_faits`.
C'est l'architecture prévue par l'issue #80 : écrire les faits à chaque
sélection.

Une sélection ne crée pas de doublon. `faits.ecrire_faits` fait d'abord un
`DELETE` ciblé sur la sélection (commune, culture, horizon), puis ses
`INSERT`, dans une seule transaction. Or toutes les sélections que
l'application accepte, 16 communes et 4 cultures sur 2 horizons, sont déjà
dans `sql/05`. Une sélection remplace donc ses faits sans en ajouter : le
compte reste à 1600. Ce qui change, ce sont les valeurs et la `date_calcul`
de la sélection recalculée.

Recharger `sql/05` fonctionne de la même façon : ses 128 `DELETE` couvrent
les mêmes sélections, il remet les 1600 faits commités à la place des faits
recalculés par l'application.
