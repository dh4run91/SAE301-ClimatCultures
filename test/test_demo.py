"""Tests sans MySQL ni réseau : python -m unittest discover -s test -p test_demo.py

Cas qui cassent pendant une démonstration (issue #108) : une panne ou un geste
maladroit donne une page lisible, jamais une erreur 500 ni une trace technique.
"""
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from app import app
from dev import client_openmeteo

RACINE = Path(__file__).resolve().parent.parent
VILLE = {'id_commune': '51454', 'nom': 'Reims', 'nom_region': 'Grand Est', 'latitude': 49.25, 'longitude': 4.03}
CULTURE = {'id_culture': 'VIGNE', 'nom': 'Vigne', 'gdd_maturite_cj': 1300}
FORMULAIRE = {'commune': '51454', 'culture': 'VIGNE'}
PAGES = ('/', '/analyser', '/explorer', '/explorer/donnees?culture=VIGNE', '/donnees-climatiques',
         '/donnees-climatiques/series?commune=51454', '/analyse-regionale?region=44&culture=VIGNE', '/informations',
         '/mentions-legales', '/donnees-personnelles', '/connexion')


def ligne(valeur, modele='MRI_AGCM3_2_S', horizon='PROJ_2041_2050'):
    return {'indicateur': 'gdd', 'unite': 'degres-jours', 'id_horizon': horizon, 'libelle': horizon,
            'id_modele': modele, 'valeur': valeur, 'nb_annees': 10 if valeur is not None else None}


class DemoSansFiletTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        config = patch.dict(app.config, {'SECRET_KEY': 'secret-test-' * 5, 'SESSION_COOKIE_SECURE': False})
        config.start()
        self.addCleanup(config.stop)
        self.web = app.test_client()

    def analyser(self, effet=None, lignes=None):
        with patch('dev.database.selection', return_value=(VILLE, CULTURE)), \
             patch('dev.analyse.analyser', side_effect=effet, return_value=lignes):
            return self.web.post('/evaluation', data=FORMULAIRE)

    def test_chaque_panne_du_service_climatique_donne_une_page_lisible(self):
        for code, (message, statut) in client_openmeteo.ErreurClimat.messages.items():
            with self.subTest(code=code):
                reponse = self.analyser(effet=client_openmeteo.ErreurClimat(code, retry_after=30))
                page = reponse.get_data(as_text=True)
                self.assertEqual(reponse.status_code, statut)
                self.assertIn(message, page)
                self.assertNotIn('Traceback', page)
                self.assertEqual(reponse.headers['Retry-After'], '30')

    def test_double_clic_pendant_une_analyse(self):
        reponse = self.analyser(effet=client_openmeteo.ErreurClimat('occupe'))
        self.assertEqual(reponse.status_code, 503)
        self.assertIn('Une autre analyse est en cours', reponse.get_data(as_text=True))

    def test_panne_imprevue_sans_detail_technique(self):
        reponse = self.analyser(effet=RuntimeError('mot-de-passe-secret'))
        page = reponse.get_data(as_text=True)
        self.assertEqual(reponse.status_code, 503)
        self.assertIn('Analyse momentanément impossible', page)
        self.assertNotIn('mot-de-passe-secret', page)

    def test_culture_non_calculable_n_affiche_ni_zero_ni_erreur(self):
        reponse = self.analyser(lignes=[ligne(None), ligne(None, 'CMCC_CM2_VHR4')])
        page = reponse.get_data(as_text=True)
        self.assertEqual(reponse.status_code, 200)
        self.assertNotIn('Traceback', page)
        self.assertIn('non calculable', page.lower())

    def test_retour_arriere_et_rechargement(self):
        reponse = self.web.get('/evaluation')
        self.assertEqual(reponse.status_code, 302)
        self.assertTrue(reponse.headers['Location'].endswith('/analyser'))
        script = (RACINE / 'static' / 'js' / 'analyser.js').read_text(encoding='utf-8')
        self.assertIn("addEventListener('submit'", script)
        self.assertIn('disabled = true', script)
        self.assertIn("addEventListener('pageshow'", script)
        self.assertIn('disabled=false', script.replace(' ', ''))

    def test_commune_ou_culture_inconnue_ou_non_validee(self):
        with patch('dev.database.selection', return_value=(None, None)):
            self.assertEqual(self.web.post('/evaluation', data=FORMULAIRE).status_code, 404)
        with patch('dev.database.selection', return_value=(VILLE, dict(CULTURE, id_culture='COLZA_H'))):
            reponse = self.web.post('/evaluation', data={'commune': '51454', 'culture': 'COLZA_H'})
        self.assertEqual(reponse.status_code, 422)
        self.assertIn('en cours de validation', reponse.get_data(as_text=True))

    def test_pages_sans_aucun_fait_en_base(self):
        connexion = MagicMock()
        connexion.cursor.return_value.fetchall.return_value = []
        connexion.cursor.return_value.fetchone.return_value = None
        with patch('dev.database.lire', return_value=[]), patch('dev.database.selections', return_value=([], [])), \
             patch('dev.database.connecter', return_value=connexion), patch('faits.connecter', return_value=connexion):
            for url in PAGES:
                with self.subTest(url=url):
                    reponse = self.web.get(url)
                    self.assertIn(reponse.status_code, (200, 400, 404, 503))
                    self.assertNotIn('Traceback', reponse.get_data(as_text=True))

    def test_pages_quand_la_base_est_coupee(self):
        coupure = RuntimeError('base coupée')
        with patch('dev.database.lire', side_effect=coupure), patch('dev.database.selections', side_effect=coupure), \
             patch('dev.database.connecter', side_effect=coupure), patch('faits.connecter', side_effect=coupure):
            for url in PAGES:
                with self.subTest(url=url):
                    reponse = self.web.get(url)
                    page = reponse.get_data(as_text=True)
                    self.assertIn(reponse.status_code, (200, 503))
                    self.assertNotIn('Traceback', page)
                    self.assertNotIn('base coupée', page)


if __name__ == '__main__':
    unittest.main()
