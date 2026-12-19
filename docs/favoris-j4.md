# J4 — Issue #140 : favoris

Un compte enregistre une analyse (commune × culture) depuis la page des résultats, la retrouve dans Mon espace, la relance ou la retire. Sans compte, la page des résultats invite à se connecter.

## Mise en service sur une base existante

Importer **une seule fois** `sql/08-favori-unique.sql` (phpMyAdmin). Il supprime d'éventuels doublons puis ajoute la contrainte d'unicité `uq_favori_compte`. Sans lui, l'application empêche déjà les doublons en vérifiant avant d'insérer, mais deux clics simultanés pourraient en créer un. Retour en arrière : `ALTER TABLE Favori DROP INDEX uq_favori_compte;`. La table `Favori` appartient au pôle DATA : le prévenir avant l'import sur la base partagée.

## Les 10 cases de l'issue

| Case | Où |
|---|---|
| Exploiter la table `Favori` | `dev/favoris.py` : `lister`, `existe`, `ajouter`, `retirer` |
| Bouton commune × culture | `templates/evaluation.html`, route `POST /favoris/ajouter` |
| Bouton selon l'état | « ☆ Ajouter aux favoris » ou « ★ Dans vos favoris · Retirer » (`favoris.existe`). Le clic ne quitte pas la page : `static/js/favoris.js` envoie la demande en JSON et change le bouton sur place. Sans JavaScript, le formulaire ramène à la liste des favoris. |
| Favoris dans la page Compte | `templates/compte.html`, section `#favoris`, tout en bas de la page |
| Supprimer un favori | `POST /favoris/retirer`, depuis les résultats ou Mon espace |
| Relancer une analyse favorite | bouton « Relancer l'analyse » : `POST /evaluation` |
| Empêcher les doublons | vérification avant insertion, et `sql/08` en second rempart |
| Accès limité à ses favoris | l'identifiant du compte vient de la session, jamais du formulaire ; toutes les requêtes filtrent sur `id_compte` |
| Utilisateurs non connectés | redirection vers la connexion, message sur la page des résultats, aucun cookie posé |
| Export et suppression | l'export contient les favoris ; `ON DELETE CASCADE` les supprime avec le compte |

Les routes exigent le jeton CSRF, refusent toute commune ou culture non valide avant d'interroger la base, et ne renvoient jamais le détail d'une erreur SQL. La page « Données personnelles » a été mise à jour (tableau des données, section favoris).

## Vérification

`python lancer_tests.py` : routes, réponses JSON, droits, SQL simulé, logique JavaScript du bouton et parcours complet (ajout, doublon, déconnexion/reconnexion, retrait, deux comptes, suppression du compte). Le comportement du bouton a été vérifié dans un navigateur (aucune navigation, bouton et lien mis à jour). Les requêtes n'ont pas été exécutées contre un vrai MySQL : à essayer en ligne avec un compte jetable.
