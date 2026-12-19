"""Contrat de restitution des incertitudes (#105, #141), hors réseau."""
from decimal import Decimal
from unittest import TestCase
from unittest.mock import patch

from app import app, presentation
from dev.client_openmeteo import MODELES_CONTRAT, HORIZONS_CONTRAT

REF, PROJ = HORIZONS_CONTRAT
MRI, CMCC = MODELES_CONTRAT
VILLE = {'id_commune':'51454','nom':'Reims','nom_region':'Grand Est','latitude':49.2535,'longitude':4.0551}
CULTURE = {'id_culture':'VIGNE','nom':'Vigne','gdd_maturite_cj':Decimal('1300.0')}


def fait(valeur, modele=MRI, horizon=PROJ, code='gdd', unite='degres-jours', annees=10):
    return dict(indicateur=code, id_horizon=horizon, id_modele=modele,
                unite=unite, valeur=valeur, nb_annees=annees, libelle='2050')


def groupe(rows, seuil=1300, code='gdd'):
    return presentation(rows,seuil)[0][code]


class PresentationTests(TestCase):
    def test_cas_issue_105(self):
        g=groupe([fait(Decimal('1295.9')),fait(Decimal('1431.7'),CMCC)])
        p=g['periodes'][PROJ]
        self.assertEqual(p['fourchette'],(1295.9,1431.7))
        self.assertAlmostEqual(p['ecart'],135.8)
        self.assertEqual(p['verdict'],'divergent')
        self.assertTrue(p['seuil_dans_fourchette'])
        self.assertLess(p['debut'],g['seuil_position'])
        self.assertLess(g['seuil_position'],p['debut']+p['largeur'])
        self.assertFalse(p['modeles'][0]['seuil_atteint'])
        self.assertTrue(p['modeles'][1]['seuil_atteint'])

    def test_bornes_exactes(self):
        for a,b,state in [(1300,1400,'atteint'),(1200,1300,'divergent'),(1190,1299.99,'insuffisant'),(1300,1300,'atteint')]:
            with self.subTest(a=a,b=b):
                p=groupe([fait(a),fait(b,CMCC)])['periodes'][PROJ]
                self.assertEqual(p['verdict'],state)

    def test_modele_absent_null_et_doublon(self):
        for rows in ([fait(1200)], [fait(1200),fait(None,CMCC)], [fait(1200),fait(1400)], [fait(1200),fait(1400,'INCONNU')]):
            p=groupe(rows)['periodes'][PROJ]
            self.assertIsNone(p['fourchette'])
            self.assertEqual(p['verdict'],'inconnu')
            self.assertLess(p['couverture'],2)
            self.assertEqual(len(p['modeles']),2)

    def test_unite_invalide_annees_invalides_et_nan(self):
        for other in (fait(1400,CMCC,unite='mm'),fait(1400,CMCC,annees=0),fait(float('nan'),CMCC),fait(1400,CMCC,annees=None)):
            self.assertIsNone(groupe([fait(1200),other])['periodes'][PROJ]['fourchette'])

    def test_seuil_absent(self):
        p=groupe([fait(1200),fait(1400,CMCC)],None)['periodes'][PROJ]
        self.assertEqual(p['verdict'],'inconnu')
        self.assertEqual(p['fourchette'],(1200,1400))

    def test_zero_et_negatif(self):
        rows=[fait(0,code='bilan_hydrique',unite='mm'),fait(-35,CMCC,code='bilan_hydrique',unite='mm')]
        g=groupe(rows,code='bilan_hydrique')
        self.assertEqual(g['periodes'][PROJ]['fourchette'],(-35,0))
        self.assertLess(g['axe'][0],0);self.assertGreater(g['axe'][1],0)
        self.assertIsNone(g['seuil_position'])

    def test_ecart_modele_apparie(self):
        g=groupe([fait(1000,MRI,REF),fait(1500,CMCC,REF),fait(1200,MRI),fait(1400,CMCC)])
        self.assertEqual([x['valeur'] for x in g['evolutions']],[200,-100])
        self.assertGreater(g['periodes'][REF]['modeles'][1]['position'],g['periodes'][PROJ]['modeles'][1]['position'])

    def test_points_identiques_et_couverture(self):
        g=groupe([fait(0,code='gel',unite='jours'),fait(0,CMCC,code='gel',unite='jours',annees=9)],code='gel')
        p=g['periodes'][PROJ]
        self.assertEqual(p['fourchette'],(0,0));self.assertEqual(p['ecart'],0)
        self.assertTrue(p['superposes']);self.assertTrue(p['couverture_differente'])
        self.assertEqual(g['axe'][0],0)

    def test_indicateurs_attendus_sans_faits(self):
        g,_=presentation([],1300,'VIGNE')
        self.assertIn('gdd',g); self.assertIn('gel_dormance',g)
        self.assertNotIn('echaudage',g)
        self.assertEqual(g['gel']['periodes'][REF]['statut'],'absent')


class EvaluationWebTests(TestCase):
    def test_divergence_visible_sans_javascript(self):
        rows=[fait(Decimal('1295.9')),fait(Decimal('1431.7'),CMCC)]
        with patch('dev.database.selection',return_value=(VILLE,CULTURE)), patch('dev.analyse.analyser',return_value=rows):
            r=app.test_client().post('/evaluation',data={'commune':'51454','culture':'VIGNE'})
        self.assertEqual(r.status_code,200)
        s=r.get_data(as_text=True)
        for t in ('data-verdict="divergent"','135,8','Modèles divergents','Seuil atteint','Sous le seuil','pas des prévisions','eval-interval-warning','eval-threshold','Fourchette indisponible'):
            self.assertIn(t,s)
        self.assertNotIn('cdn.jsdelivr.net',s)

    def test_derniers_faits_non_divergents(self):
        rows=[fait(1332.1),fait(1481.2,CMCC)]
        self.assertEqual(groupe(rows)['periodes'][PROJ]['verdict'],'atteint')
