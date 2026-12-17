"""Issue #134 : tests hors réseau/MySQL, y compris le parcours Flask → DATA."""
import csv
import gzip
import hashlib
import io
import json
import os
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from app import app
from dev import analyse, cache_cli, client_openmeteo as client
from test_api_robustesse import payload, response


MODELE = 'CMCC_CM2_VHR4'
CHAMPS_TEMP = client.VARIABLES[:3]
PLUIE = client.VARIABLES[3]


def inversion():
    """Exemple synthétique de deux jours reproduisant l'inversion observée."""
    data = payload()
    for k, valeur in zip(CHAMPS_TEMP, (-1.6, -2.2, -1.9)):
        data['daily'][k][0] = valeur
    return data


class IncoherencesApiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        patch_cache = patch.object(client, 'CACHE_DIR', tmp.name)
        patch_cache.start()
        self.addCleanup(patch_cache.stop)
        self.session = Mock()
        self.session.get.return_value = response(data=inversion())
        self.params = client._params(44.9, 6.6, '2049-01-01', '2049-01-02', MODELE)
        self.path = client._chemin_cache(self.params)

    def appel(self, mesures=None):
        return client._appeler_openmeteo(44.9, 6.6, '2049-01-01', '2049-01-02', MODELE,
                                         session=self.session, mesures=mesures)

    def test_inversion_neutralisee_pluie_et_autre_jour_conserves(self):
        m = client.Mesures()
        data = inversion()
        data['secret'] = 'CLE-PRIVEE-TEST'
        self.session.get.return_value = response(data=data)
        with self.assertLogs(client.LOG, level='WARNING') as logs:
            resultat = self.appel(m)
        self.assertIn(MODELE, ' '.join(logs.output))
        self.assertIn('2049-01-01', ' '.join(logs.output))
        self.assertNotIn('CLE-PRIVEE-TEST', ' '.join(logs.output))
        for k in CHAMPS_TEMP:
            self.assertEqual(resultat['daily'][k], [None, 2.])
        self.assertEqual(resultat['daily'][PLUIE], data['daily'][PLUIE])
        self.assertEqual(resultat['daily']['time'], data['daily']['time'])
        self.assertEqual(m.valeurs_manquantes, 3)
        self.assertNotIn('secret', resultat)
        self.assertTrue(self.path.exists())
        with gzip.open(self.path, 'rt', encoding='utf-8') as f:
            stocke = json.load(f)
        self.assertEqual(stocke[client.ANOMALIES_CACHE], ['2049-01-01'])
        self.assertIsNone(stocke['daily'][CHAMPS_TEMP[0]][0])
        self.assertNotIn('secret', stocke)

    def test_cache_chaud_compte_encore_les_valeurs_manquantes(self):
        premier = self.appel()
        self.session.get.side_effect = AssertionError('Nouvel appel API interdit')
        mesures = client.Mesures()
        self.assertEqual(self.appel(mesures), premier)
        self.assertEqual((mesures.appels, mesures.cache_hits, mesures.valeurs_manquantes), (0, 1, 3))
        self.session.get.assert_called_once()

    def test_compteur_ne_compte_pas_deux_fois_un_null_initial(self):
        data = inversion()
        data['daily'][CHAMPS_TEMP[2]][0] = None
        data['daily'][CHAMPS_TEMP[2]][1] = None
        self.session.get.return_value = response(data=data)
        m = client.Mesures()
        self.appel(m)
        self.assertEqual(m.valeurs_manquantes, 4)
        self.assertTrue(self.path.exists())
        chaud = client.Mesures()
        self.appel(chaud)
        self.assertEqual(chaud.valeurs_manquantes, 4)
        self.assertEqual(chaud.appels, 0)

    def test_temperature_entierement_inexploitable_refusee(self):
        data = inversion()
        data['daily'][CHAMPS_TEMP[0]][1] = 9.
        self.session.get.return_value = response(data=data)
        with self.assertRaises(client.ErreurClimat) as e:
            self.appel()
        self.assertEqual(e.exception.code, 'partielle')
        self.assertFalse(self.path.exists())

    def test_structure_invalide_toujours_refusee(self):
        data = inversion()
        data['daily'][PLUIE].pop()
        self.session.get.return_value = response(data=data)
        with self.assertRaises(client.ErreurClimat) as e:
            self.appel()
        self.assertEqual(e.exception.code, 'partielle')
        self.assertFalse(self.path.exists())

    def test_marqueur_http_non_fiable_ne_permet_pas_de_cacher_un_null(self):
        data = payload()
        for k in CHAMPS_TEMP:
            data['daily'][k][0] = None
        data[client.ANOMALIES_CACHE] = ['2049-01-01']
        self.session.get.return_value = response(data=data)
        resultat = self.appel()
        self.assertNotIn(client.ANOMALIES_CACHE, resultat)
        self.assertFalse(self.path.exists())

    def test_cache_marqueur_corrompu_rejete(self):
        data = self.appel()
        data[client.ANOMALIES_CACHE] = ['2049-01-02']
        with gzip.open(self.path, 'wt', encoding='utf-8') as f:
            json.dump(data, f)
        m = client.Mesures()
        resultat = self.appel(m)
        self.assertEqual(resultat[client.ANOMALIES_CACHE], ['2049-01-01'])
        self.assertEqual((m.appels, m.cache_hits), (1, 0))

    def test_cache_partiel_expire_avant_cache_complet(self):
        self.appel()
        age = time.time() - client.CACHE_TTL_PARTIEL - 10
        os.utime(self.path, (age, age))
        self.session.get.return_value = response(data=payload())
        m = client.Mesures()
        self.assertEqual(self.appel(m), payload())
        self.assertEqual((m.appels, m.valeurs_manquantes), (1, 0))

    def test_migration_ancien_cache_incoherent(self):
        empreinte = hashlib.md5(json.dumps(self.params, sort_keys=True).encode()).hexdigest()
        ancien = self.tmp / (empreinte + '.json')
        ancien.write_text(json.dumps(inversion()), encoding='utf-8')
        m = client.Mesures()
        data = self.appel(m)
        self.assertEqual(data[client.ANOMALIES_CACHE], ['2049-01-01'])
        self.assertEqual((m.appels, m.cache_hits, m.valeurs_manquantes), (0, 1, 3))
        self.assertFalse(ancien.exists())
        self.assertTrue(self.path.exists())
        self.assertEqual(self.appel(), data)
        self.session.get.assert_not_called()

    def test_csv_garde_date_pluie_et_code_insee(self):
        chemin = self.tmp / 'export.csv'
        client.exporter_series_csv('05023', 44.9, 6.6, '2049-01-01', '2049-01-02',
                                   chemin_csv=chemin, session=self.session)
        with chemin.open(encoding='utf-8', newline='') as f:
            lignes = list(csv.DictReader(f, delimiter=';'))
        self.assertEqual(len(lignes), 4)
        for l in lignes:
            self.assertEqual(l['id_commune'], '05023')
            if l['date'] == '2049-01-01':
                self.assertEqual([l[k] for k in ('t_min', 't_max', 't_moy')], ['', '', ''])
                self.assertEqual(l['precip'], '1.00')
            else:
                self.assertEqual(l['t_min'], '2.0')


