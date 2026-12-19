"""Tests sans MySQL ni réseau : python -m unittest discover -s test -p test_favoris.py

Routes des favoris (issue #140) : droits, jeton CSRF, entrées invalides, affichage.
Les requêtes SQL sont vérifiées dans test_comptes_sql.py, le parcours complet
dans test_parcours.py.
"""
import unittest
from datetime import datetime
from unittest.mock import patch

from app import app

SECRET = 'secret-test-' * 5
COMPTE = {'id_compte': 7, 'email': 'a@example.org', 'date_creation': datetime(2026, 1, 1), 'derniere_visite': None}
VILLE = {'id_commune': '05023', 'nom': 'Briançon', 'nom_region': 'PACA', 'latitude': 44.9, 'longitude': 6.6}
CULTURE = {'id_culture': 'VIGNE', 'nom': 'Vigne', 'gdd_maturite_cj': 1300}
LIGNES = [{'indicateur': 'gdd', 'unite': 'degres-jours', 'id_horizon': 'PROJ_2041_2050', 'libelle': '2050',
           'id_modele': m, 'valeur': v, 'nb_annees': 10}
          for m, v in (('MRI_AGCM3_2_S', 1200), ('CMCC_CM2_VHR4', 1400))]
FAVORIS = [{'id_commune': '05023', 'commune': 'Briançon', 'nom_region': 'PACA',
            'id_culture': 'VIGNE', 'culture': 'Vigne'}]


class FavorisTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        config = patch.dict(app.config, {'SECRET_KEY': SECRET, 'SESSION_COOKIE_SECURE': False})
        config.start()
        self.addCleanup(config.stop)
        self.web = app.test_client()
        for cible, valeur in (('dev.comptes.lire_session', COMPTE), ('dev.favoris.lister', FAVORIS)):
            patcher = patch(cible, return_value=valeur)
            patcher.start()
            self.addCleanup(patcher.stop)

    def connecte(self):
        with self.web.session_transaction() as session:
            session['sid'] = 'session-test'

    def jeton(self):
        self.web.get('/compte')
        with self.web.session_transaction() as session:
            return session['csrf']

    def poster(self, url, **donnees):
        base = {'commune': '05023', 'culture': 'VIGNE', 'csrf_token': self.jeton()}
        base.update(donnees)
        return self.web.post(url, data=base)

    def analyser(self):
        with patch('dev.database.selection', return_value=(VILLE, CULTURE)), \
             patch('dev.analyse.analyser', return_value=LIGNES):
            return self.web.post('/evaluation', data={'commune': '05023', 'culture': 'VIGNE'})

    def test_sans_compte_renvoi_vers_la_connexion(self):
        with patch('dev.favoris.ajouter') as ajouter, patch('dev.favoris.retirer') as retirer:
            for url in ('/favoris/ajouter', '/favoris/retirer'):
                reponse = self.web.post(url, data={'commune': '05023', 'culture': 'VIGNE'})
                self.assertEqual(reponse.status_code, 302, url)
                self.assertTrue(reponse.headers['Location'].endswith('/connexion'), url)
            ajouter.assert_not_called()
            retirer.assert_not_called()

    def test_les_deux_routes_refusent_get(self):
        self.connecte()
        for url in ('/favoris/ajouter', '/favoris/retirer'):
            self.assertEqual(self.web.get(url).status_code, 405, url)

    def test_jeton_obligatoire(self):
        self.connecte()
        self.jeton()
        with patch('dev.favoris.ajouter') as ajouter, patch('dev.favoris.retirer') as retirer:
            for url in ('/favoris/ajouter', '/favoris/retirer'):
                for donnees in ({'commune': '05023', 'culture': 'VIGNE'},
                                {'commune': '05023', 'culture': 'VIGNE', 'csrf_token': 'faux'}):
                    self.assertEqual(self.web.post(url, data=donnees).status_code, 400, (url, donnees))
            ajouter.assert_not_called()
            retirer.assert_not_called()

    def test_entrees_invalides_refusees_avant_la_base(self):
        self.connecte()
        invalides = ({'commune': ''}, {'commune': '5023'}, {'commune': "05023' OR 1=1 --"}, {'commune': '0502a'},
                     {'culture': ''}, {'culture': 'vigne'}, {'culture': "VIGNE' OR 1=1"}, {'culture': 'COLZA_H'})
        with patch('dev.favoris.ajouter') as ajouter, patch('dev.favoris.retirer') as retirer, \
             patch('dev.database.selection') as selection:
            for url in ('/favoris/ajouter', '/favoris/retirer'):
                for champs in invalides:
                    with self.subTest(url=url, champs=champs):
                        self.assertEqual(self.poster(url, **champs).status_code, 400)
            ajouter.assert_not_called()
            retirer.assert_not_called()
            selection.assert_not_called()

    def test_commune_inconnue_refusee(self):
        self.connecte()
        with patch('dev.database.selection', return_value=(None, None)), patch('dev.favoris.ajouter') as ajouter:
            self.assertEqual(self.poster('/favoris/ajouter').status_code, 404)
            ajouter.assert_not_called()

    def test_ajout_pour_le_compte_connecte_seulement(self):
        self.connecte()
        with patch('dev.database.selection', return_value=(VILLE, CULTURE)), \
             patch('dev.favoris.ajouter', return_value=True) as ajouter:
            reponse = self.poster('/favoris/ajouter', id_compte='99', id_favori='1')
        self.assertEqual(reponse.status_code, 303)
        self.assertTrue(reponse.headers['Location'].endswith('/compte#favoris'))
        ajouter.assert_called_once_with(7, '05023', 'VIGNE')

    def test_doublon_ne_provoque_pas_d_erreur(self):
        self.connecte()
        with patch('dev.database.selection', return_value=(VILLE, CULTURE)), \
             patch('dev.favoris.ajouter', return_value=False):
            self.assertEqual(self.poster('/favoris/ajouter').status_code, 303)

    def test_retrait_pour_le_compte_connecte_seulement(self):
        self.connecte()
        with patch('dev.favoris.retirer', return_value=True) as retirer:
            reponse = self.poster('/favoris/retirer', id_compte='99')
        self.assertEqual(reponse.status_code, 303)
        retirer.assert_called_once_with(7, '05023', 'VIGNE')

    def test_base_indisponible_sans_fuite(self):
        self.connecte()
        erreur = RuntimeError('mot-de-passe-secret')
        with patch('dev.database.selection', return_value=(VILLE, CULTURE)), \
             patch('dev.favoris.ajouter', side_effect=erreur), patch('dev.favoris.retirer', side_effect=erreur):
            for url in ('/favoris/ajouter', '/favoris/retirer'):
                reponse = self.poster(url)
                self.assertEqual(reponse.status_code, 503, url)
                self.assertNotIn('mot-de-passe-secret', reponse.get_data(as_text=True))

    def test_sans_cle_secrete_indisponible(self):
        with patch.dict(app.config, {'SECRET_KEY': None}):
            web = app.test_client()
            for url in ('/favoris/ajouter', '/favoris/retirer'):
                self.assertEqual(web.post(url).status_code, 503, url)

    def poster_json(self, url, **donnees):
        base = {'commune': '05023', 'culture': 'VIGNE', 'csrf_token': self.jeton()}
        base.update(donnees)
        return self.web.post(url, data=base, headers={'Accept': 'application/json'})

    def test_bouton_de_la_page_des_resultats_reste_sur_la_page(self):
        self.connecte()
        with patch('dev.database.selection', return_value=(VILLE, CULTURE)), \
             patch('dev.favoris.ajouter', return_value=True) as ajouter, \
             patch('dev.favoris.retirer', return_value=True) as retirer:
            ajout = self.poster_json('/favoris/ajouter')
            retrait = self.poster_json('/favoris/retirer')
        for reponse, attendu in ((ajout, True), (retrait, False)):
            self.assertEqual(reponse.status_code, 200)
            self.assertEqual(reponse.get_json(), {'favori': attendu})
            self.assertNotIn('Location', reponse.headers)
        ajouter.assert_called_once_with(7, '05023', 'VIGNE')
        retirer.assert_called_once_with(7, '05023', 'VIGNE')

    def test_refus_en_json_sans_redirection_ni_fuite(self):
        erreur = RuntimeError('mot-de-passe-secret')
        avec_json = {'Accept': 'application/json'}
        anonyme = self.web.post('/favoris/ajouter', data={'commune': '05023', 'culture': 'VIGNE'}, headers=avec_json)
        self.assertEqual(anonyme.status_code, 401)
        self.assertIn('erreur', anonyme.get_json())
        self.connecte()
        sans_jeton = self.web.post('/favoris/ajouter', data={'commune': '05023', 'culture': 'VIGNE'}, headers=avec_json)
        self.assertEqual(sans_jeton.status_code, 400)
        self.assertEqual(self.poster_json('/favoris/ajouter', culture='COLZA_H').status_code, 400)
        with patch('dev.database.selection', return_value=(None, None)):
            self.assertEqual(self.poster_json('/favoris/ajouter').status_code, 404)
        with patch('dev.database.selection', return_value=(VILLE, CULTURE)), \
             patch('dev.favoris.ajouter', side_effect=erreur):
            panne = self.poster_json('/favoris/ajouter')
        self.assertEqual(panne.status_code, 503)
        self.assertNotIn('mot-de-passe-secret', panne.get_data(as_text=True))
        for reponse in (sans_jeton, panne):
            self.assertNotIn('Location', reponse.headers)
            self.assertIn('erreur', reponse.get_json())

    def test_bouton_pilote_par_le_script(self):
        self.connecte()
        with patch('dev.favoris.existe', return_value=False):
            page = self.analyser().get_data(as_text=True)
        self.assertIn('data-favori-form', page)
        self.assertIn('data-ajouter="/favoris/ajouter" data-retirer="/favoris/retirer"', page)
        self.assertRegex(page, r'data-favori-lien hidden')
        self.assertIn('js/favoris.js', page)
        with patch('dev.favoris.existe', return_value=True):
            page = self.analyser().get_data(as_text=True)
        self.assertNotRegex(page, r'data-favori-lien hidden')

    def test_favoris_en_bas_de_la_page_compte(self):
        self.connecte()
        page = self.web.get('/compte').get_data(as_text=True)
        self.assertGreater(page.index('id="favoris"'), page.index('Supprimer mon compte'))
        self.assertGreater(page.index('id="favoris"'), page.index('Modifier mon adresse e-mail'))

    def test_page_compte_liste_les_favoris(self):
        self.connecte()
        page = self.web.get('/compte').get_data(as_text=True)
        self.assertIn('Mes analyses favorites', page)
        self.assertIn('Vigne</strong> à Briançon', page)
        self.assertIn('action="/evaluation"', page)
        self.assertIn('action="/favoris/retirer"', page)
        self.assertIn('name="csrf_token"', page)

    def test_page_compte_sans_favori_et_favoris_indisponibles(self):
        self.connecte()
        with patch('dev.favoris.lister', return_value=[]):
            self.assertIn('Aucun favori pour l’instant', self.web.get('/compte').get_data(as_text=True))
        with patch('dev.favoris.lister', side_effect=RuntimeError('panne')):
            reponse = self.web.get('/compte')
        self.assertEqual(reponse.status_code, 200)
        self.assertIn('momentanément indisponibles', reponse.get_data(as_text=True))

    def test_noms_affiches_sans_injection_html(self):
        self.connecte()
        piege = [dict(FAVORIS[0], commune='<script>alert(1)</script>')]
        with patch('dev.favoris.lister', return_value=piege):
            page = self.web.get('/compte').get_data(as_text=True)
        self.assertNotIn('<script>alert(1)</script>', page)
        self.assertIn('&lt;script&gt;', page)

    def test_bouton_selon_l_etat_du_favori(self):
        self.connecte()
        with patch('dev.favoris.existe', return_value=False):
            page = self.analyser().get_data(as_text=True)
        self.assertIn('☆ Ajouter aux favoris', page)
        self.assertIn('action="/favoris/ajouter"', page)
        self.assertNotIn('Dans vos favoris', page)
        with patch('dev.favoris.existe', return_value=True):
            page = self.analyser().get_data(as_text=True)
        self.assertIn('★ Dans vos favoris · Retirer', page)
        self.assertIn('action="/favoris/retirer"', page)
        self.assertNotIn('Ajouter aux favoris', page)

    def test_pas_de_bouton_si_l_etat_est_inconnu(self):
        self.connecte()
        with patch('dev.favoris.existe', side_effect=RuntimeError('panne')):
            reponse = self.analyser()
        self.assertEqual(reponse.status_code, 200)
        page = reponse.get_data(as_text=True)
        self.assertNotIn('Ajouter aux favoris', page)
        self.assertNotIn('Dans vos favoris', page)

    def test_visiteur_sans_compte_invite_a_se_connecter(self):
        with patch('dev.favoris.existe') as existe:
            reponse = self.analyser()
        existe.assert_not_called()
        page = reponse.get_data(as_text=True)
        self.assertIn('pour enregistrer cette analyse dans vos favoris', page)
        self.assertNotIn('Ajouter aux favoris', page)
        self.assertNotIn('csrf_token', page)
        self.assertNotIn('Set-Cookie', reponse.headers)


if __name__ == '__main__':
    unittest.main()
