"""Installe les ressources cartographiques facultatives en fichiers statiques.

Usage : python scripts/installer_explorer.py
Aucun accès à MySQL, à Open-Meteo, au .env ou aux comptes. Bibliothèque Python standard.
Les visiteurs n'auront ensuite aucun appel à un CDN cartographique.
"""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen

RACINE = Path(__file__).resolve().parents[1]
VERSION = '5.24.0'  # version UMD 5.x épinglée ; évite une mise à jour majeure implicite
MAPLIBRE = f'https://unpkg.com/maplibre-gl@{VERSION}/dist/'
FRANCE = 'https://raw.githubusercontent.com/gregoiredavid/france-geojson/master/'
MAX_OCTETS = 12 * 1024 * 1024


def telecharger(url):
    requete = Request(url, headers={'User-Agent': 'ClimAgricole-SAE301/1.0'})
    with urlopen(requete, timeout=30) as reponse:
        data = reponse.read(MAX_OCTETS + 1)
    if not data or len(data) > MAX_OCTETS:
        raise ValueError('Ressource vide ou trop volumineuse')
    return data


def ecrire(fichier, data):
    fichier.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=fichier.parent, delete=False) as f:
            temp = Path(f.name)
            f.write(data)
        temp.chmod(0o644)
        temp.replace(fichier)
    finally:
        if temp is not None and temp.exists():
            temp.unlink()
    print(f'  {fichier.relative_to(RACINE)} : {len(data):,} octets · SHA256 {hashlib.sha256(data).hexdigest()}')


def contours(data):
    obj = json.loads(data)
    if obj.get('type') != 'FeatureCollection' or not isinstance(obj.get('features'), list):
        raise ValueError('GeoJSON invalide')
    fs = []
    for f in obj['features']:
        g, p = f.get('geometry') or {}, f.get('properties') or {}
        if g.get('type') not in ('Polygon', 'MultiPolygon') or not g.get('coordinates'):
            raise ValueError('Géométrie inattendue')
        fs.append({'type': 'Feature', 'geometry': g, 'properties': {'code': str(p.get('code', '')), 'nom': str(p.get('nom', ''))}})
    if not fs:
        raise ValueError('Aucun contour')
    return (json.dumps({'type': 'FeatureCollection', 'features': fs}, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sans-contours', action='store_true', help='Installer seulement MapLibre (fond local simplifié).')
    args = parser.parse_args()
    vendor = RACINE / 'static/vendor/maplibre'
    print(f'Installation locale de MapLibre GL JS {VERSION}…')
    try:
        # Télécharger et contrôler les trois fichiers avant toute écriture.
        js = telecharger(MAPLIBRE + 'maplibre-gl.js')
        css = telecharger(MAPLIBRE + 'maplibre-gl.css')
        licence = telecharger(MAPLIBRE + 'LICENSE.txt')
        if len(js) < 100_000 or b'maplibregl' not in js or b'.maplibregl-map' not in css or b'Copyright' not in licence:
            raise ValueError('Contenu MapLibre inattendu : aucun fichier remplacé')
        for name, data in [('maplibre-gl.js', js), ('maplibre-gl.css', css), ('LICENSE.txt', licence)]:
            ecrire(vendor / name, data)
    except (OSError, ValueError) as exc:
        print(f'Échec MapLibre : {exc}. Le mode SVG local reste disponible.')
        return 1
    if not args.sans_contours:
        print('Installation des contours administratifs simplifiés (IGN / INSEE, millésime 2018)…')
        for nom in ('regions', 'departements'):
            try:
                data = contours(telecharger(FRANCE + nom + '-version-simplifiee.geojson'))
                ecrire(RACINE / f'static/geo/explorer-{nom}.geojson', data)
            except (OSError, ValueError) as exc:
                print(f'Contours {nom} non installés : {exc}. Le fond local reste disponible.')
    print('Terminé. Ouvrir /explorer (actualisation forcée si nécessaire).')
    print('Pour déployer sans accès Internet, versionner les ressources installées et leurs attributions.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
