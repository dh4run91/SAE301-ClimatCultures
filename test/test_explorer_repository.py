"""Tests Explorer sans Flask, sans MySQL distant et sans appel Open-Meteo.

La fixture SQLite rejoue les INSERT du dépôt, en mémoire uniquement. Elle
ne remplace pas un test de production MariaDB mais valide les SELECT réels.
"""
from copy import deepcopy
from pathlib import Path
import re
import sqlite3
import unittest
from unittest.mock import patch

from dev import explorer_repository as r

RACINE = Path(__file__).resolve().parents[1]


def base_fixture():
    """Copie locale temporaire des dimensions et faits SQL versionnés."""
    db = sqlite3.connect(':memory:')
    db.row_factory = sqlite3.Row
    scripts = [(RACINE / f'sql/{nom}').read_text(encoding='utf-8-sig') for nom in ('02-insertion-dimensions.sql', '05-insertion-faits.sql')]
    tables = set()
    for script in scripts:
        for table, columns in re.findall(r'INSERT INTO (\w+)\s*\(([^)]*)\)\s*VALUES', script):
            if table not in tables:
                db.execute(f'CREATE TABLE {table} ({columns})')
                tables.add(table)
    for script in scripts:
        script = re.sub(r'^SET NAMES .*?;\s*$', '', script, flags=re.MULTILINE)
        db.executescript(script.replace('START TRANSACTION;', 'BEGIN;'))
    return db


class ConnexionLecture:
    """Adaptateur du seul protocole mysql.connector utilisé par le repository."""
    def __init__(self, db):
        self.db = db
        self.requetes = []
        self.fermee = False
        self.curseur_ferme = False
        self.cur = None

    def cursor(self, dictionary=False):
        assert dictionary
        self.cur = self.db.cursor()
        parent = self

        class Curseur:
            def execute(self, sql, params=()):
                assert sql.lstrip().upper().startswith('SELECT '), sql
                parent.requetes.append((sql, params))
                parent.cur.execute(sql.replace('%s', '?'), params)

            def fetchall(self):
                return [dict(row) for row in parent.cur.fetchall()]

            def close(self):
                parent.curseur_ferme = True
                parent.cur.close()

        return Curseur()

    def close(self):
        self.fermee = True


def charger_fixture(db, culture=None):
    c = ConnexionLecture(db)
    with patch('dev.explorer_repository.database.connecter', return_value=c):
        payload = r.charger(culture)
    return payload, c


class RepositoryExplorerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = base_fixture()

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def test_seed_et_lecture_seule(self):
        before = self.db.total_changes
        p, c = charger_fixture(self.db)
        self.assertEqual(p['culture'], 'VIGNE')
        self.assertEqual(len(p['communes']), 16)
        self.assertEqual(len(p['cultures']), 4)
        self.assertEqual(len(p['modeles']), 2)
        self.assertEqual(len(p['horizons']), 2)
        self.assertTrue(c.fermee and c.curseur_ferme)
        self.assertEqual(len(c.requetes), 6)
        self.assertEqual(before, self.db.total_changes)
        self.assertEqual(c.requetes[-1][1][0], 'VIGNE')
        b = next(x for x in p['communes'] if x['id'] == '05023')
        self.assertEqual(b['nom'], 'Briançon')
        self.assertEqual(b['coordonnees'], [6.6536, 44.8995])

    def test_faits_identiques_au_sql(self):
        for culture in r.faits.CULTURES_TRAITEES:
            with self.subTest(culture=culture):
                p, _ = charger_fixture(self.db, culture)
                villes = {c['id']: c for c in p['communes']}
                faits = self.db.execute('SELECT * FROM Fact_Indicateur WHERE id_culture=?', (culture,)).fetchall()
                self.assertGreater(len(faits), 0)
                for f in faits:
                    v = villes[f['id_commune']]['series'][f['indicateur']][f['id_horizon']][f['id_modele']]
                    self.assertEqual(v['valeur'], f['valeur'])
                    self.assertEqual(v['annees'], f['nb_annees'])

    def test_fenetres_specifiques(self):
        ble, _ = charger_fixture(self.db, 'BLE_TENDRE_H')
        self.assertEqual({x['id'] for x in ble['indicateurs']}, {'gdd', 'gel', 'echaudage', 'bilan_hydrique', 'precipitations', 'et0_hargreaves'})
        gdd = next(i for i in ble['indicateurs'] if i['id'] == 'gdd')
        self.assertEqual((gdd['debut'], gdd['fin']), (10, 7))
        vigne, _ = charger_fixture(self.db, 'VIGNE')
        self.assertIn('gel_dormance', {i['id'] for i in vigne['indicateurs']})

    def test_culture_invalide_avant_connexion(self):
        with patch('dev.explorer_repository.database.connecter') as connect:
            for code in ('', 'SOJA', "VIGNE' OR 1=1", 'x'*500):
                with self.assertRaises(KeyError):
                    r.charger(code)
            connect.assert_not_called()

    def fixture_construire(self):
        def rows(table):
            return [dict(x) for x in self.db.execute(f'SELECT * FROM {table}')]
        return ('VIGNE', [x for x in rows('Dim_Culture') if x['id_culture']=='VIGNE'],
                rows('Dim_Commune'), rows('Dim_Temps'), rows('Dim_Modele'),
                [x for x in rows('Fenetre_Calcul') if x['id_culture']=='VIGNE'])

    def test_null_zero_et_unite(self):
        args = self.fixture_construire()
        base = dict(id_commune='05023', id_horizon=r.HORIZONS_CONTRAT[0], id_modele=r.MODELES_CONTRAT[0], indicateur='gel', valeur=0, unite='jours', nb_annees=10, date_calcul='2026-12-17')
        lignes = [base, dict(base, id_modele=r.MODELES_CONTRAT[1], valeur=None, nb_annees=None), dict(base, id_horizon=r.HORIZONS_CONTRAT[1], valeur=7, unite='mm'), dict(base, id_commune='51454', valeur=5, nb_annees=None)]
        p = r.construire(*args, lignes)
        b = next(x for x in p['communes'] if x['id']=='05023')['series']['gel']
        self.assertEqual(b[r.HORIZONS_CONTRAT[0]][r.MODELES_CONTRAT[0]]['valeur'], 0)
        self.assertIsNone(b[r.HORIZONS_CONTRAT[0]][r.MODELES_CONTRAT[1]]['valeur'])
        self.assertIsNone(b[r.HORIZONS_CONTRAT[1]][r.MODELES_CONTRAT[0]]['valeur'])
        self.assertNotIn(r.MODELES_CONTRAT[1], b[r.HORIZONS_CONTRAT[1]])
        a = next(x for x in p['communes'] if x['id']=='51454')
        self.assertIsNone(a['series']['gel'][r.HORIZONS_CONTRAT[0]][r.MODELES_CONTRAT[0]]['valeur'])

    def test_aucun_fait_ne_devient_pas_zero(self):
        p = r.construire(*self.fixture_construire(), [])
        self.assertEqual(len(p['communes']), 16)
        self.assertTrue(all(c['series']=={} for c in p['communes']))

    def test_coordonnees_inexploitables(self):
        args = list(self.fixture_construire())
        args[2] = deepcopy(args[2]); args[2][0]['latitude'] = 999
        p = r.construire(*args, [])
        self.assertIsNone(p['communes'][0]['coordonnees'])

    def test_dimension_incomplete(self):
        args = list(self.fixture_construire()); args[3] = args[3][:1]
        with self.assertRaises(r.PerimetreIncompatible):
            r.construire(*args, [])

    def test_fermeture_en_cas_erreur(self):
        db = sqlite3.connect(':memory:'); conn = ConnexionLecture(db)
        try:
            with patch('dev.explorer_repository.database.connecter', return_value=conn):
                with self.assertRaises(sqlite3.OperationalError):
                    r.charger('VIGNE')
            self.assertTrue(conn.fermee and conn.curseur_ferme)
        finally:
            db.close()

    def test_limite_communes(self):
        args = list(self.fixture_construire()); args[2] = args[2] * 100
        with self.assertRaises(r.PerimetreIncompatible):
            r.construire(*args, [])


if __name__ == '__main__':
    unittest.main()
