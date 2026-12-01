"""Tests sans serveur MySQL ni appel réseau : python -m unittest discover -s test -p test_dev.py"""
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import date
import csv
from app import app, presentation
from dev import analyse

VILLE = {'id_commune':'05023','nom':'Briançon','nom_region':'PACA','latitude':44.9,'longitude':6.6}
CULTURE = {'id_culture':'VIGNE','nom':'Vigne','gdd_maturite_cj':1300}

class DevTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        self.client = app.test_client()

    def test_accueil(self):
        self.assertEqual(self.client.get('/').status_code, 200)

    @patch('dev.database.selections', return_value=([VILLE],[CULTURE]))
    def test_selection(self, mock):
        r = self.client.get('/analyser?commune=05023&culture=VIGNE')
        self.assertEqual(r.status_code,200)
        self.assertIn(b'value="05023" selected',r.data)

    def test_vide(self):
        self.assertEqual(self.client.post('/evaluation',data={}).status_code,400)

    @patch('dev.database.selection',return_value=(None,None))
    def test_inconnu(self,mock):
        self.assertEqual(self.client.post('/evaluation',data={'commune':'05023','culture':'VIGNE'}).status_code,404)

    @patch('dev.database.selection',return_value=(VILLE,{'id_culture':'TOURNESOL'}))
    def test_non_valide(self,mock):
        self.assertEqual(self.client.post('/evaluation',data={'commune':'05023','culture':'TOURNESOL'}).status_code,422)

    @patch('dev.analyse.analyser',side_effect=RuntimeError('secret'))
    @patch('dev.database.selection',return_value=(VILLE,CULTURE))
    def test_erreur(self,m1,m2):
        r=self.client.post('/evaluation',data={'commune':'05023','culture':'VIGNE'})
        self.assertEqual(r.status_code,503)
        self.assertNotIn(b'secret',r.data)

    @patch('dev.database.selection',return_value=(VILLE,CULTURE))
    def test_resultat(self,mock):
        rows=[{'indicateur':'gdd','unite':'degres-jours','id_horizon':'PROJ_2041_2050','libelle':'2050','id_modele':m,'valeur':v,'nb_annees':10} for m,v in [('MRI_AGCM3_2_S',1200),('CMCC_CM2_VHR4',1400)]]
        with patch('dev.analyse.analyser',return_value=rows):
            r=self.client.post('/evaluation',data={'commune':'05023','culture':'VIGNE'})
            self.assertEqual(r.status_code,200)
            self.assertIn(b'1200.0',r.data)
            self.assertIn(b'1400.0',r.data)
        rows[0]['valeur']=None
        g,v=presentation(rows,1300)
        self.assertIsNone(g['gdd']['periodes']['PROJ_2041_2050']['fourchette'])

    def test_csv_incomplet(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'serie.csv'
            p.write_text('id_commune;date;id_horizon;id_modele;t_min;t_max;t_moy;precip\n',encoding='utf-8')
            with self.assertRaises(ValueError):
                analyse.verifier_csv(p,'05023',{'id_horizon':'REF_2011_2020','annee_debut':2011,'annee_fin':2020})

if __name__=='__main__': unittest.main()
