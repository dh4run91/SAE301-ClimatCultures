# Restitution du sprint 1

Genere par `python restitution.py` le 2026-11-30.

**Route des chiffres** : lus dans la base MySQL locale (WampServer), remplie par `python faits.py --ecrire`, par trois requetes SQL ecrites dans `restitution.py`. Aucun chiffre de ce fichier n'est saisi a la main, sauf la verification de la section 3, qui relit le CSV.

Perimetre : une commune (Reims, `51454`), un horizon (`PROJ_2041_2050`, annee 2049 seule), deux modeles, deux cultures (`MAIS_GRAIN`, `VIGNE`), soit 26 faits. C'est le perimetre voulu : seules ces deux cultures ont tous leurs seuils sources.

## 1. Fourchette entre modeles, region Grand Est

Requete sur la vue `V_Fourchette_Region` (`sql/04-agregation-region.sql`). La region n'est representee ici que par Reims (`nb_communes` = 1) : la fourchette est donc uniquement l'ecart entre les deux modeles.

| region | culture | indicateur | unite | min | max | ecart | nb_communes | nb_modeles |
|---|---|---|---|---|---|---|---|---|
| Grand Est | MAIS_GRAIN | bilan_hydrique | mm | -302.20 | -148.20 | 154.00 | 1 | 2 |
| Grand Est | MAIS_GRAIN | et0_hargreaves | mm | 682.20 | 698.80 | 16.60 | 1 | 2 |
| Grand Est | MAIS_GRAIN | gdd | degres-jours | 2165.10 | 2305.90 | 140.80 | 1 | 2 |
| Grand Est | MAIS_GRAIN | gel | jours | 0.00 | 0.00 | 0.00 | 1 | 2 |
| Grand Est | MAIS_GRAIN | precipitations | mm | 396.60 | 534.10 | 137.50 | 1 | 2 |
| Grand Est | MAIS_GRAIN | stress_thermique | jours | 0.00 | 3.00 | 3.00 | 1 | 2 |
| Grand Est | VIGNE | bilan_hydrique | mm | -302.20 | -148.20 | 154.00 | 1 | 2 |
| Grand Est | VIGNE | et0_hargreaves | mm | 682.20 | 698.80 | 16.60 | 1 | 2 |
| Grand Est | VIGNE | gdd | degres-jours | 1295.90 | 1431.70 | 135.80 | 1 | 2 |
| Grand Est | VIGNE | gel | jours | 0.00 | 1.00 | 1.00 | 1 | 2 |
| Grand Est | VIGNE | precipitations | mm | 396.60 | 534.10 | 137.50 | 1 | 2 |
| Grand Est | VIGNE | stress_thermique | jours | 0.00 | 3.00 | 3.00 | 1 | 2 |

**Deux limites de la vue, a connaitre** (signalees, pas corrigees : elles sont coherentes avec son role de fourchette regionale) :

- Elle groupe sans `id_modele` : on lit un min et un max, mais pas quel modele donne lequel. L'identite des modeles est perdue par construction. La section 2 la retrouve par une requete en etoile.
- Elle porte `WHERE valeur IS NOT NULL` : elle ne voit que 24 faits sur 26. Les 2 faits exclus sont les `gel_dormance` de la vigne, NULL parce que leur fenetre (novembre a fevrier) est a cheval sur deux annees et que la serie n'en couvre qu'une.

## 2. La vigne : le verdict depend du modele

Requete en etoile : `Fact_Indicateur` jointe a `Dim_Commune`, `Dim_Culture`, `Dim_Temps` et `Dim_Modele`. Le seuil de maturite vient de `Dim_Culture.gdd_maturite_cj`. Verdict : viable si les degres-jours atteignent le seuil, insuffisant sinon (meme regle que `indicateurs.verdict`).

| culture | modele | degres-jours | seuil | ecart au seuil | verdict |
|---|---|---|---|---|---|
| VIGNE | MRI_AGCM3_2_S | 1295.90 | 1300 | -4.1 | insuffisant |
| VIGNE | CMCC_CM2_VHR4 | 1431.70 | 1300 | +131.7 | viable |
| MAIS_GRAIN | MRI_AGCM3_2_S | 2165.10 | 1600 | +565.1 | viable |
| MAIS_GRAIN | CMCC_CM2_VHR4 | 2305.90 | 1600 | +705.9 | viable |

Pour la vigne, MRI_AGCM3_2_S donne 1295.90 degres-jours, soit -4.1 par rapport au seuil de 1300 : insuffisant. CMCC_CM2_VHR4 donne 1431.70, soit +131.7 : viable. **Le verdict s'inverse selon le modele**, et les deux modeles sont a 135.8 degres-jours l'un de l'autre. Ils ne sont pas proches : leur ecart est assez large pour enjamber le seuil. C'est ce qu'une fourchette entre modeles doit montrer : un chiffre unique aurait cache ce desaccord.

Le mais, lui, est viable chez les deux modeles, a +565.1 et +705.9 degres-jours du seuil de 1600 : ici le desaccord entre modeles ne change pas la conclusion.

## 3. Verification a la main

Indicateur : jours de gel de la vigne au debourrement, mars a mai, t_min strictement inferieure a -2 °C (`Fenetre_Calcul`, ligne `VIGNE` / `gel`).

Le comptage ci-dessous relit le CSV `data/test/series-reims-2049-complete.csv` directement, sans passer par `indicateurs.py`. Pour le refaire sans programme : ouvrir le CSV, filtrer les mois 03 a 05, chercher les t_min (5e colonne) sous -2.

| modele | jours comptes a la main | jours concernes | valeur en base |
|---|---|---|---|
| CMCC_CM2_VHR4 | 0 | aucun | 0.00 |
| MRI_AGCM3_2_S | 1 | 2049-03-01, t_min -3.1, ligne 120 du CSV | 1.00 |

Pour montrer la ligne a l'oral, depuis la racine du projet :

```
findstr "2049-03-01" data\test\series-reims-2049-complete.csv   (Windows)
grep 2049-03-01 data/test/series-reims-2049-complete.csv           (Linux, macOS, Git Bash)
```

Aucune t_min ne vaut exactement -2,0 sur la fenetre : le choix entre < et <= ne change pas le resultat.

Resultat : le comptage a la main et la base concordent.
