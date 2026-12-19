"""Tests sans MySQL : python -m unittest discover -s test -p test_comptes_sql.py

Les autres suites remplacent dev/comptes.py par des simulations. Celle-ci
exécute le vrai code de dev/comptes.py et de dev/database.py contre une
connexion simulée, pour vérifier les requêtes, les transactions et les
paramètres.
"""
import ast
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import bcrypt

from dev import comptes, database, favoris

RACINE = Path(__file__).resolve().parent.parent


class FausseBase:
    """Connexion simulée : enregistre les requêtes, rend des résultats préparés."""

    def __init__(self, resultats=None):
        self.requetes = []
        self.resultats = list(resultats or [])
        self.conn = MagicMock()
        self.cur = MagicMock()
        self.conn.cursor.return_value = self.cur
        self.cur.lastrowid = 42
        self.cur.execute.side_effect = lambda sql, params=(): self.requetes.append((' '.join(sql.split()), params))
        self.cur.fetchall.side_effect = lambda: self.resultats.pop(0) if self.resultats else []

    def __enter__(self):
        self.patch = patch('dev.comptes.connecter', return_value=self.conn)
        self.patch.start()
        return self

    def __exit__(self, *exc):
        self.patch.stop()


class ComptesTests(unittest.TestCase):
    def test_creer_stocke_une_empreinte_bcrypt_jamais_le_mot_de_passe(self):
        with FausseBase() as base:
            ident = comptes.creer('a@example.org', 'mot-de-passe-test')
        sql, params = base.requetes[0]
        self.assertEqual(ident, 42)
        self.assertTrue(sql.startswith('INSERT INTO Compte'))
        self.assertEqual(params[0], 'a@example.org')
        self.assertTrue(params[1].startswith('$2b$12$'))
        self.assertNotIn('mot-de-passe-test', params)
        self.assertTrue(bcrypt.checkpw(b'mot-de-passe-test', params[1].encode()))
        base.conn.commit.assert_called_once()
        base.conn.close.assert_called_once()

    def test_authentifier_accepte_le_bon_mot_de_passe_et_refuse_les_autres(self):
        empreinte = bcrypt.hashpw(b'bon-mot-de-passe', bcrypt.gensalt(rounds=4)).decode()
        ligne = [{'id_compte': 7, 'mot_de_passe': empreinte}]
        with FausseBase([ligne]):
            self.assertEqual(comptes.authentifier('a@example.org', 'bon-mot-de-passe'), 7)
        with FausseBase([ligne]):
            self.assertIsNone(comptes.authentifier('a@example.org', 'mauvais-mot-de-passe'))
        with FausseBase([[]]):
            self.assertIsNone(comptes.authentifier('inconnu@example.org', 'bon-mot-de-passe'))

    def test_authentifier_empreinte_invalide_refusee(self):
        with FausseBase([[{'id_compte': 7, 'mot_de_passe': 'pas-une-empreinte'}]]):
            self.assertIsNone(comptes.authentifier('a@example.org', 'bon-mot-de-passe'))

    def test_ouvrir_session_30_jours_et_remplace_l_ancienne(self):
        with FausseBase() as base:
            ident = comptes.ouvrir(7, ancien='ancienne-session')
        sql = [r[0] for r in base.requetes]
        self.assertTrue(sql[0].startswith('DELETE FROM Session_Visiteur'))
        self.assertEqual(base.requetes[0][1], ('ancienne-session',))
        insertion = base.requetes[1][1]
        self.assertEqual(insertion[0], ident)
        self.assertEqual(insertion[2] - insertion[1], timedelta(days=30))
        self.assertEqual(insertion[3], 7)
        self.assertTrue(sql[2].startswith('UPDATE Compte SET derniere_visite'))

    def test_lire_session_ne_garde_que_les_sessions_non_expirees(self):
        ligne = [{'id_compte': 7, 'email': 'a@example.org', 'date_creation': None, 'derniere_visite': None}]
        with FausseBase([ligne]) as base:
            compte = comptes.lire_session('sid')
        self.assertEqual(compte['id_compte'], 7)
        self.assertIn('s.date_expiration>%s', base.requetes[0][0])
        self.assertTrue(base.requetes[1][0].startswith('UPDATE Compte SET derniere_visite'))
        with FausseBase([[]]) as base:
            self.assertIsNone(comptes.lire_session('sid'))
        self.assertEqual(len(base.requetes), 1)

    def test_limiter_bloque_a_la_onzieme_tentative(self):
        for tentatives, attendu in ((1, True), (10, True), (11, False)):
            with FausseBase([[{'tentatives': tentatives}]]) as base:
                self.assertIs(comptes.limiter('cle'), attendu)
        sql = [r[0] for r in base.requetes]
        self.assertTrue(sql[0].startswith('DELETE FROM Auth_Limite'))
        self.assertIn('ON DUPLICATE KEY UPDATE', sql[1])

    def test_supprimer_ne_vise_qu_un_compte(self):
        with FausseBase() as base:
            comptes.supprimer(7)
        self.assertEqual(base.requetes, [('DELETE FROM Compte WHERE id_compte=%s', (7,))])
        base.conn.commit.assert_called_once()

    def test_modifier_email_et_verifier_mot_de_passe(self):
        with FausseBase() as base:
            comptes.modifier_email(7, 'b@example.org')
        self.assertEqual(base.requetes, [('UPDATE Compte SET email=%s WHERE id_compte=%s', ('b@example.org', 7))])
        empreinte = bcrypt.hashpw(b'mot-de-passe-test', bcrypt.gensalt(rounds=4)).decode()
        with FausseBase([[{'mot_de_passe': empreinte}]]):
            self.assertTrue(comptes.verifier_mot_de_passe(7, 'mot-de-passe-test'))
        with FausseBase([[{'mot_de_passe': empreinte}]]):
            self.assertFalse(comptes.verifier_mot_de_passe(7, 'autre'))
        with FausseBase([[]]):
            self.assertFalse(comptes.verifier_mot_de_passe(7, 'mot-de-passe-test'))

    def test_exporter_inclut_les_favoris_sans_empreinte(self):
        compte = [{'email': 'a@example.org', 'date_creation': datetime(2026, 12, 19), 'derniere_visite': None}]
        favoris = [{'id_commune': '51454', 'id_culture': 'VIGNE'}]
        with FausseBase([compte, favoris]) as base:
            donnees = comptes.exporter(7)
        self.assertEqual(donnees['favoris'], favoris)
        self.assertEqual(set(donnees), {'email', 'date_creation', 'derniere_visite', 'favoris'})
        self.assertNotIn('mot_de_passe', base.requetes[0][0])
        with FausseBase([[]]):
            self.assertIsNone(comptes.exporter(999))

    def test_erreur_annule_la_transaction_et_ferme_la_connexion(self):
        with FausseBase() as base:
            base.cur.execute.side_effect = RuntimeError('boom')
            with self.assertRaises(RuntimeError):
                comptes.supprimer(7)
        base.conn.rollback.assert_called_once()
        base.conn.commit.assert_not_called()
        base.conn.close.assert_called_once()

    def test_validation_email_et_mot_de_passe(self):
        for bon in ('a@example.org', 'prenom.nom+tag@sous.domaine.fr'):
            self.assertTrue(comptes.email_valide(bon), bon)
        for mauvais in ('', 'a', 'a@b', '@example.org', 'a b@example.org', 'a@example.org\n', 'é@example.org',
                        'x' * 65 + '@example.org', 'a@' + 'x' * 250 + '.org'):
            self.assertFalse(comptes.email_valide(mauvais), repr(mauvais))
        self.assertTrue(comptes.password_valide('x' * 12))
        self.assertFalse(comptes.password_valide('x' * 11))
        self.assertTrue(comptes.password_valide('x' * 72))
        self.assertFalse(comptes.password_valide('x' * 73))
        self.assertFalse(comptes.password_valide('é' * 37))
        self.assertFalse(comptes.password_valide('a' * 12 + '\x00'))


