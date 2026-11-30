# 🔁 Revue de sprint — Équipe `9` — Sprint n° `1`

> **SAÉ 3.01 « Climat & Cultures »** — une fiche par revue (J3 et J4). À conserver dans le dépôt Git.

- **Période :** du 13 au 30 novembre 2026
- **Présents :** `[à compléter le jour de la revue]`

Équipe : pôle DATA, Sebastien MARDAUS, Rakul PARIMELALAGAN, Dharun SINOUVASSANE ;
pôle DEV, Sabiledine BOUAFIA, Adrien CREPIEUX, Remy CHAMBI LEBLANC.

Source de cette fiche : l'historique du dépôt (`git log --since=2026-11-13`,
toutes branches). Ce qui ne s'y lit pas est laissé à compléter.

## 1. Objectifs prévus pour ce sprint
- DATA, d'après les tickets cités dans les commits : écrire les faits dans `Fact_Indicateur` (#80), moyenner les indicateurs sur les années de l'horizon (#77), sourcer les opérateurs de comparaison des seuils (#75).
- DATA : fournir une restitution simple (tableau) et une requête en étoile sur des données réelles.
- DEV : `[à compléter par le pôle DEV]`

## 2. Réalisé

**💻 Pôle DEV**
- Fait : `[à compléter par le pôle DEV]`. Dans le dépôt, le dossier `dev/` contient le client Open-Meteo (`dev/client_openmeteo.py`) et un plan de tests ; `docs/maquettes/` contient huit maquettes d'écrans. Ces fichiers ont été ajoutés avant le 13/11 (le 17/11, ils ont seulement été déplacés lors du rangement du dépôt). Aucun commit d'un membre du pôle DEV n'apparaît dans le dépôt entre le 13 et le 30/11.
- En cours / non fait : `[à compléter par le pôle DEV]`

**📊 Pôle DATA**
- Fait :
  - Faits calculés et testés : 26 lignes de `Fact_Indicateur` pour Reims, 2041-2050, maïs grain et vigne ; suite de tests à 28 / 28 (25/11 et 30/11).
  - Écriture en base (`python faits.py --ecrire`, DELETE puis INSERT, rejouable) et export `sql/05-insertion-faits.sql` pour phpMyAdmin, AlwaysData refusant les connexions MySQL distantes (30/11).
  - Opérateurs de comparaison sourcés par culture : maïs gel `<`, vigne stress `>=` (#75, 17/11 et 25/11).
  - Moyenne pluriannuelle des indicateurs, `nb_annees` renvoyé (#77, 25/11).
  - Seuils J2 tranchés et sourcés pour la vigne, le blé, le maïs et le tournesol, seuils restants signalés (18/11).
  - Région dans `Dim_Commune` et vue d'agrégation régionale `V_Fourchette_Region` (16/11).
  - Réparation d'une régression de fusion : deux travaux fusionnés le même jour se contredisaient (`indicateurs_culture` renvoyait 4 valeurs, `faits.py` en attendait 3) ; corrigé par la PR #93 (30/11).
  - Restitution : `restitution.py` et `docs/restitution-sprint1.md` (30/11).
- En cours / non fait :
  - Contrôle de couverture des séries : en cours sur une branche.
  - Séries disponibles pour une seule commune (Reims) et un seul horizon (2041-2050) : 26 faits seulement, par choix.
  - Blé tendre et tournesol : seuils encore ouverts, non traités dans les faits.
  - `gel_dormance` de la vigne à NULL : fenêtre à cheval sur deux années, la moyenne groupe encore par année civile.

**👥 Intégration commune**
- Base MySQL chargeable de bout en bout par les scripts `sql/01` à `sql/05`, dans cet ordre. Le branchement de l'application web sur cette base : `[à compléter par le pôle DEV]`

## 3. Démonstration
- Ce qui a été montré : `[à compléter après la revue]` (prévu côté DATA : chargement des scripts SQL, `python faits.py`, `python restitution.py`, vérification à la main du gel de la vigne dans le CSV)
- Retour / remarques : `[à compléter après la revue]`

## 4. Obstacles & décisions
- Obstacles rencontrés :
  - Régression de fusion du 25/11 (voir section 2), détectée et corrigée sur une branche dédiée.
  - Plan gratuit AlwaysData sans connexion MySQL distante.
  - `[à compléter par le pôle DEV]`
- Décisions prises :
  - Ne traiter dans les faits que les cultures dont tous les seuils sont sourcés (maïs grain, vigne).
  - Un indicateur non calculable s'écrit NULL, jamais 0.
  - Livrer les faits au déploiement sous forme de fichier SQL plutôt que par connexion directe.

## 5. Indicateurs
- Avancement vs prévu : `[à compléter en équipe]`
- 🌱 Usage IA sur le sprint : voir `docs/JOURNAL-IA.md`. Budget de l'équipe : 15 dollars sur le compte API fourni, dont seul un test de clé est mesuré (56 tokens). La quasi-totalité des usages est passée par claude.ai, qui n'expose pas les tokens : **non mesurable en tokens**.

## 6. Plan du prochain sprint
- Priorités :
  - DATA : terminer le contrôle de couverture des séries ; obtenir des séries pour d'autres communes et pour l'horizon de référence ; trancher les seuils du blé et du tournesol ; calculer les fenêtres à cheval sur deux années par campagne agricole.
  - DEV : `[à compléter par le pôle DEV]`
- Répartition DEV / DATA : `[à compléter en équipe]`

## 7. Point d'équipe
- Ce qui a bien marché : `[à compléter en équipe]`
- À améliorer (collaboration, méthode) : `[à compléter en équipe]`
