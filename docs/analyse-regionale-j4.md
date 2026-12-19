# J4 — #138 Analyse régionale

La route GET /analyse-regionale propose les régions actuellement représentées
dans Dim_Commune, les horizons contractuels et les cultures validées par DATA.
Par défaut : Grand Est, 2041–2050, vigne si disponibles. Le bouton Comparer
actualise les résultats de la sélection ; la culture détaillée contrôle le
tableau des indicateurs, pas la synthèse des quatre cultures.

## Méthodes et limites

- La maturité thermique est évaluée pour **chaque commune et chaque culture**,
  sur les deux modèles du contrat. Le seuil GDD est celui de Dim_Culture.
  Les mêmes conventions que l'évaluation locale (#105) sont réutilisées.
- Deux résultats >= seuil : atteint ; deux résultats < seuil : non atteint ;
  désaccord : divergence ; seuil ou modèle absent : non calculable.
- Les cartes comptent les communes dans ces quatre états, sur l'ensemble
  des communes de référence de la région sélectionnée. Les barres ne sont
  ni pondérées par la superficie ni extrapolées à la région entière.
- Le verdict régional n'est jamais présenté comme exhaustif. En cas de
  couverture partielle, l'interface ne généralise pas les résultats restants.
  Aucun score global de viabilité (gel, stress, eau, etc.) n'est construit.
- Pour chaque indicateur et horizon, l'étendue min-max agrège uniquement les
  communes pour lesquelles les deux modèles sont calculables. Les étendues
  par modèle utilisent le même ensemble de communes. Les valeurs d'un modèle
  isolé restent consultables dans le détail local.
- L'évolution est min-max des différences projection moins référence
  appariées par commune et modèle, avec les deux modèles disponibles aux
  deux horizons. L'étendue associe variabilité spatiale et intermodèles,
  ce n'est pas un intervalle de confiance. Les écarts de nombre d'années
  comparées sont signalés ; aucune extrapolation des années manquantes.
- La vue V_Fourchette_Region existante n'est pas modifiée : elle agrège les
  faits non NULL, y compris les modèles isolés. Le DEV lit les mêmes faits
  au niveau commune afin de contrôler strictement les paires et la couverture.

## Intégration et performances

Quatre SELECT paramétrés sur une connexion, fermeture garantie, aucune
écriture SQL et aucun appel climatique. Les résultats proviennent des faits
déjà présents en BDD : un clic sur Évaluer ouvre le formulaire local existant,
sans analyse automatique. La page est rendue côté serveur, sans nouvelle
dépendance ni requête CDN. Les codes INSEE et région restent des chaînes.
Les filtres sont validés contre les dimensions et le contrat existant ;
limite de 300 communes par requête et volume des faits borné selon le contrat.

## Tests hors réseau

```sh
python -m unittest discover -s test -p test_region.py -v
```

Le rendu a également été vérifié dans Chromium avec les faits du dernier
sql/05, avec les régions Grand Est et Provence-Alpes-Côte d'Azur.
