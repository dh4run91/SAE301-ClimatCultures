"""Page régionale : aucun appel Open-Meteo ni écriture de faits."""
from flask import Blueprint, current_app, render_template, request
from dev import region_repository as repo

bp = Blueprint('region', __name__)


@bp.get('/analyse-regionale')
def page():
    try:
        data = repo.charger(request.args.get('region'), request.args.get('horizon', repo.PROJ),
                            request.args.get('culture'))
        return render_template('region.html', d=data, erreur=None)
    except KeyError:
        return render_template('region.html', d=None, erreur='Sélection régionale invalide.'), 400
    except repo.PerimetreIncompatible:
        return render_template('region.html', d=None, erreur='Le périmètre des données régionales est indisponible ou incomplet.'), 503
    except Exception as exc:
        current_app.logger.warning('Lecture régionale impossible (%s)', type(exc).__name__)
        return render_template('region.html', d=None, erreur='Les données régionales sont momentanément indisponibles. Réessayez.'), 503
