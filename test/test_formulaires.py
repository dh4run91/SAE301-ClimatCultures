"""Tests sans MySQL ni réseau : python -m unittest discover -s test -p test_formulaires.py

Entrées invalides des formulaires : évaluation, connexion, inscription,
modification et suppression du compte. Une entrée invalide est refusée
avant tout accès à la base.
"""
import unittest
from unittest.mock import patch

from app import app

COMPTE = {'id_compte': 7, 'email': 'a@example.org', 'date_creation': None, 'derniere_visite': None}
SECRET = 'secret-test-' * 5
BON = dict(email='exemple@example.org', mot_de_passe='mot-de-passe-test',
           confirmation='mot-de-passe-test', conditions='oui')

COMMUNES_INVALIDES = ('', 'abc', '0502', '050234', '05O23', '05023; DROP TABLE Compte', "05023' OR '1'='1",
                      '2C001', '../../etc/passwd', '<script>alert(1)</script>', '05023\x00', ' 05023x')
CULTURES_INVALIDES = ('', 'vigne', 'VIGNE; DROP TABLE Compte', 'V' * 21, 'VIGNE\x00', '<b>VIGNE</b>', '1VIGNE')


class Base(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        self.config = patch.dict(app.config, {'SECRET_KEY': SECRET, 'SESSION_COOKIE_SECURE': False})
        self.config.start()
        self.addCleanup(self.config.stop)
        self.web = app.test_client()

    def jeton(self, url):
        self.web.get(url)
        with self.web.session_transaction() as session:
            return session['csrf']

    def connecte(self):
        self.web.get('/connexion')
        with self.web.session_transaction() as session:
            session['sid'] = 'session-test'
            session['csrf'] = 'jeton-de-test'
        return patch('dev.comptes.lire_session', return_value=COMPTE)


class EvaluationTests(Base):
    def test_entrees_invalides_refusees_avant_la_base(self):
        with patch('dev.database.selection') as selection, patch('dev.analyse.analyser') as analyser:
            for commune in COMMUNES_INVALIDES:
                r = self.web.post('/evaluation', data={'commune': commune, 'culture': 'VIGNE'})
                self.assertEqual(r.status_code, 400, repr(commune))
            for culture in CULTURES_INVALIDES:
                r = self.web.post('/evaluation', data={'commune': '05023', 'culture': culture})
                self.assertEqual(r.status_code, 400, repr(culture))
            for donnees in ({}, {'commune': '05023'}, {'culture': 'VIGNE'}):
                self.assertEqual(self.web.post('/evaluation', data=donnees).status_code, 400, donnees)
        selection.assert_not_called()
        analyser.assert_not_called()

    def test_codes_valides_acceptes_dont_la_corse(self):
        for commune in ('05023', '2A004', '2B033'):
            with patch('dev.database.selection', return_value=(None, None)) as selection:
                r = self.web.post('/evaluation', data={'commune': commune, 'culture': 'VIGNE'})
            self.assertEqual(r.status_code, 404, commune)
            selection.assert_called_once_with(commune, 'VIGNE')

    def test_corps_trop_volumineux(self):
        r = self.web.post('/evaluation', data={'commune': '05023', 'culture': 'VIGNE', 'x': 'a' * 5000})
        self.assertEqual(r.status_code, 413)

    def test_get_renvoie_vers_la_selection(self):
        r = self.web.get('/evaluation')
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers['Location'].endswith('/analyser'))

    def test_valeurs_dans_l_url_non_reflechies(self):
        piege = '"><script>alert(1)</script>'
        with patch('dev.database.selections', return_value=([], [])):
            r = self.web.get('/analyser', query_string={'commune': piege, 'culture': piege})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('<script>alert(1)', r.get_data(as_text=True))


class AuthentificationTests(Base):
    def poster(self, url, **changes):
        donnees = dict(BON, csrf_token=self.jeton(url))
        donnees.update(changes)
        return self.web.post(url, data=donnees)

    def test_inscription_invalide_refusee_sans_ecriture(self):
        invalides = [dict(email=''), dict(email='a'), dict(email='a@b'), dict(email='a b@example.org'),
                     dict(email='x' * 300 + '@example.org'), dict(mot_de_passe='x' * 11, confirmation='x' * 11),
                     dict(mot_de_passe='x' * 73, confirmation='x' * 73),
                     dict(mot_de_passe='é' * 37, confirmation='é' * 37),
                     dict(mot_de_passe='a' * 12 + '\x00', confirmation='a' * 12 + '\x00'),
                     dict(confirmation='autre-mot-de-passe-test'), dict(conditions='non'), dict(conditions='')]
        with patch('dev.comptes.creer') as creer, patch('dev.comptes.limiter', return_value=True):
            for changement in invalides:
                self.assertEqual(self.poster('/inscription', **changement).status_code, 400, changement)
        creer.assert_not_called()

    def test_champs_manquants_refuses(self):
        with patch('dev.comptes.creer') as creer, patch('dev.comptes.authentifier') as authentifier:
            for url in ('/inscription', '/connexion'):
                jeton = self.jeton(url)
                self.assertEqual(self.web.post(url, data={'csrf_token': jeton}).status_code, 400, url)
        creer.assert_not_called()
        authentifier.assert_not_called()

    def test_formulaire_sans_jeton_refuse(self):
        with patch('dev.comptes.creer') as creer, patch('dev.comptes.authentifier') as authentifier:
            self.web.get('/inscription')
            self.assertEqual(self.web.post('/inscription', data=BON).status_code, 400)
            self.assertEqual(self.web.post('/connexion', data=BON).status_code, 400)
            self.assertEqual(self.web.post('/inscription', data=dict(BON, csrf_token='faux')).status_code, 400)
        creer.assert_not_called()
        authentifier.assert_not_called()

    def test_corps_trop_volumineux(self):
        r = self.web.post('/connexion', data=dict(BON, csrf_token=self.jeton('/connexion'), x='a' * 5000))
        self.assertEqual(r.status_code, 413)

    def test_trop_de_tentatives(self):
        with patch('dev.comptes.limiter', return_value=False), patch('dev.comptes.authentifier') as authentifier:
            r = self.poster('/connexion')
        self.assertEqual(r.status_code, 429)
        authentifier.assert_not_called()

    def test_mauvais_identifiants_message_neutre(self):
        with patch('dev.comptes.limiter', return_value=True), patch('dev.comptes.authentifier', return_value=None):
            r = self.poster('/connexion')
        self.assertEqual(r.status_code, 401)
        self.assertIn('Adresse e-mail ou mot de passe incorrect', r.get_data(as_text=True))

    def test_adresse_deja_utilisee_message_neutre(self):
        class Doublon(Exception):
            errno = 1062
        with patch('dev.comptes.limiter', return_value=True), patch('dev.comptes.creer', side_effect=Doublon()):
            r = self.poster('/inscription')
        self.assertEqual(r.status_code, 409)
        self.assertNotIn('existe déjà', r.get_data(as_text=True))


