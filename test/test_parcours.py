"""Tests sans MySQL ni réseau : python -m unittest discover -s test -p test_parcours.py

Parcours utilisateur de bout en bout, de la visite sans compte à la suppression
du compte. Les comptes sont gardés en mémoire à la place de MySQL ; les routes,
les formulaires, les sessions et les jetons sont ceux de l'application.
"""
import json
import unittest
from unittest.mock import patch

from app import app

SECRET = 'secret-test-' * 5
VILLE = {'id_commune': '05023', 'nom': 'Briançon', 'nom_region': 'PACA', 'latitude': 44.9, 'longitude': 6.6}
CULTURE = {'id_culture': 'VIGNE', 'nom': 'Vigne', 'gdd_maturite_cj': 1300}
LIGNES = [{'indicateur': 'gdd', 'unite': 'degres-jours', 'id_horizon': 'PROJ_2041_2050', 'libelle': '2050',
           'id_modele': m, 'valeur': v, 'nb_annees': 10}
          for m, v in (('MRI_AGCM3_2_S', 1200), ('CMCC_CM2_VHR4', 1400))]
EMAIL, MOT_DE_PASSE = 'visiteur@example.org', 'mot-de-passe-test'
NOMS = {'05023': 'Briançon', '51454': 'Reims'}
CULTURES = {'VIGNE': 'Vigne', 'MAIS_GRAIN': 'Maïs grain'}


class ComptesEnMemoire:
    """Remplace dev/comptes.py : mêmes fonctions, un dictionnaire à la place de MySQL."""

    def __init__(self):
        self.comptes, self.sessions, self.suivant = {}, {}, 1
        self.favoris = {}

    def creer(self, email, password):
        ident = self.suivant
        self.suivant += 1
        self.comptes[ident] = {'id_compte': ident, 'email': email, 'mot_de_passe': password,
                               'date_creation': '2026-12-19 10:00:00', 'derniere_visite': '2026-12-19 10:00:00'}
        return ident

    def authentifier(self, email, password):
        for c in self.comptes.values():
            if c['email'] == email and c['mot_de_passe'] == password:
                return c['id_compte']
        return None

    def ouvrir(self, id_compte, ancien=None):
        self.sessions.pop(ancien, None)
        sid = f'session-{len(self.sessions) + 1}-{id_compte}'
        self.sessions[sid] = id_compte
        return sid

    def lire_session(self, sid):
        c = self.comptes.get(self.sessions.get(sid))
        return {k: c[k] for k in ('id_compte', 'email', 'date_creation', 'derniere_visite')} if c else None

    def fermer(self, sid):
        self.sessions.pop(sid, None)

    def verifier_mot_de_passe(self, id_compte, password):
        return id_compte in self.comptes and self.comptes[id_compte]['mot_de_passe'] == password

    def modifier_email(self, id_compte, email):
        self.comptes[id_compte]['email'] = email

    def supprimer(self, id_compte):
        self.comptes.pop(id_compte, None)
        self.favoris.pop(id_compte, None)
        self.sessions = {s: i for s, i in self.sessions.items() if i != id_compte}

    def exporter(self, id_compte):
        c = self.comptes.get(id_compte)
        if not c:
            return None
        return {'email': c['email'], 'date_creation': c['date_creation'],
                'derniere_visite': c['derniere_visite'],
                'favoris': [{'id_commune': a, 'id_culture': b} for a, b in self.favoris.get(id_compte, [])]}

    def lister_favoris(self, id_compte):
        return [{'id_commune': a, 'commune': NOMS[a], 'nom_region': 'PACA', 'id_culture': b, 'culture': CULTURES[b]}
                for a, b in self.favoris.get(id_compte, [])]

    def existe_favori(self, id_compte, commune, culture):
        return (commune, culture) in self.favoris.get(id_compte, [])

    def ajouter_favori(self, id_compte, commune, culture):
        if self.existe_favori(id_compte, commune, culture):
            return False
        self.favoris.setdefault(id_compte, []).append((commune, culture))
        return True

    def retirer_favori(self, id_compte, commune, culture):
        if not self.existe_favori(id_compte, commune, culture):
            return False
        self.favoris[id_compte].remove((commune, culture))
        return True

    def installer(self, testcase):
        for nom in ('creer', 'authentifier', 'ouvrir', 'lire_session', 'fermer', 'verifier_mot_de_passe',
                    'modifier_email', 'supprimer', 'exporter'):
            patcher = patch(f'dev.comptes.{nom}', getattr(self, nom))
            patcher.start()
            testcase.addCleanup(patcher.stop)
        for nom, fonction in (('lister', self.lister_favoris), ('existe', self.existe_favori),
                              ('ajouter', self.ajouter_favori), ('retirer', self.retirer_favori)):
            patcher = patch(f'dev.favoris.{nom}', fonction)
            patcher.start()
            testcase.addCleanup(patcher.stop)
        patcher = patch('dev.comptes.limiter', return_value=True)
        patcher.start()
        testcase.addCleanup(patcher.stop)


class ParcoursTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        config = patch.dict(app.config, {'SECRET_KEY': SECRET, 'SESSION_COOKIE_SECURE': False})
        config.start()
        self.addCleanup(config.stop)
        self.base = ComptesEnMemoire()
        self.base.installer(self)
        self.web = app.test_client()

    def jeton(self, url):
        self.web.get(url)
        with self.web.session_transaction() as session:
            return session['csrf']

    def formulaire(self, url, **donnees):
        return self.web.post(url, data=dict(csrf_token=self.jeton(url), **donnees))

    def inscrire(self):
        return self.formulaire('/inscription', email=EMAIL, mot_de_passe=MOT_DE_PASSE,
                               confirmation=MOT_DE_PASSE, conditions='oui')

    def analyser(self):
        with patch('dev.database.selection', return_value=(VILLE, CULTURE)), \
             patch('dev.analyse.analyser', return_value=LIGNES):
            return self.web.post('/evaluation', data={'commune': '05023', 'culture': 'VIGNE'})

    def test_analyse_sans_compte(self):
        with patch('dev.database.selections', return_value=([VILLE], [CULTURE])):
            self.assertEqual(self.web.get('/analyser').status_code, 200)
        reponse = self.analyser()
        self.assertEqual(reponse.status_code, 200)
        self.assertIn('1200.0', reponse.get_data(as_text=True))
        self.assertNotIn('Set-Cookie', reponse.headers)
        self.assertEqual(self.web.get('/compte').status_code, 302)

    def test_parcours_complet_du_visiteur_au_compte_supprime(self):
        self.assertEqual(self.analyser().status_code, 200)

        reponse = self.inscrire()
        self.assertEqual(reponse.status_code, 303)
        self.assertTrue(reponse.headers['Location'].endswith('/compte'))
        page = self.web.get('/compte').get_data(as_text=True)
        self.assertIn(EMAIL, page)
        self.assertIn('Mon espace', self.web.get('/').get_data(as_text=True))
        self.assertEqual(self.analyser().status_code, 200)

        export = self.web.get('/compte/export')
        self.assertEqual(export.status_code, 200)
        self.assertIn('attachment', export.headers['Content-Disposition'])
        donnees = json.loads(export.get_data(as_text=True))
        self.assertEqual(donnees['email'], EMAIL)
        self.assertEqual(donnees['favoris'], [])
        self.assertNotIn(MOT_DE_PASSE, export.get_data(as_text=True))
        self.assertNotIn('mot_de_passe', donnees)

        self.web.get('/compte')
        with self.web.session_transaction() as session:
            jeton = session['csrf']
        reponse = self.web.post('/compte/modifier', data={'csrf_token': jeton, 'email': 'nouveau@example.org',
                                                          'mot_de_passe': MOT_DE_PASSE})
        self.assertEqual(reponse.status_code, 303)
        self.assertEqual(json.loads(self.web.get('/compte/export').get_data(as_text=True))['email'],
                         'nouveau@example.org')

        reponse = self.web.post('/deconnexion', data={'csrf_token': jeton})
        self.assertEqual(reponse.status_code, 303)
        self.assertEqual(self.web.get('/compte').status_code, 302)
        self.assertEqual(self.web.get('/compte/export').status_code, 302)

        self.assertEqual(self.formulaire('/connexion', email='nouveau@example.org',
                                         mot_de_passe='mauvais-mot-de-passe').status_code, 401)
        self.assertEqual(self.formulaire('/connexion', email='nouveau@example.org',
                                         mot_de_passe=MOT_DE_PASSE).status_code, 303)
        self.assertEqual(self.web.get('/compte').status_code, 200)

        self.web.get('/compte')
        with self.web.session_transaction() as session:
            jeton = session['csrf']
        refus = self.web.post('/compte/supprimer', data={'csrf_token': jeton, 'mot_de_passe': MOT_DE_PASSE})
        self.assertEqual(refus.status_code, 400)
        self.assertEqual(len(self.base.comptes), 1)
        reponse = self.web.post('/compte/supprimer', data={'csrf_token': jeton, 'mot_de_passe': MOT_DE_PASSE,
                                                           'confirmer': 'oui'})
        self.assertEqual(reponse.status_code, 303)
        self.assertEqual(self.base.comptes, {})
        self.assertEqual(self.base.sessions, {})
        self.assertEqual(self.web.get('/compte').status_code, 302)
        self.assertEqual(self.formulaire('/connexion', email='nouveau@example.org',
                                         mot_de_passe=MOT_DE_PASSE).status_code, 401)
        self.assertEqual(self.analyser().status_code, 200)

    def test_un_compte_ne_voit_pas_les_donnees_d_un_autre(self):
        self.base.creer('autre@example.org', 'autre-mot-de-passe')
        self.inscrire()
        donnees = json.loads(self.web.get('/compte/export').get_data(as_text=True))
        self.assertEqual(donnees['email'], EMAIL)
        self.assertNotIn('autre@example.org', self.web.get('/compte').get_data(as_text=True))

    def test_session_inconnue_equivaut_a_pas_de_compte(self):
        with self.web.session_transaction() as session:
            session['sid'] = 'session-forgee'
        self.assertEqual(self.web.get('/compte').status_code, 302)
        self.assertEqual(self.web.get('/').status_code, 200)

    def favori(self, action, commune='05023', culture='VIGNE'):
        self.web.get('/compte')
        with self.web.session_transaction() as session:
            jeton = session['csrf']
        with patch('dev.database.selection', return_value=(VILLE, CULTURE)):
            return self.web.post(f'/favoris/{action}', data={'commune': commune, 'culture': culture,
                                                              'csrf_token': jeton})

    def test_favoris_de_l_ajout_a_la_suppression_du_compte(self):
        self.inscrire()
        self.assertIn('☆ Ajouter aux favoris', self.analyser().get_data(as_text=True))

        reponse = self.favori('ajouter')
        self.assertEqual(reponse.status_code, 303)
        self.assertTrue(reponse.headers['Location'].endswith('/compte#favoris'))
        self.assertIn('★ Dans vos favoris', self.analyser().get_data(as_text=True))
        self.assertIn('Vigne</strong> à Briançon', self.web.get('/compte').get_data(as_text=True))

        self.assertEqual(self.favori('ajouter').status_code, 303)
        self.assertEqual(self.base.favoris[1], [('05023', 'VIGNE')])
        self.assertEqual(json.loads(self.web.get('/compte/export').get_data(as_text=True))['favoris'],
                         [{'id_commune': '05023', 'id_culture': 'VIGNE'}])

        self.web.get('/compte')
        with self.web.session_transaction() as session:
            jeton = session['csrf']
        self.assertEqual(self.web.post('/deconnexion', data={'csrf_token': jeton}).status_code, 303)
        self.assertEqual(self.formulaire('/connexion', email=EMAIL, mot_de_passe=MOT_DE_PASSE).status_code, 303)
        self.assertIn('Vigne</strong> à Briançon', self.web.get('/compte').get_data(as_text=True))

        self.assertEqual(self.favori('retirer').status_code, 303)
        self.assertEqual(self.base.favoris[1], [])
        self.assertIn('Aucun favori', self.web.get('/compte').get_data(as_text=True))

        self.favori('ajouter')
        reponse = self.web.post('/compte/supprimer', data={'csrf_token': self.jeton('/compte'),
                                                           'mot_de_passe': MOT_DE_PASSE, 'confirmer': 'oui'})
        self.assertEqual(reponse.status_code, 303)
        self.assertEqual(self.base.favoris, {})

    def test_un_compte_ne_voit_ni_ne_retire_les_favoris_d_un_autre(self):
        self.inscrire()
        self.favori('ajouter')
        premier = self.web
        self.web = app.test_client()
        self.formulaire('/inscription', email='autre@example.org', mot_de_passe='autre-mot-de-passe',
                        confirmation='autre-mot-de-passe', conditions='oui')
        self.assertNotIn('Briançon', self.web.get('/compte').get_data(as_text=True))
        self.assertEqual(self.favori('retirer').status_code, 303)
        self.assertEqual(self.base.favoris[1], [('05023', 'VIGNE')])
        self.assertNotIn('Dans vos favoris', self.analyser().get_data(as_text=True))
        self.web = premier

    def test_visiteur_sans_compte_ne_peut_pas_enregistrer_de_favori(self):
        reponse = self.web.post('/favoris/ajouter', data={'commune': '05023', 'culture': 'VIGNE'})
        self.assertEqual(reponse.status_code, 302)
        self.assertEqual(self.base.favoris, {})


if __name__ == '__main__':
    unittest.main()
