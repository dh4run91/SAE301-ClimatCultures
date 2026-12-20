"""Contrôle de démonstration sur le site en ligne (issue #108).

Rejoue les gestes qui font casser une démo : pages, analyse chaude, entrées
invalides, double clic simultané, redirection HTTPS. Aucune donnée n'est
modifiée en dehors d'une analyse normale de Reims.

Usage (en SSH sur AlwaysData, ou depuis n'importe quelle machine) :
    ~/venv/bin/python demo_sans_filet.py https://adresse-du-site
    ~/venv/bin/python demo_sans_filet.py https://adresse-du-site --froid 35238 VIGNE

--froid ajoute un double clic sur une commune absente du cache : cela fait
de vrais appels à Open-Meteo (une analyse à froid).
Code de sortie : 0 si tout est conforme, 1 sinon.
"""
import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

PAGES = ('/', '/analyser', '/explorer', '/donnees-climatiques', '/analyse-regionale', '/informations',
         '/mentions-legales', '/donnees-personnelles', '/connexion')
ANALYSE = {'commune': '51454', 'culture': 'VIGNE'}
LENT = 5.0


class Controle:
    def __init__(self):
        self.lignes = []

    def noter(self, nom, ok, detail, duree=None):
        temps = f'{duree:5.2f} s' if duree is not None else '      -'
        self.lignes.append((nom, ok, detail, temps))
        print(f"{'OK   ' if ok else 'ECART'}  {temps}  {nom}  {detail}", flush=True)

    @property
    def ecarts(self):
        return sum(1 for _, ok, _, _ in self.lignes if not ok)


def chronometrer(fonction, *args, **kwargs):
    debut = time.monotonic()
    reponse = fonction(*args, **kwargs)
    return reponse, time.monotonic() - debut


def pages(base, controle):
    for chemin in PAGES:
        reponse, duree = chronometrer(requests.get, base + chemin, timeout=60)
        ok = reponse.status_code == 200 and 'Traceback' not in reponse.text and duree < LENT
        controle.noter(f'GET {chemin}', ok, f'HTTP {reponse.status_code}' + ('' if duree < LENT else ' (lent)'), duree)


def analyse_chaude(base, controle):
    reponse, duree = chronometrer(requests.post, base + '/evaluation', data=ANALYSE, timeout=120)
    ok = reponse.status_code == 200 and 'Vigne' in reponse.text and 'Traceback' not in reponse.text
    controle.noter('POST /evaluation Reims Vigne (chaud)', ok, f'HTTP {reponse.status_code}', duree)


def entrees_invalides(base, controle):
    cas = (
        ('GET /evaluation renvoie vers /analyser', lambda: requests.get(base + '/evaluation', allow_redirects=False, timeout=30), 302),
        ('commune invalide', lambda: requests.post(base + '/evaluation', data={'commune': 'abc', 'culture': 'VIGNE'}, timeout=30), 400),
        ('commune inconnue', lambda: requests.post(base + '/evaluation', data={'commune': '99999', 'culture': 'VIGNE'}, timeout=30), 404),
        ('culture hors périmètre', lambda: requests.post(base + '/evaluation', data={'commune': '51454', 'culture': 'COLZA_H'}, timeout=30), 404),
        ('formulaire trop gros', lambda: requests.post(base + '/evaluation', data={'commune': 'x' * 5000, 'culture': 'VIGNE'}, timeout=30), 413),
    )
    for nom, envoi, attendu in cas:
        reponse = envoi()
        controle.noter(nom, reponse.status_code == attendu and 'Traceback' not in reponse.text,
                       f'HTTP {reponse.status_code}, attendu {attendu}')


def double_clic(base, controle, commune, culture):
    donnees = {'commune': commune, 'culture': culture}
    with ThreadPoolExecutor(max_workers=2) as pool:
        debut = time.monotonic()
        reponses = list(pool.map(lambda _: requests.post(base + '/evaluation', data=donnees, timeout=180), range(2)))
    duree = time.monotonic() - debut
    codes = sorted(r.status_code for r in reponses)
    occupees = [r for r in reponses if r.status_code == 503]
    ok = (200 in codes and all(c in (200, 503) for c in codes)
          and all('Une autre analyse est en cours' in r.text for r in occupees)
          and all('Traceback' not in r.text for r in reponses))
    controle.noter(f'double clic {commune} {culture}', ok, f'HTTP {codes} (200 et 503 « analyse en cours » acceptés)', duree)


def https(base, controle):
    if not base.startswith('https://'):
        return
    reponse = requests.get('http://' + base[len('https://'):] + '/', allow_redirects=False, timeout=30)
    ok = reponse.status_code in (301, 302, 308) and reponse.headers.get('Location', '').startswith('https://')
    controle.noter('HTTP redirige vers HTTPS', ok, f'HTTP {reponse.status_code}')
    en_tetes = requests.get(base + '/', timeout=30).headers
    manquants = [n for n in ('X-Content-Type-Options', 'X-Frame-Options', 'Referrer-Policy') if n not in en_tetes]
    controle.noter('en-têtes de sécurité', not manquants, 'présents' if not manquants else 'absents : ' + ', '.join(manquants))


def main(argv=None):
    analyseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    analyseur.add_argument('url', help="adresse du site, par exemple https://exemple.alwaysdata.net")
    analyseur.add_argument('--froid', nargs=2, metavar=('COMMUNE', 'CULTURE'),
                           help="double clic sur une commune absente du cache (appels réels à Open-Meteo)")
    args = analyseur.parse_args(argv)
    base = args.url.rstrip('/')
    controle = Controle()
    try:
        pages(base, controle)
        analyse_chaude(base, controle)
        entrees_invalides(base, controle)
        double_clic(base, controle, ANALYSE['commune'], ANALYSE['culture'])
        if args.froid:
            double_clic(base, controle, *args.froid)
        https(base, controle)
    except requests.RequestException as exc:
        print(f'ECART  le site ne répond pas : {type(exc).__name__}')
        return 1
    print()
    if controle.ecarts:
        print(f'{controle.ecarts} écart(s) sur {len(controle.lignes)} contrôles.')
        return 1
    print(f'Tous les contrôles sont conformes ({len(controle.lignes)}).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
