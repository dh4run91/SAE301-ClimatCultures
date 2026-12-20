"""Analyse des communes de référence d'une région, strictement en lecture."""
from collections import Counter, defaultdict

import faits
from dev import database
from dev.client_openmeteo import HORIZONS_CONTRAT, MODELES_CONTRAT
from dev.evaluation_presentation import presentation, HORIZONS, INDICATEURS

MAX_COMMUNES = 300
REF, PROJ = HORIZONS_CONTRAT
ETATS = ('atteint', 'divergent', 'insuffisant', 'inconnu')
ETIQUETTES = dict(zip(ETATS, ('Seuil atteint', 'Modèles divergents', 'Seuil non atteint', 'Non calculable')))


class PerimetreIncompatible(ValueError):
    pass


def _lire(cur, sql, params=()):
    cur.execute(sql, params)
    return cur.fetchall()


def charger(region=None, horizon=PROJ, culture=None):
    if horizon not in HORIZONS or (culture is not None and culture not in faits.CULTURES_TRAITEES):
        raise KeyError('filtre')
    conn = database.connecter()
    try:
        cur = conn.cursor(dictionary=True)
        try:
            regions = _lire(cur, '''SELECT id_region, nom_region, COUNT(*) AS nb_communes
                FROM Dim_Commune GROUP BY id_region, nom_region ORDER BY nom_region''')
            cultures = _lire(cur, '''SELECT id_culture, nom, gdd_maturite_cj FROM Dim_Culture
                WHERE perimetre = 'MVP' ORDER BY nom''')
            cultures = [c for c in cultures if c['id_culture'] in faits.CULTURES_TRAITEES]
            if not regions or not cultures:
                raise PerimetreIncompatible('dimensions')
            region = region if region is not None else next((r['id_region'] for r in regions if r['id_region']=='44'), regions[0]['id_region'])
            culture = culture if culture is not None else next((c['id_culture'] for c in cultures if c['id_culture']=='VIGNE'), cultures[0]['id_culture'])
            chosen = next((r for r in regions if r['id_region']==region), None)
            if chosen is None or culture not in {c['id_culture'] for c in cultures}:
                raise KeyError('filtre')
            if chosen['nb_communes'] > MAX_COMMUNES:
                raise PerimetreIncompatible('communes')
            communes = _lire(cur, '''SELECT id_commune, nom, departement FROM Dim_Commune
                WHERE id_region = %s ORDER BY nom LIMIT %s''', (region, MAX_COMMUNES+1))
            if not communes or len(communes)>MAX_COMMUNES:
                raise PerimetreIncompatible('communes')
            # Le nombre de faits est borné par la clé primaire du schéma.
            limite = len(communes)*len(faits.CULTURES_TRAITEES)*len(HORIZONS)*len(MODELES_CONTRAT)*len(INDICATEURS)
            lignes = _lire(cur, '''SELECT f.id_commune, f.id_culture, f.id_horizon, f.id_modele,
                f.indicateur, f.valeur, f.unite, f.nb_annees
                FROM Fact_Indicateur f JOIN Dim_Commune c ON c.id_commune=f.id_commune
                WHERE c.id_region=%s AND f.id_culture IN (%s,%s,%s,%s)
                  AND f.id_horizon IN (%s,%s) AND f.id_modele IN (%s,%s)
                  AND f.indicateur IN (%s,%s,%s,%s,%s,%s,%s,%s)
                LIMIT %s''', (region, *faits.CULTURES_TRAITEES, *HORIZONS, *MODELES_CONTRAT, *INDICATEURS, limite+1))
            if len(lignes)>limite:
                raise PerimetreIncompatible('faits')
            return construire(regions, chosen, cultures, communes, lignes, horizon, culture)
        finally:
            cur.close()
    finally:
        conn.close()


def _etendue(vals):
    return (min(vals), max(vals)) if vals else None


def _compter(periodes):
    compte = Counter(p['verdict'] for p in periodes)
    return {e: compte[e] for e in ETATS}


def _local(groupes, horizon):
    return groupes['gdd']['periodes'][horizon]


