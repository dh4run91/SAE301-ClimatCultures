# Gestion des données personnelles (J4, issue #150)

Cette note suit les 11 cases de l'issue et le dossier `docs/CONCEPTION-RGPD.md` (version 3). Elle dit pour chaque case ce qui est vérifié dans le code, par quel test, et ce qui reste à contrôler sur AlwaysData.

## Correspondance avec la checklist

| Case de l'issue | État | Où, et comment c'est vérifié |
|---|---|---|
| Vérifier les données réellement collectées | Vérifié | `dev/auth.py`, `dev/comptes.py` : e-mail, empreinte bcrypt, date de création, date de dernière visite, identifiant de session, empreinte HMAC de l'adresse réseau. Rien d'autre. Correspond au tableau de la section 3 du dossier. |
| Ajouter les mentions relatives à la protection des données | Fait | Pages `/mentions-legales` et `/donnees-personnelles` (`dev/legal.py`), liens dans le pied de page |
| Informer l'utilisateur des finalités et durées | Fait | Tableau de la page Données personnelles ; lien « Vos données et vos droits » dans le formulaire de connexion et d'inscription |
| Vérifier la possibilité d'utiliser l'application sans compte | Vérifié | `test_aucun_cookie_sans_compte` : aucune page publique ne pose de cookie ; aucune ligne `Session_Visiteur` sans compte |
| Vérifier l'export des données personnelles | Existant, testé | `/compte/export` (`test_export_prive` dans `test/test_auth.py`). À essayer en ligne avec un compte jetable. |
| Vérifier la modification et la suppression du compte | Existant, testé | `test_modification_champs_et_proprietaire`, `test_suppression_protegee`, `test_reauthentification_obligatoire`. À essayer en ligne avec un compte jetable. |
| Inclure les favoris et l'historique | Partiel, assumé | Les favoris sont dans l'export et partent en cascade avec le compte. L'interface (#140) et l'historique (#143) n'existent pas : c'est écrit sur la page, sans les présenter comme réalisés. À reprendre quand #140 sera fait. |
| Mettre en place la purge des sessions expirées | Script prêt, tâche à créer | `purge_rgpd.py`, testé avec une connexion simulée. La tâche planifiée sur AlwaysData est à créer (procédure plus bas). |
| Appliquer les durées de conservation | Partiel, assumé | Sessions 30 jours (`comptes.ouvrir`), limite de tentatives 15 minutes (`comptes.limiter`). Comptes inactifs 24 mois : le script les compte sans les supprimer, car l'e-mail d'avertissement n'existe pas. |
| Vérifier la configuration des cookies en production | Vérifié dans le code, à contrôler en ligne | `app.py` : HttpOnly, SameSite=Lax, Secure par défaut (désactivé seulement avec `SESSION_COOKIE_SECURE=0`), 30 jours. Testé. |
| Vérifier qu'aucune donnée personnelle inutile n'est journalisée | Vérifié | `test_journaux_sans_donnee_personnelle` contrôle les 18 appels de journalisation de `app.py` et `dev/` : aucun ne cite e-mail, mot de passe, adresse IP ou formulaire. Les journaux de l'hébergeur sont un autre sujet (plus bas). |

## Ce qui reste à faire sur AlwaysData

1. **Contact.** Dans le `.env` du serveur (jamais dans Git), renseigner `CONTACT_RGPD=` avec l'adresse choisie par l'équipe. Tant qu'elle est vide, les pages affichent « en cours de validation ».
2. **Journaux de l'hébergeur.** Par défaut, alwaysdata garde les journaux tant que le compte existe. La durée se règle dans l'administration, menu Avancé > Journaux. Choisir une durée, la régler, puis renseigner `JOURNAUX_CONSERVATION_JOURS=` dans le `.env` pour que la page l'affiche. Sinon la page indique le réglage par défaut.
3. **Cookie en ligne.** Vérifier que `FLASK_SECRET_KEY` est défini et que `SESSION_COOKIE_SECURE=1`. Dans le navigateur, ouvrir la page de connexion puis Outils de développement > Application > Cookies : le cookie `session` doit avoir HttpOnly, Secure et SameSite=Lax.
4. **Adresse vue par l'application.** Depuis un appareil extérieur, faire quelques tentatives de connexion et vérifier que la limite de tentatives se déclenche pour cet appareil et pas pour tous les visiteurs à la fois. Si tous les visiteurs partageaient la même adresse (celle d'un proxy), la limite bloquerait tout le monde.
5. **Test de la purge** `sql/07b-test-purge-rgpd.sql` sur la base AlwaysData, avec l'accord de l'équipe (il est annulé par un `ROLLBACK`).

## Tâche planifiée de purge

Dans l'administration AlwaysData, Avancé > Tâches planifiées > Ajouter une tâche :

- **Commande :** `/home/COMPTE/CHEMIN/venv/bin/python /home/COMPTE/CHEMIN/purge_rgpd.py` (même dossier et même virtualenv que le site ; remplacer `COMPTE` et `CHEMIN`). `source venv/bin/activate` ne fonctionne pas dans ce champ, il faut le chemin complet de l'interpréteur.
- **Fréquence :** une fois par jour, à une heure creuse.
- **E-mail d'erreur :** l'adresse de l'équipe. AlwaysData n'envoie un e-mail que si le code de sortie n'est pas 0.
- Le fichier `.env` doit se trouver à côté de `faits.py`, comme pour le site.

Pour tester une première fois, en SSH dans le dossier du site : `venv/bin/python purge_rgpd.py`. La sortie attendue ressemble à `Purge RGPD : 0 session(s) et 0 fenêtre(s) supprimée(s) ; 0 compte(s) inactif(s) depuis plus de 24 mois, à traiter à la main.` Les journaux de la tâche sont dans `admin/logs/jobs/`.

## Écarts assumés

- La suppression des comptes inactifs n'est pas automatique : elle suppose un e-mail d'avertissement non réalisé. La page le dit.
- Les favoris et l'historique ne sont pas disponibles dans l'interface.
- La limitation du traitement reste une procédure manuelle, sur demande au contact.
- `docs/CONCEPTION-RGPD.md`, sections 8 et 9, dit encore que les deux pages ne sont pas réalisées. À mettre à jour avec le pôle DATA une fois la livraison faite.

## Tests

`PYTHONPATH=. python -m unittest discover -s test -p test_rgpd.py -v` : 21 tests, sans MySQL ni réseau.
