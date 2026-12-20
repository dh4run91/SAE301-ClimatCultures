"""Page régionale : aucun appel Open-Meteo ni écriture de faits."""
from flask import Blueprint, current_app, render_template, request
from dev import export, region_repository as repo

bp = Blueprint('region', __name__)


def _donnees():
    """Données de la sélection, ou la page d'erreur à renvoyer : (données, None) ou (None, réponse)."""
    try:
        return repo.charger(request.args.get('region'), request.args.get('horizon', repo.PROJ),
                            request.args.get('culture')), None
    except KeyError:
        return None, (render_template('region.html', d=None, erreur='Sélection régionale invalide.'), 400)
    except repo.PerimetreIncompatible:
        return None, (render_template('region.html', d=None, erreur='Le périmètre des données régionales est indisponible ou incomplet.'), 503)
    except Exception as exc:
        current_app.logger.warning('Lecture régionale impossible (%s)', type(exc).__name__)
        return None, (render_template('region.html', d=None, erreur='Les données régionales sont momentanément indisponibles. Réessayez.'), 503)


@bp.get('/analyse-regionale')
def page():
    data, refus = _donnees()
    return refus or render_template('region.html', d=data, erreur=None)


@bp.get('/analyse-regionale/export')
def exporter():
    data, refus = _donnees()
    if refus:
        return refus
    reponse = current_app.response_class(export.csv_region(data).encode('utf-8'), mimetype='text/csv')
    reponse.headers['Content-Type'] = 'text/csv; charset=utf-8'
    reponse.headers['Content-Disposition'] = f'attachment; filename="{export.nom_fichier_region(data)}"'
    reponse.headers['Cache-Control'] = 'no-store'
    return reponse
