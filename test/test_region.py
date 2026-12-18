"""Tests régionaux : aucune connexion MySQL ou API réelle."""
from unittest import TestCase
from unittest.mock import patch, MagicMock

from app import app
from dev import region_repository as R
from dev.client_openmeteo import MODELES_CONTRAT

MRI, CMCC = MODELES_CONTRAT
REGIONS=[dict(id_region='44',nom_region='Grand Est',nb_communes=2)]
COMMUNES=[dict(id_commune='51454',nom='Reims',departement='51'),dict(id_commune='54395',nom='Nancy',departement='54')]
CULTURES=[dict(id_culture='VIGNE',nom='Vigne',gdd_maturite_cj=1300),dict(id_culture='MAIS_GRAIN',nom='Maïs grain',gdd_maturite_cj=1600)]


def fait(v, m=MRI, h=R.PROJ, c='51454', k='VIGNE', i='gdd', u='degres-jours', a=10):
    return dict(id_commune=c,id_culture=k,id_horizon=h,id_modele=m,indicateur=i,valeur=v,unite=u,nb_annees=a)


def construire(rows, horizon=R.PROJ):
    return R.construire(REGIONS,REGIONS[0],CULTURES,COMMUNES,rows,horizon,'VIGNE')


class RegionTests(TestCase):
    def test_comptage_communes_pas_modeles(self):
        d=construire([fait(1295.9),fait(1431.7,CMCC),fait(1500,c='54395'),fait(1600,CMCC,c='54395')])
        vigne=d['syntheses'][0]
        self.assertEqual(vigne['compte'],dict(atteint=1,divergent=1,insuffisant=0,inconnu=0))
        self.assertEqual(vigne['statut'],'mixte')
        self.assertEqual(d['couvertures'],2);self.assertEqual(d['total'],4)
        self.assertEqual(d['syntheses'][1]['compte']['inconnu'],2)

    def test_absence_et_un_modele(self):
        d=construire([fait(1500),fait(1600,c='54395'),fait(None,CMCC,c='54395')])
        s=d['syntheses'][0];self.assertEqual(s['compte']['inconnu'],2)
        self.assertEqual(s['statut'],'absent')
        self.assertIsNone(d['indicateurs'][0]['periodes'][R.PROJ]['etendue'])
        self.assertEqual(d['indicateurs'][0]['periodes'][R.PROJ]['partiels'],2)

    def test_couverture_partielle_pas_de_verdict_exhaustif(self):
        d=construire([fait(1500),fait(1600,CMCC)])
        s=d['syntheses'][0];self.assertEqual(s['statut'],'partiel');self.assertEqual(s['compte']['atteint'],1)

    def test_etendue_exclut_modele_isole_et_garde_zero(self):
        d=construire([fait(0,i='gel',u='jours'),fait(3,CMCC,i='gel',u='jours'),fait(1000,c='54395',i='gel',u='jours')])
        p=next(i for i in d['indicateurs'] if i['code']=='gel')['periodes'][R.PROJ]
        self.assertEqual(p['etendue'],(0,3));self.assertEqual(p['couverture'],1);self.assertEqual(p['partiels'],1)

    def test_evolution_appariee(self):
        d=construire([fait(1000,h=R.REF),fait(1200,CMCC,h=R.REF),fait(1500),fait(1400,CMCC),fait(2500,c='54395'),fait(2600,CMCC,c='54395')])
        i=d['indicateurs'][0]
        self.assertEqual(i['evolution'],(200,500))
        self.assertEqual(i['apparies'],1)
        self.assertEqual(i['periodes'][R.PROJ]['etendue'],(1400,2600))

    def test_horizon_et_seuil_egal(self):
        d=construire([fait(1300,h=R.REF),fait(1400,CMCC,h=R.REF)],R.REF)
        self.assertEqual(d['syntheses'][0]['compte']['atteint'],1)
        self.assertEqual(d['matrice'][0]['cellules'][0]['periode']['verdict'],'atteint')

    def test_region_etrangere_ignoree_et_unite_invalide(self):
        d=construire([fait(1500,c='99999'),fait(1600,CMCC,c='99999'),fait(1500),fait(1600,CMCC,u='mm')])
        self.assertEqual(d['couvertures'],0)

    def test_requetes_preparees_lecture_seule(self):
        connection=MagicMock()
        cur=connection.cursor.return_value
        cur.fetchall.side_effect=[REGIONS,CULTURES,COMMUNES,[fait(1300),fait(1400,CMCC)]]
        with patch('dev.region_repository.database.connecter',return_value=connection),patch('faits.ecrire_faits') as write,patch('requests.Session.get') as api:
            d=R.charger('44',R.PROJ,'VIGNE')
        self.assertEqual(d['n'],2);self.assertEqual(cur.execute.call_count,4)
        for call in cur.execute.call_args_list:
            self.assertTrue(call.args[0].lstrip().startswith('SELECT'))
        self.assertEqual(cur.execute.call_args_list[2].args[1][0],'44')
        self.assertEqual(cur.execute.call_args_list[3].args[1][0],'44')
        connection.close.assert_called_once();cur.close.assert_called_once()
        connection.commit.assert_not_called();write.assert_not_called();api.assert_not_called()

    def test_filtre_inconnu(self):
        connection=MagicMock();connection.cursor.return_value.fetchall.side_effect=[REGIONS,CULTURES]
        with patch('dev.region_repository.database.connecter',return_value=connection):
            with self.assertRaises(KeyError): R.charger("44' OR 1=1",R.PROJ,'VIGNE')
        connection.close.assert_called_once()
        self.assertEqual(connection.cursor.return_value.execute.call_count,2)

    def test_page(self):
        d=construire([fait(1295.9),fait(1431.7,CMCC)])
        with patch('dev.region.repo.charger',return_value=d),patch('faits.ecrire_faits') as write:
            r=app.test_client().get('/analyse-regionale?region=44&culture=VIGNE')
        self.assertEqual(r.status_code,200);write.assert_not_called()
        s=r.get_data(as_text=True)
        for t in ('Grand Est','Modèles divergents','Évolution appariée','Non calculable','commune=51454','pas un diagnostic régional exhaustif'):
            self.assertIn(t,s)

    def test_erreurs_sans_secret(self):
        with patch('dev.region.repo.charger',side_effect=RuntimeError('password=SECRET')):
            r=app.test_client().get('/analyse-regionale')
        self.assertEqual(r.status_code,503);self.assertNotIn(b'SECRET',r.data)
        with patch('dev.region.repo.charger',side_effect=KeyError('filtre')):
            self.assertEqual(app.test_client().get('/analyse-regionale').status_code,400)
