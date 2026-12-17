"""Lecture cartographique des faits existants (#136).

Aucun calcul climatique, aucun appel HTTP et aucune écriture SQL. La carte
ne représente que les communes effectivement présentes dans Dim_Commune.
"""
from math import isfinite

import faits
from dev import database
from dev.client_openmeteo import HORIZONS_CONTRAT, MODELES_CONTRAT

MAX_COMMUNES = 1000  # garde-fou : périmètre actuel de 16 communes, pas un SIG national exhaustif
INDICATEURS = {
    'gdd': ('Cumul thermique (GDD)', 'degres-jours', '°C·j', 'Chaleur cumulée sur la fenêtre de la culture.'),
    'gel': ('Gel critique', 'jours', 'j', 'Nombre moyen de jours de gel sur la fenêtre sensible.'),
    'gel_dormance': ('Gel en dormance', 'jours', 'j', 'Nombre moyen de jours de gel pendant la dormance.'),
    'echaudage': ('Échaudage', 'jours', 'j', 'Nombre moyen de jours au-dessus du seuil d’échaudage.'),
    'stress_thermique': ('Stress thermique', 'jours', 'j', 'Nombre moyen de jours de chaleur critique sur la fenêtre sensible.'),
    'bilan_hydrique': ('Bilan hydrique', 'mm', 'mm', 'Précipitations moins évapotranspiration estimée sur la fenêtre agricole.'),
    'precipitations': ('Précipitations', 'mm', 'mm', 'Cumul moyen sur la fenêtre hydrique de la culture, pas sur l’année civile.'),
    'et0_hargreaves': ('Évapotranspiration estimée', 'mm', 'mm', 'ET0 estimée par Hargreaves sur la fenêtre hydrique.'),
}


class PerimetreIncompatible(ValueError):
    """Dimensions insuffisantes ou trop volumineuses pour la carte locale."""


def _nombre(valeur):
    if valeur is None:
        return None
    n = float(valeur)
    return n if isfinite(n) else None


def _lire(cur, sql, params=()):
    cur.execute(sql, params)
    return cur.fetchall()


def charger(culture=None):
    """Une connexion, uniquement des SELECT paramétrés ; aucun commit.

    La fermeture est garantie même en cas d'erreur. Le nombre de lignes est
    borné et l'absence de faits n'est jamais remplacée par des données de test.
    """
    if culture is not None and culture not in faits.CULTURES_TRAITEES:
        raise KeyError('culture')
    conn = database.connecter()
    try:
        cur = conn.cursor(dictionary=True)
        try:
            cultures = _lire(cur, "SELECT id_culture, nom, gdd_maturite_cj FROM Dim_Culture WHERE perimetre = 'MVP' ORDER BY nom")
            cultures = [c for c in cultures if c['id_culture'] in faits.CULTURES_TRAITEES]
            if not cultures:
                raise PerimetreIncompatible('cultures')
            ids = {c['id_culture'] for c in cultures}
            culture = culture or ('VIGNE' if 'VIGNE' in ids else cultures[0]['id_culture'])
            if culture not in ids:
                raise KeyError('culture')
            communes = _lire(cur, '''SELECT id_commune, nom, latitude, longitude,
                altitude_m, zone_climatique, departement, id_region, nom_region
                FROM Dim_Commune ORDER BY nom LIMIT %s''', (MAX_COMMUNES + 1,))
            if len(communes) > MAX_COMMUNES:
                raise PerimetreIncompatible('communes')
            horizons = _lire(cur, '''SELECT id_horizon, libelle, annee_debut, annee_fin, type
                FROM Dim_Temps WHERE id_horizon IN (%s, %s) ORDER BY annee_debut''', HORIZONS_CONTRAT)
            modeles = _lire(cur, '''SELECT id_modele, nom_complet, resolution_native_km
                FROM Dim_Modele WHERE id_modele IN (%s, %s) ORDER BY id_modele''', MODELES_CONTRAT)
            fenetres = _lire(cur, '''SELECT indicateur, mois_debut, mois_fin, seuil_specifique
                FROM Fenetre_Calcul WHERE id_culture = %s''', (culture,))
            # Le nombre de faits est borné par la clé primaire et les filtres.
            lignes = _lire(cur, '''SELECT id_commune, id_horizon, id_modele, indicateur,
                valeur, unite, nb_annees, date_calcul FROM Fact_Indicateur
                WHERE id_culture = %s AND id_horizon IN (%s, %s)
                  AND id_modele IN (%s, %s) AND indicateur IN (%s,%s,%s,%s,%s,%s,%s,%s)
                ORDER BY id_commune, indicateur, id_horizon, id_modele LIMIT %s''',
                (culture, *HORIZONS_CONTRAT, *MODELES_CONTRAT, *INDICATEURS,
                 MAX_COMMUNES * len(HORIZONS_CONTRAT) * len(MODELES_CONTRAT) * len(INDICATEURS) + 1))
            return construire(culture, cultures, communes, horizons, modeles, fenetres, lignes)
        finally:
            cur.close()
    finally:
        conn.close()


