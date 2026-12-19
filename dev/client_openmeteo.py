"""Client Climate : validation, délais bornés, cache compressé partagé, CSV contractuel."""
import gzip
import hashlib
import json
import logging
import math
import os
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta, datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')
CACHE_DIR = str(ROOT / 'data' / 'cache')

# Les jeux de test sont des preuves versionnées, jamais des destinations d’export.
RACINE = ROOT
DOSSIER_EXPORT = RACINE / 'data' / 'export'
DOSSIER_JEUX_DE_TEST = RACINE / 'data' / 'test'
CACHE_MAX = 8 * 1024 * 1024
CACHE_TTL = 30 * 86400
# Une série neutralisée est réessayée plus tôt qu’une série complète.
CACHE_TTL_PARTIEL = 86400
ANOMALIES_CACHE = "_jours_temperatures_incoherentes"
MAX_RESPONSE = 2 * 1024 * 1024
MODELES_CONTRAT = ('MRI_AGCM3_2_S', 'CMCC_CM2_VHR4')
HORIZONS_CONTRAT = ('REF_2011_2020', 'PROJ_2041_2050')
VARIABLES = ('temperature_2m_min', 'temperature_2m_max', 'temperature_2m_mean', 'precipitation_sum')
LOG = logging.getLogger(__name__)
# urllib3 peut journaliser la query string (et donc la clé) au niveau DEBUG.
logging.getLogger("urllib3").setLevel(logging.WARNING)


class ErreurClimat(RuntimeError):
    messages = {
        'indisponible': ('Le service climatique est momentanément indisponible. Réessayez dans quelques instants.', 503),
        'delai': ('Le service climatique met trop de temps à répondre. Réessayez dans quelques instants.', 504),
        'quota': ('Le quota du service climatique est atteint. Réessayez plus tard.', 503),
        'partielle': ('Le service climatique a fourni des données incomplètes ou invalides. Réessayez plus tard.', 502),
        'auth': ('Le service climatique refuse les identifiants du site. Contactez l’équipe du projet.', 503),
        'requete': ('Le service climatique a refusé la demande. Contactez l’équipe du projet.', 502),
        'occupe': ('Une autre analyse est en cours. Réessayez dans quelques instants.', 503),
    }

    def __init__(self, code, retry_after=None):
        self.code = code
        self.message, self.status = self.messages[code]
        self.retry_after = retry_after
        super().__init__(self.message)


@dataclass
class Mesures:
    appels: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    retries: int = 0
    cache_errors: int = 0
    valeurs_manquantes: int = 0
    reseau_s: float = 0.0


def budget_analyse():
    try:
        valeur = float(os.getenv('OPENMETEO_BUDGET_SECONDS', '25'))
        return max(5.0, min(120.0, valeur)) if math.isfinite(valeur) else 25.0
    except ValueError:
        return 25.0


def restant(deadline):
    reste = deadline - time.monotonic()
    if reste <= 0:
        raise ErreurClimat('delai')
    return reste


def formater_insee(id_commune: str) -> str:
    code = str(id_commune).strip()
    if len(code) < 5 and code.isdigit():
        code = code.zfill(5)
    if len(code) != 5 or not code.isascii() or not code.isalnum():
        raise ValueError('Code INSEE invalide')
    return code


def formater_valeur(val, decimales=1):
    return '' if val is None else f'{float(val):.{decimales}f}'


def _params(latitude, longitude, start_date, end_date, id_modele):
    return {'latitude': round(float(latitude), 4), 'longitude': round(float(longitude), 4),
            'start_date': start_date, 'end_date': end_date, 'models': id_modele,
            'daily': ','.join(VARIABLES), 'timezone': 'Europe/Paris'}


def _chemin_cache(params):
    # Pas de clé API dans le nom ni dans le contenu du cache.
    empreinte = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
    return Path(CACHE_DIR) / (empreinte + '.json.gz')


def _compter_manquants(data):
    return sum(v is None for k in VARIABLES for v in data['daily'][k])


def _cache_autorise(data, manquants):
    # Les NULL isolés fournis seuls par l'API restent non cachés (#99).
    # Exception #134 : réponse structurée comportant des inversions neutralisées.
    return not manquants or bool(data.get(ANOMALIES_CACHE))


