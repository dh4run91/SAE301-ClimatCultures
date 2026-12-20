"""Tests sans MySQL ni réseau : python -m unittest discover -s test -p test_css.py

Identité visuelle (issue #145) : les couleurs communes sont définies une seule fois
dans style.css ; les feuilles de page s'y réfèrent au lieu de les redéfinir.
"""
import re
import unittest
from pathlib import Path

CSS = Path(__file__).resolve().parent.parent / 'static' / 'css'
PAGES = ['climat.css', 'evaluation.css', 'explorer.css', 'region.css']
JETONS = ['--bg', '--panel', '--line', '--text', '--muted', '--lime', '--good', '--warning', '--danger',
          '--radius-s', '--radius-m', '--shadow']


class TestCss(unittest.TestCase):
    def test_jetons_communs_definis(self):
        racine = re.search(r':root\{(.*?)\}', (CSS / 'style.css').read_text(encoding='utf-8'), re.S).group(1)
        for jeton in JETONS:
            self.assertIn(jeton + ':', racine, jeton)

    def test_les_pages_n_ont_pas_leur_propre_vert_citron(self):
        for nom in PAGES:
            self.assertNotIn('#d4e95e', (CSS / nom).read_text(encoding='utf-8').lower(), nom)

    def test_variables_utilisees_toujours_definies(self):
        tout = ''.join(f.read_text(encoding='utf-8') for f in CSS.glob('*.css'))
        definies = set(re.findall(r'(--[a-z0-9-]+)\s*:', tout))
        utilisees = set(re.findall(r'var\((--[a-z0-9-]+)', tout))
        # --from, --width, --at sont posées en style en ligne par le gabarit des fourchettes
        self.assertEqual(utilisees - definies - {'--from', '--width', '--at'}, set())


if __name__ == '__main__':
    unittest.main()
