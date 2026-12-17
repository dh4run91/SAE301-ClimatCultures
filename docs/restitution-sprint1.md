# Restitution du sprint 1

Genere par `python restitution.py` le 2026-12-17.

**Route des chiffres** : lus dans la base MySQL locale (WampServer), chargee par les fichiers `sql/01` a `sql/05`, dont `sql/05-insertion-faits.sql` produit par `python decalage.py --sql`, par quatre requetes SQL ecrites dans `restitution.py`. Aucun chiffre de ce fichier n'est saisi a la main, sauf la verification de la section 3, qui relit le CSV.

Contenu de la base : 1600 faits, 16 communes, 2 horizons de dix ans, 2 modeles. Cultures traitees par `faits.py` : `MAIS_GRAIN`, `VIGNE`, `BLE_TENDRE_H`, `TOURNESOL`.

Perimetre des tableaux : la region de Reims pour la section 1, la commune de Reims (`51454`) pour les sections 2 et 3, toujours sur l'horizon `PROJ_2041_2050`.

## 1. Fourchette entre modeles, region Grand Est

Requete sur la vue `V_Fourchette_Region` (`sql/04-agregation-region.sql`). La region est representee par 3 communes (`nb_communes`) : le min et le max portent sur toutes ces communes et tous les modeles. La fourchette melange donc deux ecarts, celui entre communes et celui entre modeles. La section 2 isole l'ecart entre modeles sur une seule commune.

| region | culture | indicateur | unite | min | max | ecart | nb_communes | nb_modeles |
|---|---|---|---|---|---|---|---|---|
| Grand Est | BLE_TENDRE_H | bilan_hydrique | mm | -313.70 | -197.60 | 116.10 | 3 | 2 |
| Grand Est | BLE_TENDRE_H | echaudage | jours | 2.10 | 4.30 | 2.20 | 3 | 2 |
| Grand Est | BLE_TENDRE_H | et0_hargreaves | mm | 693.60 | 743.90 | 50.30 | 3 | 2 |
| Grand Est | BLE_TENDRE_H | gdd | degres-jours | 3228.40 | 3347.00 | 118.60 | 3 | 2 |
| Grand Est | BLE_TENDRE_H | gel | jours | 0.00 | 0.80 | 0.80 | 3 | 2 |
| Grand Est | BLE_TENDRE_H | precipitations | mm | 403.70 | 520.60 | 116.90 | 3 | 2 |
| Grand Est | MAIS_GRAIN | bilan_hydrique | mm | -313.70 | -197.60 | 116.10 | 3 | 2 |
| Grand Est | MAIS_GRAIN | et0_hargreaves | mm | 693.60 | 743.90 | 50.30 | 3 | 2 |
| Grand Est | MAIS_GRAIN | gdd | degres-jours | 2226.00 | 2502.40 | 276.40 | 3 | 2 |
| Grand Est | MAIS_GRAIN | gel | jours | 0.00 | 0.30 | 0.30 | 3 | 2 |
| Grand Est | MAIS_GRAIN | precipitations | mm | 403.70 | 520.60 | 116.90 | 3 | 2 |
| Grand Est | MAIS_GRAIN | stress_thermique | jours | 2.90 | 5.90 | 3.00 | 3 | 2 |
| Grand Est | TOURNESOL | bilan_hydrique | mm | -313.70 | -197.60 | 116.10 | 3 | 2 |
| Grand Est | TOURNESOL | et0_hargreaves | mm | 693.60 | 743.90 | 50.30 | 3 | 2 |
| Grand Est | TOURNESOL | gdd | degres-jours | 2029.50 | 2348.40 | 318.90 | 3 | 2 |
| Grand Est | TOURNESOL | gel | jours | 0.00 | 0.20 | 0.20 | 3 | 2 |
| Grand Est | TOURNESOL | precipitations | mm | 403.70 | 520.60 | 116.90 | 3 | 2 |
| Grand Est | TOURNESOL | stress_thermique | jours | 10.30 | 20.20 | 9.90 | 3 | 2 |
| Grand Est | VIGNE | bilan_hydrique | mm | -313.70 | -197.60 | 116.10 | 3 | 2 |
| Grand Est | VIGNE | et0_hargreaves | mm | 693.60 | 743.90 | 50.30 | 3 | 2 |
| Grand Est | VIGNE | gdd | degres-jours | 1332.10 | 1647.60 | 315.50 | 3 | 2 |
| Grand Est | VIGNE | gel | jours | 0.40 | 1.60 | 1.20 | 3 | 2 |
| Grand Est | VIGNE | gel_dormance | jours | 0.00 | 1.00 | 1.00 | 3 | 2 |
| Grand Est | VIGNE | precipitations | mm | 403.70 | 520.60 | 116.90 | 3 | 2 |
| Grand Est | VIGNE | stress_thermique | jours | 2.90 | 5.90 | 3.00 | 3 | 2 |

**Deux limites de la vue, a connaitre** (signalees, pas corrigees : elles sont coherentes avec son role de fourchette regionale) :

- Elle groupe sans `id_modele` : on lit un min et un max, mais pas quel modele donne lequel. L'identite des modeles est perdue par construction. La section 2 la retrouve par une requete en etoile.
- Elle porte `WHERE valeur IS NOT NULL` : un fait non calculable n'entre ni dans le min ni dans le max. Aucun des 1600 faits n'est NULL aujourd'hui : le filtre n'ecarte rien.

