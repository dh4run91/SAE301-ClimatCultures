from pathlib import Path
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for
import faits
from dev import database, analyse, client_openmeteo
import logging
import os
import re
from datetime import timedelta
from dev.auth import installer
from dev.explorer import bp as explorer_bp
from dev.climat import bp as climat_bp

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
LABELS = {'gdd':'Cumul thermique (GDD)', 'gel':'Jours de gel', 'gel_dormance':'Gel en dormance',
          'echaudage':'Jours d’échaudage', 'stress_thermique':'Stress thermique',
          'bilan_hydrique':'Bilan hydrique', 'precipitations':'Précipitations', 'et0_hargreaves':'Évapotranspiration estimée'}


def presentation(lignes, seuil):
    groupes = {}
    for f in lignes:
        g = groupes.setdefault(f['indicateur'], {'nom':LABELS.get(f['indicateur'], f['indicateur']), 'unite':f['unite'], 'periodes':{}})
        p = g['periodes'].setdefault(f['id_horizon'], {'libelle':f['libelle'], 'modeles':[]})
        v = float(f['valeur']) if f['valeur'] is not None else None
        p['modeles'].append({'nom':f['id_modele'], 'valeur':v, 'annees':f['nb_annees']})
    for g in groupes.values():
        for p in g['periodes'].values():
            vals = [m['valeur'] for m in p['modeles'] if m['valeur'] is not None]
            p['fourchette'] = (min(vals), max(vals)) if len(vals)==2 else None
    verdicts = {}
    for h,p in groupes.get('gdd',{}).get('periodes',{}).items():
        valeurs = [m['valeur'] for m in p['modeles']]
        verdicts[h] = 'Non calculable' if seuil is None or len(valeurs)!=2 or None in valeurs else ('Seuil atteint dans les deux modèles' if min(valeurs)>=seuil else 'Seuil non atteint dans les deux modèles' if max(valeurs)<seuil else 'Résultat divergent selon le modèle')
    return groupes, verdicts


@app.route('/')
def accueil():
    return render_template('accueil.html')


@app.route('/analyser')
def selection():
    try:
        communes, cultures = database.selections()
    except Exception:
        return render_template('erreur.html', message='La base de données est momentanément inaccessible.'), 503
    return render_template('analyser.html', communes=communes, cultures=cultures,
        disponibles=faits.CULTURES_TRAITEES, commune=request.args.get('commune',''), culture=request.args.get('culture',''))


@app.route('/evaluation', methods=['GET','POST'])
def evaluation():
    if request.method == 'GET':
        return redirect(url_for('selection'))
    code = request.form.get('commune','').strip()
    cid = request.form.get('culture','').strip()
    def erreur(message, status):
        return render_template('erreur.html', message=message, commune=code, culture=cid), status
    if not re.fullmatch(r'(?:[0-9]{5}|2[AB][0-9]{3})', code) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,19}', cid):
        return render_template('erreur.html', message='Sélectionnez une commune et une culture valides.'), 400
    try:
        ville, culture = database.selection(code,cid)
        if not ville or not culture:
            return erreur('Commune ou culture inconnue.',404)
        if cid not in faits.CULTURES_TRAITEES:
            return erreur('Les seuils de cette culture sont encore en cours de validation par le pôle DATA.',422)
        mesures = client_openmeteo.Mesures()
        lignes = analyse.analyser(ville,culture, mesures=mesures)
        groupes, verdicts = presentation(lignes,culture['gdd_maturite_cj'])
        return render_template('evaluation.html', ville=ville, culture=culture, groupes=groupes, verdicts=verdicts, donnees_partielles=bool(mesures.valeurs_manquantes))
    except client_openmeteo.ErreurClimat as exc:
        app.logger.warning('Analyse climatique: %s', exc.code)
        page, statut = erreur(exc.message, exc.status)
        if exc.retry_after:
            return page, statut, {'Retry-After': str(exc.retry_after)}
        return page, statut
    except Exception as exc:
        # Ne jamais journaliser une URL API ou des identifiants.
        app.logger.warning('Analyse impossible (%s)', type(exc).__name__)
        return erreur('Analyse momentanément impossible. Vérifiez la disponibilité de la base et du service climatique, puis réessayez.',503)


if __name__ == '__main__':
    app.run()