def _valider(data, params, *, depuis_cache=False):
    """Valide la structure et neutralise les inversions t_min > t_max (#134).

    Les trois températures du jour deviennent None, jamais des valeurs
    inventées. La pluie et la date restent intactes. Le marqueur interne
    distingue les séries neutralisées des autres réponses partielles.
    """
    try:
        debut, fin = date.fromisoformat(params['start_date']), date.fromisoformat(params['end_date'])
        n = (fin - debut).days + 1
        if not 0 < n <= 36600 or not isinstance(data, dict) or data.get('error'):
            raise ValueError
        daily = data['daily']
        dates = [(debut + timedelta(days=i)).isoformat() for i in range(n)]
        if daily['time'] != dates:
            raise ValueError
        for k in VARIABLES:
            vals = daily[k]
            if not isinstance(vals, list) or len(vals) != n:
                raise ValueError
            for v in vals:
                if v is not None and (type(v) not in (int, float) or not math.isfinite(v)
                                      or (k == 'precipitation_sum' and v < 0)):
                    raise ValueError
        units = data.get('daily_units')
        if units is not None and any(units.get(k) != u for k,u in zip(VARIABLES, ('°C','°C','°C','mm'))):
            raise ValueError
        elevation = data.get('elevation')
        if elevation is not None and (type(elevation) not in (int,float) or not math.isfinite(elevation)):
            raise ValueError

        # Le marqueur n'est jamais accepté depuis une réponse HTTP : il est
        # calculé ici. En cache, on vérifie qu'il désigne bien des jours dont
        # les trois températures ont été neutralisées.
        inversions = [i for i, (lo, hi) in enumerate(zip(daily[VARIABLES[0]], daily[VARIABLES[1]]))
                      if lo is not None and hi is not None and lo > hi]
        if depuis_cache:
            marqueur = data.get(ANOMALIES_CACHE, [])
            indices = {jour: i for i, jour in enumerate(dates)}
            if (inversions or not isinstance(marqueur, list)
                    or not all(isinstance(jour, str) and jour in indices for jour in marqueur)
                    or len(set(marqueur)) != len(marqueur)
                    or any(daily[k][indices[jour]] is not None
                           for jour in marqueur for k in VARIABLES[:3])):
                raise ValueError
        else:
            data.pop(ANOMALIES_CACHE, None)
            if inversions:
                for i in inversions:
                    for k in VARIABLES[:3]:
                        daily[k][i] = None
                data[ANOMALIES_CACHE] = [dates[i] for i in inversions]
                # Seulement des champs techniques connus, jamais URL, clé,
                # réponse brute ou texte arbitraire envoyé par le service.
                modele = params.get('models')
                LOG.warning('Open-Meteo: %d jour(s) avec t_min > t_max neutralisés; '
                            'modèle=%s période=%s/%s premier_jour=%s',
                            len(inversions), modele if modele in MODELES_CONTRAT else 'inconnu',
                            debut.isoformat(), fin.isoformat(), dates[inversions[0]])

        # Refuse toujours une variable indispensable entièrement absente,
        # y compris lorsqu'elle est devenue vide après neutralisation.
        if any(all(v is None for v in daily[k]) for k in VARIABLES if k != 'temperature_2m_mean'):
            raise ValueError
        return _compter_manquants(data)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        raise ErreurClimat('partielle') from None


