"""Tests sans MySQL ni réseau : python -m unittest discover -s test -p test_accessibilite.py

Accessibilité de base des trois écrans (issue #104) : ce qu'un contrôle automatique
du HTML peut garantir. Contraste, clavier réel et affichage mobile : docs/accessibilite-j4.md.
"""
import glob
import re
import unittest
from pathlib import Path
from html.parser import HTMLParser
from unittest.mock import patch

from app import app
from test_demo import CULTURE, FORMULAIRE, VILLE, ligne


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.balises = []
        self.ids = set()
        self.etiquettes = set()
        self.champs = []
        self.images = []
        self.dans_aside = 0
        self.asides_imbriques = 0
        self.feed(html)

    def handle_starttag(self, nom, attrs):
        a = dict(attrs)
        self.balises.append((nom, a))
        if 'id' in a:
            self.ids.add(a['id'])
        if nom == 'label' and 'for' in a:
            self.etiquettes.add(a['for'])
        if nom in ('input', 'select', 'textarea') and a.get('type') not in ('hidden', 'submit'):
            self.champs.append(a)
        if nom == 'img':
            self.images.append(a)
        if nom == 'aside':
            self.asides_imbriques += self.dans_aside
            self.dans_aside += 1

    def handle_endtag(self, nom):
        if nom == 'aside':
            self.dans_aside -= 1

    def trouver(self, nom):
        return [a for n, a in self.balises if n == nom]


class AccessibiliteTests(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        config = patch.dict(app.config, {'SECRET_KEY': 'secret-test-' * 5, 'SESSION_COOKIE_SECURE': False})
        config.start()
        self.addCleanup(config.stop)
        self.web = app.test_client()
        com = [{'id_commune': '51454', 'nom': 'Reims', 'nom_region': 'Grand Est'}]
        cul = [{'id_culture': 'VIGNE', 'nom': 'Vigne'}]
        for p in (patch('dev.database.selections', return_value=(com, cul)),
                  patch('dev.database.selection', return_value=(VILLE, CULTURE)),
                  patch('dev.analyse.analyser', return_value=[ligne(1200), ligne(1400, 'CMCC_CM2_VHR4')])):
            p.start()
            self.addCleanup(p.stop)

    def pages(self):
        return {
            'accueil': self.web.get('/').get_data(as_text=True),
            'analyser': self.web.get('/analyser').get_data(as_text=True),
            'evaluation': self.web.post('/evaluation', data=FORMULAIRE).get_data(as_text=True),
        }

    def test_langue_titre_et_adaptation_au_telephone(self):
        for nom, html in self.pages().items():
            with self.subTest(page=nom):
                self.assertRegex(html, r'<html lang="fr"')
                self.assertRegex(html, r'<title>[^<]+</title>')
                self.assertIn('name="viewport"', html)

    def test_lien_d_evitement_vers_le_contenu_principal(self):
        for nom, html in self.pages().items():
            with self.subTest(page=nom):
                page = Page(html)
                liens = [a for a in page.trouver('a') if 'skip-link' in a.get('class', '')]
                self.assertEqual(len(liens), 1)
                self.assertEqual(liens[0]['href'], '#contenu')
                self.assertIn('contenu', [a.get('id') for a in page.trouver('main')])
                self.assertLess(html.index('<a class="skip-link"'), html.index('<header'))

    def test_un_seul_titre_principal_et_un_seul_main(self):
        for nom, html in self.pages().items():
            with self.subTest(page=nom):
                page = Page(html)
                self.assertEqual(len(page.trouver('h1')), 1)
                self.assertEqual(len(page.trouver('main')), 1)

    def test_chaque_champ_de_formulaire_a_son_libelle(self):
        for nom, html in self.pages().items():
            page = Page(html)
            for champ in page.champs:
                with self.subTest(page=nom, champ=champ.get('name')):
                    self.assertTrue(champ.get('id') in page.etiquettes or champ.get('aria-label'))

    def test_images_avec_texte_alternatif_et_pas_de_zone_complementaire_imbriquee(self):
        for nom, html in self.pages().items():
            with self.subTest(page=nom):
                page = Page(html)
                for image in page.images:
                    self.assertIn('alt', image)
                self.assertEqual(page.asides_imbriques, 0)

    def test_graphiques_decoratifs_doubles_par_le_texte(self):
        html = self.pages()['evaluation']
        self.assertIn('aria-hidden="true"', html)
        self.assertRegex(html, r'eval-range')
        self.assertRegex(re.sub(r'<[^>]+>', ' ', html), r'1[  ]?[0-9]{3}')

    def test_le_menu_met_en_evidence_la_page_consultee(self):
        attendu = {'/': '/', '/analyser': '/analyser', '/connexion': '/connexion', '/informations': '/informations',
                   '/explorer': '/explorer', '/donnees-climatiques': '/donnees-climatiques', '/analyse-regionale': '/analyse-regionale'}
        for chemin, lien in attendu.items():
            with self.subTest(page=chemin):
                reponse = self.web.get(chemin)
                actuels = [a['href'] for n, a in Page(reponse.get_data(as_text=True)).balises if n == 'a' and a.get('aria-current') == 'page']
                self.assertEqual(actuels, [lien])
        evaluation = Page(self.web.post('/evaluation', data=FORMULAIRE).get_data(as_text=True))
        self.assertEqual([a['href'] for n, a in evaluation.balises if n == 'a' and a.get('aria-current') == 'page'], ['/analyser'])

    def test_aucun_lien_interne_mort_dans_les_gabarits(self):
        points = {r.endpoint for r in app.url_map.iter_rules()}
        chemins = {r.rule for r in app.url_map.iter_rules()}
        for gabarit in sorted(glob.glob(str(Path(__file__).resolve().parent.parent / 'templates' / '*.html'))):
            texte = Path(gabarit).read_text(encoding='utf-8')
            with self.subTest(gabarit=Path(gabarit).name):
                for nom in re.findall(r"url_for\(\s*'([\w.]+)'", texte):
                    self.assertTrue(nom == 'static' or nom in points, nom)
                for lien in re.findall(r'href="([^"{]*)"', texte):
                    if lien.startswith('/'):
                        self.assertIn(lien.split('?')[0].split('#')[0], chemins, lien)
                    elif lien.startswith('#'):
                        self.assertIn('id="%s"' % lien[1:], texte, lien)
                    else:
                        self.assertTrue(lien.startswith(('http', 'mailto:')), lien)

    def test_redirections_coherentes(self):
        for chemin, cible in (('/compte', '/connexion'), ('/compte/export', '/connexion'), ('/evaluation', '/analyser')):
            with self.subTest(chemin=chemin):
                reponse = self.web.get(chemin)
                self.assertEqual(reponse.status_code, 302)
                self.assertTrue(reponse.headers['Location'].endswith(cible))

    def test_identifiants_uniques(self):
        for nom, html in self.pages().items():
            with self.subTest(page=nom):
                ids = [a['id'] for n, a in Page(html).balises if 'id' in a]
                self.assertEqual(len(ids), len(set(ids)))


if __name__ == '__main__':
    unittest.main()
