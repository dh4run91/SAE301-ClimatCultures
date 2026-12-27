# Revue de sprint — Équipe `9` — Sprint n° `2`

- **Période :** du 1er au 20 décembre 2026
- **Date de la revue :** 20/12/2026
- **Présents :** toute l'équipe (six membres)
- Équipe : pôle DATA, Sebastien MARDAUS, Rakul PARIMELALAGAN, Dharun SINOUVASSANE ; pôle DEV, Sabiledine BOUAFIA, Adrien CREPIEUX, Remy CHAMBI LEBLANC.

## 1. Objectifs prévus pour ce sprint
- DEV : client Open-Meteo plus robuste (#99), comptes (#100), écrans Explorer (#136), Données climatiques (#137) et Analyse régionale (#138), incertitudes (#105, #141), page Informations (#139), RGPD (#150), tests (#152), déploiement (#153), favoris (#140), démonstration sans filet (#108), accessibilité et responsive (#104, #148), export CSV (#144), navigation (#147). En bonus : accueil (#142), identité visuelle et harmonisation (#145, #146), historique (#143), performances (#151), animations (#149).
- DATA : seuils du blé tendre et du tournesol pour passer à quatre cultures (#96), contrôle qualité des séries (#101), décalage des zones de culture d'ici 2050 (#106), courbes d'évolution (#103), mesures RGPD (#107), cohérence de la restitution (#117, #126).

## 2. Réalisé

**Pôle DEV**
- Fait :
  - Client Open-Meteo renforcé (#99) : validation des réponses, gestion des erreurs, délais et quotas, cache amélioré.
  - Corrections (#113, #123, #134) : tournesol pris en charge, valeurs manquantes jamais remplacées par un zéro, cas de Briançon (température minimale supérieure à la maximale) neutralisé sans inventer de valeur.
  - Comptes (#100) : connexion, inscription facultative, espace compte, mots de passe hachés (bcrypt), sessions côté serveur, protection CSRF, export et suppression du compte.
  - Explorer (#136) : carte interactive (MapLibre, mode SVG léger), filtres, détail par commune.
  - Données climatiques (#137) : séries d'une commune pour les deux modèles et horizons, graphiques ECharts.
  - Évaluation et incertitudes (#105, #141) : fourchettes entre modèles, seuil de maturité thermique, divergences signalées, jamais de moyenne unique.
  - Analyse régionale (#138) : synthèse par région, horizon et culture, matrice communes × cultures.
  - Page Informations : 7 couples commune × culture deviennent viables sur 64 (#139).
  - RGPD : pages légales, cookie de session, purge quotidienne (#150). Détail : `docs/rgpd-j4.md`.
  - Tests : 25 suites, 384 tests, sans MySQL ni réseau (#152). Détail : `docs/tests-j4.md`.
  - Déploiement AlwaysData : HTTPS, `.env`, tâche de purge, mise à jour finale du 20/12 (#153).
  - Favoris (#140) et démonstration sans filet, 18 contrôles sur le serveur (#108).
  - Accessibilité et responsive : axe-core à 0 violation à 1280 px et 375 px (#104, #148). Export CSV (#144). Navigation (#147).
  - (bonus) Accueil (#142), identité visuelle et harmonisation (#145, #146).
  - Mesures sur AlwaysData : 3,0 s à froid, 2,2 s avec le cache.
  - Démonstration répétée le 20/12/2026, pendant la revue : quelques requêtes et toutes les pages (#108).
- En cours / non fait :
  - (bonus) Historique (#143) non fait ; performances (#151) : mesures faites, pas d'optimisation ; animations (#149) abandonnées.
  - Comptes inactifs : listés par `purge_rgpd.py`, ni purge ni e-mail d'avertissement.

**Pôle DATA**
- Fait :
  - Quatre cultures (#96) : blé tendre d'hiver et tournesol rejoignent le maïs grain et la vigne.
  - Seuils tracés : `data/sources-seuils.csv`, 101 lignes sourcées (55 confirmées, 11 compatibles, 16 à revoir, 18 non sourcées, 1 sans objet). `controle_seuils.py` : 80 valeurs comparées sur 10 cultures, les sources concordent.
  - Base en étoile chargée : 1600 faits, 16 communes, 10 régions, 10 cultures, 2 horizons, 2 modèles, 17 fenêtres de calcul.
  - Contrôle qualité (#101) : `qualite.py` écarte les valeurs impossibles et les séries constantes de cinq jours ou plus.
  - Fenêtres sur deux années civiles traitées par campagne agricole (`nb_annees` porté sur chaque fait).
  - Décalage des zones de culture d'ici 2050 (#106) : `livrables/decalage-zones-2050.csv`, 128 lignes, 19 verdicts qui changent (tous vers « viable »), 10 lignes discordantes entre modèles signalées.
  - Courbes d'évolution (#103) : `livrables/evolution-gdd.csv` et `.svg`, vigne à Reims, rupture d'axe visible pour 2021–2040.
  - Mesures RGPD (#107) : `sql/07-purge-rgpd.sql` et son test `sql/07b`, exécuté le 18/12, annulé par `ROLLBACK`. Détail : `docs/CONCEPTION-RGPD.md`.
  - Restitution régénérée après le rechargement des faits sur dix ans (#117, #126). Garde-fou : `faits.py` refuse `--ecrire` et `--sql`.
  - Tests du module : 84 tests (`test/test_indicateurs.py`).
- En cours / non fait :
  - `altitude_m` : altitude de la ville et non de la maille de l'API, sauf pour Reims.
  - Le verdict ne repose que sur les degrés-jours. Les autres indicateurs sont calculés et affichés, mais n'entrent pas dans la décision.
  - 18 seuils non sourcés et 16 à revoir, signalés comme tels.
  - Un seul scénario d'émissions (approximativement RCP 8.5) et deux modèles ; années 2021–2040 non téléchargées, la coupure est affichée.

**Intégration commune :** site déployé sur https://saeclimatcultures.alwaysdata.net/ . Commit de référence `302a96a` du 20/12/2026, fusion de la PR #167 sur `main`.

## 3. Démonstration
- Ce qui a été montré : quelques requêtes et toutes les pages. Parcours prévu : `docs/demo-j4.md`.
- Retour / remarques : application ouverte le 20/12 depuis un téléphone, hors du réseau de l'équipe : affichage et navigation corrects, les quatre cultures du périmètre s'affichent avec leur verdict. L'affichage sur tablette n'a pas été vérifié.

## 4. Obstacles & décisions
- Obstacles rencontrés :
  - Plusieurs absences et cas de maladie dans l'équipe pendant le sprint, période difficile : certaines tâches ont été reprises par d'autres ou décalées.
  - Open-Meteo renvoyait parfois des valeurs manquantes ou incohérentes (Briançon), qui faisaient rejeter des séries entières.
  - Une fusion a écrasé des modifications du client API et du README ; elles ont été rétablies après vérification des différences Git.
  - `Favori` n'avait pas de clé unique : corrigé par `sql/08`, après accord de DATA.
  - Sur le plan gratuit d'AlwaysData, le site s'endort après 30 minutes sans visite : la première page demandée ensuite met plus longtemps à s'afficher.
  - Le quota de l'API Open-Meteo a été atteint pendant les mesures du 20/12 : l'application affiche un message d'erreur clair, les communes en cache continuent de fonctionner.
  - Côté DATA, le calcul des verdicts et l'écriture des faits n'appliquaient pas le même filtre qualité (deux chiffres différents pour un même indicateur). Corrigé et couvert par un test.
  - L'historique de `main` a été réécrit par un rebase poussé en force vers le 8 décembre. Le contenu est intact, les tags `jalon-2` et `jalon-3` ont été recréés sur les commits équivalents.
- Décisions prises :
  - Ne jamais remplacer une valeur climatique manquante ou incohérente par une valeur inventée.
  - Afficher les deux modèles et leurs désaccords, sans assimiler une fourchette à un intervalle de confiance. Carte en MapLibre avec rendu SVG de secours (`docs/explorer-j4.md`).
  - Adresse de contact RGPD et clé de session uniquement dans le `.env` du serveur, jamais dans Git.
  - Cookie de session sécurisé (détail : `docs/rgpd-j4.md`).
  - Issues bonus abandonnées ou laissées ouvertes (#149, #151) pour sécuriser d'abord le RGPD, les tests et le déploiement.
  - Côté DATA, peu d'indicateurs justes et expliqués plutôt qu'une liste longue mais approximative.

## 5. Indicateurs
- Avancement vs prévu : DEV, toutes les issues obligatoires du jalon sont réalisées ainsi que les bonus #142, #145 et #146 ; #143, #149 et #151 non faits. DATA : toutes les issues du jalon sont réalisées et fermées (#96, #101, #103, #106, #107, #117, #126) ; le périmètre passe de 2 à 4 cultures, la base de 26 à 1600 faits.
- Usage IA sur le sprint : journal individuel de chaque équipier (`docs/JOURNAL-IA.md`).

## 6. Plan du prochain sprint
- Mise en production finale (J5.1), testée depuis une machine qui n'est pas celle de l'équipe.
- Rapport, guide et journal IA (J5.2).
- Code DEV documenté et testé.
- Côté DATA : reprendre `altitude_m`, sourcer ou retirer les 18 seuils non sourcés, décider si d'autres indicateurs entrent dans le verdict.

## 7. Point d'équipe
- Ce qui a bien marché : la plupart des tâches ont été effectuées, et la communication s'est un peu améliorée par rapport à d'habitude.
- À améliorer : la communication.
- Bilan collectif de la revue : la revue s'est bien passée, malgré un manque de ponctualité de la part de certaines personnes.