class FavorisSqlTests(unittest.TestCase):
    """Le vrai dev/favoris.py contre une connexion simulée."""

    def test_toute_requete_est_limitee_au_compte(self):
        with FausseBase([[], []]) as base:
            favoris.lister(7)
            favoris.existe(7, '05023', 'VIGNE')
        with FausseBase([[]]) as base_ajout:
            favoris.ajouter(7, '05023', 'VIGNE')
        with FausseBase() as base_retrait:
            favoris.retirer(7, '05023', 'VIGNE')
        for requete in base.requetes + base_ajout.requetes + base_retrait.requetes:
            sql, params = requete
            if not sql.startswith('INSERT'):
                self.assertIn('id_compte = %s', sql)
            self.assertEqual(params[0], 7)
            self.assertNotIn('05023', sql)

    def test_lister_renvoie_les_noms_tries(self):
        favori = [{'id_commune': '05023', 'commune': 'Briançon', 'nom_region': 'PACA',
                   'id_culture': 'VIGNE', 'culture': 'Vigne'}]
        with FausseBase([favori]) as base:
            self.assertEqual(favoris.lister(7), favori)
        sql, params = base.requetes[0]
        self.assertIn('JOIN Dim_Commune', sql)
        self.assertIn('JOIN Dim_Culture', sql)
        self.assertIn('ORDER BY c.nom, k.nom', sql)
        self.assertEqual(params, (7,))

    def test_ajouter_insere_une_seule_fois(self):
        with FausseBase([[]]) as base:
            self.assertTrue(favoris.ajouter(7, '05023', 'VIGNE'))
        self.assertEqual(len(base.requetes), 2)
        self.assertTrue(base.requetes[0][0].startswith('SELECT id_favori FROM Favori'))
        self.assertEqual(base.requetes[1], ('INSERT INTO Favori (id_compte, id_commune, id_culture) VALUES (%s, %s, %s)',
                                            (7, '05023', 'VIGNE')))
        base.conn.commit.assert_called_once()
        with FausseBase([[{'id_favori': 3}]]) as base:
            self.assertFalse(favoris.ajouter(7, '05023', 'VIGNE'))
        self.assertEqual(len(base.requetes), 1)

    def test_ajouter_deux_clics_simultanes_ne_cree_pas_de_doublon(self):
        class Doublon(Exception):
            errno = 1062
        with FausseBase([[]]) as base:
            base.cur.execute.side_effect = [None, Doublon('Duplicate entry')]
            self.assertFalse(favoris.ajouter(7, '05023', 'VIGNE'))
        base.conn.rollback.assert_called_once()
        with FausseBase([[]]) as base:
            base.cur.execute.side_effect = [None, RuntimeError('boom')]
            with self.assertRaises(RuntimeError):
                favoris.ajouter(7, '05023', 'VIGNE')

    def test_retirer_ne_vise_qu_un_favori_du_compte(self):
        with FausseBase() as base:
            base.cur.rowcount = 1
            self.assertTrue(favoris.retirer(7, '05023', 'VIGNE'))
        self.assertEqual(base.requetes, [('DELETE FROM Favori WHERE id_compte = %s AND id_commune = %s AND id_culture = %s',
                                          (7, '05023', 'VIGNE'))])
        with FausseBase() as base:
            base.cur.rowcount = 0
            self.assertFalse(favoris.retirer(7, '05023', 'VIGNE'))

    def test_schema_suppression_en_cascade_et_unicite(self):
        schema = (RACINE / 'sql' / '03-tables-rgpd.sql').read_text(encoding='utf-8')
        favori = schema[schema.index('CREATE TABLE Favori'):]
        self.assertIn('fk_favori_compte  FOREIGN KEY (id_compte)', favori)
        self.assertIn('ON DELETE CASCADE', favori.split('fk_favori_session')[0])
        migration = ' '.join((RACINE / 'sql' / '08-favori-unique.sql').read_text(encoding='utf-8').split())
        self.assertIn('ADD UNIQUE KEY uq_favori_compte (id_compte, id_commune, id_culture)', migration)
        self.assertIn('DELETE f1 FROM Favori f1', migration)


