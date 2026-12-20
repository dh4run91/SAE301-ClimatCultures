# Tests du jalon 4 (issue #152)

Résultats du 19 décembre 2026. Une commande lance toutes les suites, sans MySQL ni réseau :

```
python lancer_tests.py
```

Résultat : 25 suites en succès, 387 tests, aucun ignoré. Aucune régression détectée. Node est facultatif : sans lui, les 2 suites JavaScript sont signalées « IGNORÉ ». Une suite seule : `PYTHONPATH=. python -m unittest discover -s test -p test_routes.py -v`.

## Suites

| Pôle | Suite | Tests |
|---|---|---|
| DATA | indicateurs | 84 |
| DATA | sources des seuils (`controle_seuils.py`) | contrôle |
| DEV | application et client, explorer, lecture explorer, données climatiques, analyse régionale, présentation des évaluations, page Informations | 15, 7, 10, 8, 11, 11, 11 |
| DEV | routes (20 routes, base coupée, avec et sans compte), formulaires invalides, parcours de bout en bout | 10, 17, 7 |
| DEV | démonstration : cas qui cassent (erreurs sans trace technique, double clic, base vide ou coupée) | 8 |
| DEV | accessibilité de base et navigation (lien d'évitement, libellés, page courante, liens morts, redirections) | 10 |
| DEV | export CSV des résultats (évaluation et analyse régionale) | 18 |
| DEV | cache navigateur des fichiers statiques | 3 |
| DEV | page d'accueil | 11 |
| DEV | identité visuelle (variables CSS communes) | 3 |
| DEV | explorer, données climatiques et favoris en JavaScript | 10, 7, 2 |
| API | client, cache, pannes, incohérences | 46 |
| AUTH | authentification, favoris, requêtes SQL des comptes et des favoris | 16, 20, 21 |
| RGPD | pages légales, cookies, purge | 21 |

`test_routes.py` échoue si une route est ajoutée sans test. `test_comptes_sql.py` exécute le vrai code de `dev/comptes.py` contre une connexion simulée (couverture de ce fichier : 49 % avant, 96 % après) et vérifie qu'aucune requête n'est construite par concaténation. Couverture de `app.py` et `dev/` : 91 % des lignes.

## Limites

- **Pas de vrai MySQL.** Les tests ne voient pas une table manquante, une colonne en retard ou un seuil périmé, comme sur AlwaysData avant le rechargement. `verifier_informations.py` contrôle la base réelle après chaque chargement.
- **Pas d'appel réel à Open-Meteo.** Les pannes sont simulées.
- **Pas de navigateur dans la suite.** Ni mise en page, ni contraste, ni clavier réel (contrôlés à la main avec axe-core : `docs/accessibilite-j4.md`). Les tests JavaScript portent sur la logique.
- **Parcours de bout en bout simulé** : routes, formulaires et sessions réels, comptes gardés en mémoire.
- **Historique** non testé : il n'existe pas (#143). Les favoris sont testés (routes, droits, SQL simulé, parcours), mais pas contre un vrai MySQL : `sql/08` et les requêtes sont à essayer sur AlwaysData.
- **`dev/cache_cli.py`** (46 %) et `comparer_faits.py` (demande Git) ne sont pas lancés.
- **À vérifier à la main sur le site déployé** : `/informations`, inscription, export, modification et suppression d'un compte jetable, pages légales, flags du cookie de session.
