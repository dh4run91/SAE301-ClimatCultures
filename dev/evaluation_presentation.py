"""Restitution des faits agroclimatiques : comparaison, pas nouveau calcul DATA."""
from math import isfinite, floor, ceil

import indicateurs
from dev.client_openmeteo import HORIZONS_CONTRAT, MODELES_CONTRAT

HORIZONS = dict(zip(HORIZONS_CONTRAT, ('2011–2020', '2041–2050')))
MODELES = dict(zip(MODELES_CONTRAT, ('MRI', 'CMCC')))
MOIS = ('janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.')
INDICATEURS = {
    'gdd': ('Cumul thermique (GDD)', 'degres-jours', '°C·j', 'Chaleur cumulée pendant la fenêtre de croissance. Le seuil de maturité concerne uniquement cet indicateur.'),
    'gel': ('Jours de gel', 'jours', 'j', 'Nombre moyen de jours atteignant la condition de gel critique pendant la fenêtre sensible.'),
    'gel_dormance': ('Gel en dormance', 'jours', 'j', 'Nombre moyen de jours de gel critique pendant le repos végétatif.'),
    'echaudage': ('Jours d’échaudage', 'jours', 'j', 'Nombre moyen de jours soumis à une chaleur critique pendant la fenêtre sensible.'),
    'stress_thermique': ('Stress thermique', 'jours', 'j', 'Nombre moyen de jours soumis à une chaleur critique pendant la fenêtre sensible.'),
    'bilan_hydrique': ('Bilan hydrique', 'mm', 'mm', 'Précipitations moins évapotranspiration estimée. Un bilan négatif indique un déficit sur la fenêtre, pas à lui seul un besoin d’irrigation.'),
    'precipitations': ('Précipitations', 'mm', 'mm', 'Cumul moyen des précipitations sur la fenêtre hydrique agricole.'),
    'et0_hargreaves': ('Évapotranspiration estimée', 'mm', 'mm', 'Évapotranspiration de référence estimée par la méthode de Hargreaves sur la fenêtre hydrique.'),
}
VERDICTS = {
    'atteint': 'Seuil atteint dans les deux modèles',
    'divergent': 'Résultat divergent selon le modèle',
    'insuffisant': 'Seuil non atteint dans les deux modèles',
    'inconnu': 'Non calculable',
}


def nombre(v):
    try:
        n = float(v)
        return n if isfinite(n) else None
    except (ValueError, TypeError, OverflowError):
        return None


def formater(v, signe=False):
    if v is None:
        return '—'
    # DATA arrondit généralement à 0,1 ; SQL conserve jusqu'à deux décimales.
    # Afficher la seconde décimale si nécessaire (un seuil ne doit pas
    # sembler atteint à cause d'un arrondi d'affichage).
    v = round(v, 2)
    if v == 0:
        v = 0.0
    dec = 1 if v == round(v, 1) else 2
    return (f'{v:+,.{dec}f}' if signe and v > 0 else f'{v:,.{dec}f}').replace(',', '\u202f').replace('.', ',')


def fenetre(culture, code):
    cle = 'bilan_hydrique' if code in ('precipitations', 'et0_hargreaves') else code
    f = indicateurs.FENETRES.get((culture, cle))
    if not f:
        return None
    debut, fin, _ = f
    return f'{MOIS[debut-1]} – {MOIS[fin-1]}' + (' · campagne interannuelle' if debut > fin else '')


def _axe(g, seuil):
    valeurs = [m['valeur'] for p in g['periodes'].values() for m in p['modeles'] if m['valeur'] is not None]
    if seuil is not None:
        valeurs.append(seuil)
    if not valeurs:
        return None
    lo, hi = min(valeurs), max(valeurs)
    # Plage commune aux deux horizons ; inclut le seuil et zéro pour le bilan
    # hydrique afin de rendre le signe visible. Marges pour les extrémités.
    if g['code'] == 'bilan_hydrique':
        lo, hi = min(lo, 0), max(hi, 0)
    marge = max((hi-lo)*.12, .5 if g['unite']=='j' else 1)
    lo, hi = lo-marge, hi+marge
    # Arrondi vers l'extérieur aux valeurs effectivement affichables.
    lo, hi = floor(lo*10)/10, ceil(hi*10)/10
    if g['code'] != 'bilan_hydrique' and min(valeurs) >= 0:
        lo = max(lo, 0)
    return (lo, hi)


