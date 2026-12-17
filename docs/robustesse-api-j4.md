# J4 — Issue #99 : robustesse de l'API, cache et performances

## Périmètre

ClimAgricole conserve le contrat CSV et les fonctions DATA (`faits.py`, `indicateurs.py`). Le client appelle réellement Open-Meteo Climate, sauf si une réponse valide est disponible en cache. Aucun résultat de test n'est utilisé par le site. Aucun changement de schéma MySQL ni de dépendance Python.

## Comportements

| Situation | Comportement |
|---|---|
| Coupure réseau / 5xx | Une nouvelle tentative au maximum si le budget restant le permet ; ensuite page explicite (503). |
| Délai dépassé | Page explicite (504) ; délais connexion 2 s, lecture 5 s, budget d'analyse partagé de 25 s par défaut. |
| HTTP 429 | Pas de nouvelle tentative immédiate ; respect de `Retry-After` (60 s par défaut, plafonné à 7 jours), délai partagé via le cache, réponse 503 avec en-tête Retry-After. Les entrées déjà en cache restent utilisables. |
| 401/403 | Message de configuration sans révéler la clé. Pas de nouvelle tentative ni bascule silencieuse vers l'offre publique. |
| JSON non valide, tableau absent/tronqué, dates manquantes/dupliquées, série requise entièrement NULL, valeurs non finies | Refus de la réponse (502) et pas de mise en cache ni d'écriture partielle des faits. |
| Quelques valeurs NULL | Indication visible dans les résultats, indicateurs dont une donnée nécessaire manque dans la fenêtre marqués non calculables. Pas de mise en cache si les NULL sont la seule anomalie. |
| Température minimale supérieure à la maximale (#134) | Les trois températures de la journée sont neutralisées (`None`, cases CSV vides) ; la date et la pluie restent intactes. Si la série reste exploitable, elle est conservée 24 h en cache, même si d’autres valeurs NULL y figurent. Le compteur et l’avertissement restent actifs sur lecture du cache. |
| Cache corrompu ou expiré | Nouvelle récupération si possible. Pas de valeurs inventées. |
| Cache non inscriptible | Journal technique, analyse possible via l'API sans cache. La commande `check` doit impérativement passer avant démonstration. |
| Analyse concurrente | Verrou non bloquant dans un worker et verrou fichier entre workers lorsque le cache est accessible ; message « autre analyse en cours ». |

Le budget utilise une horloge monotone et est vérifié entre les opérations et les blocs reçus. Il ne constitue pas un timeout dur du processus : la résolution DNS, une lecture réseau bloquante, les calculs et les requêtes MySQL synchrones peuvent dépasser ponctuellement le budget. La limite effective du serveur WSGI doit être vérifiée par mesure sur AlwaysData. `OPENMETEO_BUDGET_SECONDS` permet d'ajuster la valeur entre 5 et 120 s ; augmenter seulement après validation du serveur. Aucun thread de calcul laissé en arrière-plan.

## Cache

`data/cache/` (chemin absolu à partir du projet, indépendant du dossier courant), fichiers JSON gzip, clé SHA-256 des paramètres sans secret, durée de validité 30 jours (24 h pour les séries comportant des inversions neutralisées, #134), budget 8 Mio pour les entrées JSON/gzip, éviction des plus anciennes. Les anciens fichiers du MVP sont réutilisés/migrés si encore valides. Écriture atomique, verrou OS partagé entre workers Linux et Windows. La limite de 8 Mio ne couvre pas les journaux ni les fichiers temporaires résiduels d'un arrêt brutal. Aucun changement aux séries CSV de démonstration. Le cache ne doit jamais être commité.

## Tests automatisés

Depuis la racine, dans l'environnement virtuel du projet :

```bash
python -m pip install -r requirements.txt
python test/test_indicateurs.py
python -m unittest discover -s test -p test_dev.py
python -m unittest discover -s test -p 'test_api*.py'
```

Ne pas lancer une découverte non filtrée : `test/test_cle.py`, fourni par DATA, appelle l'API Anthropic et consomme le budget de l'équipe.

Le test `test_coupure_reseau_reelle_dans_client_simule` simule une coupure au niveau HTTP (Requests), traverse la route Flask, vérifie le message clair, l'absence de fuite de clé et l'absence d'écriture des faits. Les deux tests de parcours complet utilisent des réponses synthétiques explicitement réservées aux tests et une base simulée ; ils vérifient le vrai code CSV/DATA et le cache, pas l'exactitude des projections réelles. Aucun appel réseau dans ces tests.

## Correction des inversions de température (#134)

Le modèle `CMCC_CM2_VHR4` a renvoyé pour Briançon (`05023`), le
24/01/2011, une température minimale de -1,6 °C et une maximale de
-2,2 °C. La validation rejetait alors tout l’horizon 2011–2020.

La neutralisation se fait avant l’export CSV, en accord avec le contrôle
`qualite.controler` du pôle DATA. On ne permute ni ne reconstitue les
valeurs. Les jours sont conservés pour le contrôle de couverture. Les
indicateurs nécessitant une donnée absente dans leur fenêtre restent non
calculables selon la protection DEV existante (#127). Une pluie valide
n'est plus invalidée par cette seule protection si les températures du
jour manquent. Le module DATA conserve ses propres règles de couverture.
Les réponses structurellement incorrectes, les valeurs non finies, les
pluies négatives ou les variables indispensables entièrement manquantes
restent refusées, y compris après neutralisation.

Un marqueur interne en cache liste les dates neutralisées ; il est créé
par le client, contrôlé à la lecture et jamais accepté depuis l’API.
Les journaux indiquent le nombre de jours neutralisés, le modèle, la
période et la première date, sans clé ni URL. La durée de 24 h évite des
appels répétitifs tout en permettant de réessayer les données corrigées.

Vérifier sans réseau ni MySQL :

```bash
python -m unittest discover -s test -p test_api_incoherences.py -v
```

Puis vérifier avec WAMP et `python app.py` : lancer Briançon × vigne,
contrôler l’affichage des résultats et l’avertissement sur les données
manquantes, puis refaire la même analyse. Le journal doit signaler les
inversions lors des appels à froid ; à chaud, viser `appels=0 hits=4`,
avec `valeurs_manquantes` toujours positif si des inversions ont été
neutralisées. Une autre anomalie (hors du périmètre de #134) peut encore
empêcher l’analyse ou la mise en cache d’une série. Ne pas supprimer le
cache existant pour ce test.

Sur AlwaysData, la commande `python -m dev.cache_cli warm 05023` accepte
les séries neutralisées et annonce leurs limites si les quatre entrées
sont présentes. Elle échoue toujours si une série manque réellement.

## Validation sur AlwaysData (à exécuter par l'équipe)

Depuis SSH, dans le dossier contenant `app.py` et avec le virtualenv du site activé (ex. `source .venv/bin/activate`). Ne pas réimporter les scripts SQL.

1. Vérifier les droits et le volume, avec le même utilisateur que le site WSGI :

   ```bash
   python -m dev.cache_cli check
   du -sh data/cache
   ```

   Attendu : `Cache accessible` suivi du chemin. Si échec, vérifier propriétaire et quota puis créer le dossier sous le compte de l'application (`mkdir -p data/cache`, `chmod 700 data/cache`). Ne pas utiliser `chmod 777`.

2. Mesurer à froid puis à chaud une analyse réelle :

   ```bash
   python -m dev.cache_cli benchmark 51454 VIGNE
   ```

   Le benchmark utilise un dossier de cache temporaire isolé (ne purge pas le cache du site), fait les vrais appels API à froid, puis relit quatre entrées à chaud. Il calcule et écrit les faits dans la base configurée, comme le site : choisir une commune/culture de démonstration et éviter l'exécution simultanée avec le site. Il mesure la chaîne `analyse.analyser` (API + CSV + DATA + écritures/lecture MySQL), pas le temps de rendu navigateur. La durée réelle varie avec le réseau et le CPU. Si le cache chaud n'est pas complet, le programme échoue avec un code non nul.

3. Préchauffer les communes de démonstration dans le vrai cache du site, sans écrire les faits :

   ```bash
   python -m dev.cache_cli warm 51454 75056
   ```

   Reims et Paris sont des choix proposés ; ajouter les codes INSEE des communes réellement retenues pour la démonstration. Chaque commune réchauffe les deux horizons et deux modèles. Le programme confirme `Cache vérifié : 4/4 séries` et s'arrête avec un code non nul en cas de problème. Ne pas lancer tous les codes sans vérifier le quota API. Les deux commandes consomment des requêtes réelles lorsqu'il manque des séries.

4. Redémarrer le site depuis Web > Sites, vérifier que les deux communes donnent des indicateurs réels. Relancer une même analyse et contrôler les logs : `appels=0 hits=4`. Le fichier WSGI se trouve normalement dans `~/admin/logs/uwsgi/<id>.log` (voir l'identifiant du site dans l'administration).

5. Compléter le relevé ci-dessous avec les résultats effectifs du serveur. Pour une mesure du temps utilisateur, ouvrir les outils développeur du navigateur, onglet Réseau, mesurer la requête POST `/evaluation` ; une commune non préchauffée peut déclencher quatre appels réels. Ne pas vider le cache de production pour ce test.

| Mesure | Valeur constatée sur AlwaysData |
|---|---|
| Date et commune/culture | À renseigner |
| Écriture cache (`check`) | À vérifier |
| Durée analyse froide | À mesurer |
| Appels froids / nouvelles tentatives | À mesurer |
| Durée analyse chaude | À mesurer |
| Appels chauds / hits | À mesurer (objectif 0 / 4) |
| Taille cache | À mesurer |
| Préchauffage communes de démonstration | À effectuer |

Aucune mesure de production n'a été inventée. Les tests simulés sont réalisés localement ; la validation réseau/MySQL réelle sur AlwaysData reste à effectuer.

## Références

- https://open-meteo.com/en/docs/climate-api (paramètres, modèles, endpoint client avec clé).
- https://help.alwaysdata.com/fr/docs/hebergement-web/langages/python/configuration/ (configuration et logs WSGI).