def construire(regions, region, cultures, communes, lignes, horizon, culture):
    """Assemblage indépendant de SQL : seuls les couples de modèles valides
    sont utilisés, les communes non renseignées restent dans le dénominateur."""
    par_couple = defaultdict(list)
    ids = {c['id_commune'] for c in communes}
    cids = {c['id_culture'] for c in cultures}
    for l in lignes:
        if l['id_commune'] in ids and l['id_culture'] in cids:
            par_couple[l['id_commune'],l['id_culture']].append(l)
    resultats = {}
    syntheses = []
    for c in cultures:
        cid = c['id_culture']
        groupes_communes = {}
        for v in communes:
            groupes_communes[v['id_commune']] = presentation(
                par_couple[v['id_commune'],cid], c['gdd_maturite_cj'], cid)[0]
        resultats[cid] = groupes_communes
        comptages = {h: _compter(_local(g,h) for g in groupes_communes.values()) for h in HORIZONS}
        compte = comptages[horizon]
        complets = sum(compte[e] for e in ETATS[:3])
        # Une région sans couverture complète ne reçoit pas de verdict global.
        if not complets:
            statut='absent'
        elif complets != len(communes):
            statut='partiel'
        elif compte['atteint']==len(communes):
            statut='atteint'
        elif compte['insuffisant']==len(communes):
            statut='insuffisant'
        else:
            statut='mixte'
        syntheses.append(dict(culture=c, comptes=comptages, compte=compte, complets=complets, statut=statut))
    detail = resultats[culture]
    indicateurs = []
    # Les indicateurs et fenêtres proviennent des mêmes métadonnées DATA que
    # l'évaluation locale. L'étendue régionale mélange espace et modèles :
    # elle est étiquetée comme telle, pas comme une incertitude pure.
    for code, premier in next(iter(detail.values())).items():
        periodes = {}
        for h in HORIZONS:
            ps = [g[code]['periodes'][h] for g in detail.values() if code in g]
            complets = [p for p in ps if p['fourchette'] is not None]
            valeurs = [m['valeur'] for p in complets for m in p['modeles']]
            periodes[h] = dict(etendue=_etendue(valeurs), couverture=len(complets),
                modeles=[_etendue([p['modeles'][i]['valeur'] for p in complets]) for i in range(2)],
                partiels=sum(p['couverture']==1 for p in ps),
                annees_differentes=sum(p['couverture_differente'] for p in complets))
        apparies = [g[code] for g in detail.values() if code in g and all(g[code]['periodes'][h]['fourchette'] is not None for h in HORIZONS)]
        # Les différences portent sur la même commune et le même modèle,
        # jamais sur deux étendues agrégées de composition différente.
        evolutions = [m['valeur'] for g in apparies for m in g['evolutions']]
        indicateurs.append(dict(code=code, nom=premier['nom'], unite=premier['unite'],
            fenetre=premier['fenetre'], periodes=periodes,
            evolution=_etendue(evolutions), apparies=len(apparies),
            annees_differentes=sum(any(m['couverture_differente'] for m in g['evolutions']) for g in apparies)))
    matrice=[]
    for v in communes:
        cellules=[]
        for c in cultures:
            p=_local(resultats[c['id_culture']][v['id_commune']],horizon)
            cellules.append(dict(culture=c, periode=p))
        matrice.append(dict(commune=v, cellules=cellules))
    local=[]
    for v in communes:
        gs=detail[v['id_commune']]
        local.append(dict(commune=v, indicateurs=[dict(nom=g['nom'],unite=g['unite'],
            periode=g['periodes'][horizon]) for g in gs.values()]))
    return dict(regions=regions, region=region, cultures=cultures, communes=communes,
        horizon=horizon, horizons=HORIZONS, culture=culture,
        culture_nom=next(c['nom'] for c in cultures if c['id_culture']==culture),
        syntheses=syntheses, lignes_culture={v['id_commune']: par_couple[v['id_commune'],culture] for v in communes}, matrice=matrice, indicateurs=indicateurs, local=local,
        etats=ETATS, etiquettes=ETIQUETTES, n=len(communes),
        couvertures=sum(s['complets'] for s in syntheses), total=len(communes)*len(cultures))
