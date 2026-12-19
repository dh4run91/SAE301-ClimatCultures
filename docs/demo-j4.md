# Démonstration sans filet (#108)

## Contrôle avant la démo

Après chaque déploiement, depuis le serveur :

```
~/venv/bin/python demo_sans_filet.py https://saeclimatcultures.alwaysdata.net
```

Le script vérifie 9 pages (200, pas de trace technique, moins de 5 s), une analyse Reims + Vigne, les erreurs attendues (commune absente, culture en validation, formulaire trop gros, retour direct sur `/evaluation`), le double clic et la redirection HTTPS. Il se termine par un tableau OK / ÉCART. Option : `--froid 35238 VIGNE` teste le double clic sur une commune non préchauffée (appels réels à Open-Meteo).

Le site s'endort après 30 minutes sans visite : l'ouvrir 5 minutes avant. Si les chiffres de `/informations` ont changé, rejouer `sql/05`.

## Parcours

1. Accueil.
2. Analyser : Reims + Vigne. Référence 2011–2020 : 1 120,5 à 1 211,8 °C·j, sous le seuil de 1 300. Projection 2041–2050 : 1 332,1 à 1 481,2, seuil atteint.
3. Explorer, Données climatiques, Analyse régionale.
4. Informations : 7 deviennent viables, 0 cessent, 5 discordants sur 64 couples, 94 gdd d'écart moyen.
5. Compte jetable : inscription, favori, export, suppression.

Communes préchauffées : Reims, Paris, Montpellier, Briançon. Montpellier a des séries partiellement renseignées : vérifier ses indicateurs avant de la montrer.

## Cas qui cassent

| Cas | Comportement | Garanti par |
|---|---|---|
| Erreur du client climatique | message en français, pas de trace, `Retry-After` | `test_demo.py` |
| Double clic ou deux analyses en même temps | bouton bloqué ; sinon 503 « Une autre analyse est en cours » | `test_demo.py`, `analyser.js` |
| Retour arrière du navigateur | bouton réactivé (`pageshow`) | `analyser.js` |
| Erreur inattendue | « Analyse momentanément impossible » | `test_demo.py` |
| Indicateur non calculable | 200 avec « non calculable » | `test_demo.py` |
| `/evaluation` ouvert directement | redirection vers `/analyser` | `test_demo.py` |
| Commune inconnue / culture en validation | 404 / 422 | `test_demo.py` |
| Base vide ou coupée | 200, 400, 404 ou 503 sans fuite | `test_demo.py` |

## Répétitions

| Date | Deux personnes | Incident | Action |
|---|---|---|---|
|  |  |  |  |
|  |  |  |  |
