# J4 — Issue #100 : comptes et sécurité

## Installation sur une base existante

1. Sauvegarder la base. Vérifier la présence de `Compte`, `Session_Visiteur` et `Favori` (script `sql/03`).
2. Importer **une seule fois** `sql/06-authentification.sql` dans la base sélectionnée (phpMyAdmin local, puis AlwaysData). Il ajoute une clé étrangère nullable à `Session_Visiteur` et crée `Auth_Limite`. Il ne supprime aucune donnée. Ne pas relancer `sql/03` sur une base existante : ce script supprime les tables et leurs données. Si une migration a été appliquée partiellement, inspecter les tables avant de poursuivre.
3. `python -m pip install -r requirements.txt` (nouvelle dépendance bcrypt).
4. Générer un secret différent pour chaque environnement : `python -c "import secrets; print(secrets.token_hex(32))"`. Ajouter le résultat au `.env` sous `FLASK_SECRET_KEY`. Ne jamais le committer ni le partager. Tous les workers d'un même environnement doivent partager ce secret. Le changer invalide les cookies existants. Sans secret les routes comptes renvoient 503, les analyses publiques restent disponibles.
5. Ajouter `SESSION_COOKIE_SECURE=0` en local HTTP ; `SESSION_COOKIE_SECURE=1` en production HTTPS. Sur AlwaysData installer les dépendances dans le virtualenv du site, puis redémarrer le WSGI.

## Fonctionnement

- `/connexion` et `/inscription` : compte facultatif par e-mail et mot de passe ; bcrypt (coût 12, 12 caractères minimum et 72 octets maximum à l'inscription). Pas de confirmation par e-mail ni de récupération de mot de passe dans ce lot.
- `/compte` : informations réelles, modification d'adresse après vérification du mot de passe, export JSON (sans empreinte), suppression après confirmation et vérification du mot de passe.
- Session : UUID aléatoire dans un cookie Flask signé (HttpOnly, SameSite=Lax, Secure en production). Association serveur à `Compte`, expiration fixe à 30 jours, révocation au logout, nouvelle session lors d'une connexion. Suppression du compte en cascade pour les sessions et favoris. Le cookie contient également le jeton CSRF, aucun e-mail ni mot de passe. Les visiteurs non connectés ne reçoivent pas de ligne `Session_Visiteur` dans ce lot.
- Toutes les opérations de compte modifiant l'état sont POST et protégées par CSRF. Les routes compte utilisent exclusivement l'identifiant issu de la session serveur, jamais un identifiant fourni par le formulaire.
- Limite partagée en base : 10 tentatives par fenêtre de 15 minutes par adresse réseau pseudonymisée (HMAC avec le secret). Les fenêtres expirées sont purgées à la prochaine tentative. Vérifier sur AlwaysData que `remote_addr` correspond à la bonne adresse ; aucun en-tête proxy fourni par le client n'est considéré fiable. Une IP partagée peut entraîner un blocage collectif temporaire. Cette limite est une protection de base, pas une protection complète contre les attaques distribuées.
- Les requêtes des comptes utilisent des curseurs préparés et des paramètres séparés ; les requêtes applicatives existantes utilisent des paramètres séparés. Les noms de colonnes assemblés dans `controle_seuils.py` viennent exclusivement d'une constante interne, pas d'une entrée HTTP. Les requêtes statiques ne nécessitent pas de paramètres. Aucun module DATA/API modifié.
- Validation côté serveur : code INSEE ASCII de cinq caractères (y compris les codes corses), code culture ASCII de 1 à 20 caractères, e-mail, mot de passe, confirmation, consentement et CSRF. Les champs invalides ne sont pas réinjectés dans les URL d'erreur.
- Les exceptions des comptes sont remplacées par un message générique ; aucune URL d'API, donnée du formulaire, empreinte ou identifiant de session n'est journalisé par ces routes. Le compte authentifié affiche volontairement son propre e-mail. Les journaux d'accès de l'hébergeur (IP, chemin) restent à vérifier ; ne jamais placer des secrets dans les URL ni activer Flask DEBUG en production.

## Tests

Depuis la racine :

```bash
python -m unittest discover -s test -p test_auth.py -v
python -m unittest discover -s test -p test_dev.py -v
python -m unittest discover -s test -p 'test_api*.py' -v
python test/test_indicateurs.py
```

Les tests web simulent MySQL et le réseau ; bcrypt est réellement exécuté. À valider en local puis sur AlwaysData : inscription avec un compte jetable, mauvais mot de passe, connexion, accès à /compte, modification d'adresse, export JSON, déconnexion, nouvelle connexion, suppression. Dans phpMyAdmin vérifier que les lignes `Compte` contiennent une empreinte bcrypt (`$2b$...`), que les sessions expirées/refusées ne permettent pas d'accéder au compte et que la suppression se fait en cascade. Ne pas publier de captures contenant des identifiants réels ou des empreintes.

## Reste hors de ce lot

Historique d'analyses, interface de favoris, téléchargements d'analyses, préférences et récupération/confirmation d'e-mail : non développés. Aucun compteur fictif n'est affiché. Les analyses restent accessibles sans compte. Les mentions légales et données personnelles complètes (contact UPEC à valider), le choix de cookie anonyme et la tâche de purge planifiée RGPD (sessions expirées, compte inactif avec avertissement selon le document de conception) restent à valider avec l'équipe. Pour la purge des sessions expirées, la commande SQL `DELETE FROM Session_Visiteur WHERE date_expiration <= UTC_TIMESTAMP();` est compatible avec les clés étrangères ; la planifier côté AlwaysData après validation collective. Ne pas supprimer automatiquement les comptes sans la procédure d'avertissement prévue.
