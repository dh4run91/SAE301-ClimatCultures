🔁 Revue de sprint — Équipe 9 — Sprint n° 1
SAÉ 3.01 « Climat & Cultures » — une fiche par revue (J3 et J4). À conserver dans le dépôt Git.

- Période : du 13 au 30 novembre 2026
- Équipe : pôle DATA, Sebastien MARDAUS, Rakul PARIMELALAGAN, Dharun SINOUVASSANE ; pôle DEV, Sabiledine BOUAFIA, Adrien CREPIEUX, Remy CHAMBI LEBLANC.

Sources de cette fiche : historique du dépôt (git log --since=2026-11-13, toutes branches) pour le bilan DATA, complété par le bilan des réalisations DEV pour le rendu J3 (dont les tests locaux du 1er décembre). Ce qui reste à confirmer collectivement est laissé à compléter.
1. Objectifs prévus pour ce sprint
- DATA, d'après les tickets cités dans les commits : écrire les faits dans Fact_Indicateur (#80), moyenner les indicateurs sur les années de l'horizon (#77), sourcer les opérateurs de comparaison des seuils (#75).
- DATA : fournir une restitution simple (tableau) et une requête en étoile sur des données réelles.
- DEV : réaliser l'écran de sélection commune × culture (#86), construire les trois écrans du MVP et leur navigation (#87), intégrer le client Open-Meteo et les modules DATA pour afficher des indicateurs réels (#88), mettre le MVP en ligne sur AlwaysData (#89, tâche commune).
2. Réalisé
💻 Pôle DEV
- Fait :
  - Réalisation de l'application web avec Flask, Jinja2, HTML, CSS et JavaScript, en reprenant le dépôt du pôle DATA et en s'inspirant des maquettes existantes.
  - Trois écrans fonctionnels : accueil, sélection commune × culture et évaluation de la culture, avec navigation et retour à la sélection (#86 et #87).
  - Chargement des 16 communes et des quatre cultures du MVP depuis MySQL, validation des sélections côté serveur et conservation des codes INSEE sur cinq caractères.
  - Intégration du client dev/client_openmeteo.py côté serveur et des modules de calcul et de stockage du pôle DATA, via le format CSV du contrat d'interface (#88).
  - Restitution des indicateurs avec Chart.js, comparaison de la référence 2011-2020 et de la projection 2041-2050 pour les deux modèles climatiques, affichage des fourchettes et du verdict de maturité thermique.
  - Gestion des erreurs, des données non calculables et du cache API ; protection des identifiants par les variables d'environnement.
  - Création et alimentation de la base MySQL sur AlwaysData, préparation des dépendances Python et de la configuration WSGI (#89).
  - Parcours de sélection et affichage des résultats testés en local pour le maïs et la vigne.
- En cours / non fait :
  - Analyse du blé tendre et du tournesol dépendante de la finalisation des calculs par le pôle DATA.
  - Validation collective du choix du CSV dans le contrat d'interface.
  - Les écrans Connexion, Compte, Explorer, Information et Données climatiques sont réservés au jalon 4.
📊 Pôle DATA
- Fait :
  - Faits calculés et testés : 26 lignes de Fact_Indicateur pour Reims, 2041-2050, maïs grain et vigne ; suite de tests à 28 / 28 (25/11 et 30/11).
  - Écriture en base (python faits.py --ecrire, DELETE puis INSERT, rejouable) et export sql/05-insertion-faits.sql pour phpMyAdmin, AlwaysData refusant les connexions MySQL distantes (30/11).
  - Opérateurs de comparaison sourcés par culture : maïs gel <, vigne stress >= (#75, 17/11 et 25/11).
  - Moyenne pluriannuelle des indicateurs, nb_annees renvoyé (#77, 25/11).
  - Seuils J2 tranchés et sourcés pour la vigne, le blé, le maïs et le tournesol, seuils restants signalés (18/11).
  - Région dans Dim_Commune et vue d'agrégation régionale V_Fourchette_Region (16/11).
  - Réparation d'une régression de fusion : deux travaux fusionnés le même jour se contredisaient (indicateurs_culture renvoyait 4 valeurs, faits.py en attendait 3) ; corrigé par la PR #93 (30/11).
  - Restitution : restitution.py et docs/restitution-sprint1.md (30/11).
- En cours / non fait :
  - Contrôle de couverture des séries : en cours sur une branche.
  - Séries disponibles pour une seule commune (Reims) et un seul horizon (2041-2050) : 26 faits seulement, par choix.
  - Blé tendre et tournesol : seuils encore ouverts, non traités dans les faits.
  - gel_dormance de la vigne à NULL : fenêtre à cheval sur deux années, la moyenne groupe encore par année civile.
👥 Intégration commune
- Base MySQL chargeable de bout en bout par les scripts sql/01 à sql/05, dans cet ordre. L'application web est reliée à MySQL et au module DATA : sélection d'une commune et d'une culture, récupération des coordonnées, appel Open-Meteo Climate (ou cache), génération des CSV, calcul des indicateurs, écriture dans Fact_Indicateur, relecture et affichage des résultats. Le parcours a été testé en local avec le maïs et la vigne. Les 26 faits initiaux du bilan DATA correspondent au jeu de démonstration livré, et non à une limite des analyses dynamiques du MVP.
3. Démonstration
- Ce qui a été montré : [à compléter après la revue] (prévu côté DATA : chargement des scripts SQL, python faits.py, python restitution.py, vérification à la main du gel de la vigne dans le CSV ; prévu côté DEV : parcours accueil → sélection → résultats sur le MVP, comparaison des deux horizons et modèles, graphiques et vérification des faits en base).
- Retour / remarques : [à compléter après la revue]
4. Obstacles & décisions
- Obstacles rencontrés :
  - Régression de fusion du 25/11 (voir section 2), détectée et corrigée sur une branche dédiée.
  - Plan gratuit AlwaysData sans connexion MySQL distante.
  - Adaptation du MVP à MySQL plutôt qu'au SQLite du kit du professeur ; nécessité de respecter la casse des noms de tables sous Linux.
  - Intégration de deux modules distincts (client API et calcul DATA), gestion des données manquantes et des séries incomplètes.
- Décisions prises :
  - Ne traiter dans les faits que les cultures dont tous les seuils sont sourcés (maïs grain, vigne).
  - Un indicateur non calculable s'écrit NULL, jamais 0.
  - Livrer les faits au déploiement sous forme de fichier SQL plutôt que par connexion directe.
  - Utiliser Flask et MySQL, conserver les modules DATA existants et développer sur une base MySQL locale avant la mise en ligne.
  - Retenir le CSV comme format d'échange DEV/DATA, conformément au contrat existant (choix à valider collectivement).
  - Limiter le MVP aux trois écrans demandés et utiliser le terme « projection climatique », avec attribution à Open-Meteo.
5. Indicateurs
- Avancement vs prévu : [à compléter en équipe] (issues DEV #86 à #88 implémentées ; pour #89, base importée et configuration de déploiement préparée).
- 🌱 Usage IA sur le sprint : voir docs/JOURNAL-IA.md. Budget de l'équipe : 15 dollars sur le compte API fourni, dont seul un test de clé est mesuré (56 tokens). La quasi-totalité des usages est passée par claude.ai, qui n'expose pas les tokens : non mesurable en tokens. Côté DEV, ChatGPT a également été utilisé pour la génération du squelette Flask, des interfaces, de l'intégration et des tests, ainsi que l'aide au déploiement ; consommation non mesurée, à reporter dans le journal IA.
6. Plan du prochain sprint
- Priorités :
  - DATA : terminer le contrôle de couverture des séries ; obtenir des séries pour d'autres communes et pour l'horizon de référence ; trancher les seuils du blé et du tournesol ; calculer les fenêtres à cheval sur deux années par campagne agricole.
  - DEV : enrichir les écrans du jalon 4 (connexion, compte, exploration, information et données climatiques), intégrer les cultures supplémentaires lorsque DATA les rend disponibles, renforcer la sécurité, la gestion des erreurs API, le cache et les performances, améliorer l'accessibilité et la restitution de l'incertitude entre modèles climatiques.
- Répartition DEV / DATA : [à compléter en équipe]
7. Point d'équipe
- Ce qui a bien marché : [à compléter en équipe] (côté DEV : réutilisation des modules DATA et du schéma MySQL, intégration des résultats dans les trois écrans du MVP).
- À améliorer (collaboration, méthode) : [à compléter en équipe] (pistes DEV : valider plus tôt le contrat d'interface, synchroniser régulièrement les branches et tester l'intégration à chaque évolution des modules).