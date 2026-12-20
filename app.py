from pathlib import Path
from dotenv import load_dotenv
from flask import Flask, g, render_template, request, redirect, url_for
import faits
from dev import database, analyse, client_openmeteo, favoris, export
from dev import accueil as accueil_donnees
import logging
import os
import re
from datetime import timedelta
from dev.auth import installer
from dev.explorer import bp as explorer_bp
from dev.climat import bp as climat_bp
from dev.region import bp as region_bp
from dev.informations import bp as informations_bp
from dev.legal import bp as legal_bp
from dev.evaluation_presentation import presentation, formater

load_dotenv(Path(__file__).resolve().parent / '.env')
app = Flask(__name__)
logging.getLogger('dev').setLevel(logging.INFO)
if not logging.getLogger('dev').handlers:
    logging.getLogger('dev').addHandler(logging.StreamHandler())
    logging.getLogger('dev').propagate = False
app.config['MAX_CONTENT_LENGTH'] = 4096
app.config.update(SECRET_KEY=os.getenv('FLASK_SECRET_KEY') or None,
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  SESSION_COOKIE_SECURE=os.getenv('SESSION_COOKIE_SECURE', '1') != '0',
                  PERMANENT_SESSION_LIFETIME=timedelta(days=30),
                  SESSION_REFRESH_EACH_REQUEST=False)
installer(app)
app.register_blueprint(explorer_bp)
app.register_blueprint(climat_bp)
app.register_blueprint(region_bp)
app.register_blueprint(informations_bp)
app.register_blueprint(legal_bp)

app.add_template_filter(formater, 'eval_nombre')


@app.route('/')
def accueil():
    return render_template('accueil.html', **accueil_donnees.charger(g.compte))


@app.route('/analyser')
def selection():
    try:
        communes, cultures = database.selections()
    except Exception:
        return render_template('erreur.html', message='La base de données est momentanément inaccessible.'), 503
    return render_template('analyser.html', communes=communes, cultures=cultures,
        disponibles=faits.CULTURES_TRAITEES, commune=request.args.get('commune',''), culture=request.args.get('culture',''))


MESSAGE_INDISPONIBLE = 'Analyse momentanément impossible. Vérifiez la disponibilité de la base et du service climatique, puis réessayez.'


class RefusAnalyse(Exception):
    def __init__(self, reponse):
        super().__init__()
        self.reponse = reponse


def analyse_demandee():
    """Valide le formulaire commune × culture et calcule l'analyse ; lève RefusAnalyse avec la page d'erreur."""
    code = request.form.get('commune','').strip()
    cid = request.form.get('culture','').strip()
    def erreur(message, status):
        return render_template('erreur.html', message=message, commune=code, culture=cid), status
    if not re.fullmatch(r'(?:[0-9]{5}|2[AB][0-9]{3})', code) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,19}', cid):
        raise RefusAnalyse((render_template('erreur.html', message='Sélectionnez une commune et une culture valides.'), 400))
    try:
        ville, culture = database.selection(code,cid)
        if not ville or not culture:
            raise RefusAnalyse(erreur('Commune ou culture inconnue.',404))
        if cid not in faits.CULTURES_TRAITEES:
            raise RefusAnalyse(erreur('Les seuils de cette culture sont encore en cours de validation par le pôle DATA.',422))
        mesures = client_openmeteo.Mesures()
        lignes = analyse.analyser(ville,culture, mesures=mesures)
        return ville, culture, lignes, mesures
    except RefusAnalyse:
        raise
    except client_openmeteo.ErreurClimat as exc:
        app.logger.warning('Analyse climatique: %s', exc.code)
        page, statut = erreur(exc.message, exc.status)
        if exc.retry_after:
            raise RefusAnalyse((page, statut, {'Retry-After': str(exc.retry_after)}))
        raise RefusAnalyse((page, statut))
    except Exception as exc:
        # Ne jamais journaliser une URL API ou des identifiants.
        app.logger.warning('Analyse impossible (%s)', type(exc).__name__)
        raise RefusAnalyse(erreur(MESSAGE_INDISPONIBLE,503))


@app.route('/evaluation', methods=['GET','POST'])
def evaluation():
    if request.method == 'GET':
        return redirect(url_for('selection'))
    try:
        ville, culture, lignes, mesures = analyse_demandee()
    except RefusAnalyse as refus:
        return refus.reponse
    try:
        groupes, verdicts = presentation(lignes,culture['gdd_maturite_cj'],culture['id_culture'])
        favori = None
        if g.compte:
            try:
                favori = favoris.existe(g.compte['id_compte'], ville['id_commune'], culture['id_culture'])
            except Exception:
                app.logger.warning('Lecture des favoris impossible')
        return render_template('evaluation.html', ville=ville, culture=culture, groupes=groupes, verdicts=verdicts, donnees_partielles=bool(mesures.valeurs_manquantes), favori=favori)
    except Exception as exc:
        app.logger.warning('Analyse impossible (%s)', type(exc).__name__)
        return render_template('erreur.html', message=MESSAGE_INDISPONIBLE, commune=ville['id_commune'], culture=culture['id_culture']), 503


@app.post('/evaluation/export')
def exporter_evaluation():
    try:
        ville, culture, lignes, _ = analyse_demandee()
    except RefusAnalyse as refus:
        return refus.reponse
    reponse = app.response_class(export.csv_evaluation(ville, culture, lignes).encode('utf-8'), mimetype='text/csv')
    reponse.headers['Content-Type'] = 'text/csv; charset=utf-8'
    reponse.headers['Content-Disposition'] = f'attachment; filename="{export.nom_fichier(ville, culture)}"'
    reponse.headers['Cache-Control'] = 'no-store'
    return reponse


if __name__ == '__main__':
    app.run()