@contextmanager
def verrou_fichier(path, deadline):
    """Verrou OS inter-processus (Linux AlwaysData et Windows local)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a+b') as f:
        if os.name == 'nt':
            import msvcrt
            if f.tell() == 0:
                f.write(b'0'); f.flush()
            def prendre():
                f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            def liberer():
                f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            def prendre(): fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            def liberer(): fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        while True:
            try:
                prendre(); break
            except (BlockingIOError, PermissionError):
                if time.monotonic() >= deadline:
                    raise ErreurClimat('occupe') from None
                time.sleep(0.05)
            except OSError as exc:
                if os.name != 'nt' or exc.errno not in (13, 36):
                    raise
                if time.monotonic() >= deadline:
                    raise ErreurClimat('occupe') from None
                time.sleep(0.05)
        try:
            yield
        finally:
            liberer()


def _lire_cache(path, params):
    try:
        if time.time() - path.stat().st_mtime > CACHE_TTL:
            path.unlink(missing_ok=True)
            return None
        with gzip.open(path, 'rb') as f:
            raw = f.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ValueError
        data = json.loads(raw)
        manquants = _valider(data, params, depuis_cache=True)
        if not _cache_autorise(data, manquants):
            raise ValueError
        if manquants and time.time() - path.stat().st_mtime > CACHE_TTL_PARTIEL:
            path.unlink(missing_ok=True)
            return None
        return data
    except FileNotFoundError:
        return None
    except (OSError, EOFError, ValueError, ErreurClimat):
        LOG.warning('cache climatique illisible ou invalide; nouvelle requête')
        try: path.unlink(missing_ok=True)
        except OSError: pass
        return None


def _est_cache(p):
    # Inclut les anciennes entrées JSON du MVP dans la limite totale.
    nom = p.name
    for suffixe, longueur in (('.json.gz', 64), ('.json', 32)):
        if nom.endswith(suffixe):
            cle = nom[:-len(suffixe)]
            return len(cle) == longueur and all(c in '0123456789abcdef' for c in cle) and p.is_file()
    return False


def _migrer_ancien_cache(path, params):
    ancienne_cle = hashlib.md5(json.dumps(params, sort_keys=True).encode()).hexdigest()
    ancien = path.parent / (ancienne_cle + '.json')
    try:
        if time.time() - ancien.stat().st_mtime > CACHE_TTL:
            ancien.unlink(missing_ok=True)
            return None
        with ancien.open('rb') as f:
            raw = f.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE: raise ValueError
        data = json.loads(raw)
        manquants = _valider(data, params)
        if not _cache_autorise(data, manquants): raise ValueError
        # Garde l'âge initial et ne détruit l'ancien fichier qu'après écriture.
        age = ancien.stat().st_mtime
        if manquants and time.time() - age > CACHE_TTL_PARTIEL:
            ancien.unlink(missing_ok=True)
            return None
        _ecrire_cache(path, data)
        os.utime(path, (age, age))
        ancien.unlink(missing_ok=True)
        return data
    except FileNotFoundError:
        return None
    except (ValueError, ErreurClimat):
        try: ancien.unlink(missing_ok=True)
        except OSError: pass
        return None
    except OSError:
        LOG.warning('migration du cache MVP impossible')
        return None


def _ecrire_cache(path, data):
    raw = gzip.compress(json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode(), compresslevel=3)
    if len(raw) > CACHE_MAX:
        raise OSError('cache trop volumineux')
    # Appelé sous le verrou global : éviction avant écriture pour limiter le quota.
    fichiers = sorted((p for p in path.parent.iterdir() if p != path and _est_cache(p)), key=lambda p:p.stat().st_mtime)
    total = sum(p.stat().st_size for p in fichiers)
    for p in fichiers:
        if total + len(raw) <= CACHE_MAX:
            break
        total -= p.stat().st_size
        p.unlink()
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            f.write(raw)
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def _retry_after(value):
    try:
        return max(1, min(7 * 86400, int(value)))
    except (TypeError, ValueError):
        try:
            return max(1, min(7 * 86400, int((parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())))
        except (TypeError, ValueError, OverflowError):
            return 60


def _telecharger(params, deadline, mesures, session):
    key = os.getenv('OPENMETEO_API_KEY', '').strip()
    base = 'https://customer-climate-api.open-meteo.com/v1/climate' if key else 'https://climate-api.open-meteo.com/v1/climate'
    requete = dict(params)
    if key:
        requete['apikey'] = key
    for tentative in range(2):
        reste = restant(deadline)
        debut = time.monotonic()
        mesures.appels += 1
        try:
            with session.get(base, params=requete, timeout=(min(2, reste), min(5, reste)),
                             stream=True, allow_redirects=False) as r:
                status = r.status_code
                if status == 429:
                    raise ErreurClimat('quota', _retry_after(r.headers.get('Retry-After')))
                if status in (401,403):
                    raise ErreurClimat('auth')
                if status == 408:
                    raise ErreurClimat('delai')
                if status >= 500:
                    raise ErreurClimat('indisponible')
                if status != 200:
                    raise ErreurClimat('requete')
                raw = bytearray()
                for chunk in r.iter_content(chunk_size=16384):
                    restant(deadline)
                    raw.extend(chunk)
                    if len(raw) > MAX_RESPONSE:
                        raise ErreurClimat('partielle')
                restant(deadline)
                try:
                    data = json.loads(raw)
                except (ValueError, UnicodeError):
                    raise ErreurClimat('partielle') from None
                manque = _valider(data, params)
                mesures.valeurs_manquantes += manque
                # Ne stocke que les champs utilisés par le contrat ; ignore les métadonnées étrangères.
                data = {k: data[k] for k in ('daily','daily_units','elevation', ANOMALIES_CACHE) if k in data}
                data['daily'] = {k: data['daily'][k] for k in ('time', *VARIABLES)}
                if 'daily_units' in data:
                    data['daily_units'] = {k: data['daily_units'][k] for k in VARIABLES}
                return data, manque
        except requests.exceptions.Timeout:
            erreur = ErreurClimat('delai')
        except requests.exceptions.ChunkedEncodingError:
            erreur = ErreurClimat('partielle')
        except requests.exceptions.ConnectionError as exc:
            # Requests encapsule parfois un read timeout en ConnectionError lors du streaming.
            from urllib3.exceptions import ReadTimeoutError
            erreur = ErreurClimat('delai' if any(isinstance(a, ReadTimeoutError) for a in exc.args) else 'indisponible')
        except requests.exceptions.RequestException:
            erreur = ErreurClimat('indisponible')
        except ErreurClimat as exc:
            erreur = exc
        finally:
            mesures.reseau_s += time.monotonic() - debut
        if tentative == 0 and erreur.code in ('indisponible','delai') and deadline-time.monotonic() > 2:
            mesures.retries += 1
            time.sleep(0.25)
            continue
        raise erreur from None


def _appeler_openmeteo(latitude, longitude, start_date, end_date, id_modele, *, deadline=None, mesures=None, session=None):
    deadline = time.monotonic() + budget_analyse() if deadline is None else deadline
    mesures = Mesures() if mesures is None else mesures
    restant(deadline)
    params = _params(latitude, longitude, start_date, end_date, id_modele)
    path = _chemin_cache(params)
    if session is None:
        with requests.Session() as s:
            return _appeler_openmeteo(latitude, longitude, start_date, end_date, id_modele,
                                      deadline=deadline, mesures=mesures, session=s)
    # Verrou global pour éviter les doublons entre workers et l'éviction concurrente.
    # Si le disque est indisponible, l'API reste utilisable sans cache.
    lock = verrou_fichier(path.parent / '.cache.lock', min(deadline, time.monotonic()+2))
    try:
        lock.__enter__()
    except OSError:
        mesures.cache_errors += 1
        mesures.cache_misses += 1
        LOG.warning('cache climatique inaccessible; mode sans cache')
        return _telecharger(params, deadline, mesures, session)[0]
    try:
        restant(deadline)
        data = _lire_cache(path, params)
        if data is None:
            data = _migrer_ancien_cache(path, params)
        if data is not None:
            mesures.cache_hits += 1
            mesures.valeurs_manquantes += _compter_manquants(data)
            return data
        mesures.cache_misses += 1
        cooldown = path.parent / '.quota-until'
        try:
            pause = float(cooldown.read_text()) - time.time()
            if pause > 0:
                raise ErreurClimat('quota', max(1, int(pause)))
        except (OSError, ValueError):
            pass
        try:
            data, manque = _telecharger(params, deadline, mesures, session)
        except ErreurClimat as exc:
            if exc.code == 'quota':
                try: cooldown.write_text(str(time.time() + exc.retry_after))
                except OSError: mesures.cache_errors += 1
            raise
        if _cache_autorise(data, manque):
            try: _ecrire_cache(path, data)
            except (OSError, ValueError):
                mesures.cache_errors += 1
                LOG.warning('écriture du cache climatique impossible')
        return data
    finally:
        lock.__exit__(None, None, None)


def lire_serie(latitude, longitude, horizon, modele, **options):
    """Série journalière validée en mémoire, avec le cache du client existant."""
    from referentiel import HORIZONS
    if horizon not in HORIZONS or modele not in MODELES_CONTRAT:
        raise ValueError('Horizon ou modèle hors contrat')
    debut, fin = HORIZONS[horizon]
    return _appeler_openmeteo(latitude, longitude, debut, fin, modele, **options)


def _verifier_destination(chemin: Path, ecraser: bool) -> None:
    """Protège les jeux de test et les fichiers existants avant tout appel réseau."""
    resolu = chemin.resolve()
    dossier_test = DOSSIER_JEUX_DE_TEST.resolve()
    if resolu == dossier_test or dossier_test in resolu.parents:
        raise ValueError(
            f"Ecriture refusee dans {DOSSIER_JEUX_DE_TEST} : les jeux de test sont "
            f"des preuves versionnees. Exporte dans {DOSSIER_EXPORT}, puis copie le fichier a la main.")
    if resolu.exists() and not ecraser:
        raise FileExistsError(
            f"{resolu} existe deja. Ajoute --ecraser (ou ecraser=True) pour le remplacer.")


def exporter_series_csv(id_commune, latitude, longitude, start_date, end_date,
                         id_horizon='PROJ_2041_2050', chemin_csv=None, ecraser=False, *, deadline=None, mesures=None, session=None):
    """Exporte les deux modèles hors de data/test/, sans écrasement implicite."""
    deadline = time.monotonic() + budget_analyse() if deadline is None else deadline
    mesures = Mesures() if mesures is None else mesures
    code = formater_insee(id_commune)
    if chemin_csv is None:
        chemin_csv = DOSSIER_EXPORT / f'series-{code}-{start_date}-{end_date}.csv'
    path = Path(chemin_csv)
    chemin_elevation = path.with_suffix('.elevation.json')
    _verifier_destination(path, ecraser)
    _verifier_destination(chemin_elevation, ecraser)
    if session is None:
        with requests.Session() as s:
            return exporter_series_csv(id_commune, latitude, longitude, start_date, end_date, id_horizon, chemin_csv,
                                       ecraser=ecraser, deadline=deadline, mesures=mesures, session=s)
    lignes = ['id_commune;date;id_horizon;id_modele;t_min;t_max;t_moy;precip']
    elevation = None
    for modele in MODELES_CONTRAT:
        data = _appeler_openmeteo(latitude, longitude, start_date, end_date, modele,
                                  deadline=deadline, mesures=mesures, session=session)
        if elevation is None: elevation = data.get('elevation')
        daily = data['daily']
        for d, lo, hi, moy, pluie in zip(daily['time'], *(daily[k] for k in VARIABLES)):
            lignes.append(';'.join((code,d,id_horizon,modele,formater_valeur(lo),formater_valeur(hi),formater_valeur(moy),formater_valeur(pluie,2))))
    restant(deadline)
    # Revérifie les destinations après les appels réseau. Le mode x protège
    # aussi contre une création concurrente sans autorisation d'écrasement.
    _verifier_destination(path, ecraser)
    _verifier_destination(chemin_elevation, ecraser)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = 'w' if ecraser else 'x'
    with path.open(mode, encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lignes) + '\n')
    with chemin_elevation.open(mode, encoding='utf-8') as f:
        json.dump({'id_commune': code, 'elevation': elevation}, f, ensure_ascii=False, indent=2)
    return str(path)


def verifier_cache_ecriture():
    """Teste effectivement l'écriture, la lecture et le verrou sous l'utilisateur courant."""
    dossier = Path(CACHE_DIR)
    with verrou_fichier(dossier / '.cache.lock', time.monotonic()+2):
        p = None
        try:
            with tempfile.NamedTemporaryFile(dir=dossier, delete=False) as f:
                p = Path(f.name)
                f.write(b'cache-ok'); f.flush()
            if p.read_bytes() != b'cache-ok': raise OSError('lecture cache impossible')
        finally:
            if p is not None: p.unlink(missing_ok=True)
    return dossier.resolve()


if __name__ == '__main__':
    print(exporter_series_csv('51454',49.2583,4.0317,'2049-01-01','2049-12-31',ecraser='--ecraser' in sys.argv[1:]))
