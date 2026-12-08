"""Tests déterministes sans API ni MySQL : python -m unittest discover -s test -p test_api_robustesse.py"""
import gzip
import json
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
import requests
from dev import client_openmeteo as c, analyse


def payload():
    return {'daily':{'time':['2049-01-01','2049-01-02'],
                     **{k:[1.,2.] for k in c.VARIABLES}},'elevation':100}


def response(status=200, data=None, headers=None, raw=None):
    r=Mock(); r.status_code=status; r.headers=headers or {}
    r.__enter__=Mock(return_value=r); r.__exit__=Mock(return_value=False)
    r.iter_content.return_value=[raw if raw is not None else json.dumps(payload() if data is None else data).encode()]
    return r


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p=patch.object(c,'CACHE_DIR',self.tmp.name); self.p.start(); self.addCleanup(self.p.stop)
        self.s=Mock(); self.s.get.return_value=response()
        self.m=c.Mesures()
        self.params=c._params(49,4,'2049-01-01','2049-01-02',c.MODELES_CONTRAT[0])

    def appel(self):
        return c._appeler_openmeteo(49,4,'2049-01-01','2049-01-02',c.MODELES_CONTRAT[0],session=self.s,mesures=self.m)

    def erreur(self, code):
        with self.assertRaises(c.ErreurClimat) as e: self.appel()
        self.assertEqual(e.exception.code,code)
        self.assertNotIn('secret',str(e.exception))

    def test_cache_chaud_sans_reseau(self):
        self.assertEqual(self.appel(),payload()); self.s.get.side_effect=requests.ConnectionError('secret')
        self.assertEqual(self.appel(),payload()); self.assertEqual(self.s.get.call_count,1)
        self.assertEqual((self.m.appels,self.m.cache_hits),(1,1))

    def test_reseau_coupe(self):
        self.s.get.side_effect=requests.ConnectionError('secret'); self.erreur('indisponible')
        self.assertEqual(self.s.get.call_count,2)

    def test_timeout(self):
        self.s.get.side_effect=requests.Timeout('secret'); self.erreur('delai')
        self.assertEqual(self.s.get.call_count,2)

    def test_quota_et_cooldown(self):
        self.s.get.return_value=response(429,headers={'Retry-After':'12'}); self.erreur('quota'); self.erreur('quota')
        self.assertEqual(self.s.get.call_count,1)

    def test_401(self):
        self.s.get.return_value=response(401); self.erreur('auth'); self.assertEqual(self.s.get.call_count,1)

    def test_403(self):
        self.s.get.return_value=response(403); self.erreur('auth')

    def test_400(self):
        self.s.get.return_value=response(400); self.erreur('requete')

    def test_500_puis_succes(self):
        self.s.get.side_effect=[response(503),response()]; self.appel(); self.assertEqual(self.m.retries,1)

    def test_json_invalide(self):
        self.s.get.return_value=response(raw=b'not json'); self.erreur('partielle')

    def test_dates_dupliquees(self):
        d=payload(); d['daily']['time'][1]=d['daily']['time'][0]; self.s.get.return_value=response(data=d); self.erreur('partielle')

    def test_champ_absent(self):
        d=payload(); del d['daily'][c.VARIABLES[0]]; self.s.get.return_value=response(data=d); self.erreur('partielle')

    def test_longueur_invalide(self):
        d=payload(); d['daily'][c.VARIABLES[0]].pop(); self.s.get.return_value=response(data=d); self.erreur('partielle')

    def test_tout_null(self):
        d=payload(); d['daily'][c.VARIABLES[0]]=[None,None]; self.s.get.return_value=response(data=d); self.erreur('partielle')

    def test_null_isole_non_cache(self):
        d=payload(); d['daily'][c.VARIABLES[0]][0]=None; self.s.get.return_value=response(data=d)
        self.appel(); self.assertEqual(self.m.valeurs_manquantes,1); self.assertFalse(c._chemin_cache(self.params).exists())

    def test_nan(self):
        d=payload(); d['daily'][c.VARIABLES[0]][0]=float('nan'); self.s.get.return_value=response(data=d); self.erreur('partielle')

    def test_cache_corrompu(self):
        c._chemin_cache(self.params).write_bytes(b'broken'); self.appel(); self.assertEqual(self.m.appels,1)
        with gzip.open(c._chemin_cache(self.params),'rt') as f: self.assertEqual(json.load(f),payload())

    def test_migration_mvp(self):
        import hashlib
        ancien=Path(self.tmp.name)/(hashlib.md5(json.dumps(self.params,sort_keys=True).encode()).hexdigest()+'.json')
        ancien.write_text(json.dumps(payload()))
        self.assertEqual(self.appel(),payload()); self.s.get.assert_not_called(); self.assertFalse(ancien.exists())
        self.assertTrue(c._chemin_cache(self.params).exists())

    def test_verrou_cache_occupe(self):
        path=Path(self.tmp.name)/'.cache.lock'
        with c.verrou_fichier(path,time.monotonic()+1):
            with self.assertRaises(c.ErreurClimat) as e:
                with c.verrou_fichier(path,time.monotonic()): pass
        self.assertEqual(e.exception.code,'occupe')

    def test_cache_perime(self):
        import os
        self.appel(); t=time.time()-c.CACHE_TTL-10; os.utime(c._chemin_cache(self.params),(t,t)); self.appel()
        self.assertEqual(self.m.appels,2)

    def test_ecriture_impossible(self):
        with patch.object(c,'_ecrire_cache',side_effect=OSError('secret')): self.assertEqual(self.appel(),payload())
        self.assertEqual(self.m.cache_errors,1)

    def test_dossier_impossible(self):
        with patch.object(c,'CACHE_DIR',str(Path(self.tmp.name)/'fichier')):
            Path(c.CACHE_DIR).write_text('x'); self.assertEqual(self.appel(),payload())
        self.assertEqual(self.m.cache_errors,1)

    def test_budget_expire(self):
        with self.assertRaises(c.ErreurClimat) as e:
            c._appeler_openmeteo(49,4,'2049-01-01','2049-01-02',c.MODELES_CONTRAT[0],session=self.s,deadline=time.monotonic()-1)
        self.assertEqual(e.exception.code,'delai'); self.s.get.assert_not_called()

    def test_ecriture_cache(self):
        self.assertEqual(c.verifier_cache_ecriture(),Path(self.tmp.name))

    def test_eviction(self):
        self.appel(); p=c._chemin_cache(self.params); taille=p.stat().st_size
        with patch.object(c,'CACHE_MAX',taille+20):
            c._appeler_openmeteo(50,4,'2049-01-01','2049-01-02',c.MODELES_CONTRAT[0],session=self.s)
        self.assertFalse(p.exists()); self.assertLessEqual(sum(f.stat().st_size for f in Path(self.tmp.name).glob('*.json.gz')),taille+20)

    def test_csv_contrat(self):
        p=Path(self.tmp.name)/'export.csv'
        c.exporter_series_csv('05023',49,4,'2049-01-01','2049-01-02',chemin_csv=str(p),session=self.s)
        self.assertEqual(len(p.read_text().splitlines()),5); self.assertIn('05023;2049-01-01;',p.read_text())

    def test_analyse_panne_pas_ecriture(self):
        ville={'id_commune':'05023','latitude':49,'longitude':4}
        horizons=[{'id_horizon':h,'annee_debut':a,'annee_fin':a+9} for h,a in zip(c.HORIZONS_CONTRAT,(2011,2041))]
        with patch('dev.database.horizons',return_value=horizons), patch('dev.client_openmeteo.exporter_series_csv',side_effect=c.ErreurClimat('indisponible')), patch('faits.ecrire_faits') as ecrire:
            with self.assertRaises(c.ErreurClimat): analyse.analyser(ville,{'id_culture':'VIGNE'})
            ecrire.assert_not_called()

    def test_analyse_occupee(self):
        with analyse.verrou_analyse():
            with self.assertRaises(c.ErreurClimat) as e:
                with analyse.verrou_analyse(): pass
            self.assertEqual(e.exception.code,'occupe')

if __name__=='__main__': unittest.main()
