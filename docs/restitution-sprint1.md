# Restitution du sprint 1

Genere par `python restitution.py` le 2026-11-30, a partir de la base remplie par `python faits.py --ecrire`.

Perimetre : une commune (Reims, `51454`), un horizon (`PROJ_2041_2050`, annee 2049 seule), deux modeles, deux cultures (`MAIS_GRAIN`, `VIGNE`).

## 1. Fourchette entre modeles, region Grand Est

Requete sur la vue `V_Fourchette_Region`. La region n'est representee ici que par Reims (`nb_communes` = 1) : la fourchette est donc uniquement l'ecart entre les deux modeles.

La vue porte `WHERE valeur IS NOT NULL` : elle agrege 24 faits sur les 26 de la table. Les 2 faits NULL sont les `gel_dormance` de la vigne, non calculables sur une seule annee (fenetre novembre-fevrier).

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

## 2. La vigne : le verdict depend du modele

Requete en etoile : `Fact_Indicateur` jointe a `Dim_Commune`, `Dim_Culture`, `Dim_Temps` et `Dim_Modele`. Le seuil de maturite vient de `Dim_Culture.gdd_maturite_cj`.

| commune | horizon | modele | degres-jours | seuil | verdict |
|---|---|---|---|---|---|
| Reims | Projection 2041-2050 | MRI-AGCM3-2-S | 1295.90 | 1300 | maturite non atteinte |
| Reims | Projection 2041-2050 | CMCC-CM2-VHR4 | 1431.70 | 1300 | maturite atteinte |

Avec MRI-AGCM3-2-S, la vigne reste a 4.1 degres-jours sous le seuil de 1300. Avec CMCC-CM2-VHR4, elle le depasse de 131.7. Selon le modele retenu, la conclusion s'inverse. C'est ce que la fourchette sert a montrer : afficher un seul modele donnerait une fausse certitude.

## 3. Verification a la main

Indicateur : jours de gel de la vigne au debourrement, mars a mai, t_min strictement inferieure a -2 °C (`Fenetre_Calcul`, ligne `VIGNE` / `gel`).

Le comptage ci-dessous relit le CSV `data/test/series-reims-2049-complete.csv` directement, sans passer par `indicateurs.py`. Pour le refaire sans ordinateur : ouvrir le CSV, filtrer les mois 03 a 05, chercher les t_min sous -2.

| modele | jours comptes a la main | jours concernes | valeur en base |
|---|---|---|---|
| CMCC_CM2_VHR4 | 0 | aucun | 0.00 |
| MRI_AGCM3_2_S | 1 | 2049-03-01 (t_min -3.1) | 1.00 |

Aucune t_min ne vaut exactement -2,0 sur la fenetre : le choix entre < et <= ne change pas le resultat.

Resultat : le comptage a la main et la base concordent.
