"""Tests sans MySQL ni réseau : python -m unittest discover -s test -p test_rgpd.py

Pages légales, absence de cookie sans compte, réglage du cookie de session,
journaux sans donnée personnelle, et script de purge avec une connexion simulée.
"""
import os
import re
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import purge_rgpd
from app import app

RACINE = Path(__file__).resolve().parent.parent
CONTACT = 'contact@example.org'


class PagesLegalesTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        self.client = app.test_client()

    def lire(self, url, **env):
        with patch.dict(os.environ, env, clear=False):
            reponse = self.client.get(url)
        return reponse, reponse.get_data(as_text=True)

    def test_les_deux_pages_repondent(self):
        for url in ('/mentions-legales', '/donnees-personnelles'):
            reponse, _ = self.lire(url)
            self.assertEqual(reponse.status_code, 200, url)

    def test_contact_affiche_quand_il_est_renseigne(self):
        for url in ('/mentions-legales', '/donnees-personnelles'):
            _, html = self.lire(url, CONTACT_RGPD=CONTACT)
            self.assertIn(f'mailto:{CONTACT}', html)
            self.assertNotIn('en cours de validation', html)

    def test_message_d_attente_sans_contact(self):
        for url in ('/mentions-legales', '/donnees-personnelles'):
            _, html = self.lire(url, CONTACT_RGPD='')
            self.assertNotIn('mailto:', html)
            self.assertIn('en cours de validation', html)

    def test_contact_invalide_ignore(self):
        _, html = self.lire('/mentions-legales', CONTACT_RGPD='<script>alert(1)</script>')
        self.assertNotIn('<script>alert', html)
        self.assertNotIn('mailto:', html)

    def test_hebergeur_indique(self):
        _, html = self.lire('/mentions-legales')
        self.assertIn('alwaysdata', html)
        self.assertIn('91 rue du Faubourg Saint-Honoré', html)
        self.assertIn('CC BY 4.0', html)

    def test_duree_des_journaux(self):
        _, html = self.lire('/donnees-personnelles', JOURNAUX_CONSERVATION_JOURS='30')
        self.assertIn('30 jours', html)
        _, html = self.lire('/donnees-personnelles', JOURNAUX_CONSERVATION_JOURS='')
        self.assertIn('tant que le compte d’hébergement existe', html)
        _, html = self.lire('/donnees-personnelles', JOURNAUX_CONSERVATION_JOURS='abc')
        self.assertIn('tant que le compte d’hébergement existe', html)

    def test_ne_presente_pas_comme_realise_ce_qui_ne_l_est_pas(self):
        _, html = self.lire('/donnees-personnelles')
        self.assertIn('La suppression automatique n’est pas en place', html)
        self.assertNotIn('ne les propose pas encore', html)
        self.assertIn('« Ajouter aux favoris », uniquement si vous avez un compte', html)
        self.assertIn('Il n’y a pas d’historique', html)

    def test_durees_du_dossier_rgpd(self):
        _, html = self.lire('/donnees-personnelles')
        for attendu in ('24 mois', '30 jours', '15 minutes', 'Sans compte', 'CNIL'):
            self.assertIn(attendu, html)

    def test_pied_de_page_et_inscription_renvoient_vers_les_pages(self):
        with patch('dev.database.selections', return_value=([], [])):
            _, html = self.lire('/analyser')
        self.assertIn('href="/mentions-legales"', html)
        self.assertIn('href="/donnees-personnelles"', html)
        with patch.dict(app.config, {'SECRET_KEY': 'secret-test-' * 5}):
            _, html = self.lire('/inscription')
        self.assertIn('href="/donnees-personnelles"', html)

    def test_lecture_seule(self):
        for url in ('/mentions-legales', '/donnees-personnelles'):
            self.assertEqual(self.client.post(url).status_code, 405)


class CookiesEtJournauxTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        self.client = app.test_client()

    def test_aucun_cookie_sans_compte(self):
        with patch('dev.database.selections', return_value=([], [])), \
             patch('dev.database.lire', side_effect=Exception('pas de base')):
            for url in ('/', '/analyser', '/informations', '/mentions-legales', '/donnees-personnelles'):
                reponse = self.client.get(url)
                self.assertNotIn('Set-Cookie', reponse.headers, url)

    def test_cookie_de_session_protege(self):
        with patch.dict(app.config, {'SECRET_KEY': 'secret-test-' * 5, 'SESSION_COOKIE_SECURE': True}):
            cookie = self.client.get('/connexion').headers.get('Set-Cookie', '')
        for attendu in ('HttpOnly', 'SameSite=Lax', 'Secure'):
            self.assertIn(attendu, cookie)

    def test_cookie_secure_par_defaut(self):
        if os.environ.get('SESSION_COOKIE_SECURE') != '0':
            self.assertIs(app.config['SESSION_COOKIE_SECURE'], True)
        self.assertIs(app.config['SESSION_COOKIE_HTTPONLY'], True)
        self.assertEqual(app.config['SESSION_COOKIE_SAMESITE'], 'Lax')

    def test_duree_de_session_de_30_jours(self):
        self.assertEqual(app.config['PERMANENT_SESSION_LIFETIME'].days, 30)

    def test_journaux_sans_donnee_personnelle(self):
        """Aucun appel de journalisation ne mentionne e-mail, mot de passe ou adresse IP."""
        interdits = re.compile(r'e-?mail|mot_de_passe|password|remote_addr|request\.form|request\.headers',
                               re.IGNORECASE)
        fichiers = [RACINE / 'app.py', *sorted((RACINE / 'dev').glob('*.py'))]
        for fichier in fichiers:
            for numero, ligne in enumerate(fichier.read_text(encoding='utf-8').splitlines(), 1):
                if re.search(r'(logger|LOG|logging\.getLogger\([^)]*\))\.(debug|info|warning|error|exception)\(', ligne):
                    self.assertIsNone(interdits.search(ligne), f'{fichier.name}:{numero} {ligne.strip()}')


class PurgeTests(unittest.TestCase):
    def connexion(self, comptes_inactifs=3):
        conn, cur = MagicMock(), MagicMock()
        conn.cursor.return_value = cur
        cur.rowcount = 0
        compteurs = iter([4, 2])

        def executer(sql, *args):
            if sql.startswith('DELETE'):
                cur.rowcount = next(compteurs)
        cur.execute.side_effect = executer
        cur.fetchone.return_value = (comptes_inactifs,)
        return conn, cur

    def test_purge_les_sessions_et_les_limites_expirees(self):
        conn, cur = self.connexion()
        resultat = purge_rgpd.purger(conn)
        self.assertEqual(resultat, {'sessions': 4, 'limites': 2, 'comptes_inactifs': 3})
        conn.commit.assert_called_once()

    def test_ne_supprime_aucun_compte(self):
        conn, cur = self.connexion()
        purge_rgpd.purger(conn)
        requetes = [appel.args[0] for appel in cur.execute.call_args_list]
        self.assertFalse([r for r in requetes if 'DELETE FROM Compte' in r])
        self.assertEqual(sum(r.startswith('DELETE') for r in requetes), 2)

    def test_utilise_l_heure_utc_comme_l_application(self):
        conn, cur = self.connexion()
        purge_rgpd.purger(conn)
        for appel in cur.execute.call_args_list:
            self.assertNotIn('NOW()', appel.args[0])
            self.assertIn('UTC_TIMESTAMP()', appel.args[0])

    def test_erreur_annule_et_renvoie_1(self):
        conn, cur = self.connexion()
        cur.execute.side_effect = RuntimeError('boom')
        with patch('purge_rgpd.connecter', return_value=conn):
            self.assertEqual(purge_rgpd.main(), 1)
        conn.rollback.assert_called_once()
        conn.close.assert_called_once()

    def test_connexion_impossible_renvoie_1(self):
        with patch('purge_rgpd.connecter', side_effect=OSError('refusée')):
            self.assertEqual(purge_rgpd.main(), 1)

    def test_succes_renvoie_0(self):
        conn, cur = self.connexion()
        with patch('purge_rgpd.connecter', return_value=conn):
            self.assertEqual(purge_rgpd.main(), 0)
        conn.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