class AccesBaseTests(unittest.TestCase):
    def test_lire_ferme_toujours_la_connexion(self):
        conn = MagicMock()
        conn.cursor.return_value.fetchall.return_value = [{'a': 1}]
        with patch('dev.database.connecter', return_value=conn):
            self.assertEqual(database.lire('SELECT 1 AS a WHERE x = %s', (1,)), [{'a': 1}])
        conn.close.assert_called_once()
        conn.cursor.return_value.execute.assert_called_once_with('SELECT 1 AS a WHERE x = %s', (1,))
        conn = MagicMock()
        conn.cursor.return_value.execute.side_effect = RuntimeError('boom')
        with patch('dev.database.connecter', return_value=conn):
            with self.assertRaises(RuntimeError):
                database.lire('SELECT 1')
        conn.close.assert_called_once()

    def test_selection_renvoie_none_si_inconnue(self):
        with patch('dev.database.lire', side_effect=[[], []]):
            self.assertEqual(database.selection('00000', 'XXX'), (None, None))
        with patch('dev.database.lire', side_effect=[[{'id_commune': '05023'}], [{'id_culture': 'VIGNE'}]]):
            ville, culture = database.selection('05023', 'VIGNE')
        self.assertEqual((ville['id_commune'], culture['id_culture']), ('05023', 'VIGNE'))


