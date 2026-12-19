"""Page Informations : tendances, indicateurs, modèles, limites et sources.

Les chiffres sont calculés à partir de Fact_Indicateur, les mêmes faits que
ceux affichés par l'évaluation et l'analyse régionale. Si la base est
indisponible, les chiffres sont remplacés par un message : le reste de la
page, qui est du texte, reste lisible.
"""
from collections import Counter, defaultdict

from flask import Blueprint, current_app, render_template

import decalage
import referentiel
from dev import database, client_openmeteo as client

bp = Blueprint('informations', __name__)

REF = referentiel.HORIZON_REF
PROJ = referentiel.HORIZON_PROJ

# Les classes de decalage.py, dans l'ordre d'affichage du tableau.
CLASSES = (
    ('reste viable', 'Reste viable'),
    ('devient viable', 'Devient viable'),
    ("cesse d'etre viable", 'Cesse d’être viable'),
    ('reste non viable', 'Reste non viable'),
    ('discordant', 'Modèles en désaccord'),
)


def signe(valeur, decimales=0):
    """Nombre signé à la française : +12, −3,5 ou 0."""
    arrondi = round(valeur, decimales)
    if arrondi == 0:
        return '0'
    texte = f'{abs(arrondi):.{decimales}f}'.replace('.', ',')
    return ('+' if arrondi > 0 else '−') + texte


def fourchette(valeurs, decimales=0):
    """Texte « bas à haut » entre le plus petit et le plus grand écart, None si vide."""
    if not valeurs:
        return None
    bas, haut = signe(min(valeurs), decimales), signe(max(valeurs), decimales)
    return bas if bas == haut else f'{bas} à {haut}'


def periodes():
    """Les horizons du calcul, avec leur rôle (référence ou projection)."""
    return [{'libelle': f'{debut[:4]}-{fin[:4]}',
             'role': 'référence' if cle == REF else 'projection'}
            for cle, (debut, fin) in referentiel.HORIZONS.items()]


def ecarts_modeles(moyennes, id_culture, indicateur):
    """Écart projection − référence de chaque modèle, pour une culture et un indicateur."""
    modeles = sorted({cle[3] for cle in moyennes})
    ecarts = []
    for modele in modeles:
        ref = moyennes.get((id_culture, indicateur, REF, modele))
        proj = moyennes.get((id_culture, indicateur, PROJ, modele))
        if ref is not None and proj is not None:
            ecarts.append(proj - ref)
    return ecarts


def tendances(moyennes, cultures):
    """Une ligne par culture : écarts entre les deux périodes, en fourchette entre modèles.

    moyennes : {(id_culture, indicateur, id_horizon, id_modele): moyenne sur les communes}.
    Le blé n'a pas de stress thermique : ses jours de forte chaleur sont l'échaudage.
    """
    lignes = []
    for id_culture, nom in cultures:
        chaleur = 'stress_thermique'
        if not ecarts_modeles(moyennes, id_culture, chaleur):
            chaleur = 'echaudage'
        lignes.append({
            'nom': nom,
            'degres_jours': fourchette(ecarts_modeles(moyennes, id_culture, 'gdd'), 0),
            'gel': fourchette(ecarts_modeles(moyennes, id_culture, 'gel'), 1),
            'forte_chaleur': fourchette(ecarts_modeles(moyennes, id_culture, chaleur), 1),
        })
    return lignes


def moyenne_pluie(moyennes, indicateur, horizon, modele):
    """Moyenne d'un indicateur de pluie sur toutes les cultures (même fenêtre pour toutes)."""
    valeurs = [v for (_, ind, h, m), v in moyennes.items()
               if ind == indicateur and h == horizon and m == modele]
    return sum(valeurs) / len(valeurs) if valeurs else None


def pluie(moyennes):
    """Précipitations et bilan hydrique : écarts en mm (et en % pour la pluie), par fourchette."""
    modeles = sorted({cle[3] for cle in moyennes})
    mm, pourcent, bilan = [], [], []
    for modele in modeles:
        p_ref = moyenne_pluie(moyennes, 'precipitations', REF, modele)
        p_proj = moyenne_pluie(moyennes, 'precipitations', PROJ, modele)
        if p_ref is not None and p_proj is not None:
            mm.append(p_proj - p_ref)
            if p_ref:
                pourcent.append((p_proj - p_ref) / p_ref * 100)
        b_ref = moyenne_pluie(moyennes, 'bilan_hydrique', REF, modele)
        b_proj = moyenne_pluie(moyennes, 'bilan_hydrique', PROJ, modele)
        if b_ref is not None and b_proj is not None:
            bilan.append(b_proj - b_ref)
    return {'precipitations_mm': fourchette(mm, 0),
            'precipitations_pourcent': fourchette(pourcent, 0),
            'bilan_mm': fourchette(bilan, 0)}


