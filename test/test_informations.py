"""Tests sans serveur MySQL ni appel réseau : python -m unittest discover -s test -p test_informations.py

La base est simulée avec les vrais faits de sql/05-insertion-faits.sql : les
chiffres de la page sont donc ceux que l'application afficherait en production.
"""
import re
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import indicateurs
from app import app
from dev import informations

RACINE = Path(__file__).resolve().parent.parent
FAIT = re.compile(r"\('(\w{5})',\s*'(\w+)',\s*'(\w+)',\s*'(\w+)',\s*'(\w+)',\s*(-?[\d.]+),\s*'([^']*)',\s*(\d+),")
NOMS = {'BLE_TENDRE_H': 'Blé tendre d’hiver', 'MAIS_GRAIN': 'Maïs grain',
        'TOURNESOL': 'Tournesol', 'VIGNE': 'Vigne'}
MODELES = [{'id_modele': 'CMCC_CM2_VHR4', 'nom_complet': 'CMCC-CM2-VHR4', 'institution': 'CMCC',
            'pays': 'Italie', 'resolution_native_km': 30},
           {'id_modele': 'MRI_AGCM3_2_S', 'nom_complet': 'MRI-AGCM3-2-S', 'institution': 'MRI',
            'pays': 'Japon', 'resolution_native_km': 20}]


def faits():
    texte = (RACINE / 'sql' / '05-insertion-faits.sql').read_text(encoding='utf-8')
    return [dict(id_commune=a, id_culture=b, id_horizon=c, id_modele=d, indicateur=e, valeur=float(f))
            for a, b, c, d, e, f, g, h in FAIT.findall(texte)]


def fausse_base(sql, params=()):
    """Répond aux trois ou quatre requêtes de la page avec les faits du dépôt."""
    lignes = faits()
    if 'GROUP BY id_culture' in sql:
        groupes = defaultdict(list)
        for l in lignes:
            groupes[(l['id_culture'], l['indicateur'], l['id_horizon'], l['id_modele'])].append(l['valeur'])
        return [dict(id_culture=k[0], indicateur=k[1], id_horizon=k[2], id_modele=k[3],
                     moyenne=sum(v) / len(v)) for k, v in groupes.items()]
    if "indicateur = 'gdd'" in sql:
        return [dict(id_commune=l['id_commune'], id_culture=l['id_culture'],
                     nom_culture=NOMS[l['id_culture']], id_horizon=l['id_horizon'],
                     id_modele=l['id_modele'], valeur=l['valeur'],
                     seuil=indicateurs.CULTURES[l['id_culture']]['gdd_maturite'])
                for l in lignes if l['indicateur'] == 'gdd']
    if 'FROM Dim_Modele' in sql:
        return MODELES
    if 'COUNT(DISTINCT f.id_commune) AS communes' in sql:
        return [{'communes': len({l['id_commune'] for l in lignes}), 'regions': 10}]
    raise AssertionError(sql)


class InformationsTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        self.client = app.test_client()

    def page(self):
        with patch('dev.database.lire', side_effect=fausse_base):
            return self.client.get('/informations')

    def test_page_avec_donnees(self):
        r = self.page()
        self.assertEqual(r.status_code, 200)
        html = r.data.decode()
        for attendu in ('id="chiffres"', 'id="tendances"', 'id="consequences"', 'id="indicateurs"',
                        'id="modeles"', 'id="projection"', 'id="limites"', 'id="sources"',
                        'CC BY 4.0', 'Hargreaves', 'RCP 8.5'):
            self.assertIn(attendu, html)

    @patch('dev.database.lire', side_effect=RuntimeError('base arrêtée'))
    def test_page_sans_base(self, mock):
        r = self.client.get('/informations')
        self.assertEqual(r.status_code, 200)
        html = r.data.decode()
        self.assertIn('momentanément indisponibles', html)
        self.assertIn('id="limites"', html)
        self.assertIn('CC BY 4.0', html)

    @patch('dev.database.lire', return_value=[])
    def test_base_vide_traitee_comme_indisponible(self, mock):
        self.assertIn('momentanément indisponibles', self.client.get('/informations').data.decode())

    def test_comptes_coherents_avec_les_faits(self):
        with patch('dev.database.lire', side_effect=fausse_base):
            chiffres = informations.chiffres_depuis_la_base()
        ch = chiffres['changements']
        self.assertEqual(ch['couples'], 64)
        self.assertEqual(sum(ch['total'].values()), 64)
        for ligne in ch['par_culture']:
            self.assertEqual(sum(ligne['compteurs'].values()), ligne['total'])
        self.assertEqual(chiffres['communes'], 16)
        self.assertEqual(chiffres['cultures'], 4)

    def test_verdict_identique_a_celui_du_module(self):
        for id_culture, seuils in indicateurs.CULTURES.items():
            seuil = seuils['gdd_maturite']
            self.assertEqual(informations.verdict(seuil, seuil), 'viable')
            self.assertEqual(informations.verdict(seuil - 0.1, seuil), 'insuffisant')

    def test_signe_et_fourchette(self):
        self.assertEqual(informations.signe(12.4), '+12')
        self.assertEqual(informations.signe(-3.55, 1), '−3,5')
        self.assertEqual(informations.signe(0.2), '0')
        self.assertEqual(informations.fourchette([250.2, 376.6]), '+250 à +377')
        self.assertEqual(informations.fourchette([-0.4, -0.4], 1), '−0,4')
        self.assertIsNone(informations.fourchette([]))

    def test_un_changement_exige_l_accord_des_modeles(self):
        base = dict(id_commune='51454', id_culture='VIGNE', nom_culture='Vigne', seuil=1300)
        ligne = lambda h, m, v: dict(base, id_horizon=h, id_modele=m, valeur=v)
        accord = [ligne('REF_2011_2020', 'A', 1000), ligne('PROJ_2041_2050', 'A', 1400),
                  ligne('REF_2011_2020', 'B', 1100), ligne('PROJ_2041_2050', 'B', 1500)]
        desaccord = [ligne('REF_2011_2020', 'A', 1000), ligne('PROJ_2041_2050', 'A', 1400),
                     ligne('REF_2011_2020', 'B', 1000), ligne('PROJ_2041_2050', 'B', 1200)]
        self.assertEqual(informations.changements(accord)['total'], {'devient viable': 1})
        self.assertEqual(informations.changements(desaccord)['total'], {'discordant': 1})

    def test_donnee_manquante_n_est_pas_un_verdict_negatif(self):
        base = dict(id_commune='51454', id_culture='VIGNE', nom_culture='Vigne', seuil=1300)
        lignes = [dict(base, id_horizon='REF_2011_2020', id_modele='A', valeur=1400)]
        self.assertEqual(informations.changements(lignes)['total'], {'non calculable': 1})

    def test_aucun_chiffre_invente(self):
        html = self.page().data.decode()
        for interdit in ('34 935', '+1,8', 'Copernicus', 'RCP 4.5', 'Scénario intermédiaire'):
            self.assertNotIn(interdit, html)

    def test_lien_dans_la_navigation(self):
        self.assertIn('href="/informations"', self.client.get('/').data.decode())

    def test_methode_get_seulement(self):
        self.assertEqual(self.client.post('/informations').status_code, 405)


if __name__ == '__main__':
    unittest.main()
