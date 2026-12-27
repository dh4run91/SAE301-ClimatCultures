# Plan de continuité de l'équipe

**SAÉ 3.01 « Climat & Cultures » — Équipe 9**
**Version 1 — 01/12/2026, sprint 1**

## 1. Objet

Ce document répond à une seule question : si un membre de l'équipe devient
indisponible, l'équipe peut-elle continuer ? Il recense les rôles, les
suppléances, les accès, et les points où une seule personne bloquerait le
projet.

Il est à relire à chaque jalon.

## 2. Rôles et suppléance

| Pôle | Équipier | GitHub | Rôle principal | Qui peut reprendre |
|---|---|---|---|---|
| DATA | Sebastien MARDAUS | `undershades` | Module de calcul, table de faits, export SQL, restitution | Rakul PARIMELALAGAN sur le module, personne sur l'export SQL |
| DATA | Rakul PARIMELALAGAN | `Rakul07` | Sourçage des seuils, opérateurs de comparaison, moyenne pluriannuelle | Sebastien MARDAUS |
| DATA | Dharun SINOUVASSANE | `dh4run91` | Rangement du dépôt, contrôle de couverture des données | Sebastien MARDAUS |
| DEV | Sabiledine BOUAFIA | `sabiledine` | Client API Open-Meteo | Adrien CREPIEUX |
| DEV | Adrien CREPIEUX | `ThunderJoy61` | Application Flask, intégration du module DATA | Sabiledine BOUAFIA |
| DEV | Remy CHAMBI LEBLANC | aucun commit à ce jour | rôle à définir au sprint 2 | Adrien CREPIEUX |

**Participation observée sur le sprint 1**, du 13/11 au 01/12, mesurée dans
l'historique Git :

| Équipier | Commits |
|---|---|
| Sebastien MARDAUS | 16 |
| Dharun SINOUVASSANE | 12 |
| Rakul PARIMELALAGAN | 12 |
| Adrien CREPIEUX | 6 |
| Sabiledine BOUAFIA | 4 |
| Remy CHAMBI LEBLANC | 0 |

Sur l'ensemble du projet, Remy CHAMBI LEBLANC n'a aucun commit à son nom. Le
constat est factuel et sert à dimensionner la suppléance, pas à sanctionner.

## 3. Accès et points uniques de défaillance

| Accès | Détenteur | Second détenteur | Risque si indisponible |
|---|---|---|---|
| Dépôt GitHub `sae301-climatcultures` | compte `dh4run91` (propriétaire) | `Sébastien Mardaus` | **Élevé** : personne d'autre ne peut gérer les droits, les branches protégées ou les réglages |
| Compte AlwaysData | `Équipe` | `Équipe` | **Élevé** : sans lui, ni base ni application déployée |
| Mot de passe de la base MySQL | `Équipe` | `Équipe` | Moyen : la base est rechargeable avec les cinq scripts SQL |
| Clé d'API fournie par l'enseignant | `Équipe` | `Équipe` | Faible : seul le script d'empreinte l'utilise |

**Mesures décidées :**

- Au moins **deux personnes** doivent détenir chaque accès. À compléter avant
  le jalon 4.
- Les mots de passe ne circulent **jamais** dans une archive ni dans un message.
  Le fichier `.env` est ignoré par Git et le dépôt contient un `.env.example`
  avec les clés vides.
- Le mot de passe de la base a été changé le `28/11/2026` après avoir circulé dans
  une archive de travail.

## 4. Comment reprendre le travail de quelqu'un

Tout ce qui est nécessaire pour reprendre est versionné dans le dépôt. Aucune
connaissance ne vit uniquement dans la tête d'une personne.

| Pour reprendre | Lire | Vérifier que ça tourne |
|---|---|---|
| Le module de calcul | `README.md`, commentaires de `indicateurs.py` | `python test/test_indicateurs.py` doit donner un bilan `N / N` |
| La concordance des seuils | `data/sources-seuils.csv`, `data/referentiel-cultures-v2.csv` | `python controle_seuils.py` doit annoncer que les sources concordent (10 cultures, 80 valeurs) |
| La table de faits | `faits.py`, `sql/01` à `sql/05` | `python faits.py` doit afficher 26 lignes |
| Le chargement de la base | `docs/deploiement-alwaysdata.md` | les sept comptages de la section 4 |
| L'échange entre les deux pôles | `docs/CONTRAT-INTERFACE.md` | la section 5 donne les signatures réelles des fonctions |
| L'application | `app.py`, `dev/analyse.py`, `dev/database.py` | `python -m unittest discover -s test -p test_dev.py` |
| Les décisions prises | `docs/BACKLOG.md`, `docs/TRAME-REVUE-SPRINT.md`, les issues GitHub | |

## 5. Communication

- **Canal principal :** Discord, salon de l'équipe.
- **Délai de réponse attendu :** `2/3h`.
- **Sans réponse pendant `2 jours` :** le pôle concerné
  prévient l'équipe, reprend la tâche et l'indique dans la fiche de revue de
  sprint, pour que la reprise soit tracée.
- **Suivi des tâches :** les issues GitHub. Toute tâche reprise par quelqu'un
  d'autre est commentée dans son issue, avec la date et la raison.

## 6. Risques identifiés et mesures

| Risque | Probabilité | Mesure |
|---|---|---|
| Un membre ne contribue pas | **avérée**, deux membres sans commit sur le sprint | Suppléance nommée en section 2, tâches reprises et tracées dans les issues |
| La chaîne DATA repose sur une seule personne | élevée | `faits.py`, `sql/05` et `restitution.py` sont documentés et testés, n'importe qui peut les relancer |
| Perte d'un accès unique | élevée | Doubler les détenteurs avant le jalon 4, section 3 |
| Un secret part dans le dépôt ou dans l'archive | moyenne | `.gitignore` couvre `.env`, l'archive est faite depuis un clone neuf et non depuis un dossier de travail |
| Le déploiement casse avant un rendu | moyenne | Procédure reproductible dans `docs/deploiement-alwaysdata.md`, la base se recharge en cinq imports |
| Divergence entre le code et la base | moyenne | `controle_seuils.py` compare le CSV et le SQL sur les dix cultures, et le module sur les quatre du MVP, à chaque exécution |

## 7. Révision

| Version | Date | Auteur | Objet |
|---|---|---|---|
| 1 | 01/12/2026 | Équipe 9 | Création au sprint 1 |