class RequetesParametreesTests(unittest.TestCase):
    """Les valeurs passent par les paramètres : jamais de requête construite par concaténation."""

    ENVELOPPES = {'lire', '_lire'}

    @classmethod
    def appels(cls, fichier, noms):
        """Renvoie (ligne, constante) pour chaque appel dont le nom est dans noms {nom: rang de l'argument SQL}."""
        arbre = ast.parse(fichier.read_text(encoding='utf-8'))
        constantes = {cible.id for noeud in arbre.body if isinstance(noeud, ast.Assign)
                      and isinstance(noeud.value, ast.Constant) and isinstance(noeud.value.value, str)
                      for cible in noeud.targets if isinstance(cible, ast.Name)}
        dans_enveloppe = {n.lineno for f in ast.walk(arbre)
                          if isinstance(f, ast.FunctionDef) and f.name in cls.ENVELOPPES
                          for n in ast.walk(f) if hasattr(n, 'lineno')}
        for noeud in ast.walk(arbre):
            if isinstance(noeud, ast.Call) and noeud.lineno not in dans_enveloppe:
                f = noeud.func
                nom = f.attr if isinstance(f, ast.Attribute) else getattr(f, 'id', None)
                rang = noms.get(nom)
                if rang is not None and len(noeud.args) > rang:
                    sql = noeud.args[rang]
                    constante = isinstance(sql, ast.Constant) or (
                        isinstance(sql, ast.Name) and sql.id in constantes)
                    yield noeud.lineno, constante

    def fichiers(self):
        return [RACINE / 'faits.py', RACINE / 'purge_rgpd.py', RACINE / 'app.py',
                *sorted((RACINE / 'dev').glob('*.py'))]

    def controler(self, noms, minimum):
        total = 0
        for fichier in self.fichiers():
            for ligne, constante in self.appels(fichier, noms):
                total += 1
                self.assertTrue(constante, f'{fichier.name}:{ligne} requête non constante')
        self.assertGreater(total, minimum)

    def test_execute_recoit_un_texte_constant(self):
        self.controler({'execute': 0}, 10)

    def test_les_fonctions_de_lecture_recoivent_un_texte_constant(self):
        """lire() et _lire() transmettent leur texte tel quel : leurs appelants doivent le fournir constant."""
        self.controler({'lire': 0, '_lire': 1}, 10)


if __name__ == '__main__':
    unittest.main()
