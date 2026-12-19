"""Tests de sécurité sans MySQL ni réseau ; bcrypt réel."""
import unittest
from unittest.mock import patch, MagicMock
from datetime import datetime
import bcrypt
from app import app
from dev import comptes


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.config = patch.dict(app.config, {'TESTING': True, 'SECRET_KEY': 'secret-test-' * 5,
                                              'SESSION_COOKIE_SECURE': False})
        self.config.start(); self.addCleanup(self.config.stop)
        self.web = app.test_client()
        self.limiter = patch('dev.comptes.limiter', return_value=True)
        self.limiter.start(); self.addCleanup(self.limiter.stop)

    def form(self, url='/inscription', **changes):
        self.web.get(url)
        with self.web.session_transaction() as s:
            csrf = s['csrf']
        data = dict(email='exemple@example.org', mot_de_passe='mot-de-passe-test',
                    confirmation='mot-de-passe-test', conditions='oui', csrf_token=csrf)
        data.update(changes)
        return self.web.post(url, data=data)

    def test_champs_inscription_malformes(self):
        with patch('dev.comptes.creer') as creer:
            for champs in ({'email': 'invalide'}, {'email': "x' OR 1=1 --"}, {'mot_de_passe': 'court'},
                           {'mot_de_passe': 'é'*40}, {'confirmation': 'different'},
                           {'conditions': ''}, {'csrf_token': 'invalide'}):
                with self.subTest(champs=champs):
                    self.assertEqual(self.form(**champs).status_code, 400)
            creer.assert_not_called()

    def test_champs_connexion_malformes(self):
        with patch('dev.comptes.authentifier') as auth:
            for champs in ({'email': 'invalide'}, {'mot_de_passe': ''}, {'csrf_token': ''}, {'mot_de_passe': 'a'*73}):
                self.assertEqual(self.form('/connexion', **champs).status_code, 400)
            auth.assert_not_called()

    def test_inscription(self):
        with patch('dev.comptes.creer', return_value=7) as creer, patch('dev.comptes.ouvrir', return_value='uuid-test'):
            r = self.form(); self.assertEqual(r.status_code, 303)
            creer.assert_called_once_with('exemple@example.org', 'mot-de-passe-test')
            with self.web.session_transaction() as s:
                self.assertEqual(s['sid'], 'uuid-test'); self.assertNotIn('csrf', s); self.assertNotIn('email', s)

    def test_connexion_refusee(self):
        with patch('dev.comptes.authentifier', return_value=None):
            self.assertEqual(self.form('/connexion').status_code, 401)

    def test_connexion_et_deconnexion(self):
        with patch('dev.comptes.authentifier', return_value=7), patch('dev.comptes.ouvrir', return_value='uuid-test'):
            self.assertEqual(self.form('/connexion').status_code, 303)
        row = dict(id_compte=7,email='exemple@example.org',date_creation=datetime(2026,1,1),derniere_visite=None)
        with patch('dev.comptes.lire_session', return_value=row), patch('dev.favoris.lister', return_value=[]), \
             patch('dev.comptes.fermer') as fermer:
            r = self.web.get('/compte'); self.assertEqual(r.status_code, 200); self.assertIn(b'exemple@example.org',r.data)
            self.assertEqual(r.headers['Cache-Control'],'no-store')
            self.assertEqual(self.web.post('/deconnexion').status_code,400)
            fermer.assert_not_called()
            with self.web.session_transaction() as s: csrf=s['csrf']
            self.assertEqual(self.web.post('/deconnexion',data={'csrf_token':csrf}).status_code,303)
            fermer.assert_called_once_with('uuid-test')
        self.assertEqual(self.web.get('/compte').status_code,302)

    def test_session_expiree(self):
        with self.web.session_transaction() as s: s['sid']='expiree'
        with patch('dev.comptes.lire_session',return_value=None):
            self.assertEqual(self.web.get('/compte').status_code,302)
        with self.web.session_transaction() as s: self.assertNotIn('sid',s)

    def test_compte_prive_et_analyse_publique(self):
        self.assertEqual(self.web.get('/compte').status_code,302)
        self.assertEqual(self.web.get('/').status_code,200)
        self.assertEqual(self.web.get('/deconnexion').status_code,405)

    def test_quota(self):
        with patch('dev.comptes.limiter',return_value=False), patch('dev.comptes.creer') as creer:
            self.assertEqual(self.form().status_code,429); creer.assert_not_called()

    def test_erreur_sans_secret(self):
        with patch('dev.comptes.creer',side_effect=RuntimeError('SECRET-DB')):
            with self.assertLogs(app.logger,level='WARNING') as logs:
                r=self.form()
            self.assertEqual(r.status_code,503)
            for secret in ('SECRET-DB','exemple@example.org','mot-de-passe-test'):
                self.assertNotIn(secret,r.get_data(as_text=True)); self.assertNotIn(secret,str(logs.output))

    def test_selection_malformee(self):
        with patch('dev.database.selection') as select:
            for code,culture in [('5023','VIGNE'),('１２３４５','VIGNE'),('ABCDE','VIGNE'),('05023',"' OR 1=1"),('05023',''),('','VIGNE')]:
                self.assertEqual(self.web.post('/evaluation',data={'commune':code,'culture':culture}).status_code,400)
            select.assert_not_called()

    def compte_connecte(self):
        with self.web.session_transaction() as s:
            s['sid'] = 'uuid-test'
            s['csrf'] = 'csrf-test'
        row = dict(id_compte=7,email='exemple@example.org',date_creation=datetime(2026,1,1),derniere_visite=None)
        p = patch('dev.comptes.lire_session', return_value=row)
        p.start(); self.addCleanup(p.stop)

    def test_modification_champs_et_proprietaire(self):
        self.compte_connecte()
        base = dict(email='nouveau@example.org',mot_de_passe='mot-de-passe-test',csrf_token='csrf-test',id_compte='999')
        with patch('dev.comptes.modifier_email') as modifier, patch('dev.comptes.verifier_mot_de_passe',return_value=True):
            for mauvais in ({'email':'invalide'},{'mot_de_passe':''},{'csrf_token':'faux'}):
                self.assertEqual(self.web.post('/compte/modifier',data=dict(base,**mauvais)).status_code,400)
            modifier.assert_not_called()
            self.assertEqual(self.web.post('/compte/modifier',data=base).status_code,303)
            modifier.assert_called_once_with(7,'nouveau@example.org')

    def test_suppression_protegee(self):
        self.compte_connecte()
        base = dict(mot_de_passe='mot-de-passe-test',csrf_token='csrf-test',confirmer='oui',id_compte='999')
        with patch('dev.comptes.supprimer') as supprimer, patch('dev.comptes.verifier_mot_de_passe',return_value=True):
            for mauvais in ({'confirmer':''},{'mot_de_passe':''},{'csrf_token':'faux'}):
                self.assertEqual(self.web.post('/compte/supprimer',data=dict(base,**mauvais)).status_code,400)
            supprimer.assert_not_called()
            self.assertEqual(self.web.post('/compte/supprimer',data=base).status_code,303)
            supprimer.assert_called_once_with(7)
        with self.web.session_transaction() as s: self.assertNotIn('sid',s)

    def test_reauthentification_obligatoire(self):
        self.compte_connecte()
        with patch('dev.comptes.verifier_mot_de_passe',return_value=False), patch('dev.comptes.supprimer') as supprimer:
            self.assertEqual(self.web.post('/compte/supprimer',data=dict(mot_de_passe='incorrect',csrf_token='csrf-test',confirmer='oui')).status_code,401)
            supprimer.assert_not_called()

    def test_export_prive(self):
        self.assertEqual(self.web.get('/compte/export').status_code,302)
        self.compte_connecte()
        with patch('dev.comptes.exporter',return_value={'email':'exemple@example.org','favoris':[]}) as exporter:
            r=self.web.get('/compte/export?id_compte=999'); self.assertEqual(r.status_code,200)
            self.assertEqual(r.headers['Cache-Control'],'no-store'); self.assertEqual(r.json['email'],'exemple@example.org')
            exporter.assert_called_once_with(7)

    def test_hash_et_parametres(self):
        conn=MagicMock(); cur=conn.cursor.return_value; cur.lastrowid=7
        with patch('dev.comptes.connecter',return_value=conn):
            self.assertEqual(comptes.creer('exemple@example.org','mot-de-passe-test'),7)
        sql, params=cur.execute.call_args.args
        self.assertNotIn(params[0],sql); self.assertNotIn('mot-de-passe-test',str(params))
        self.assertTrue(bcrypt.checkpw(b'mot-de-passe-test',params[1].encode()))
        conn.commit.assert_called_once()

    def test_authentification_hash(self):
        conn=MagicMock(); cur=conn.cursor.return_value
        cur.fetchall.return_value=[{'id_compte':7,'mot_de_passe':bcrypt.hashpw(b'mot-de-passe-test',bcrypt.gensalt(rounds=4)).decode()}]
        with patch('dev.comptes.connecter',return_value=conn):
            self.assertEqual(comptes.authentifier('exemple@example.org','mot-de-passe-test'),7)
            self.assertIsNone(comptes.authentifier('exemple@example.org','mauvais'))
        self.assertEqual(cur.execute.call_args.args[1],('exemple@example.org',))

if __name__ == '__main__': unittest.main()
