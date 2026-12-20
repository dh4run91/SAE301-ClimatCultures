"""Tests sans MySQL ni réseau : python -m unittest discover -s test -p test_export.py

Export CSV d'une évaluation (issue #144).
"""
import csv
import io
import unittest
from unittest.mock import patch

from app import app
from dev import client_openmeteo, export
from dev import region_repository as R
import test_region as TR

H_REF, H_PROJ = client_openmeteo.HORIZONS_CONTRAT
M1, M2 = client_openmeteo.MODELES_CONTRAT
VILLE = {'id_commune': '05023', 'nom': 'Briançon', 'nom_region': 'Provence-Alpes-Côte d\'Azur', 'latitude': 44.9, 'longitude': 6.6}
CULTURE = {'id_culture': 'VIGNE', 'nom': 'Vigne', 'gdd_maturite_cj': 1300}
FORMULAIRE = {'commune': '05023', 'culture': 'VIGNE'}


def fait(indicateur, horizon, modele, valeur, annees=10):
    return {'indicateur': indicateur, 'unite': 'mm' if indicateur == 'bilan_hydrique' else 'degres-jours', 'id_horizon': horizon, 'id_modele': modele, 'valeur': valeur,
            'nb_annees': annees if valeur is not None else None}


LIGNES = [fait('gdd', H_REF, M1, 1120.5), fait('gdd', H_REF, M2, 1211.8), fait('gdd', H_PROJ, M1, 1332.1),
          fait('gdd', H_PROJ, M2, None), fait('bilan_hydrique', H_PROJ, M1, -12.5)]


def lire(texte):
    assert texte.startswith('\ufeff')
    return list(csv.DictReader(io.StringIO(texte[1:]), delimiter=';'))


class ExportTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        config = patch.dict(app.config, {'SECRET_KEY': 'secret-test-' * 5, 'SESSION_COOKIE_SECURE': False})
        config.start()
        self.addCleanup(config.stop)
        self.web = app.test_client()

    def exporter(self, lignes=LIGNES, ville=VILLE, culture=CULTURE, effet=None):
        with patch('dev.database.selection', return_value=(ville, culture)), \
             patch('dev.analyse.analyser', side_effect=effet, return_value=lignes):
            return self.web.post('/evaluation/export', data=FORMULAIRE)

    def test_telechargement_csv_nomme_et_non_mis_en_cache(self):
        r = self.exporter()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers['Content-Type'], 'text/csv; charset=utf-8')
        self.assertEqual(r.headers['Content-Disposition'], 'attachment; filename="climagricole-briancon-vigne.csv"')
        self.assertEqual(r.headers['Cache-Control'], 'no-store')
        self.assertTrue(r.data.startswith('\ufeff'.encode()))

    def test_commune_culture_periodes_modeles_indicateurs_unites_et_source(self):
        lignes = lire(self.exporter().get_data(as_text=True))
        gdd = [l for l in lignes if l['code_indicateur'] == 'gdd']
        self.assertEqual(len(gdd), 4)
        self.assertEqual({(l['periode'], l['modele_climatique']) for l in gdd},
                         {('2011–2020', M1), ('2011–2020', M2), ('2041–2050', M1), ('2041–2050', M2)})
        premiere = gdd[0]
        self.assertEqual((premiere['commune'], premiere['code_insee'], premiere['culture'], premiere['code_culture']),
                         ('Briançon', '05023', 'Vigne', 'VIGNE'))
        self.assertEqual((premiere['valeur'], premiere['unite'], premiere['nombre_annees'], premiere['statut']),
                         ('1120,5', '°C·j', '10', 'calculé'))
        self.assertEqual(premiere['seuil_maturite'], '1300')
        for ligne in lignes:
            self.assertIn('Open-Meteo', ligne['source'])
            self.assertIn('non prévisions', ligne['source'])

    def test_resultat_non_calculable_est_vide_jamais_zero(self):
        lignes = lire(self.exporter().get_data(as_text=True))
        absent = [l for l in lignes if l['code_indicateur'] == 'gdd' and l['periode'] == '2041–2050' and l['modele_climatique'] == M2][0]
        self.assertEqual((absent['valeur'], absent['nombre_annees'], absent['statut']), ('', '', 'non calculable'))
        self.assertNotIn('0', absent['valeur'])

    def test_un_fait_d_une_autre_unite_n_est_pas_exporte_comme_valeur(self):
        faux = dict(fait('gdd', H_REF, M1, 1000.0), unite='mm')
        lignes = lire(self.exporter(lignes=[faux]).get_data(as_text=True))
        self.assertEqual({l['statut'] for l in lignes if l['code_indicateur'] == 'gdd'}, {'non calculable'})

    def test_un_modele_absent_reste_visible(self):
        lignes = lire(self.exporter(lignes=[fait('gdd', H_REF, M1, 1000.0)]).get_data(as_text=True))
        gdd = [l for l in lignes if l['code_indicateur'] == 'gdd']
        self.assertEqual(sorted(l['statut'] for l in gdd), ['calculé', 'non calculable', 'non calculable', 'non calculable'])

    def test_nombres_en_virgule_decimale_et_negatifs_intacts(self):
        lignes = lire(self.exporter().get_data(as_text=True))
        bilan = [l for l in lignes if l['code_indicateur'] == 'bilan_hydrique' and l['valeur']]
        self.assertEqual([(l['valeur'], l['unite']) for l in bilan], [('-12,5', 'mm')])
        self.assertEqual(export.decimal(1332.10), '1332,1')
        self.assertEqual(export.decimal(2800.0), '2800')
        self.assertEqual(export.decimal(0.004), '0')

    def test_toutes_les_lignes_ont_les_memes_colonnes(self):
        texte = self.exporter().get_data(as_text=True)
        lignes = list(csv.reader(io.StringIO(texte[1:]), delimiter=';'))
        self.assertEqual(tuple(lignes[0]), export.COLONNES)
        self.assertEqual({len(l) for l in lignes}, {len(export.COLONNES)})
        self.assertTrue(texte.endswith('\r\n'))

    def test_une_cellule_de_texte_ne_peut_pas_devenir_une_formule(self):
        ville = dict(VILLE, nom='=HYPERLINK("http://x")', nom_region='@SUM(A1)')
        lignes = lire(self.exporter(ville=ville).get_data(as_text=True))
        self.assertEqual(lignes[0]['commune'], '\'=HYPERLINK("http://x")')
        self.assertEqual(lignes[0]['region'], "'@SUM(A1)")
        self.assertEqual(export.texte('+33'), "'+33")
        self.assertEqual(export.texte('Reims'), 'Reims')

    def test_nom_de_fichier_sans_caractere_dangereux(self):
        self.assertEqual(export.nom_fichier({'nom': 'Saint-Étienne'}, {'nom': 'Blé tendre'}), 'climagricole-saint-etienne-ble-tendre.csv')
        self.assertEqual(export.nom_fichier({'nom': '../"x\r\n'}, {'nom': 'Vigne'}), 'climagricole-x-vigne.csv')

    def test_les_erreurs_de_l_analyse_sont_celles_de_la_page_resultat(self):
        self.assertEqual(self.web.post('/evaluation/export', data={'commune': 'x', 'culture': 'VIGNE'}).status_code, 400)
        self.assertEqual(self.web.get('/evaluation/export').status_code, 405)
        with patch('dev.database.selection', return_value=(None, None)):
            self.assertEqual(self.web.post('/evaluation/export', data=FORMULAIRE).status_code, 404)
        with patch('dev.database.selection', return_value=(VILLE, dict(CULTURE, id_culture='COLZA_H'))):
            r = self.web.post('/evaluation/export', data={'commune': '05023', 'culture': 'COLZA_H'})
            self.assertEqual(r.status_code, 422)
        r = self.exporter(effet=client_openmeteo.ErreurClimat('occupe'))
        self.assertEqual(r.status_code, 503)
        self.assertIn('text/html', r.headers['Content-Type'])
        self.assertNotIn('Content-Disposition', r.headers)
        self.assertNotIn('Traceback', r.get_data(as_text=True))

    def test_page_resultat_avec_faits_inexploitables_reste_une_page_503(self):
        with patch('dev.database.selection', return_value=(VILLE, CULTURE)), \
             patch('dev.analyse.analyser', return_value=[{'indicateur': 'gdd'}]):
            r = self.web.post('/evaluation', data=FORMULAIRE)
        self.assertEqual(r.status_code, 503)
        self.assertNotIn('Traceback', r.get_data(as_text=True))

    def test_la_page_resultat_propose_le_bouton(self):
        with patch('dev.database.selection', return_value=(VILLE, CULTURE)), \
             patch('dev.analyse.analyser', return_value=LIGNES):
            page = self.web.post('/evaluation', data=FORMULAIRE).get_data(as_text=True)
        self.assertIn('action="/evaluation/export"', page)
        self.assertIn('Télécharger les résultats (CSV)', page)


class ExportRegionalTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        self.web = app.test_client()
        rows = [TR.fait(1295.9), TR.fait(1431.7, TR.CMCC), TR.fait(1500, c='54395'),
                TR.fait(None, TR.CMCC, c='54395'), TR.fait(1000, h=R.REF), TR.fait(5, c='54395', k='MAIS_GRAIN')]
        self.d = R.construire(TR.REGIONS, TR.REGIONS[0], TR.CULTURES, TR.COMMUNES, rows, R.PROJ, 'VIGNE')

    def telecharger(self, url='/analyse-regionale/export?region=44&culture=VIGNE'):
        with patch('dev.region.repo.charger', return_value=self.d) as charger, patch('faits.ecrire_faits') as ecriture:
            reponse = self.web.get(url)
        ecriture.assert_not_called()
        return reponse, charger

    def test_telechargement_de_la_region(self):
        r, charger = self.telecharger()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers['Content-Disposition'], 'attachment; filename="climagricole-region-grand-est-vigne.csv"')
        self.assertEqual(charger.call_args.args[0], '44')
        self.assertEqual(charger.call_args.args[2], 'VIGNE')

    def test_toutes_les_communes_de_la_culture_choisie_seulement(self):
        lignes = lire(self.telecharger()[0].get_data(as_text=True))
        self.assertEqual({l['commune'] for l in lignes}, {'Reims', 'Nancy'})
        self.assertEqual({l['code_culture'] for l in lignes}, {'VIGNE'})
        self.assertEqual({l['region'] for l in lignes}, {'Grand Est'})
        self.assertEqual(len([l for l in lignes if l['code_indicateur'] == 'gdd']), 2 * 4)
        self.assertTrue(all('Open-Meteo' in l['source'] for l in lignes))

    def test_valeurs_et_non_calculables_par_commune(self):
        lignes = lire(self.telecharger()[0].get_data(as_text=True))
        def cellule(commune, periode, modele):
            return [l for l in lignes if l['commune'] == commune and l['code_indicateur'] == 'gdd'
                    and l['periode'] == periode and l['modele_climatique'] == modele][0]
        self.assertEqual(cellule('Reims', '2041–2050', TR.MRI)['valeur'], '1295,9')
        self.assertEqual(cellule('Reims', '2011–2020', TR.MRI)['valeur'], '1000')
        nancy = cellule('Nancy', '2041–2050', TR.CMCC)
        self.assertEqual((nancy['valeur'], nancy['statut']), ('', 'non calculable'))
        autre_culture = [l for l in lignes if l['valeur'] == '5']
        self.assertEqual(autre_culture, [])

    def test_memes_colonnes_que_l_export_d_une_commune(self):
        texte = self.telecharger()[0].get_data(as_text=True)
        self.assertEqual(tuple(next(csv.reader(io.StringIO(texte[1:]), delimiter=';'))), export.COLONNES)

    def test_erreurs_de_la_page_regionale_sans_fichier_ni_fuite(self):
        for erreur, statut in ((KeyError('filtre'), 400), (R.PerimetreIncompatible('x'), 503), (RuntimeError('password=SECRET'), 503)):
            with patch('dev.region.repo.charger', side_effect=erreur):
                r = self.web.get('/analyse-regionale/export')
            self.assertEqual(r.status_code, statut)
            self.assertNotIn('Content-Disposition', r.headers)
            self.assertNotIn(b'SECRET', r.data)

    def test_la_page_regionale_propose_le_lien(self):
        with patch('dev.region.repo.charger', return_value=self.d):
            page = self.web.get('/analyse-regionale?region=44&culture=VIGNE').get_data(as_text=True)
        self.assertIn('/analyse-regionale/export?region=44&amp;culture=VIGNE', page)
        self.assertIn('Télécharger Vigne en CSV', page)


if __name__ == '__main__':
    unittest.main()
