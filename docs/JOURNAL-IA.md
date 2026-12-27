# 📓 Journal d'usage de l'IA — Équipe `9`

> **SAÉ 3.01 « Climat & Cultures »** — à tenir **au fil de l'eau**, versionné dans le dépôt Git, annexé au livrable final.
> Membres : 

 `[Sabiledine BOUAFIA]`  
 `[Remy CHAMBI LEBLANC]`  
 `[Adrien CREPIEUX]`  
 `[Sebastien MARDAUS]`  
 `[Rakul PARIMELALAGAN]`  
 `[Dharun SINOUVASSANE]`  

## Rappel express des règles
- L'IA est un **copilote, pas un sous-traitant**. 🔑 *« Si tu ne peux pas l'expliquer, tu ne peux pas le rendre. »*
- **Tout outil est autorisé** (Claude fourni, ChatGPT, Gemini, Copilot…) — **à condition d'être déclaré**.
- **Une ligne par usage significatif** (code/requête/texte intégré, debug qui change la solution, choix orienté, tests, refactor).
- **Nominatif** : chaque ligne identifie son auteur.
- **Jamais** de données personnelles dans les prompts.
- La colonne **Justification** est le cœur : *pourquoi* + ce que vous avez **vérifié / corrigé / testé**.

---

## ⌨️ Déclaration permanente — assistants ambiants

> **À remplir en J0, une fois pour toutes.** Un assistant d'autocomplétion (Copilot, Tabnine, IA intégrée à l'IDE…) produit des suggestions **en continu** : impossible de les journaliser une par une. On le déclare donc **globalement** ici.
> ⚠️ La règle d'or continue de s'appliquer : ce que vous intégrez, vous devez savoir l'expliquer.

| Équipier | Outil ambiant utilisé | Où (IDE / éditeur) | Depuis quand |
|---|---|---|---|
| MARDAUS | Claude | VS Code | 09/09/2026 |
| PARIMELALAGAN | Claude | VS Code | 09/09/2026 |
| SINOUVASSANE | Claude | VS Code| 09/09/2026|
| CREPIEUX | Claude | VS Code | 09/09/2026 |
| BOUAFIA | Claude | VS Code | 09/09/2026 |
| CHAMBI LEBLANC | Claude | VS Code | 09/09/2026 |

*Aucun assistant ambiant utilisé ? Écrivez-le explicitement : « Aucun » — une case vide n'est pas une déclaration.*

### Outils utilisés par l’équipe

- **Claude** : assistance à la recherche, à la compréhension des indicateurs agroclimatiques, à la rédaction, à la génération de tests et au débogage. Les réponses ont été vérifiées, corrigées ou testées avant leur intégration.
- **Visual Studio Code (VS Code)** : écriture, modification et exécution du code Python, ainsi que consultation des fichiers du projet.
- **GitHub** : hébergement et versionnement du code, des données et de la documentation, avec suivi des modifications.
- **Discord** : communication entre les membres de l’équipe et coordination du travail.

Claude est utilisé comme un outil d’assistance et non comme une source d’autorité. Les résultats intégrés au projet sont confrontés aux sources officielles, aux données de l’API ou à des tests indépendants lorsque cela est pertinent.

---

## Critère de sélection des lignes

Une ligne par usage significatif, au sens du gabarit : code, requête ou texte
intégré à un livrable, débogage ayant changé la solution, choix orienté, test,
refactorisation.

**Usages volontairement non journalisés**, parce qu'ils n'ont produit ni
livrable ni décision : questions de vocabulaire, demandes d'organisation du
travail, reformulations de consignes, aide à l'installation de WampServer et
de phpMyAdmin. Ces échanges ont eu lieu, ils n'ont rien changé au rendu.

---

## Journal

