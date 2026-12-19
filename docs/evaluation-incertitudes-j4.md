# J4 — #105 et #141 : évaluation des cultures et incertitude

La page de résultats /evaluation représente les deux modèles du contrat DATA
avec des marqueurs distincts et une fourchette graphique. Les axes sont communs
aux deux horizons pour un indicateur (pas entre indicateurs d'unités différentes).
Une seule mesure ne forme jamais une fourchette. Deux mesures identiques donnent
une fourchette de largeur nulle et deux marqueurs décalés verticalement.
Les deltas sont calculés modèle par modèle, projection moins référence.
Les valeurs restent celles de Fact_Indicateur ; pas de moyenne intermodèles,
d'interpolation, de modification des formules DATA ni de migration SQL.

## Maturité thermique

Le seuil GDD vient de Dim_Culture. Il est représenté en pointillés sur
l'échelle des deux horizons. Un modèle atteint le seuil si valeur >= seuil.
La divergence est signalée si min < seuil <= max. À égalité avec le minimum,
les deux modèles atteignent le seuil ; à égalité avec le maximum uniquement,
le résultat reste divergent. Un seuil absent ou une série manquante rend
le verdict non calculable. Les autres indicateurs restent descriptifs :
un seuil de température journalière n'est pas un seuil sur un nombre de jours.

Le scénario historique de l'issue #105 (1295,9 et 1431,7 °C·j, seuil 1300,
écart 135,8 °C·j) figure uniquement dans les tests. Le dernier sql/05 fourni
contient pour Reims/Vigne/2041–2050 1332,1 et 1481,2 °C·j : dans cet export,
les deux modèles atteignent le seuil. L'application ne force pas l'ancien
verdict. Les données réellement calculées peuvent différer.

## Couverture et accessibilité

Les deux modèles et les deux périodes attendus restent affichés même lorsqu'un
fait est absent. Le nombre d'années ou campagnes est affiché et les différences
de couverture entre modèles ou horizons sont signalées. Les unités incohérentes,
valeurs non finies et doublons ne produisent pas de fourchettes. Les graphiques
sont rendus par HTML/CSS côté serveur sans CDN, sans JavaScript ni WebGL.
Les valeurs, unités, états et verdicts sont disponibles en texte ; les
marqueurs sont distingués par leur forme et pas uniquement leur couleur.

## Tests

```sh
python -m unittest discover -s test -p test_evaluation_presentation.py -v
python -m unittest discover -s test -p test_dev.py -v
```

Le script test_cle.py est un appel Anthropic réel séparé des tests hors réseau.
