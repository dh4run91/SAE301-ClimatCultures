# Navigation entre les écrans (#147)

| Critère de l'issue | État | Preuve |
|---|---|---|
| Menu principal avec toutes les pages | Accueil, Explorer, Données climatiques, Analyse régionale, Informations, Analyser ma commune, Mon espace ou Connexion ; pied de page : mentions légales, données personnelles | `templates/base.html` |
| Page consultée mise en évidence | `aria-current="page"` sur le lien actif, vert et en gras (règle déplacée dans `style.css` : elle n'existait que sur la page Explorer) | `test_accessibilite.py` |
| Navigation selon la connexion | « Connexion » pour un visiteur, « Mon espace » pour un compte connecté ; accès refusé à `/compte` sans compte | `test_accessibilite.py`, `test_auth.py` |
| Liens entre fonctionnalités | résultat → données climatiques de la commune ; analyse régionale → sélection préremplie d'une commune ; compte → favoris et relance | gabarits |
| Retour à une sélection sans perdre ses choix | « Modifier la sélection » et la page d'erreur renvoient vers `/analyser` avec la commune et la culture | `test_demo.py` |
| Redirections après connexion, inscription, déconnexion | connexion et inscription → `/compte` ; déconnexion → accueil ; `/compte` sans compte → `/connexion` ; `GET /evaluation` → `/analyser` | `test_auth.py`, `test_parcours.py`, `test_accessibilite.py` |
| Aucun lien mort ni temporaire | chaque `url_for` désigne une route existante, chaque chemin et chaque ancre locale existe | `test_accessibilite.py` (tous les gabarits) |
| Pages d'erreur avec retour | erreur d'analyse : retour à la sélection ; erreur du compte : retour à l'accueil | `erreur.html`, `erreur_compte.html` |
| Pages accessibles depuis l'accueil | le menu est sur toutes les pages ; contrôle axe-core sans violation sur les trois écrans | `docs/accessibilite-j4.md` |

## Limites

- Les liens externes (Open-Meteo, licence CC BY 4.0) ne sont pas testés : il n'y a pas d'accès réseau dans les tests.
- Les liens construits par JavaScript (carte Explorer, graphiques Données climatiques) ne sont pas parcourus.
- Sur écran étroit, le menu passe à la ligne (vers 1100 px) : non modifié.
