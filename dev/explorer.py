"""Blueprint isolé de la page Explorer ; les routes existantes sont inchangées."""
from pathlib import Path
from flask import Blueprint, current_app, jsonify, render_template, request, url_for
from dev import explorer_repository as repo

bp = Blueprint('explorer', __name__)


@bp.get('/explorer')
def page():
    # Dépendances facultatives, installées en local. Aucun CDN ni service de
    # tuiles n'est contacté par le navigateur des visiteurs.
    static = Path(current_app.static_folder)
    vendor = static / 'vendor' / 'maplibre'
    gl = all((vendor / f).is_file() for f in ('maplibre-gl.js', 'maplibre-gl.css'))
    couches = {'fond': url_for('static', filename='geo/explorer-fond.geojson')}
    for nom in ('regions', 'departements'):
        fichier = f'geo/explorer-{nom}.geojson'
        if (static / fichier).is_file():
            couches[nom] = url_for('static', filename=fichier)
    return render_template('explorer.html', maplibre_disponible=gl, couches=couches)


@bp.get('/explorer/donnees')
def donnees():
    culture = request.args.get('culture')
    try:
        payload = repo.charger(culture)
    except KeyError:
        return jsonify(erreur='Culture inconnue ou non validée.'), 400
    except repo.PerimetreIncompatible:
        return jsonify(erreur='Le périmètre de la carte est momentanément incompatible avec les dimensions climatiques disponibles.'), 503
    except Exception as exc:
        current_app.logger.warning('Lecture Explorer impossible (%s)', type(exc).__name__)
        return jsonify(erreur='Les données de la carte sont momentanément indisponibles. Réessayez.'), 503
    response = jsonify(payload)
    # Les résultats d'une analyse peuvent être actualisés à tout moment.
    response.headers['Cache-Control'] = 'no-store'
    return response