def construire(culture, cultures, communes, horizons, modeles, fenetres, lignes):
    """Contrat JSON indépendant de Flask, testable sans MySQL."""
    if (set(h['id_horizon'] for h in horizons) != set(HORIZONS_CONTRAT)
            or set(m['id_modele'] for m in modeles) != set(MODELES_CONTRAT)
            or sum(h['type'] == 'reference' for h in horizons) != 1
            or sum(h['type'] == 'projection' for h in horizons) != 1):
        raise PerimetreIncompatible('horizons/modeles')
    if len(communes) > MAX_COMMUNES:
        raise PerimetreIncompatible('communes')
    fs = {f['indicateur']: f for f in fenetres}
    indicateurs = []
    for code, (nom, unite, symbole, description) in INDICATEURS.items():
        f = fs.get('bilan_hydrique' if code in ('precipitations', 'et0_hargreaves') else code)
        if f is None:
            continue
        indicateurs.append({'id': code, 'nom': nom, 'unite': unite, 'symbole': symbole,
                            'description': description, 'debut': f['mois_debut'], 'fin': f['mois_fin'],
                            'seuil': _nombre(f['seuil_specifique']) if code not in ('precipitations', 'et0_hargreaves') else None})
    if not indicateurs:
        raise PerimetreIncompatible('fenetres')
    par_indicateur = {i['id']: i for i in indicateurs}
    par_commune = {}
    for c in communes:
        lon, lat = _nombre(c['longitude']), _nombre(c['latitude'])
        # Un code INSEE reste une chaîne ; l'ordre GeoJSON est longitude, latitude.
        valide = lon is not None and lat is not None and -180 <= lon <= 180 and -85 <= lat <= 85
        par_commune[c['id_commune']] = {
            'id': c['id_commune'], 'nom': c['nom'], 'region': c['nom_region'],
            'id_region': c['id_region'], 'departement': c['departement'],
            'coordonnees': [lon, lat] if valide else None, 'altitude': c['altitude_m'],
            'zone': c['zone_climatique'], 'series': {},
        }
    for f in lignes:
        i = par_indicateur.get(f['indicateur'])
        c = par_commune.get(f['id_commune'])
        if (not i or not c or f['id_horizon'] not in HORIZONS_CONTRAT
                or f['id_modele'] not in MODELES_CONTRAT):
            continue
        v = _nombre(f['valeur'])
        # Une unité incohérente ou un nombre d'années absent ne devient pas 0.
        annees = f['nb_annees']
        if f['unite'] != i['unite'] or not annees or annees < 1:
            v = None
        date = f['date_calcul']
        c['series'].setdefault(i['id'], {}).setdefault(f['id_horizon'], {})[f['id_modele']] = {
            'valeur': v, 'annees': annees if v is not None else None,
            'date': date.isoformat() if hasattr(date, 'isoformat') else str(date) if date else None,
        }
    return {'culture': culture,
            'cultures': [{'id': c['id_culture'], 'nom': c['nom'], 'seuil_gdd': _nombre(c['gdd_maturite_cj'])} for c in cultures],
            'horizons': list(horizons), 'modeles': list(modeles),
            'indicateurs': indicateurs, 'communes': list(par_commune.values())}