class IntegrationIncoherencesTests(unittest.TestCase):
    """Données synthétiques réservées aux tests ; vrais calculs DATA."""
    VILLE = {'id_commune': '05023', 'nom': 'Briançon', 'nom_region': 'PACA',
             'latitude': 44.9, 'longitude': 6.6}
    CULTURE = {'id_culture': 'VIGNE', 'nom': 'Vigne', 'gdd_maturite_cj': 1300}
    HORIZONS = [{'id_horizon': h, 'annee_debut': a, 'annee_fin': a+9, 'libelle': str(a)}
                for h, a in zip(client.HORIZONS_CONTRAT, (2011, 2041))]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for p in (patch.object(client, 'CACHE_DIR', tmp.name),
                  patch('dev.database.selection', return_value=(self.VILLE, self.CULTURE)),
                  patch('dev.database.horizons', return_value=self.HORIZONS),
                  patch.dict(app.config, {'TESTING': True})):
            p.start()
            self.addCleanup(p.stop)
        self.web = app.test_client()

    @staticmethod
    def get(url, params, **kwargs):
        debut, fin = date.fromisoformat(params['start_date']), date.fromisoformat(params['end_date'])
        dates = [(debut + timedelta(days=i)).isoformat() for i in range((fin-debut).days+1)]
        n = len(dates)
        # Évite les séries artificiellement constantes que le contrôle DATA écarte.
        daily = {'time': dates, CHAMPS_TEMP[0]: [8 + (i % 7)*.5 for i in range(n)],
                 CHAMPS_TEMP[1]: [20 + (i % 7)*.5 for i in range(n)],
                 CHAMPS_TEMP[2]: [14 + (i % 7)*.5 for i in range(n)], PLUIE: [1.] * n}
        if params['models'] == MODELE and debut.year == 2011:
            # Cas signalé + une inversion en pleine fenêtre GDD et pluie.
            for jour in ('2011-01-24', '2012-05-01'):
                i = dates.index(jour)
                for k, valeur in zip(CHAMPS_TEMP, (-1.6, -2.2, -1.9)):
                    daily[k][i] = valeur
        return response(data={'daily': daily, 'elevation': 1200})

    def test_parcours_flask_data_briancon_froid_et_chaud(self):
        sauvegarde = []
        def ecrire(lignes):
            sauvegarde[:] = lignes
        def lire(*args):
            return [dict(f, libelle=next(h['libelle'] for h in self.HORIZONS
                                         if h['id_horizon'] == f['id_horizon'])) for f in sauvegarde]
        with patch('requests.Session.get', side_effect=self.get) as req, \
                patch('faits.ecrire_faits', side_effect=ecrire) as ecriture, \
                patch('dev.database.resultats', side_effect=lire):
            for passage in range(2):
                r = self.web.post('/evaluation', data={'commune': '05023', 'culture': 'VIGNE'})
                self.assertEqual(r.status_code, 200)
                self.assertIn('partiellement disponibles', r.get_data(as_text=True))
                self.assertIn('Non calculable', r.get_data(as_text=True))
                self.assertEqual(req.call_count, 4)  # 4 appels à froid, aucun à chaud
                self.assertEqual(ecriture.call_count, passage+1)
                self.assertEqual({f['id_commune'] for f in sauvegarde}, {'05023'})
                faits = {(f['id_horizon'], f['id_modele'], f['indicateur']): f for f in sauvegarde}
                ref = client.HORIZONS_CONTRAT[0]
                for nom in ('gel_dormance', 'gdd', 'gel', 'et0_hargreaves', 'bilan_hydrique'):
                    self.assertIsNone(faits[ref, MODELE, nom]['valeur'], nom)
                    self.assertIsNone(faits[ref, MODELE, nom]['nb_annees'], nom)
                    self.assertIsNotNone(faits[ref, client.MODELES_CONTRAT[0], nom]['valeur'], nom)
                pluie = faits[ref, MODELE, 'precipitations']
                self.assertEqual(pluie['valeur'], 214.0)
                self.assertEqual(pluie['nb_annees'], 10)
                self.assertIsNotNone(faits[ref, MODELE, 'stress_thermique']['valeur'])
                self.assertIsNotNone(faits[client.HORIZONS_CONTRAT[1], MODELE, 'gdd']['valeur'])

    def test_prechauffage_reconnait_cache_neutralise_et_signale_limites(self):
        sortie = io.StringIO()
        with patch('requests.Session.get', side_effect=self.get) as req, redirect_stdout(sortie):
            cache_cli.prechauffer(self.VILLE)
            self.assertEqual(req.call_count, 4)
            cache_cli.prechauffer(self.VILLE)
            self.assertEqual(req.call_count, 4)
        self.assertEqual(sortie.getvalue().count('Cache vérifié : 4/4 séries'), 2)
        self.assertIn('certains indicateurs peuvent être non calculables', sortie.getvalue())

    def test_protection_fenetres_interannuelles_et_pluie_zero_valide(self):
        def fait(nom):
            return {'indicateur': nom, 'id_modele': MODELE, 'valeur': 42., 'nb_annees': 10}
        lignes = [fait(nom) for nom in ('gel_dormance', 'gdd', 'precipitations', 'et0_hargreaves')]
        manquants = {MODELE: [dict(date='2012-01-24', t_min='', t_max='', precip='0.00'),
                              dict(date='2012-05-01', t_min='', t_max='', precip='0.00')]}
        analyse.proteger_manquants(lignes, manquants, 'VIGNE')
        self.assertEqual([f['valeur'] for f in lignes], [None, None, 42., None])


if __name__ == '__main__':
    unittest.main()
