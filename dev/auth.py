"""Routes de l'espace personnel. Les analyses publiques restent accessibles."""
import hashlib
import hmac
import secrets
import json
import re
from flask import g, session, request, render_template, redirect, url_for, Response, jsonify
import faits
from dev import comptes, database, favoris


def installer(app):
    @app.before_request
    def charger_compte():
        g.compte = None
        g.auth_indisponible = False
        if app.secret_key and session.get('sid'):
            try:
                g.compte = comptes.lire_session(session['sid'])
                if not g.compte:
                    session.clear()
            except Exception:
                g.auth_indisponible = True
                app.logger.warning('Service comptes indisponible')

    def token():
        if not session.get('csrf'):
            session['csrf'] = secrets.token_urlsafe(32)
        return session['csrf']

    def csrf_valide():
        attendu = session.get('csrf', '')
        fourni = request.form.get('csrf_token', '')
        return bool(attendu and fourni.isascii() and len(fourni) <= 128 and hmac.compare_digest(attendu, fourni))

    @app.context_processor
    def jeton_des_formulaires_de_compte():
        """Jeton CSRF des boutons de favoris ; un visiteur sans compte ne reçoit aucun cookie."""
        return {'csrf_favori': token() if g.get('compte') else None}

    def erreur(message, statut):
        return render_template('erreur_compte.html', message=message), statut

    def cle_limite():
        secret = app.secret_key.encode() if isinstance(app.secret_key, str) else app.secret_key
        return hmac.new(secret, (request.remote_addr or 'inconnue').encode(), hashlib.sha256).hexdigest()

    def formulaire(mode):
        if not app.secret_key or g.auth_indisponible:
            return erreur('L’espace personnel est momentanément indisponible.', 503)
        if g.compte:
            return redirect(url_for('compte'))
        def page(message=None, statut=200):
            return render_template('auth.html', mode=mode, erreur=message, csrf_token=token()), statut
        if request.method == 'GET':
            return page()
        if not csrf_valide():
            return page('Formulaire expiré. Réessayez.', 400)
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('mot_de_passe', '')
        inscription = mode == 'inscription'
        if not comptes.email_valide(email):
            return page('Adresse e-mail invalide.', 400)
        if not comptes.password_valide(password, 12 if inscription else 1):
            return page('Mot de passe invalide (12 caractères minimum à l’inscription, 72 octets maximum).', 400)
        if inscription and password != request.form.get('confirmation', ''):
            return page('Les mots de passe ne correspondent pas.', 400)
        if inscription and request.form.get('conditions') != 'oui':
            return page('Veuillez accepter les conditions d’utilisation.', 400)
        try:
            # Ne jamais stocker l'adresse IP brute ni l'e-mail dans le compteur.
            if not comptes.limiter(cle_limite()):
                return page('Trop de tentatives. Réessayez dans 15 minutes.', 429)
            if inscription:
                try:
                    ident = comptes.creer(email, password)
                except Exception as exc:
                    if getattr(exc, 'errno', None) == 1062:
                        return page('Impossible de créer ce compte. Essayez de vous connecter.', 409)
                    raise
            else:
                ident = comptes.authentifier(email, password)
                if ident is None:
                    return page('Adresse e-mail ou mot de passe incorrect.', 401)
            sid = comptes.ouvrir(ident, session.get('sid'))
            session.clear()
            session['sid'] = sid
            session.permanent = True
            return redirect(url_for('compte'), code=303)
        except Exception:
            app.logger.warning('Opération compte impossible')
            return page('Service momentanément indisponible. Réessayez plus tard.', 503)

    @app.route('/connexion', methods=['GET', 'POST'])
    def connexion():
        return formulaire('connexion')

    @app.route('/inscription', methods=['GET', 'POST'])
    def inscription():
        return formulaire('inscription')

    def liste_favoris():
        try:
            return favoris.lister(g.compte['id_compte'])
        except Exception:
            app.logger.warning('Lecture des favoris impossible')
            return None

    def page_compte(message=None, statut=200):
        return render_template('compte.html', compte=g.compte, csrf_token=token(), erreur=message,
                               favoris=liste_favoris()), statut

    @app.get('/compte')
    def compte():
        if g.auth_indisponible or not app.secret_key:
            return erreur('L’espace personnel est momentanément indisponible.', 503)
        if not g.compte:
            return redirect(url_for('connexion'))
        return page_compte()

    @app.post('/deconnexion')
    def deconnexion():
        if not app.secret_key or not csrf_valide():
            return erreur('Formulaire expiré. Réessayez.', 400)
        try:
            if session.get('sid'):
                comptes.fermer(session['sid'])
        except Exception:
            return erreur('Déconnexion momentanément impossible. Réessayez.', 503)
        session.clear()
        return redirect(url_for('accueil'), code=303)

    @app.post('/compte/modifier', endpoint='modifier_email')
    @app.post('/compte/supprimer', endpoint='supprimer_compte')
    def modifier_compte():
        if g.auth_indisponible or not app.secret_key:
            return erreur('L’espace personnel est momentanément indisponible.', 503)
        if not g.compte:
            return redirect(url_for('connexion'))
        if not csrf_valide():
            return page_compte('Formulaire expiré. Réessayez.', 400)
        suppression = request.endpoint == 'supprimer_compte'
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('mot_de_passe', '')
        if not suppression and not comptes.email_valide(email):
            return page_compte('Adresse e-mail invalide.', 400)
        if not comptes.password_valide(password, 1):
            return page_compte('Mot de passe invalide.', 400)
        if suppression and request.form.get('confirmer') != 'oui':
            return page_compte('Confirmez la suppression du compte.', 400)
        try:
            if not comptes.limiter(cle_limite()):
                return page_compte('Trop de tentatives. Réessayez dans 15 minutes.', 429)
            ident = g.compte['id_compte']
            if not comptes.verifier_mot_de_passe(ident, password):
                return page_compte('Mot de passe incorrect.', 401)
            if suppression:
                comptes.supprimer(ident)
                session.clear()
                return redirect(url_for('accueil'), code=303)
            comptes.modifier_email(ident, email)
            return redirect(url_for('compte'), code=303)
        except Exception as exc:
            if getattr(exc, 'errno', None) == 1062:
                return page_compte('Cette adresse ne peut pas être utilisée.', 409)
            app.logger.warning('Opération compte impossible')
            return page_compte('Service momentanément indisponible.', 503)

    @app.get('/compte/export')
    def exporter_compte():
        if g.auth_indisponible or not app.secret_key:
            return erreur('L’espace personnel est momentanément indisponible.', 503)
        if not g.compte:
            return redirect(url_for('connexion'))
        try:
            donnees = comptes.exporter(g.compte['id_compte'])
            if donnees is None:
                return erreur('Compte introuvable.', 404)
            return Response(json.dumps(donnees, default=str, ensure_ascii=False, indent=2),
                            mimetype='application/json', headers={'Content-Disposition': 'attachment; filename=mes-donnees.json'})
        except Exception:
            app.logger.warning('Export compte impossible')
            return erreur('Export momentanément indisponible.', 503)

    def favori_demande():
        """Commune et culture d'un formulaire de favori, ou None si elles ne sont pas valides."""
        code = request.form.get('commune', '').strip()
        cid = request.form.get('culture', '').strip()
        if not re.fullmatch(r'(?:[0-9]{5}|2[AB][0-9]{3})', code) or cid not in faits.CULTURES_TRAITEES:
            return None
        return code, cid

    def modifier_favori(ajout):
        """Ajoute ou retire un favori. Le bouton de la page des résultats demande du JSON et reste sur la page ;
        sans JavaScript, le formulaire ramène à la liste des favoris."""
        json_demande = request.accept_mimetypes.best == 'application/json'

        def refus(message, statut):
            return (jsonify(erreur=message), statut) if json_demande else erreur(message, statut)

        if g.auth_indisponible or not app.secret_key:
            return refus('L’espace personnel est momentanément indisponible.', 503)
        if not g.compte:
            return refus('Connexion requise.', 401) if json_demande else redirect(url_for('connexion'))
        if not csrf_valide():
            return refus('Formulaire expiré. Réessayez.', 400)
        choix = favori_demande()
        if choix is None:
            return refus('Sélectionnez une commune et une culture valides.', 400)
        try:
            if ajout:
                ville, culture = database.selection(*choix)
                if not ville or not culture:
                    return refus('Commune ou culture inconnue.', 404)
                favoris.ajouter(g.compte['id_compte'], *choix)
            else:
                favoris.retirer(g.compte['id_compte'], *choix)
        except Exception:
            app.logger.warning('Opération favori impossible')
            return refus('Les favoris sont momentanément indisponibles. Réessayez.', 503)
        if json_demande:
            return jsonify(favori=ajout)
        return redirect(url_for('compte', _anchor='favoris'), code=303)

    @app.post('/favoris/ajouter', endpoint='ajouter_favori')
    def ajouter_favori():
        return modifier_favori(True)

    @app.post('/favoris/retirer', endpoint='retirer_favori')
    def retirer_favori():
        return modifier_favori(False)

    @app.after_request
    def securiser(response):
        if request.endpoint in {'connexion','inscription','compte','deconnexion','modifier_email','supprimer_compte','exporter_compte',
                                'ajouter_favori','retirer_favori'} or g.get('compte'):
            response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'no-referrer'
        return response
