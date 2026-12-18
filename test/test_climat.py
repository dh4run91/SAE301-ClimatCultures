"""Tests isolés : ni MySQL de production ni requêtes Open-Meteo réelles."""
from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import patch
from app import app
from dev import client_openmeteo as c
from referentiel import HORIZONS

VILLE = dict(id_commune='05023',nom='Briançon',nom_region='PACA',latitude=44.9,longitude=6.6)


def serie(lat, lon, horizon, modele, **kwargs):
    start, stop = map(date.fromisoformat, HORIZONS[horizon])
    days = [(start+timedelta(days=i)).isoformat() for i in range((stop-start).days+1)]
    n = len(days)
    return {'daily':{'time':days, **{k:[None if k==c.VARIABLES[0] and i==0 else 0 for i in range(n)] for k in c.VARIABLES}}}


class ClimatTests(TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        self.web = app.test_client()
        for p in (patch('dev.climat.database.lire', return_value=[VILLE]),
                  patch('dev.climat.client.lire_serie', side_effect=serie),
                  patch('dev.climat.verrou_analyse'),
                  patch('faits.ecrire_faits')):
            m=p.start(); self.addCleanup(p.stop)
            if p.attribute=='lire': self.db=m
            if p.attribute=='lire_serie': self.api=m
            if p.attribute=='ecrire_faits': self.write=m

    def get(self, code='05023'):
        return self.web.get('/donnees-climatiques/series',query_string={'commune':code})

    def test_page_sans_api(self):
        r=self.web.get('/donnees-climatiques?commune=05023')
        self.assertEqual(r.status_code,200); self.assertIn(b'05023',r.data)
        self.api.assert_not_called()

    def test_insee_et_series(self):
        r=self.get(); self.assertEqual(r.status_code,200)
        self.assertEqual(r.json['commune']['id_commune'],'05023')
        self.db.assert_called_once()
        self.assertEqual(self.db.call_args.args[1],('05023',))
        self.assertEqual(self.api.call_count,4)
        self.assertEqual(len(r.json['series']),4)
        s=r.json['series'][0]['valeurs']
        self.assertIsNone(s[c.VARIABLES[0]][0]); self.assertEqual(s[c.VARIABLES[-1]][0],0)
        self.write.assert_not_called()
        self.assertEqual(r.headers['Cache-Control'],'no-store')

    def test_invalide(self):
        for code in ('5023','abcde','05023 OR 1=1',''):
            self.assertEqual(self.get(code).status_code,400)
        self.db.assert_not_called(); self.api.assert_not_called()

    def test_inconnue(self):
        self.db.return_value=[]
        self.assertEqual(self.get().status_code,404); self.api.assert_not_called()

    def test_quota(self):
        self.api.side_effect=c.ErreurClimat('quota',30)
        r=self.get(); self.assertEqual(r.status_code,503); self.assertEqual(r.headers['Retry-After'],'30')
        self.api.assert_called_once()

    def test_partielle(self):
        self.api.side_effect=lambda *a,**kw: serie(*a,**kw) if a[3]==c.MODELES_CONTRAT[0] else (_ for _ in ()).throw(c.ErreurClimat('partielle'))
        r=self.get(); self.assertEqual(r.status_code,200)
        self.assertEqual(len(r.json['series']),2); self.assertEqual(len(r.json['erreurs']),2)

    def test_db_erreur_sans_secret(self):
        self.db.side_effect=RuntimeError('password=NEVER_SHOW')
        r=self.get(); self.assertEqual(r.status_code,503); self.assertNotIn(b'NEVER_SHOW',r.data)

    def test_wrapper_cache_meme_bornes(self):
        with patch.object(c,'_appeler_openmeteo') as appel:
            # Appeler le wrapper original, capturé avant le patch de setUp.
            original(44.9,6.6,'REF_2011_2020',c.MODELES_CONTRAT[0],session='session')
            appel.assert_called_once_with(44.9,6.6,'2011-01-01','2020-12-31',c.MODELES_CONTRAT[0],session='session')

original=c.lire_serie
