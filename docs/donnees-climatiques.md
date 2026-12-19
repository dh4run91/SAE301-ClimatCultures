# J4 — #137 Données climatiques

## Utilisation

Menu **Données climatiques** ou /donnees-climatiques. Choisir une commune de
Dim_Commune, puis charger ses séries. Chaque chargement consulte le cache du
client existant et effectue au maximum quatre demandes de séries (hors retries),
une par modèle et horizon. Changer les filtres, zoomer ou consulter le tableau
ne déclenche pas d'appel réseau supplémentaire. Les résultats d'une autre
commune ne sont jamais affichés sous le nom de celle nouvellement sélectionnée.

La page ne calcule ni ne modifie les faits agricoles ; aucune migration SQL.
Les coordonnées sont lues en base par requête paramétrée. Le client partage
le verrou et le budget de l'évaluation agricole. Une erreur sur certaines séries
n'efface pas celles qui ont abouti ; le quota et les erreurs bloquantes
interrompent les demandes restantes. La clé reste côté serveur.

## Méthodes

- Les deux périodes et les deux modèles du contrat DATA sont conservés.
- Température min/moy/max : moyenne de la variable journalière, sans
  substitution (par exemple la moyenne quotidienne n'est pas reconstruite
  à partir de min/max). La pluie est cumulée.
- Les KPI de pluie, gel (Tmin < 0 °C) et jours chauds (Tmax ≥ 30 °C) sont
  des moyennes des dix années ; ces seuils sont descriptifs, non spécifiques
  à une culture. Le KPI de température moyenne est la moyenne des jours.
- Une agrégation est absente si une valeur requise manque. Les zéros de
  précipitations sont conservés. Une anomalie thermique neutralisée par le
  client API ne rend pas la pluie manquante.
- Le cycle saisonnier compare la moyenne des dix mois homologues ;
  l'anomalie est la projection moins la référence du **même modèle**.
- Les fourchettes KPI sont affichées seulement lorsque les deux modèles
  sont disponibles pour la statistique concernée. Ce ne sont pas des
  intervalles de confiance ni un verdict de viabilité agricole.
- La période de référence est elle-même simulée, pas observée.

## Frontend

Apache ECharts 5.6.0 (distribution UMD officielle du paquet npm, Apache-2.0,
LICENSE et NOTICE inclus), placé dans static/vendor/echarts, sans npm au
déploiement, sans CDN et sans WebGL. Canvas, animation désactivée, densité
de pixels plafonnée et une année maximum affichée en journalier. Les
graphiques sont redimensionnés à la largeur du panneau. Le tableau HTML
donne accès aux mêmes valeurs sans dépendre des graphiques.

## Tests hors réseau

Depuis la racine :

```sh
python -m unittest discover -s test -p test_climat.py -v
node --test test/test_climat_frontend.js
```

Le test de clé Anthropic test/test_cle.py est un script distinct exécutant un
appel payant au niveau module : ne pas l'inclure dans les tests automatisés
hors réseau.
