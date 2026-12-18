"""Exploration des séries climatiques, sans écriture de faits ni de comptes."""
import re
import time

import requests
from flask import Blueprint, current_app, jsonify, render_template, request
from dev import database, client_openmeteo as client
from dev.analyse import verrou_analyse
from referentiel import HORIZONS

bp = Blueprint('climat', __name__)
CODE = re.compile(r'(?:[0-9]{5}|2[AB][0-9]{3})')


@bp.get('/donnees-climatiques')
def page():
    try:
        communes = database.lire(
            'SELECT id_commune, nom, nom_region FROM Dim_Commune ORDER BY nom')
        erreur = None
    except Exception as exc:
        current_app.logger.warning('Liste climat indisponible (%s)', type(exc).__name__)
        communes, erreur = [], 'Les communes sont momentanément indisponibles. Actualisez la page.'
    code = request.args.get('commune', '51454')
    return render_template('climat.html', communes=communes, code=code, erreur=erreur), 503 if erreur else 200


def echec(exc):
    response = jsonify(erreur=exc.message)
    response.headers['Cache-Control'] = 'no-store'
    if exc.retry_after:
        response.headers['Retry-After'] = str(exc.retry_after)
    return response, exc.status


@bp.get('/donnees-climatiques/series')
def series():
    code = request.args.get('commune', '')
    if not CODE.fullmatch(code):
        return jsonify(erreur='Sélectionnez un code INSEE valide (5 caractères).'), 400
    try:
        villes = database.lire(
            'SELECT id_commune, nom, nom_region, latitude, longitude FROM Dim_Commune WHERE id_commune = %s',
            (code,))
        if not villes:
            return jsonify(erreur='Commune inconnue.'), 404
        ville = villes[0]
        mesures = client.Mesures()
        deadline = time.monotonic() + client.budget_analyse()
        resultats = []
        erreurs = []
        blocage = None
        # Même cache, même budget et même verrou que l'évaluation agricole.
        # Les quatre séries sont indépendantes : une réponse partielle conserve
        # les autres modèles/horizons réellement disponibles.
        with verrou_analyse(), requests.Session() as session:
            for horizon, (debut, fin) in HORIZONS.items():
                for modele in client.MODELES_CONTRAT:
                    try:
                        if blocage:
                            raise blocage
                        data = client.lire_serie(float(ville['latitude']), float(ville['longitude']),
                            horizon, modele, deadline=deadline, mesures=mesures, session=session)
                        daily = data['daily']
                        resultats.append(dict(horizon=horizon, modele=modele,
                            dates=daily['time'], valeurs={k: daily[k] for k in client.VARIABLES},
                            anomalies=len(data.get(client.ANOMALIES_CACHE, []))))
                    except client.ErreurClimat as exc:
                        erreurs.append((horizon, modele, exc))
                        if exc.code in ('quota', 'auth', 'delai', 'occupe'):
                            blocage = exc
        if not resultats:
            return echec(erreurs[0][2])
        response = jsonify(commune={k: ville[k] for k in ('id_commune', 'nom', 'nom_region')},
            series=resultats, modeles=client.MODELES_CONTRAT,
            horizons=[dict(id=h, debut=d, fin=f) for h, (d, f) in HORIZONS.items()],
            erreurs=[dict(horizon=h, modele=m, message=e.message) for h, m, e in erreurs],
            source='Open-Meteo Climate API', cache_hits=mesures.cache_hits)
        response.headers['Cache-Control'] = 'no-store'
        return response
    except client.ErreurClimat as exc:
        return echec(exc)
    except Exception as exc:
        current_app.logger.warning('Lecture climat impossible (%s)', type(exc).__name__)
        return jsonify(erreur='Les séries climatiques sont momentanément indisponibles. Réessayez.'), 503
