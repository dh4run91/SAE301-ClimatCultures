# Page d'accueil (#142)

| Critère de l'issue | Réalisation |
|---|---|
| Objectifs de l'application | section « À quoi ça sert » : comparer et situer ; l'incertitude est dans « Comprendre les résultats » |
| Accès rapides | section « Toutes les fonctionnalités » : les six pages du menu, avec une phrase chacune |
| Compteurs dynamiques | dans la carte « Du climat aux cultures » : communes, régions, cultures analysables et leurs noms, nombre de modèles ; lus dans `database.selections()`, les cultures en validation par DATA ne sont pas comptées |
| Éléments issus des données | noms des cultures analysables et nombre de régions, dans la même carte |
| Selon la connexion | visiteur : invitation à créer un compte ; compte connecté : « Mon espace » |
| Accès rapide aux favoris | trois favoris au plus, lien « Relancer » (sélection préremplie) et « Voir tous mes favoris » |
| Organisation visuelle | carte et titre en haut, puis objectifs, accès, espace personnel, lecture des résultats ; feuille `static/css/accueil.css` |
| Mentions du MVP | supprimées de la page |
| Maquette d'accueil | titre à gauche, carte à droite, sections de cartes dessous, comme `docs/maquettes/Accueil.png` |

## Sans base de données

Chaque bloc échoue seul (`dev/accueil.py`). Sans base, la page reste un texte avec ses liens d'accès : la carte du haut n'affiche plus de chiffres. Si seuls les favoris échouent, un message le dit.

## Pas repris de la maquette

Le formulaire « analyse rapide » de la maquette (il doublait le bouton « Lancer une analyse »), l'aperçu national (température moyenne +1,8 °C, pluie d'été −12 %, hexagones d'aptitude) et le choix de l'horizon : nous n'avons pas ces données en base, donc rien n'est affiché. Le filtre « scénario intermédiaire » n'existe pas non plus dans l'application.

## Vérifié

- `test/test_accueil.py` : 11 tests (compteurs, cultures en validation, point d'entrée unique, accès, visiteur, compte, favoris, base coupée).
- axe-core sans violation, visiteur et compte connecté, à 1280 px et 375 px, sans défilement horizontal.
