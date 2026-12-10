from pathlib import Path
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session
import faits
from dev import database, analyse, client_openmeteo
import logging
import os
import re
import secrets
import hmac
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv(Path(__file__).resolve().parent / '.env')
app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY') or 'dev-only-change-this-secret-key'
if os.getenv('FLASK_ENV') == 'production' and not os.getenv('FLASK_SECRET_KEY'):
    raise RuntimeError('FLASK_SECRET_KEY doit être défini en production.')
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.getenv('FLASK_ENV') == 'production')
logging.getLogger('dev').setLevel(logging.INFO)
if not logging.getLogger('dev').handlers:
    logging.getLogger('dev').addHandler(logging.StreamHandler())
    logging.getLogger('dev').propagate = False
app.config['MAX_CONTENT_LENGTH'] = 4096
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
    for code, g in groupes.items():
        for p in g['periodes'].values():
            vals = [m['valeur'] for m in p['modeles'] if m['valeur'] is not None]
            p['fourchette'] = (min(vals), max(vals)) if len(vals)==2 else None
            p['seuil'] = seuil if code == 'gdd' else None
            p['seuil_dans_fourchette'] = bool(
                p['fourchette'] is not None and seuil is not None
                and p['fourchette'][0] <= seuil <= p['fourchette'][1]
            )
            if p['fourchette'] is not None:
                bas, haut = p['fourchette']
                etendue = max(haut - bas, abs(bas) * 0.08, 1.0)
                minimum, maximum = min(bas, seuil) if seuil is not None and code == 'gdd' else bas, max(haut, seuil) if seuil is not None and code == 'gdd' else haut
                marge = max((maximum - minimum) * 0.18, etendue * 0.08, 1.0)
                p['echelle_min'] = minimum - marge
                p['echelle_max'] = maximum + marge
                p['position_min'] = 100 * (bas - p['echelle_min']) / (p['echelle_max'] - p['echelle_min'])
                p['position_max'] = 100 * (haut - p['echelle_min']) / (p['echelle_max'] - p['echelle_min'])
                p['position_seuil'] = (100 * (seuil - p['echelle_min']) / (p['echelle_max'] - p['echelle_min'])) if seuil is not None and code == 'gdd' else None
            else:
                p['echelle_min'] = p['echelle_max'] = None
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
        return render_template('erreur.html', message=message), status
    if not re.fullmatch(r'\d{5}', code) or not re.fullmatch(r'[A-Za-z0-9_-]{1,20}', cid):
        return erreur('Sélectionnez une commune et une culture valides.',400)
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



@app.route('/inscription', methods=['GET', 'POST'])
def inscription():
    if request.method == 'GET':
        session['csrf_token'] = secrets.token_urlsafe(32)
        return render_template('auth.html', mode='inscription', csrf_token=session['csrf_token'])
    token = request.form.get('csrf_token', '')
    if not session.get('csrf_token') or not hmac.compare_digest(session['csrf_token'], token):
        return render_template('auth.html', mode='inscription', erreur='Formulaire expiré. Rechargez la page.'), 400
    email = request.form.get('email', '').strip().lower()
    password = request.form.get('mot_de_passe', '')
    if len(email) > 255 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email) or len(password) < 12 or len(password) > 128:
        return render_template('auth.html', mode='inscription', erreur='Adresse e-mail ou mot de passe invalide. Le mot de passe doit contenir au moins 12 caractères.'), 400
    try:
        if database.compte_par_email(email):
            return render_template('auth.html', mode='inscription', erreur='Impossible de créer ce compte avec ces informations.'), 409
        account_id = database.creer_compte(email, generate_password_hash(password))
        session_id = database.creer_session_visiteur()
        session.clear()
        session.update(id_compte=account_id, id_session=session_id, csrf_token=secrets.token_urlsafe(32))
        database.actualiser_visite_compte(account_id)
        return redirect(url_for('selection'))
    except Exception as exc:
        app.logger.warning('Inscription impossible (%s)', type(exc).__name__)
        return render_template('auth.html', mode='inscription', erreur='Création du compte momentanément impossible.'), 503


@app.route('/connexion', methods=['GET', 'POST'])
def connexion():
    if request.method == 'GET':
        session['csrf_token'] = secrets.token_urlsafe(32)
        return render_template('auth.html', mode='connexion', csrf_token=session['csrf_token'])
    token = request.form.get('csrf_token', '')
    if not session.get('csrf_token') or not hmac.compare_digest(session['csrf_token'], token):
        return render_template('auth.html', mode='connexion', erreur='Formulaire expiré. Rechargez la page.'), 400
    email = request.form.get('email', '').strip().lower()
    password = request.form.get('mot_de_passe', '')
    if len(email) > 255 or len(password) > 128:
        return render_template('auth.html', mode='connexion', erreur='Adresse e-mail ou mot de passe incorrect.'), 400
    try:
        account = database.compte_par_email(email)
        if not account or not check_password_hash(account['mot_de_passe'], password):
            return render_template('auth.html', mode='connexion', erreur='Adresse e-mail ou mot de passe incorrect.'), 401
        session_id = database.creer_session_visiteur()
        session.clear()
        session.update(id_compte=account['id_compte'], id_session=session_id, csrf_token=secrets.token_urlsafe(32))
        database.actualiser_visite_compte(account['id_compte'])
        return redirect(url_for('selection'))
    except Exception as exc:
        app.logger.warning('Connexion impossible (%s)', type(exc).__name__)
        return render_template('auth.html', mode='connexion', erreur='Connexion momentanément impossible.'), 503


@app.route('/deconnexion', methods=['POST'])
def deconnexion():
    token = request.form.get('csrf_token', '')
    if not session.get('csrf_token') or not hmac.compare_digest(session['csrf_token'], token):
        return redirect(url_for('accueil'))
    session_id = session.get('id_session')
    try:
        database.supprimer_session_visiteur(session_id)
    except Exception as exc:
        app.logger.warning('Fermeture de session impossible (%s)', type(exc).__name__)
    session.clear()
    return redirect(url_for('accueil'))

if __name__ == '__main__':
    app.run()
