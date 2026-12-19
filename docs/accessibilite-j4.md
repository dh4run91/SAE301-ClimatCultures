# Ergonomie et accessibilité des trois écrans (#104)

Écrans contrôlés : accueil, analyser, résultat de l'évaluation.

## Changements

- Lien d'évitement « Aller au contenu » en tête de chaque page (`templates/base.html`, `.skip-link` dans `style.css`), visible au focus clavier.
- `<main id="contenu">` : cible du lien.
- Accueil : la carte « Du climat aux cultures » n'est plus une `<aside>` (zone complémentaire imbriquée dans une autre zone, signalée par axe-core).

## Contrôles

| Critère de l'issue | Résultat | Preuve |
|---|---|---|
| Contraste du thème sombre | texte/fond 14,4 ; texte/panneau 12,9 ; texte atténué/fond 8,8 ; texte atténué/panneau 7,8 ; vert/fond 11,8 (seuil AA : 4,5) | calcul sur les variables de `style.css` ; axe-core sans erreur de contraste |
| Navigation au clavier | premier Tab = lien d'évitement ; 14 éléments atteints sur l'accueil et 17 sur Analyser, tous avec repère de focus (`outline` 3 px) | essai avec Playwright |
| Libellés associés aux champs | chaque champ a un `<label for>` | `test_accessibilite.py` |
| Textes alternatifs sur les graphiques | la jauge de l'évaluation est décorative (`aria-hidden`) et doublée par la fourchette en chiffres, le seuil et le verdict dans le texte | `test_accessibilite.py` |
| Affichage sur téléphone | 375 px de large : pas de défilement horizontal sur les trois écrans | essai avec Playwright |

Fini quand : axe-core (règles WCAG 2.0 et 2.1 niveaux A et AA, plus les bonnes pratiques) donne **0 violation** sur les trois écrans, à 1280 px et à 375 px.

## Refaire le contrôle

Les tests automatiques : `python lancer_tests.py` (suite « accessibilité de base »). Le contrôle axe-core n'est pas dans le dépôt : il demande Node, `npm i axe-core` et Playwright, et se lance sur la page affichée dans un navigateur.

## Limites

- Les pages Explorer, Données climatiques et Analyse régionale n'ont pas été auditées. Leurs graphiques ECharts ont un `role="img"` et un libellé générique (« Graphique des températures ») sans description des valeurs.
- Pas de test avec un lecteur d'écran.
- Contrôle fait sur des données simulées (une commune, une culture).
