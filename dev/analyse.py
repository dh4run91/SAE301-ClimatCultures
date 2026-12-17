"""Orchestration DEV -> CSV contractuel -> DATA -> MySQL."""
import csv
import time
import logging
import requests
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from contextlib import contextmanager
import faits
import indicateurs
from dev import database, client_openmeteo as client

# Limite les calculs concurrents dans le processus et entre workers WSGI. Les CSV restent isolés.
VERROU = Lock()


def verifier_csv(chemin, commune, horizon):
    debut = date(horizon['annee_debut'], 1, 1)
    fin = date(horizon['annee_fin'], 12, 31)
    dates = {(debut + timedelta(days=i)).isoformat() for i in range((fin-debut).days+1)}
    vus = {m: set() for m in client.MODELES_CONTRAT}
    manquants = {m: [] for m in vus}
    with open(chemin, encoding='utf-8-sig', newline='') as f:
        for ligne in csv.DictReader(f, delimiter=';'):
            m, d = ligne['id_modele'], ligne['date']
            if (ligne['id_commune'] != commune or ligne['id_horizon'] != horizon['id_horizon']
                    or m not in vus or d not in dates or d in vus[m]):
                raise ValueError('Série climatique incohérente')
            vus[m].add(d)
            if any(not ligne[k] for k in ('t_min','t_max','precip')):
                manquants[m].append(ligne)
    if any(v != dates for v in vus.values()):
        raise ValueError('Période climatique incomplète')
    return manquants


def proteger_manquants(lignes, manquants, culture):
    # DATA peut ignorer les jours manquants et produire un zéro trompeur.
    # DEV marque le fait non calculable si un champ requis manque dans sa fenêtre.
    for fait in lignes:
        nom = fait['indicateur']
        cle = 'bilan_hydrique' if nom in ('precipitations','et0_hargreaves') else nom
        debut, fin, _ = indicateurs.FENETRES[culture, cle]
        champs = {'gel': ('t_min',), 'gel_dormance': ('t_min',),
                  'stress_thermique': ('t_max',), 'echaudage': ('t_max',),
                  'precipitations': ('precip',), 'et0_hargreaves': ('t_min','t_max'),
                  'bilan_hydrique': ('t_min','t_max','precip'), 'gdd': ('t_min','t_max')}[nom]
        for jour in manquants[fait['id_modele']]:
            mois = date.fromisoformat(jour['date']).month
            # Une pluie valide reste utilisable même si les températures
            # du jour ont été écartées (#134). Chaque fait a ses propres champs.
            if indicateurs.dans_fenetre(mois, debut, fin) and any(not jour[c] for c in champs):
                fait['valeur'] = fait['nb_annees'] = None
                break


@contextmanager
def verrou_analyse():
    if not VERROU.acquire(blocking=False):
        raise client.ErreurClimat('occupe')
    try:
        partage = client.verrou_fichier(Path(client.CACHE_DIR) / '.analyse.lock', time.monotonic())
        try:
            partage.__enter__()
        except OSError:
            # Le mode sans cache doit rester utilisable ; le verrou local reste actif.
            logging.getLogger(__name__).warning('verrou inter-processus indisponible; verrou local seul')
            yield
        else:
            try:
                yield
            finally:
                partage.__exit__(None, None, None)
    finally:
        VERROU.release()


def analyser(commune, culture, *, mesures=None):
    debut = time.monotonic()
    deadline = debut + client.budget_analyse()
    mesures = client.Mesures() if mesures is None else mesures
    try:
        return _analyser(commune, culture, deadline, mesures)
    finally:
        logging.getLogger(__name__).info(
            'analyse durée=%.3fs appels=%d hits=%d misses=%d retries=%d erreurs_cache=%d valeurs_manquantes=%d',
            time.monotonic()-debut, mesures.appels, mesures.cache_hits, mesures.cache_misses,
            mesures.retries, mesures.cache_errors, mesures.valeurs_manquantes)


def _analyser(commune, culture, deadline, mesures):
    code, cid = commune['id_commune'], culture['id_culture']
    if cid not in faits.CULTURES_TRAITEES:
        raise ValueError('Culture non validée par DATA')
    with verrou_analyse(), TemporaryDirectory(prefix='climat-') as tmp, requests.Session() as session:
        lignes = []
        periodes = database.horizons()
        if {h['id_horizon'] for h in periodes} != set(client.HORIZONS_CONTRAT):
            raise ValueError('Horizons non conformes au contrat')
        for h in periodes:
            chemin = str(Path(tmp) / (h['id_horizon'] + '.csv'))
            client.exporter_series_csv(code, float(commune['latitude']), float(commune['longitude']),
                f"{h['annee_debut']}-01-01", f"{h['annee_fin']}-12-31", h['id_horizon'], chemin, deadline=deadline, mesures=mesures, session=session)
            try:
                manquants = verifier_csv(chemin, code, h)
            except (ValueError, KeyError):
                raise client.ErreurClimat('partielle') from None
            series = indicateurs.lire_csv_contrat(chemin)
            if set(series) != set(client.MODELES_CONTRAT):
                raise client.ErreurClimat('partielle')
            calcul = faits.calculer_faits(code, cid, h['id_horizon'], series, float(commune['latitude']))
            proteger_manquants(calcul, manquants, cid)
            lignes.extend(calcul)
            client.restant(deadline)
        if not lignes:
            raise ValueError('Aucun indicateur calculé')
        client.restant(deadline)
        faits.ecrire_faits(lignes)
        return database.resultats(code, cid)
