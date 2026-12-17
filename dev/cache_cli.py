"""Outils J4 : python -m dev.cache_cli --help (depuis la racine)."""
import argparse
import tempfile
import time
import json
from dataclasses import asdict
from pathlib import Path
import logging
from dev import client_openmeteo as client, database, analyse


def charger(code):
    lignes = database.lire('SELECT * FROM Dim_Commune WHERE id_commune = %s', (code,))
    if not lignes:
        raise ValueError('Commune inconnue')
    return lignes[0]


def prechauffer(ville):
    mesures = client.Mesures()
    debut = time.monotonic()
    deadline = debut + client.budget_analyse()
    with client.requests.Session() as session:
        for h in database.horizons():
            for m in client.MODELES_CONTRAT:
                client._appeler_openmeteo(ville['latitude'], ville['longitude'],
                    f"{h['annee_debut']}-01-01", f"{h['annee_fin']}-12-31", m,
                    deadline=deadline, mesures=mesures, session=session)
    afficher(ville['id_commune'], 'préchauffage', debut, mesures)
    if mesures.cache_errors:
        raise RuntimeError('Cache incomplet : vérifier les logs et les permissions')
    # Deuxième passage : vérifie que les quatre entrées sont réellement relues.
    verification = client.Mesures()
    horizons = database.horizons()
    with client.verrou_fichier(Path(client.CACHE_DIR) / '.cache.lock', time.monotonic()+2):
        for h in horizons:
            for m in client.MODELES_CONTRAT:
                params = client._params(ville['latitude'], ville['longitude'], f"{h['annee_debut']}-01-01", f"{h['annee_fin']}-12-31", m)
                if client._lire_cache(client._chemin_cache(params), params) is not None:
                    verification.cache_hits += 1
    if verification.cache_hits != 4:
        raise RuntimeError('Les quatre séries ne sont pas présentes dans le cache')
    print('Cache vérifié : 4/4 séries')
    if mesures.valeurs_manquantes:
        print('Attention : séries partiellement renseignées ; certains indicateurs peuvent être non calculables.')


def afficher(code, mode, debut, mesures):
    print(json.dumps({'commune':code,'mode':mode,'duree_s':round(time.monotonic()-debut,3), **asdict(mesures)}, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='action', required=True)
    sub.add_parser('check', help='Vérifier écriture et lecture du cache')
    w = sub.add_parser('warm', help='Préchauffer les communes indiquées (sans écrire les faits)')
    w.add_argument('communes', nargs='+')
    b = sub.add_parser('benchmark', help='Mesurer une analyse à froid puis à chaud ; écrit les faits comme le site')
    b.add_argument('commune'); b.add_argument('culture')
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    try:
        if args.action == 'check':
            print('Cache accessible :', client.verifier_cache_ecriture())
        elif args.action == 'warm':
            client.verifier_cache_ecriture()
            for code in args.communes:
                prechauffer(charger(client.formater_insee(code)))
        else:
            ville, culture = database.selection(client.formater_insee(args.commune), args.culture)
            if not ville or not culture: raise ValueError('Sélection inconnue')
            # Ne jamais vider le cache de production pour mesurer un cache froid.
            ancien = client.CACHE_DIR
            try:
                with tempfile.TemporaryDirectory(prefix='climat-bench-') as tmp:
                    client.CACHE_DIR = tmp
                    for mode in ('froid','chaud'):
                        mesures = client.Mesures(); debut = time.monotonic()
                        analyse.analyser(ville,culture,mesures=mesures)
                        afficher(ville['id_commune'], mode, debut, mesures)
                        if mode == 'chaud' and (mesures.appels or mesures.cache_hits != 4):
                            raise RuntimeError('Le cache chaud ne couvre pas les quatre séries')
            finally:
                client.CACHE_DIR = ancien
    except client.ErreurClimat as exc:
        print(exc.message); return 1
    except Exception as exc:
        print('Échec de la commande :', type(exc).__name__); return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
