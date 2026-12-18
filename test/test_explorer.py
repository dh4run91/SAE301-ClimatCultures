"""Tests des routes Flask Explorer. Aucun accès à la BDD de production."""
import unittest
from unittest.mock import patch

from app import app
from dev import explorer_repository as repo
from test_explorer_repository import base_fixture, charger_fixture


class ExplorerWebTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        self.web = app.test_client()

    @patch('dev.explorer.repo.charger')
    def test_page_sans_connexion_bdd(self, charger):
        r = self.web.get('/explorer')
        self.assertEqual(r.status_code, 200)
        self.assertIn(b'id="explorer"', r.data)
        self.assertIn(b'explorer-data.js', r.data)
        charger.assert_not_called()

    @patch('dev.explorer.repo.charger')
    def test_accueil_inchange_avec_lien(self, charger):
        r = self.web.get('/')
        self.assertEqual(r.status_code, 200)
        self.assertIn(b'href="/explorer"', r.data)
        self.assertNotIn(b'explorer-map.js', r.data)
        charger.assert_not_called()

    def test_donnees_lecture_seule(self):
        db = base_fixture()
        try:
            p, _ = charger_fixture(db, 'VIGNE')
        finally:
            db.close()
        with patch('dev.explorer.repo.charger', return_value=p) as c, patch('faits.ecrire_faits') as e, patch('requests.Session.get') as api:
            r = self.web.get('/explorer/donnees?culture=VIGNE')
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json['culture'], 'VIGNE')
            self.assertEqual(r.headers['Cache-Control'], 'no-store')
            c.assert_called_once_with('VIGNE')
            e.assert_not_called(); api.assert_not_called()

    @patch('dev.explorer.repo.charger')
    def test_post_interdit(self, charger):
        self.assertEqual(self.web.post('/explorer/donnees', data={'culture':'VIGNE'}).status_code, 405)
        charger.assert_not_called()

    @patch('dev.explorer.repo.charger', side_effect=KeyError('culture'))
    def test_culture_non_valide(self, _):
        self.assertEqual(self.web.get('/explorer/donnees?culture=SOJA').status_code, 400)

    @patch('dev.explorer.repo.charger', side_effect=RuntimeError('password=SECRET'))
    def test_panne_sans_secret(self, _):
        r = self.web.get('/explorer/donnees')
        self.assertEqual(r.status_code, 503)
        self.assertNotIn(b'SECRET', r.data)

    @patch('dev.explorer.repo.charger', side_effect=repo.PerimetreIncompatible('horizons'))
    def test_perimetre_incompatible(self, _):
        self.assertEqual(self.web.get('/explorer/donnees').status_code, 503)
