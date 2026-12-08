"""Intégration Flask -> client -> CSV -> DATA, réseau et MySQL simulés."""
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import requests
from app import app
from dev import client_openmeteo as c
from test_api_robustesse import response

VILLE = {'id_commune':'05023','nom':'Briançon','nom_region':'PACA','latitude':44.9,'longitude':6.6}
CULTURE = {'id_culture':'VIGNE','nom':'Vigne','gdd_maturite_cj':1300}
HORIZONS = [{'id_horizon':h,'annee_debut':a,'annee_fin':a+9,'libelle':str(a)} for h,a in zip(c.HORIZONS_CONTRAT,(2011,2041))]


class WebApiTests(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        for p in (patch.object(c,'CACHE_DIR',self.tmp.name), patch('dev.database.selection',return_value=(VILLE,CULTURE)), patch('dev.database.horizons',return_value=HORIZONS)):
            p.start(); self.addCleanup(p.stop)
        app.config['TESTING']=True
        self.web=app.test_client()

    def post(self):
        return self.web.post('/evaluation',data={'commune':'05023','culture':'VIGNE'})

    def test_coupure_reseau_reelle_dans_client_simule(self):
        with patch('requests.Session.get',side_effect=requests.ConnectionError('URL?apikey=SECRET')),patch('faits.ecrire_faits') as e:
            r=self.post(); self.assertEqual(r.status_code,503); self.assertIn('momentanément indisponible',r.get_data(as_text=True)); self.assertNotIn('SECRET',r.get_data(as_text=True)); e.assert_not_called()
        self.assertIn('commune=05023',r.get_data(as_text=True))

    def test_delai(self):
        with patch('requests.Session.get',side_effect=requests.Timeout('secret')):
            r=self.post(); self.assertEqual(r.status_code,504); self.assertIn('trop de temps',r.get_data(as_text=True))

    def test_quota(self):
        with patch('requests.Session.get',return_value=response(429,headers={'Retry-After':'60'})) as get:
            r=self.post(); self.assertEqual(r.status_code,503); self.assertEqual(r.headers['Retry-After'],'60'); self.assertIn('quota',r.get_data(as_text=True)); self.assertEqual(get.call_count,1)

    def test_reponse_partielle(self):
        with patch('requests.Session.get',return_value=response(data={'daily':{'time':[]}})):
            r=self.post(); self.assertEqual(r.status_code,502); self.assertIn('incomplètes',r.get_data(as_text=True))

    def _parcours(self, manque=False):
        # Données SYNTHÉTIQUES exclusives aux tests, jamais utilisées en production.
        sauvegarde=[]
        def get(url,params,**kwargs):
            start,end=date.fromisoformat(params['start_date']),date.fromisoformat(params['end_date'])
            dates=[(start+timedelta(days=i)).isoformat() for i in range((end-start).days+1)]
            n=len(dates)
            daily={'time':dates,c.VARIABLES[0]:[12.]*n,c.VARIABLES[1]:[24.]*n,c.VARIABLES[2]:[18.]*n,c.VARIABLES[3]:[1.]*n}
            if manque: daily[c.VARIABLES[0]][dates.index(f'{start.year}-05-01')]=None
            return response(data={'daily':daily,'elevation':100})
        def ecrire(lignes):
            sauvegarde[:]=lignes
        def lire(*args):
            return [dict(f,libelle=next(h['libelle'] for h in HORIZONS if h['id_horizon']==f['id_horizon'])) for f in sauvegarde]
        with patch('requests.Session.get',side_effect=get) as req,patch('faits.ecrire_faits',side_effect=ecrire),patch('dev.database.resultats',side_effect=lire):
            r=self.post(); self.assertEqual(r.status_code,200); self.assertEqual(req.call_count,4)
            self.assertTrue(sauvegarde); self.assertEqual({f['id_commune'] for f in sauvegarde},{'05023'}); self.assertEqual({f['id_modele'] for f in sauvegarde},set(c.MODELES_CONTRAT)); self.assertEqual({f['id_horizon'] for f in sauvegarde},set(c.HORIZONS_CONTRAT))
            if manque:
                self.assertIn('partiellement disponibles',r.get_data(as_text=True)); self.assertTrue(any(f['indicateur']=='gdd' and f['valeur'] is None for f in sauvegarde))
            else:
                self.assertTrue(all(f['nb_annees']==10 for f in sauvegarde if f['valeur'] is not None)); self.assertEqual(self.post().status_code,200); self.assertEqual(req.call_count,4)
    def test_parcours_complet_cache_chaud(self): self._parcours()
    def test_null_affiche_sans_zero(self): self._parcours(manque=True)