class CompteTests(Base):
    def poster(self, url, **donnees):
        donnees.setdefault('csrf_token', 'jeton-de-test')
        return self.web.post(url, data=donnees)

    def test_modification_invalide_refusee(self):
        with self.connecte(), patch('dev.comptes.modifier_email') as modifier, \
             patch('dev.comptes.verifier_mot_de_passe', return_value=True), patch('dev.comptes.limiter', return_value=True):
            for donnees in (dict(email='', mot_de_passe='x' * 12), dict(email='pas-un-email', mot_de_passe='x' * 12),
                            dict(email='b@example.org', mot_de_passe=''), dict(email='b@example.org', mot_de_passe='x' * 73),
                            dict(email='b@example.org', mot_de_passe='x' * 12, csrf_token='faux')):
                self.assertEqual(self.poster('/compte/modifier', **donnees).status_code, 400, donnees)
        modifier.assert_not_called()

    def test_mauvais_mot_de_passe_refuse(self):
        with self.connecte(), patch('dev.comptes.modifier_email') as modifier, \
             patch('dev.comptes.verifier_mot_de_passe', return_value=False), patch('dev.comptes.limiter', return_value=True):
            r = self.poster('/compte/modifier', email='b@example.org', mot_de_passe='x' * 12)
        self.assertEqual(r.status_code, 401)
        modifier.assert_not_called()

    def test_suppression_sans_confirmation_ou_jeton_refusee(self):
        with self.connecte(), patch('dev.comptes.supprimer') as supprimer, \
             patch('dev.comptes.verifier_mot_de_passe', return_value=True), patch('dev.comptes.limiter', return_value=True):
            self.assertEqual(self.poster('/compte/supprimer', mot_de_passe='x' * 12).status_code, 400)
            self.assertEqual(self.poster('/compte/supprimer', mot_de_passe='x' * 12, confirmer='non').status_code, 400)
            self.assertEqual(self.poster('/compte/supprimer', mot_de_passe='x' * 12, confirmer='oui',
                                         csrf_token='faux').status_code, 400)
            self.assertEqual(self.poster('/compte/supprimer', mot_de_passe='', confirmer='oui').status_code, 400)
        supprimer.assert_not_called()

    def test_adresse_deja_prise_message_neutre(self):
        class Doublon(Exception):
            errno = 1062
        with self.connecte(), patch('dev.comptes.verifier_mot_de_passe', return_value=True), \
             patch('dev.comptes.limiter', return_value=True), patch('dev.comptes.modifier_email', side_effect=Doublon()):
            r = self.poster('/compte/modifier', email='b@example.org', mot_de_passe='x' * 12)
        self.assertEqual(r.status_code, 409)
        self.assertIn('ne peut pas être utilisée', r.get_data(as_text=True))

    def test_pannes_de_base_sans_fuite(self):
        def panne(*args, **kwargs):
            raise RuntimeError('base secret-xyz')
        with self.connecte(), patch('dev.comptes.verifier_mot_de_passe', side_effect=panne), \
             patch('dev.comptes.limiter', return_value=True):
            for url, donnees in (('/compte/modifier', dict(email='b@example.org', mot_de_passe='x' * 12)),
                                 ('/compte/supprimer', dict(mot_de_passe='x' * 12, confirmer='oui'))):
                r = self.poster(url, **donnees)
                self.assertEqual(r.status_code, 503, url)
                self.assertNotIn('secret-xyz', r.get_data(as_text=True))
        with self.connecte(), patch('dev.comptes.exporter', side_effect=panne):
            r = self.web.get('/compte/export')
        self.assertEqual(r.status_code, 503)
        self.assertNotIn('secret-xyz', r.get_data(as_text=True))


if __name__ == '__main__':
    unittest.main()
