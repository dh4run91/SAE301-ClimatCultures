"""Tests sans MySQL ni réseau : python -m unittest discover -s test -p test_accueil.py

Page d'accueil (issue #142) : compteurs lus en base, contenu selon la connexion, repli sans base.
"""
import unittest
from unittest.mock import patch

from app import app

COMMUNES = [{'id_commune': '51454', 'nom': 'Reims', 'nom_region': 'Grand Est'},
            {'id_commune': '34172', 'nom': 'Montpellier', 'nom_region': 'Occitanie'},
            {'id_commune': '05023', 'nom': 'Briançon', 'nom_region': 'PACA'}]
CULTURES = [{'id_culture': 'VIGNE', 'nom': 'Vigne'}, {'id_culture': 'MAIS_GRAIN', 'nom': 'Maïs grain'},
            {'id_culture': 'COLZA_H', 'nom': 'Colza'}]
COMPTE = {'id_compte': 1, 'email': 'a@example.org', 'date_creation': 'x', 'derniere_visite': 'x'}
FAVORIS = [{'id_commune': '51454', 'commune': 'Reims', 'nom_region': 'Grand Est', 'id_culture': 'VIGNE', 'culture': 'Vigne'}]


def en_panne(*args, **kwargs):
    raise RuntimeError('base indisponible secret-xyz')


class AccueilTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        config = patch.dict(app.config, {'SECRET_KEY': 'secret-test-' * 5, 'SESSION_COOKIE_SECURE': False})
        config.start()
        self.addCleanup(config.stop)
        self.addCleanup(patch.stopall)
        self.web = app.test_client()
        patch('dev.database.selections', return_value=(COMMUNES, CULTURES)).start()

    def connecte(self, favoris=FAVORIS):
        with self.web.session_transaction() as session:
            session['sid'] = 'session-test'
        patch('dev.comptes.lire_session', return_value=COMPTE).start()
        if isinstance(favoris, Exception):
            patch('dev.favoris.lister', side_effect=favoris).start()
        else:
            patch('dev.favoris.lister', return_value=favoris).start()

    def page(self):
        return self.web.get('/').get_data(as_text=True)

    def test_compteurs_venus_de_la_base_dans_la_carte_du_haut(self):
        page = self.page()
        self.assertIn('3 communes de référence, dans 3 régions', page)
        self.assertIn('2 cultures : Vigne, Maïs grain', page)
        self.assertIn('2 modèles climatiques', page)

    def test_la_culture_en_validation_n_est_pas_comptee_ni_citee(self):
        page = self.page()
        self.assertNotIn('Colza', page)
        self.assertNotIn('COLZA_H', page)

    def test_un_seul_point_d_entree_vers_l_analyse(self):
        page = self.page()
        self.assertNotIn('<form', page)
        self.assertEqual(page.count('Lancer une analyse'), 1)

    def test_acces_rapides_vers_toutes_les_fonctionnalites(self):
        page = self.page()
        for lien in ('/analyser', '/explorer', '/donnees-climatiques', '/analyse-regionale', '/informations', '/connexion'):
            self.assertIn(f'<a class="panel" href="{lien}">', page)

    def test_visiteur_invite_a_creer_un_compte(self):
        page = self.page()
        self.assertIn('/inscription', page)
        self.assertNotIn('Vos analyses favorites', page)

    def test_connecte_voit_ses_favoris_et_mon_espace(self):
        self.connecte()
        page = self.page()
        self.assertIn('Vos analyses favorites', page)
        self.assertIn('Reims · Vigne', page)
        self.assertIn('/analyser?commune=51454&amp;culture=VIGNE', page)
        self.assertIn('/compte#favoris', page)
        self.assertIn('Mon espace', page)
        self.assertNotIn('Créer un compte', page)

    def test_au_plus_trois_favoris(self):
        autres = [dict(FAVORIS[0], id_commune=str(i)) for i in range(6)]
        with patch('dev.accueil.MAX_FAVORIS', 3):
            self.connecte(favoris=autres)
            self.assertEqual(self.page().count('Relancer →'), 3)

    def test_connecte_sans_favori(self):
        self.connecte(favoris=[])
        self.assertIn('Aucun favori pour le moment', self.page())

    def test_favoris_indisponibles_la_page_reste_affichee(self):
        self.connecte(favoris=RuntimeError('secret-xyz'))
        reponse = self.web.get('/')
        self.assertEqual(reponse.status_code, 200)
        page = reponse.get_data(as_text=True)
        self.assertIn('momentanément indisponibles', page)
        self.assertNotIn('secret-xyz', page)

    def test_sans_base_la_page_reste_lisible_avec_ses_liens(self):
        patch('dev.database.selections', side_effect=en_panne).start()
        reponse = self.web.get('/')
        page = reponse.get_data(as_text=True)
        self.assertEqual(reponse.status_code, 200)
        self.assertIn('Des communes de référence', page)
        self.assertNotRegex(page, r'\d+ communes de référence')
        self.assertNotIn('secret-xyz', page)
        self.assertIn('Lancer une analyse', page)
        self.assertIn('/explorer', page)

    def test_plus_de_mention_du_perimetre_mvp(self):
        self.assertNotIn('MVP', self.page())


if __name__ == '__main__':
    unittest.main()