def verdict(gdd, seuil):
    """Même règle que indicateurs.verdict : viable si les degrés-jours atteignent le besoin."""
    return 'viable' if gdd >= seuil else 'insuffisant'


def changements(lignes):
    """Classe chaque couple commune × culture avec la règle de decalage.py.

    lignes : {id_commune, id_culture, nom_culture, id_horizon, id_modele, valeur, seuil},
    une ligne par fait « gdd ». Un changement n'est annoncé que si tous les modèles
    donnent la même classe, sinon le couple est « discordant ».
    """
    gdd = {(l['id_commune'], l['id_culture'], l['id_horizon'], l['id_modele']): float(l['valeur'])
           for l in lignes}
    seuils = {l['id_culture']: float(l['seuil']) for l in lignes}
    noms = {l['id_culture']: l['nom_culture'] for l in lignes}
    modeles = sorted({l['id_modele'] for l in lignes})
    couples = sorted({(l['id_commune'], l['id_culture']) for l in lignes})

    par_culture = defaultdict(Counter)
    ecarts = []
    for commune, culture in couples:
        classes = []
        for modele in modeles:
            ref = gdd.get((commune, culture, REF, modele))
            proj = gdd.get((commune, culture, PROJ, modele))
            if ref is None or proj is None:
                classes.append(decalage.NON_CALCULABLE)
            else:
                classes.append(decalage.classer(verdict(ref, seuils[culture]),
                                                verdict(proj, seuils[culture])))
        if decalage.NON_CALCULABLE in classes:
            classe = decalage.NON_CALCULABLE
        elif decalage.concordance(classes) == 'concordant':
            classe = classes[0]
        else:
            classe = 'discordant'
        par_culture[culture][classe] += 1

        valeurs = [gdd.get((commune, culture, PROJ, m)) for m in modeles]
        if len(modeles) > 1 and None not in valeurs:
            ecarts.append(max(valeurs) - min(valeurs))

    total = Counter()
    for compteur in par_culture.values():
        total.update(compteur)
    lignes_culture = [{'nom': noms[c], 'compteurs': dict(par_culture[c]),
                       'total': sum(par_culture[c].values())}
                      for c in sorted(par_culture, key=lambda c: noms[c])]
    return {'par_culture': lignes_culture, 'total': dict(total), 'couples': len(couples),
            'ecart_moyen': sum(ecarts) / len(ecarts) if ecarts else None}


def chiffres_depuis_la_base():
    """Lit Fact_Indicateur et les dimensions, puis calcule tout ce que la page affiche."""
    moyennes = {}
    for l in database.lire(
            'SELECT id_culture, indicateur, id_horizon, id_modele, AVG(valeur) AS moyenne '
            'FROM Fact_Indicateur WHERE valeur IS NOT NULL '
            'GROUP BY id_culture, indicateur, id_horizon, id_modele'):
        moyennes[(l['id_culture'], l['indicateur'], l['id_horizon'], l['id_modele'])] = float(l['moyenne'])
    gdd = database.lire(
        "SELECT f.id_commune, f.id_culture, c.nom AS nom_culture, f.id_horizon, f.id_modele, "
        "f.valeur, c.gdd_maturite_cj AS seuil FROM Fact_Indicateur f "
        "JOIN Dim_Culture c ON c.id_culture = f.id_culture "
        "WHERE f.indicateur = 'gdd' AND f.valeur IS NOT NULL AND c.gdd_maturite_cj IS NOT NULL")
    if not moyennes or not gdd:
        raise LookupError('Aucun fait en base')
    cultures = sorted({(l['id_culture'], l['nom_culture']) for l in gdd}, key=lambda c: c[1])
    modeles = database.lire(
        'SELECT id_modele, nom_complet, institution, pays, resolution_native_km '
        'FROM Dim_Modele ORDER BY id_modele')
    perimetre = database.lire(
        'SELECT COUNT(DISTINCT f.id_commune) AS communes, COUNT(DISTINCT d.nom_region) AS regions '
        'FROM Fact_Indicateur f JOIN Dim_Commune d ON d.id_commune = f.id_commune '
        'WHERE f.valeur IS NOT NULL')[0]
    return {'communes': perimetre['communes'], 'regions': perimetre['regions'],
            'cultures': len(cultures), 'modeles': modeles,
            'tendances': tendances(moyennes, cultures), 'pluie': pluie(moyennes),
            'changements': changements(gdd)}


@bp.get('/informations')
def page():
    try:
        chiffres = chiffres_depuis_la_base()
    except Exception as exc:
        current_app.logger.warning('Chiffres de la page Informations indisponibles (%s)',
                                   type(exc).__name__)
        chiffres = None
    return render_template('informations.html', chiffres=chiffres, classes=CLASSES,
                           periodes=periodes(), noms_modeles=client.MODELES_CONTRAT)