| Date | Équipier | Outil/modèle | Tâche / contexte | Prompt (résumé) | Sortie IA | Gardé/modifié/rejeté | Justification (vérif. / correction / test) | Tokens (≈) |
|---|---|---|---|---|---|---|---|---|
| 08/09 | Dharun | Claude Sonnet 5.5 (claude.ai, compte perso) | C9 : indicateur agro-climatique officiel français | « trouve un indicateur officiel, sa formule, ses seuils, sa période » | réponse complète : somme de températures base 6 du maïs (DRIAS), plafond de Tx à 30 °C, comparaison avec la formule générique | **modifié** | formule recoupée avec la note « Logique des indicateurs » de l'amorçage DATA (même formule) ; date de consultation et rubrique « ce que ça change » corrigées ; réponse raccourcie | non mesurable |
| 08/09 | Dharun | Claude Sonnet 5.5 (claude.ai, compte perso) | C10 : indicateur le plus simple à calculer | « lequel est le plus simple de bout en bout ? » | réponse : le GDD (Tmin/Tmax seulement), confiance moyenne | **modifié** | réponse raccourcie ; question de jugement sans source externe, la conclusion dépend des champs réellement renvoyés par l'API (confiance moyenne conservée) | non mesurable |
| 10/09 | Dharun | Claude Sonnet 5.5 (claude.ai, compte perso) | C5 : ET0 et méthode de repli | « l'API fournit-elle l'ET0 ? sinon quelle méthode avec les seules températures ? » | formule Hargreaves-Samani ; hypothèse « ET0 absente de la Climate API » | **modifié** | hypothèse invalidée ensuite par le test API réel de l'équipe (11/09 : ET0 trouvée sous `_sum`) ; Hargreaves gardé uniquement comme repli ; réponse C5 à corriger dans le cahier | non mesurable |
| 11/09 | Dharun | Claude Sonnet 5.5 (claude.ai, compte perso) | Première liste de communes (grandes villes puis 10 communes rurales agricoles) | « propose des communes agricoles réelles pour vigne, maïs, blé, tournesol » | 10 communes avec code INSEE, coordonnées, altitude issus de recherches web | **rejeté** | valeurs non vérifiées sur l'API Géo ; remplacées par les 16 communes officielles de l'amorçage ; les 10 communes gardées en réserve pour une piste d'enrichissement | non mesurable |
| 14/09 | Rakul |Claude Sonnet 5.5 (claude.ai, compte perso) | Test API Reims, 2 modèles | comparer les deux modèles à partir du CSV | tableau MRI / CMCC | **gardé** | appel réalisé par nous ; 28 jours de gel contre 11. ___ | non mesurable |
| 21/09 | Dharun | Claude Sonnet 5.5 (claude.ai, compte perso) | Vérification des 16 communes officielles (INSEE, lat/lon, altitude) | « comment vérifier ces données ? » | URL `geo.api.gouv.fr/communes?nom=…&fields=nom,code,centre`, méthode min/max Wikipédia pour l'altitude, colonnes de traçabilité | **modifié** | requêtes exécutées par moi pour les 16 communes et comparées au CSV (15 concordantes ; Dijon refait ; signe de la longitude de Brest corrigé) ; altitude de Lille relevée sur Wikipédia (18 à 46 m) ; l'IA n'a fourni aucune valeur retenue | non mesurable |
| 06/10 | Sébastien | Claude Sonnet 5.5 (claude.ai, compte perso) | Traçabilité des seuils | confronter chaque seuil du référentiel à sa source | `sources-seuils.csv`, 62 vérifications | gardé | 12 seuils sont contredits par leur propre source et sont signalés comme tels plutôt que corrigés en silence. | non mesurable |
| 13/10 | Rakul | Claude Sonnet 5.5 (claude.ai, compte perso) | Jeu de séries de test | produire un jeu de test avec résultats attendus | `data/test/`, 2 CSV et un README | modifié | Données issues de notre propre export Open-Meteo, reformaté. Les valeurs attendues avaient d'abord été produites par le module lui-même, donc circulaires ; recalculées le 17/10 par un programme séparé depuis l'export d'origine, les 14 concordent. | non mesurable |
| 17/10 | Rakul | Claude Sonnet 5.5 (claude.ai, compte perso) | Document du schéma | reprendre notre capture et rédiger une légende | `docs/Modele-dimensionnel-en-etoile.pdf` | modifié | Légende raccourcie et réécrite par nous. La mention de `V_Fourchette_Indicateur` (vue SQL, pas une table) a été ajoutée par nous après relecture du schéma. Schéma et document produits par Sébastien. | non mesurable |
| 17/10 | Sébastien | Claude Sonnet 5.5 (claude.ai, compte perso) | Débogage et allègement de `indicateurs.py` | le script affiche `None`, pointe vers un fichier inexistant, et contient trop de commentaires | message d'usage réécrit, fichier de test par défaut, version sans commentaires | gardé | Deux défauts du code produit par l'IA, repérés par nous à l'exécution. Corrections testées depuis deux répertoires. Sortie de la version allégée comparée à celle de la version commentée : identique. Contrepartie acceptée : les références de formules FAO-56 et ARVALIS ne sont plus dans le code. | non mesurable |
| 17/10 | Dharun | claude-haiku-4-5 (API fournie par l'équipe) | Test de la clé API | « Dis bonjour. » (max_tokens=50) | une courte réponse de bienvenue | **gardé** | test technique réussi ; tokens relevés avec `reponse.parse().usage` | 56 (13 entrée + 43 sortie) |
| 25/11 | Dharun | Claude Sonnet 5.5 (claude.ai, compte perso) | Ticket #77 : moyenner les indicateurs sur les années de l'horizon (indicateurs.py) | « aide-moi à faire le ticket #77 » (texte du ticket collé) | fonctions par_annee et moyenne_sur_annees, indicateurs_culture qui renvoie (indicateur, valeur, unité, nb_annees), verdict sur la moyenne, 3 tests | **gardé** (une ligne de test existant adaptée : déballage à 4 valeurs) | patch appliqué sur une branche, python3 test/test_indicateurs.py relancé par moi : 19 / 19 ; relu avec git diff ; sur le jeu de 2049 (1 année), valeurs inchangées et nb_annees = 1, comme annoncé dans le ticket ; limite signalée à Sebastien : fenêtres à cheval regroupées par année civile, pas par campagne | non mesurable |
| 30/11 | Dharun | Claude Sonnet 5.5 (claude.ai, compte personnel) | Ticket couverture des données (indicateurs.py) | Utilisation ponctuelle de l'IA pour clarifier certains points du ticket | Implémentation de la couverture minimale des données pour les indicateurs de gel, d'échaudage, de cumul de pluie, de bilan hydrique et de degrés-jours. Gestion des données manquantes, ajout de 11 tests et rédaction du README du jeu de tests. | Conservé | Fonctionnalités intégrées au code, seuil fixé à 0,68 et limites de la méthode documentées. Vérification finale des tests : 38/38 réussis. | Non mesurable |
| 19/12 | Sabiledine | Claude Haiku 5.5 (claude.ai, compte perso) | #139 : page Informations (couples dont la culture devient viable ou cesse de l'être) | « construis la page Informations à partir des faits en base » | `dev/informations.py`, `templates/informations.html`, correctif du décompte du périmètre | **modifié** | mentions légales ajoutées par l'IA hors périmètre de #139 : retirées ; chiffres relus contre la base (7 deviennent viables, 0 cessent, 5 discordants sur 64 couples, 94 gdd d'écart moyen) | ~150 000 |
| 19/12 | Sabiledine | Claude Haiku 5.5 (claude.ai, compte perso) | #150 : RGPD (pages légales, cookies, purge) | « pages légales, durées de conservation et purge des sessions et des limites de connexion » | `dev/legal.py`, gabarits, `purge_rgpd.py`, `test/test_rgpd.py`, `docs/rgpd-j4.md` | **modifié** | adresse de contact lue dans `CONTACT_RGPD` (variable d'environnement, jamais dans Git) ; purge lancée en SSH sur le serveur (« 0 session(s) et 1 fenêtre(s) supprimée(s) ») ; durées de conservation des comptes inactifs : seulement listées, pas de purge ni d'e-mail d'avertissement | ~200 000 |
| 19/12 | Sabiledine | Claude Haiku 5.5 (claude.ai, compte perso) | #153 : déploiement sur AlwaysData | « guide pas à pas du déploiement, `.env`, HTTPS, tâche planifiée » | procédure, commandes SSH, zip des seuls fichiers d'exécution | **modifié** | commandes exécutées par moi sur le serveur ; `FLASK_SECRET_KEY` générée sur le serveur sans l'afficher ; HTTPS vérifié (redirection 301) ; drapeaux du cookie vérifiés dans le navigateur ; logs contrôlés (aucun e-mail, hash ni secret) ; la sauvegarde avait été faite après les migrations, ce qui a été corrigé dans le commentaire de l'issue | non mesurable |
| 19/12 | Sabiledine | Claude Haiku 5.5 (claude.ai, compte perso) | #140 : favoris (ajout, relance, retrait) | « commune + culture en favori, par compte, sans quitter la page » | `dev/favoris.py`, routes, `static/js/favoris.js`, `sql/08-favori-unique.sql`, 20 tests | **modifié** | l'IA avait annoncé « aucune migration » alors que `Favori` n'avait pas de clé unique : `sql/08` ajouté, DATA prévenu, importé ; comportement vérifié dans un vrai navigateur (le bouton bascule sans changer de page) ; accès toujours filtré par compte, testé avec deux comptes | ~250 000 |
| 20/12 | Sabiledine | Claude Haiku 5.5 (claude.ai, compte personnel) | Tickets #145 et #146 : identité visuelle et harmonisation des interfaces (CSS, templates) | « J'aimerais pouvoir avancer sur l'uniformisation du CSS dans ce projet »| Variables CSS communes dans style.css reprises par les feuilles de page, macro Jinja `entete_page` pour l'en-tête des pages, icône du site, test_css.py (3 tests) | **gardé** (changement de libellé sur la page Informations **rejeté**, correctif du lanceur de tests ajouté) | python lancer_tests.py relancé par moi, 25 suites OK ; contrôle axe-core à 0 violation ; HTML avant/après comparé sur 4 pages ; site ouvert en local avant le push | ≈ 250 000 (estimation, non mesuré) |





---

## 🌱 Synthèse environnementale (à compléter pour le rendu final)

> Méthode et exemple de calcul : voir `17-poc-empreinte-ia.py`. Manier avec **esprit critique** (forte incertitude).

- **Total tokens** sur le projet : non mesurable pour les usages via claude.ai ; mesuré sur le compte API fourni : 56 (entrée : 13 / sortie : 43)
- **Énergie estimée** : non calculable, voir le périmètre ci-dessous.
- **CO₂e estimé** : non calculable, pour la même raison.
- **Équivalence parlante** : sans objet, faute de volume mesurable.
- **Hypothèses retenues** : `[Wh/1k tokens, intensité carbone du réseau, modèle…]`
- **Périmètre de la mesure** : mes usages via claude.ai n'exposent pas les tokens (non mesurables) ; seul le test de la clé du compte API fourni (claude-haiku-4-5) est mesuré : 56 tokens (13 entrée + 43 sortie).
  > ℹ️ La colonne **Tokens** n'est renseignable que pour le compte API fourni. Un usage sur ChatGPT, Gemini ou Copilot n'expose pas ses tokens : **écrivez « non mesurable »** dans la colonne et dites-le ici. Annoncer ce qu'on n'a **pas** pu mesurer fait partie d'une mesure honnête — c'est valorisé, pas pénalisé.
- **Discussion de l'incertitude** : `[pourquoi ces chiffres varient d'un facteur ~10 ?]`
- **Regard coût/bénéfice** : `[cet usage de l'IA en valait-il la peine ? où aurait-on pu être plus sobre ?]`