## 2. Verdict par culture et par modele, a Reims

Requete en etoile : `Fact_Indicateur` jointe a `Dim_Commune`, `Dim_Culture`, `Dim_Temps` et `Dim_Modele`. Le seuil de maturite vient de `Dim_Culture.gdd_maturite_cj`. Verdict : viable si les degres-jours atteignent le seuil, insuffisant s'ils ne l'atteignent pas, non calculable si la valeur est absente (meme regle que `indicateurs.verdict`).

| culture | modele | degres-jours | seuil | ecart au seuil | verdict |
|---|---|---|---|---|---|
| VIGNE | MRI_AGCM3_2_S | 1332.10 | 1300 | +32.1 | viable |
| VIGNE | CMCC_CM2_VHR4 | 1481.20 | 1300 | +181.2 | viable |
| TOURNESOL | MRI_AGCM3_2_S | 2029.50 | 1600 | +429.5 | viable |
| TOURNESOL | CMCC_CM2_VHR4 | 2182.90 | 1600 | +582.9 | viable |
| MAIS_GRAIN | MRI_AGCM3_2_S | 2226.00 | 1600 | +626.0 | viable |
| MAIS_GRAIN | CMCC_CM2_VHR4 | 2365.50 | 1600 | +765.5 | viable |
| BLE_TENDRE_H | MRI_AGCM3_2_S | 3291.00 | 2800 | +491.0 | viable |
| BLE_TENDRE_H | CMCC_CM2_VHR4 | 3347.00 | 2800 | +547.0 | viable |

Pour `VIGNE`, le verdict est viable chez les deux modeles, a +32.1 et +181.2 degres-jours du seuil de 1300 : le desaccord entre modeles (149.1 degres-jours) ne change pas la conclusion.

Pour `TOURNESOL`, le verdict est viable chez les deux modeles, a +429.5 et +582.9 degres-jours du seuil de 1600 : le desaccord entre modeles (153.4 degres-jours) ne change pas la conclusion.

Pour `MAIS_GRAIN`, le verdict est viable chez les deux modeles, a +626.0 et +765.5 degres-jours du seuil de 1600 : le desaccord entre modeles (139.5 degres-jours) ne change pas la conclusion.

Pour `BLE_TENDRE_H`, le verdict est viable chez les deux modeles, a +491.0 et +547.0 degres-jours du seuil de 2800 : le desaccord entre modeles (56.0 degres-jours) ne change pas la conclusion.

Pour une autre commune ou le verdict de la vigne s'inverse selon le modele, voir `livrables/decalage-zones-2050.csv` (produit par `decalage.py`), colonne `concordance`, ligne Lille. C'est la que la fourchette entre modeles change la conclusion.

## 3. Verification a la main

Indicateur : jours de gel de la vigne au debourrement, mars a mai, t_min strictement inferieure a -2 °C (`Fenetre_Calcul`, ligne `VIGNE` / `gel`).

Le comptage ci-dessous relit le CSV `data/test/series-reims-2041-2050-projection.csv` (Reims, `PROJ_2041_2050`, dix ans) directement, sans passer par `indicateurs.py`. Pour le refaire sans programme : ouvrir le CSV, filtrer les mois 03 a 05, chercher les t_min (5e colonne) sous -2.

La base stocke une moyenne par annee. Le total compte a la main est donc divise par le nombre d'annees du fichier. Cette division simple est juste parce que la fenetre mars a mai ne traverse pas le 31 decembre : une annee civile y est exactement une campagne. Elle ne vaudrait pas pour `gel_dormance` (novembre a fevrier), qui n'est pas verifie ici.

| modele | jours comptes a la main | annees | moyenne par an | jours concernes | valeur en base |
|---|---|---|---|---|---|
| CMCC_CM2_VHR4 | 4 | 10 | 0.4 | 2044-03-22, t_min -2.2, ligne 4830 du CSV, 2046-03-12, t_min -2.4, ligne 5550 du CSV, 2046-03-13, t_min -2.2, ligne 5551 du CSV, 2046-04-05, t_min -2.5, ligne 5574 du CSV | 0.40 |
| MRI_AGCM3_2_S | 7 | 10 | 0.7 | 2044-03-13, t_min -2.5, ligne 1169 du CSV, 2044-03-15, t_min -3.4, ligne 1171 du CSV, 2047-03-16, t_min -2.9, ligne 2267 du CSV, 2047-03-17, t_min -3.8, ligne 2268 du CSV, 2047-03-18, t_min -3.5, ligne 2269 du CSV, 2047-03-19, t_min -3.1, ligne 2270 du CSV, 2049-03-01, t_min -3.5, ligne 2983 du CSV | 0.70 |

Pour montrer la ligne a l'oral, depuis la racine du projet :

```
findstr "2047-03-17" data\test\series-reims-2041-2050-projection.csv   (Windows)
grep 2047-03-17 data/test/series-reims-2041-2050-projection.csv           (Linux, macOS, Git Bash)
```

1 t_min a exactement -2,0 sur la fenetre : le resultat depend du choix entre < et <=. Le comptage ci-dessus suit le < strict qu'applique `indicateurs.py` : pour la vigne, l'operateur de gel est indetermine dans les sources (`op_gel`) et le module retombe sur <.

Resultat : le comptage a la main et la base concordent.
