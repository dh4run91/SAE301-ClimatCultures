"""Lance toutes les suites de tests du projet et affiche un bilan.

Usage : python lancer_tests.py
        python lancer_tests.py -v     (affiche aussi la sortie des suites réussies)

Aucune base MySQL ni accès réseau n'est nécessaire. Node est facultatif : sans
lui, les tests JavaScript sont ignorés. Code de sortie 0 si tout passe, 1 sinon.
"""
import os
import re
import shutil
import subprocess
import sys
import time

RACINE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def unittest_(motif):
    return [PY, '-m', 'unittest', 'discover', '-s', 'test', '-p', motif]


# (pôle, nom, commande). test_cle.py n'est pas une suite : il vérifie la clé API.
SUITES = [
    ('DATA', 'indicateurs', [PY, 'test/test_indicateurs.py']),
    ('DATA', 'sources des seuils', [PY, 'controle_seuils.py']),
    ('DEV', 'application et client', unittest_('test_dev.py')),
    ('DEV', 'explorer', unittest_('test_explorer.py')),
    ('DEV', 'explorer (lecture base)', unittest_('test_explorer_repository.py')),
    ('DEV', 'données climatiques', unittest_('test_climat.py')),
    ('DEV', 'analyse régionale', unittest_('test_region.py')),
    ('DEV', 'présentation des évaluations', unittest_('test_evaluation_presentation.py')),
    ('DEV', 'page Informations', unittest_('test_informations.py')),
    ('DEV', 'routes', unittest_('test_routes.py')),
    ('DEV', 'formulaires invalides', unittest_('test_formulaires.py')),
    ('DEV', 'parcours de bout en bout', unittest_('test_parcours.py')),
    ('API', 'client, cache, pannes, incohérences', unittest_('test_api*.py')),
    ('AUTH', 'authentification', unittest_('test_auth.py')),
    ('AUTH', 'favoris', unittest_('test_favoris.py')),
    ('DEV', 'démonstration : cas qui cassent', unittest_('test_demo.py')),
    ('DEV', 'accessibilité de base', unittest_('test_accessibilite.py')),
    ('DEV', 'export CSV des résultats', unittest_('test_export.py')),
    ('DEV', 'cache navigateur (performances)', unittest_('test_performances.py')),
    ('DEV', 'page d\'accueil', unittest_('test_accueil.py')),
    ('DEV', 'identité visuelle (CSS)', unittest_('test_css.py')),
    ('AUTH', 'requêtes SQL des comptes', unittest_('test_comptes_sql.py')),
    ('RGPD', 'pages légales, cookies, purge', unittest_('test_rgpd.py')),
]
JS = [('DEV', 'explorer (JavaScript)', 'test/test_explorer_frontend.js'),
      ('DEV', 'données climatiques (JavaScript)', 'test/test_climat_frontend.js'),
      ('AUTH', 'favoris (JavaScript)', 'test/test_favoris_frontend.js')]


def compter(sortie):
    """Nombre de tests lu dans la sortie d'unittest, ou dans le bilan « N / N tests reussis »."""
    m = re.search(r'Ran (\d+) tests?', sortie) or re.search(r'(\d+) / \d+ tests', sortie)
    m = m or re.search(r'(\d+) tests? r[ée]ussis?', sortie) or re.search(r'# pass (\d+)', sortie)
    return int(m.group(1)) if m else None


def lancer(commande):
    env = dict(os.environ, PYTHONPATH=RACINE, PYTHONIOENCODING='utf-8')
    debut = time.monotonic()
    p = subprocess.run(commande, cwd=RACINE, env=env, capture_output=True, text=True, encoding='utf-8',
                       errors='replace')
    return p.returncode, p.stdout + p.stderr, time.monotonic() - debut


def main():
    verbeux = '-v' in sys.argv[1:]
    taches = [(pole, nom, cmd) for pole, nom, cmd in SUITES]
    node = shutil.which('node')
    taches += [(pole, nom, [node, chemin] if node else None) for pole, nom, chemin in JS]
    echecs, total, lignes = [], 0, []
    for pole, nom, commande in taches:
        if commande is None:
            lignes.append((pole, nom, 'IGNORÉ', '-', 'node absent'))
            continue
        code, sortie, duree = lancer(commande)
        n = compter(sortie)
        total += n or 0
        lignes.append((pole, nom, 'OK' if code == 0 else 'ÉCHEC', '-' if n is None else str(n), f'{duree:.1f} s'))
        if code != 0:
            echecs.append((pole, nom, sortie))
        elif verbeux:
            print(sortie)
    largeur = max(len(nom) for _, nom, *_ in lignes)
    print(f"{'Pôle':<5} {'Suite':<{largeur}}  {'Résultat':<8} {'Tests':>5}  Durée")
    for pole, nom, etat, n, duree in lignes:
        print(f'{pole:<5} {nom:<{largeur}}  {etat:<8} {n:>5}  {duree}')
    print()
    for pole, nom, sortie in echecs:
        print(f'===== {pole} / {nom} : sortie =====')
        print('\n'.join(sortie.strip().splitlines()[-40:]))
        print()
    if echecs:
        print(f'{len(echecs)} suite(s) en échec sur {len(lignes)}.')
        return 1
    print(f'Toutes les suites passent ({total} tests comptés, {sum(l[2] == "IGNORÉ" for l in lignes)} ignorée(s)).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
