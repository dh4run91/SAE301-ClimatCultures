"""Export CSV des résultats d'une évaluation (issue #144)."""
import csv
import io
import re
import unicodedata

from dev.evaluation_presentation import HORIZONS, INDICATEURS, MODELES, fenetre, nombre

COLONNES = ('commune', 'code_insee', 'region', 'culture', 'code_culture', 'periode', 'modele_climatique',
            'indicateur', 'code_indicateur', 'valeur', 'unite', 'nombre_annees', 'statut', 'fenetre', 'seuil_maturite', 'source')
SOURCE = 'Open-Meteo Climate API (CC BY 4.0), calculs du pôle DATA, simulations climatiques et non prévisions'


def texte(valeur):
    """Neutralise les cellules qu'un tableur lirait comme une formule."""
    valeur = '' if valeur is None else str(valeur)
    return "'" + valeur if valeur[:1] in ('=', '+', '-', '@', '\t', '\r') else valeur


def decimal(valeur):
    """Virgule décimale, sans séparateur de milliers : lisible par Excel et LibreOffice en français."""
    return f'{round(valeur, 2):.2f}'.rstrip('0').rstrip('.').replace('.', ',')


def lignes_export(ville, culture, lignes):
    par_cle = {(f['indicateur'], f['id_horizon'], f['id_modele']): f for f in lignes}
    codes = [c for c in INDICATEURS if any(k[0] == c for k in par_cle) or fenetre(culture['id_culture'], c)]
    for code in codes:
        nom, _, unite, _ = INDICATEURS[code]
        for horizon, periode in HORIZONS.items():
            for modele in MODELES:
                fait = par_cle.get((code, horizon, modele))
                valeur = nombre(fait['valeur']) if fait else None
                seuil = nombre(culture.get('gdd_maturite_cj')) if code == 'gdd' else None
                yield (texte(ville['nom']), texte(ville['id_commune']), texte(ville.get('nom_region')),
                       texte(culture['nom']), texte(culture['id_culture']), periode, modele, nom, code,
                       '' if valeur is None else decimal(valeur), unite,
                       fait['nb_annees'] if fait and valeur is not None and fait.get('nb_annees') is not None else '',
                       'non calculable' if valeur is None else 'calculé', fenetre(culture['id_culture'], code) or '',
                       '' if seuil is None else decimal(seuil), SOURCE)


def csv_evaluation(ville, culture, lignes):
    """Texte CSV : séparateur « ; », UTF-8 avec BOM, lignes terminées par CRLF."""
    sortie = io.StringIO()
    ecrivain = csv.writer(sortie, delimiter=';', lineterminator='\r\n')
    ecrivain.writerow(COLONNES)
    ecrivain.writerows(lignes_export(ville, culture, lignes))
    return '\ufeff' + sortie.getvalue()


def nom_fichier(ville, culture):
    brut = f"climagricole-{ville['nom']}-{culture['nom']}"
    ascii_ = unicodedata.normalize('NFKD', brut).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '-', ascii_.lower()).strip('-') + '.csv'
