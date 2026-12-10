"""Tests sans serveur MySQL ni appel réseau : python -m unittest discover -s test -p test_dev.py"""
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import date
import csv
from app import app, presentation
from dev import analyse, client_openmeteo as client
import os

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

    def test_code_insee_est_une_chaine_de_cinq_chiffres(self):
        for code in ('5023', '050230', 'ABCDE'):
            with self.subTest(code=code):
                self.assertEqual(self.client.post('/evaluation', data={'commune': code, 'culture': 'VIGNE'}).status_code, 400)

    def test_fourchette_et_seuil_dans_le_desaccord(self):
        rows = [{'indicateur':'gdd','unite':'degres-jours','id_horizon':'PROJ_2041_2050','libelle':'2041–2050','id_modele':m,'valeur':v,'nb_annees':10} for m,v in [('MRI_AGCM3_2_S',1295.9),('CMCC_CM2_VHR4',1431.7)]]
        groupes, verdicts = presentation(rows, 1300)
        periode = groupes['gdd']['periodes']['PROJ_2041_2050']
        self.assertTrue(periode['seuil_dans_fourchette'])
        self.assertLess(periode['position_min'], periode['position_seuil'])
        self.assertLess(periode['position_seuil'], periode['position_max'])
        self.assertEqual(verdicts['PROJ_2041_2050'], 'Résultat divergent selon le modèle')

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


FAUSSE_REPONSE = {
    'elevation': 104.0,
    'daily': {'time': ['2049-01-01', '2049-01-02'],
              'temperature_2m_min': [2.7, 3.1], 'temperature_2m_max': [6.3, 5.7],
              'temperature_2m_mean': [4.2, 4.7], 'precipitation_sum': [0.25, 6.1]},
}


def _instantane_de(dossier):
    """Noms, tailles et dates de modification : change si un fichier est ecrit."""
    return sorted((p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in Path(dossier).iterdir())


class ExportTests(unittest.TestCase):
    """Aucun script de collecte ne peut ecrire dans data/test/ (jeux de test = preuves)."""

    def exporter(self, **kw):
        with patch.object(client, '_appeler_openmeteo', return_value=FAUSSE_REPONSE) as api:
            return client.exporter_series_csv('51454', 49.2535, 4.0551, '2049-01-01', '2049-01-02', **kw), api

    def test_dossier_par_defaut_hors_du_jeu_de_test(self):
        self.assertNotIn(client.DOSSIER_JEUX_DE_TEST.resolve(), client.DOSSIER_EXPORT.resolve().parents)
        self.assertEqual(client.DOSSIER_EXPORT, client.RACINE / 'data' / 'export')

    def test_sans_chemin_ecrit_dans_le_dossier_d_export_sans_toucher_data_test(self):
        avant = _instantane_de(client.DOSSIER_JEUX_DE_TEST)
        with TemporaryDirectory() as tmp, patch.object(client, 'DOSSIER_EXPORT', Path(tmp)):
            chemin, _ = self.exporter()
            self.assertEqual(Path(chemin), Path(tmp) / 'series-51454-2049-01-01-2049-01-02.csv')
            self.assertTrue(Path(chemin).exists())
            self.assertTrue(Path(chemin).with_suffix('.elevation.json').exists())
        self.assertEqual(_instantane_de(client.DOSSIER_JEUX_DE_TEST), avant)

    def test_refuse_data_test_et_n_appelle_pas_l_api(self):
        cible = client.DOSSIER_JEUX_DE_TEST / 'series-ne-doit-pas-exister.csv'
        avant = _instantane_de(client.DOSSIER_JEUX_DE_TEST)
        with patch.object(client, '_appeler_openmeteo', side_effect=AssertionError('API appelee')):
            with self.assertRaises(ValueError):
                client.exporter_series_csv('51454', 49.2535, 4.0551, '2049-01-01', '2049-01-02',
                                           chemin_csv=cible)
        self.assertFalse(cible.exists())
        self.assertEqual(_instantane_de(client.DOSSIER_JEUX_DE_TEST), avant)

    def test_refuse_data_test_meme_avec_ecraser_et_chemin_relatif(self):
        """L'option --ecraser ne leve pas l'interdiction, et un « .. » ne la contourne pas."""
        ancien = os.getcwd()
        os.chdir(client.RACINE)
        try:
            for chemin in ('data/test/series-reims-2049-complete.csv',
                           'data/export/../test/series-reims-2049-complete.csv'):
                with patch.object(client, '_appeler_openmeteo', side_effect=AssertionError('API appelee')):
                    with self.assertRaises(ValueError):
                        client.exporter_series_csv('51454', 49.2535, 4.0551, '2049-01-01', '2049-01-02',
                                                   chemin_csv=chemin, ecraser=True)
        finally:
            os.chdir(ancien)

    def test_refuse_d_ecraser_un_fichier_existant_sans_option(self):
        with TemporaryDirectory() as tmp:
            cible = Path(tmp) / 'serie.csv'
            cible.write_text('preuve', encoding='utf-8')
            with patch.object(client, '_appeler_openmeteo', side_effect=AssertionError('API appelee')):
                with self.assertRaises(FileExistsError):
                    client.exporter_series_csv('51454', 49.2535, 4.0551, '2049-01-01', '2049-01-02',
                                               chemin_csv=cible)
            self.assertEqual(cible.read_text(encoding='utf-8'), 'preuve')
            self.exporter(chemin_csv=cible, ecraser=True)
            self.assertTrue(cible.read_text(encoding='utf-8').startswith('id_commune;date;'))

    def test_deux_exports_de_periodes_differentes_dans_le_meme_dossier(self):
        """Le fichier d'altitude porte le nom du CSV : il ne bloque pas un second export."""
        with TemporaryDirectory() as tmp:
            for fin in ('2049-01-02', '2049-01-03'):
                with patch.object(client, '_appeler_openmeteo', return_value=FAUSSE_REPONSE):
                    client.exporter_series_csv('51454', 49.2535, 4.0551, '2049-01-01', fin,
                                               chemin_csv=Path(tmp) / f'serie-{fin}.csv')
            self.assertEqual(len(list(Path(tmp).glob('*.csv'))), 2)
            self.assertEqual(len(list(Path(tmp).glob('*.elevation.json'))), 2)

if __name__=='__main__': unittest.main()
