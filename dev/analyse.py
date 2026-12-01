"""Orchestration DEV -> CSV contractuel -> DATA -> MySQL."""
import csv
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
import faits
import indicateurs
from dev import database, client_openmeteo as client

# Limite les calculs concurrents dans un processus WSGI. Les CSV restent isolés.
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
            if debut <= mois <= fin and (any(not jour[c] for c in champs) or
                    (not jour['t_min'] and not jour['t_max'])):
                fait['valeur'] = fait['nb_annees'] = None
                break


def analyser(commune, culture):
    code, cid = commune['id_commune'], culture['id_culture']
    if cid not in faits.CULTURES_TRAITEES:
        raise ValueError('Culture non validée par DATA')
    with VERROU, TemporaryDirectory(prefix='climat-') as tmp:
        lignes = []
        periodes = database.horizons()
        if {h['id_horizon'] for h in periodes} != set(client.HORIZONS_CONTRAT):
            raise ValueError('Horizons non conformes au contrat')
        for h in periodes:
            chemin = str(Path(tmp) / (h['id_horizon'] + '.csv'))
            client.exporter_series_csv(code, float(commune['latitude']), float(commune['longitude']),
                f"{h['annee_debut']}-01-01", f"{h['annee_fin']}-12-31", h['id_horizon'], chemin)
            manquants = verifier_csv(chemin, code, h)
            series = indicateurs.lire_csv_contrat(chemin)
            if set(series) != set(client.MODELES_CONTRAT):
                raise ValueError('Modèle climatique sans données exploitables')
            calcul = faits.calculer_faits(code, cid, h['id_horizon'], series, float(commune['latitude']))
            proteger_manquants(calcul, manquants, cid)
            lignes.extend(calcul)
        if not lignes:
            raise ValueError('Aucun indicateur calculé')
        faits.ecrire_faits(lignes)
        return database.resultats(code, cid)
