# 📋 Backlog priorisé — SAÉ 3.01 « Climat & Cultures »

> Méthode MoSCoW : **M**ust have (indispensable) · **S**hould have (important) · **C**ould have (si le temps permet) · **W**on't have (hors périmètre, assumé)

## Must have — indispensable pour que l'application ait un sens

- [x] Sélection d'une commune parmi les 16 de référence
- [ ] Sélection d'une culture parmi les 4 retenues (blé tendre, maïs, vigne, tournesol)
  - **Non tenu : 2 cultures sur 4 calculées, maïs grain et vigne.** Voir l'arbitrage plus bas.
- [x] Sélection d'un horizon (aujourd'hui vs 2050)
- [x] Appel réel à l'API Open-Meteo Climate (back-end, jamais depuis le navigateur)
- [x] Calcul d'**un seul indicateur simple** : jours de gel critiques
  - Dépassé : 7 indicateurs calculés (`gdd`, `gel`, `gel_dormance`, `stress_thermique`, `bilan_hydrique`, `precipitations`, `et0_hargreaves`).
- [x] Affichage du résultat (tableau ou graphique simple)
- [x] Schéma en étoile déployé sur AlwaysData (4 dimensions + Fact_Indicateur)
- [ ] Référentiel cultures/seuils sourcé (au moins nos 4 cultures)
  - **Non tenu : 2 cultures sur 4 ont tous leurs seuils sourcés.** Audit dans `data/sources-seuils.csv`, colonne `verdict`, lignes de statut `courant` :
    - Vigne : 7 seuils sur 7 `confirmé`. Calculable.
    - Maïs grain : 8 `confirmé`, 1 `compatible`. Calculable.
    - Blé tendre d'hiver : 5 `confirmé`, 1 `compatible`, 1 `non_sourcé`. Le seuil `non_sourcé` est `gdd_maturite_cj` à 2150 : aucune somme de cycle n'a été trouvée dans la source citée. C'est justement le seuil que l'application compare pour conclure « viable » ou « insuffisant ».
    - Tournesol : 5 `confirmé`, 1 `non_sourcé`, 1 `à_revoir`. `seuil_gel_c` à -1 °C est `non_sourcé` : la source parle de -5 à -7 °C au stade cotylédon. Ce n'est pas un arrondi, c'est un autre stade. `seuil_stress_thermique_c` à 34 °C est `à_revoir` : la source donne 37 °C.
- [x] Jeu d'essais de données (vérifier un GDD/gel à la main sur une commune connue)

## Should have — important, mais pas bloquant pour un MVP fonctionnel

- [x] Indicateur GDD (maturité de la culture)
- [x] Indicateur stress thermique
- [x] Indicateur bilan hydrique (P − ET0 via Hargreaves)
- [x] Comparaison entre 2 modèles climatiques (incertitude)
- [ ] Comptes utilisateurs (session anonyme + compte persistant)
- [ ] Favoris (communes/cultures)
- [x] Gestion des erreurs API (timeout, retry, cache)
- [ ] Ergonomie & accessibilité de base
- [x] Conception RGPD (anonymisation, minimisation)

## Could have — si le temps le permet (effet « waouh »)

- [ ] Carte du décalage des zones de culture à l'horizon 2050
- [ ] Recherche libre de n'importe quelle commune (pas seulement les 16), calcul à la demande
- [ ] Visualisation de l'incertitude (fourchette entre modèles plutôt qu'un chiffre unique)
- [ ] Courbes d'évolution temporelle (pas juste un instantané 2050)
- [ ] Indicateur de vernalisation pour le blé (angle mort identifié dans l'amorçage)

## Won't have — explicitement hors périmètre (assumé, pas oublié)

- Comparaison de communes dans un rayon géographique (idée intéressante, mais complexité ajoutée : formule de distance, calcul multiplié par le nombre de communes dans le rayon)
- Couverture des ~35 000 communes de France (l'énoncé le déconseille explicitement)
- Comparaison de scénarios d'émission (RCP) — l'API Open-Meteo n'en propose qu'un seul (≈RCP 8.5) ; nécessiterait DRIAS, hors périmètre pour ce projet
- Cultures au-delà des 4 retenues (bien que le référentiel officiel en propose 10, sourcer le reste demanderait un temps disproportionné)

## Point au jalon 3 (01/12/2026)

Cases cochées : engagements tenus et vérifiés. Cases vides : pas faits, ou pas tenus.

**Deux Must have ne sont pas tenus, par choix.** Ils portent sur les cultures. Nous calculons le maïs grain et la vigne, pas le blé tendre ni le tournesol. Dans le code, `faits.py` porte `CULTURES_TRAITEES = ("MAIS_GRAIN", "VIGNE")`.

La raison : nous avons préféré ne pas afficher un verdict fondé sur un seuil invérifiable. Pour le blé, le seuil manquant est celui qui décide du verdict « viable » ou « insuffisant ». Pour le tournesol, le seuil de gel retenu correspond à un autre stade que celui de la source. Afficher ces résultats irait contre notre règle : chaque valeur retenue pointe vers une source réelle vérifiable.

**Une contradiction visible dans l'application, et volontaire.** Dans `Dim_Culture`, la colonne `perimetre` vaut `'MVP'` pour les quatre cultures. La liste déroulante de l'application lit cette colonne. Les quatre cultures apparaissent donc à l'écran, dont deux marquées « validation DATA en cours ».

Nous gardons `'MVP'` pour les quatre. Le blé et le tournesol restent dans le périmètre visé : seuls deux seuils par culture manquent de source. Les passer en `'hors_perimetre'` dirait le contraire. La mention « validation DATA en cours » dit l'état réel à l'utilisateur, sans afficher de résultat.

---

*Document vivant : à revoir à chaque jalon (fin J1, J2...) plutôt que figé une fois pour toutes.*