def _position(v, axe):
    return round(100*(v-axe[0])/(axe[1]-axe[0]), 5) if v is not None and axe else None


def presentation(lignes, seuil, culture=None):
    """Conserve les deux horizons et les deux modèles, même s'ils manquent.

    Une fourchette exige les deux modèles distincts du contrat, avec une
    unité cohérente et un nombre d'années valide. Aucune moyenne intermodèles.
    """
    seuil = nombre(seuil)
    par_cle = {}
    codes = {f['indicateur'] for f in lignes if f['indicateur'] in INDICATEURS}
    if culture:
        codes |= {code for code in INDICATEURS if fenetre(culture, code)}
    for f in lignes:
        cle = (f['indicateur'], f['id_horizon'], f['id_modele'])
        if cle[0] in INDICATEURS and cle[1] in HORIZONS and cle[2] in MODELES:
            # La clé primaire SQL interdit les doublons ; ne pas fabriquer
            # une comparaison si la source ne respecte plus le contrat.
            par_cle[cle] = f if cle not in par_cle else None
    groupes, verdicts = {}, {}
    for code, (nom, unite_sql, unite, description) in INDICATEURS.items():
        if code not in codes:
            continue
        g = dict(code=code, nom=nom, unite=unite, description=description,
                 fenetre=fenetre(culture, code), periodes={}, seuil=seuil if code=='gdd' else None)
        for h, libelle in HORIZONS.items():
            modeles = []
            for mid, court in MODELES.items():
                f = par_cle.get((code,h,mid))
                v, a = None, None
                if f and f['unite'] == unite_sql:
                    v, a = nombre(f['valeur']), nombre(f['nb_annees'])
                    if v is None or a is None or not 1 <= a <= 10 or a != int(a):
                        v, a = None, None
                modeles.append(dict(nom=mid, court=court, valeur=v, annees=int(a) if a is not None else None))
            vals = [m['valeur'] for m in modeles if m['valeur'] is not None]
            fourchette = (min(vals), max(vals)) if len(vals)==2 else None
            p = dict(libelle=libelle, nature='Référence' if h==HORIZONS_CONTRAT[0] else 'Projection',
                     modeles=modeles, fourchette=fourchette,
                     ecart=fourchette[1]-fourchette[0] if fourchette is not None else None,
                     couverture=len(vals), statut='complet' if len(vals)==2 else 'partiel' if vals else 'absent',
                     couverture_differente=len(vals)==2 and modeles[0]['annees']!=modeles[1]['annees'])
            if code=='gdd':
                if seuil is None or fourchette is None:
                    verdict='inconnu'
                elif fourchette[0]>=seuil:
                    verdict='atteint'
                elif fourchette[1]<seuil:
                    verdict='insuffisant'
                else:
                    verdict='divergent'
                p['verdict']=verdict
                verdicts[h]=VERDICTS[verdict]
                p['seuil_dans_fourchette'] = fourchette is not None and seuil is not None and fourchette[0]<=seuil<=fourchette[1]
                for m in modeles:
                    m['seuil_atteint'] = m['valeur']>=seuil if m['valeur'] is not None and seuil is not None else None
            g['periodes'][h]=p
        axe = _axe(g, g['seuil'])
        g['axe'] = axe
        g['seuil_position'] = _position(g['seuil'], axe)
        for p in g['periodes'].values():
            for m in p['modeles']:
                m['position'] = _position(m['valeur'], axe)
            if p['fourchette'] is not None:
                p['debut'] = _position(p['fourchette'][0], axe)
                p['largeur'] = _position(p['fourchette'][1], axe)-p['debut']
            p['superposes'] = (p['fourchette'] is not None and abs(p['modeles'][0]['position']-p['modeles'][1]['position']) < 4)
        ref, proj = (g['periodes'][h] for h in HORIZONS)
        g['evolutions'] = [dict(court=r['court'], valeur=p['valeur']-r['valeur'] if r['valeur'] is not None and p['valeur'] is not None else None,
                              couverture_differente=r['annees']!=p['annees'] if r['valeur'] is not None and p['valeur'] is not None else False)
                           for r,p in zip(ref['modeles'],proj['modeles'])]
        groupes[code]=g
    return groupes, verdicts
