"""Tests sans MySQL ni réseau : python -m unittest discover -s test -p test_routes.py

Chaque route de l'application est exercée : base indisponible, avec et sans
compte, avec et sans clé secrète. Une route ajoutée sans test fait échouer
test_chaque_route_est_couverte.
"""
import unittest
from unittest.mock import patch

from app import app

COMPTE = {'id_compte': 7, 'email': 'a@example.org', 'date_creation': None, 'derniere_visite': None}
SECRET = 'secret-test-' * 5

PAGES_GET = ('/', '/analyser', '/explorer', '/explorer/donnees', '/donnees-climatiques',
             '/donnees-climatiques/series', '/analyse-regionale', '/informations',
             '/mentions-legales', '/donnees-personnelles', '/connexion', '/inscription',
             '/compte', '/compte/export', '/analyse-regionale/export')
ROUTES_POST = ('/evaluation', '/compte/modifier', '/compte/supprimer', '/deconnexion',
               '/connexion', '/inscription', '/favoris/ajouter', '/favoris/retirer', '/evaluation/export')
PUBLIQUES_SANS_BASE = ('/', '/explorer', '/informations', '/mentions-legales', '/donnees-personnelles')
PRIVEES = ('/compte', '/compte/export')
POST_PRIVES = ('/compte/modifier', '/compte/supprimer', '/favoris/ajouter', '/favoris/retirer')
COUVERTES = set(PAGES_GET) | set(ROUTES_POST)


def base_en_panne(*args, **kwargs):
    raise RuntimeError('base indisponible secret-xyz')


class RoutesTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        self.config = patch.dict(app.config, {'SECRET_KEY': SECRET, 'SESSION_COOKIE_SECURE': False})
        self.config.start()
        self.addCleanup(self.config.stop)
        self.web = app.test_client()

    def en_panne(self):
        return (patch('dev.database.lire', side_effect=base_en_panne),
                patch('dev.database.selections', side_effect=base_en_panne),
                patch('dev.database.selection', side_effect=base_en_panne),
                patch('dev.database.connecter', side_effect=base_en_panne))

    def connecte(self):
        with self.web.session_transaction() as session:
            session['sid'] = 'session-test'

    def test_chaque_route_est_couverte(self):
        regles = {r.rule for r in app.url_map.iter_rules() if r.endpoint != 'static'}
        self.assertEqual(regles, COUVERTES, 'route ajoutée ou retirée : mettre à jour ce test et en écrire un pour elle')

    def test_base_indisponible_jamais_d_erreur_500_ni_de_fuite(self):
        patchs = self.en_panne()
        for p in patchs:
            p.start()
            self.addCleanup(p.stop)
        reponses = [(u, self.web.get(u)) for u in PAGES_GET]
        reponses += [(u, self.web.post(u, data={'commune': '05023', 'culture': 'VIGNE'})) for u in ROUTES_POST]
        for url, reponse in reponses:
            self.assertIn(reponse.status_code, (200, 302, 400, 503), url)
            corps = reponse.get_data(as_text=True)
            self.assertNotIn('secret-xyz', corps, url)
            self.assertNotIn('Traceback', corps, url)

    def test_pages_publiques_sans_compte(self):
        patchs = self.en_panne()
        for p in patchs:
            p.start()
            self.addCleanup(p.stop)
        for url in PUBLIQUES_SANS_BASE:
            self.assertEqual(self.web.get(url).status_code, 200, url)
        with patch('dev.database.selections', return_value=([], [])):
            self.assertEqual(self.web.get('/analyser').status_code, 200)

    def test_pages_privees_renvoient_vers_la_connexion(self):
        for url in PRIVEES:
            reponse = self.web.get(url)
            self.assertEqual(reponse.status_code, 302, url)
            self.assertTrue(reponse.headers['Location'].endswith('/connexion'), url)
        for url in POST_PRIVES:
            reponse = self.web.post(url, data={'mot_de_passe': 'x' * 12})
            self.assertEqual(reponse.status_code, 302, url)
            self.assertTrue(reponse.headers['Location'].endswith('/connexion'), url)

    def test_deconnexion_exige_un_jeton(self):
        self.assertEqual(self.web.post('/deconnexion').status_code, 400)
        self.assertEqual(self.web.get('/deconnexion').status_code, 405)

    def test_sans_cle_secrete_l_espace_personnel_est_indisponible(self):
        with patch.dict(app.config, {'SECRET_KEY': None}):
            web = app.test_client()
            for url in ('/connexion', '/inscription', '/compte', '/compte/export'):
                self.assertEqual(web.get(url).status_code, 503, url)
            for url in POST_PRIVES + ('/deconnexion',):
                self.assertEqual(web.post(url).status_code, 400 if url == '/deconnexion' else 503, url)
            self.assertEqual(web.get('/').status_code, 200)

    def test_pages_publiques_avec_compte(self):
        self.connecte()
        with patch('dev.comptes.lire_session', return_value=COMPTE), patch('dev.favoris.lister', return_value=[]), \
             patch('dev.database.selections', return_value=([], [])):
            accueil = self.web.get('/')
            for url in ('/', '/analyser', '/explorer', '/informations', '/mentions-legales',
                        '/donnees-personnelles'):
                self.assertEqual(self.web.get(url).status_code, 200, url)
            self.assertIn('Mon espace', accueil.get_data(as_text=True))
            self.assertEqual(self.web.get('/compte').status_code, 200)
            self.assertTrue(self.web.get('/connexion').headers['Location'].endswith('/compte'))

    def test_pages_privees_non_mises_en_cache(self):
        self.connecte()
        with patch('dev.comptes.lire_session', return_value=COMPTE), patch('dev.favoris.lister', return_value=[]):
            reponse = self.web.get('/compte')
        self.assertEqual(reponse.headers['Cache-Control'], 'no-store')

    def test_en_tetes_de_securite_partout(self):
        for url in ('/', '/informations', '/connexion', '/mentions-legales'):
            en_tetes = self.web.get(url).headers
            self.assertEqual(en_tetes['X-Content-Type-Options'], 'nosniff', url)
            self.assertEqual(en_tetes['X-Frame-Options'], 'DENY', url)
            self.assertEqual(en_tetes['Referrer-Policy'], 'no-referrer', url)

    def test_methodes_non_prevues_refusees(self):
        for url in ('/', '/analyser', '/explorer', '/explorer/donnees', '/donnees-climatiques',
                    '/donnees-climatiques/series', '/analyse-regionale', '/informations',
                    '/mentions-legales', '/donnees-personnelles', '/compte', '/compte/export'):
            self.assertEqual(self.web.post(url).status_code, 405, url)
        for url in POST_PRIVES + ('/deconnexion',):
            self.assertEqual(self.web.get(url).status_code, 405, url)
        for url in ('/', '/informations', '/connexion'):
            self.assertEqual(self.web.delete(url).status_code, 405, url)


if __name__ == '__main__':
    unittest.main()
