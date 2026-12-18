"""Courbes d'evolution annee par annee d'un indicateur (issue #103).

SAE 3.01 Climat & Cultures, equipe 9, pole DATA.

Fact_Indicateur ne garde qu'une moyenne par horizon : une courbe tiree de la
base n'aurait que deux points. Les valeurs annee par annee se recalculent ici
a partir des 32 exports de data/export/, sans aucune formule nouvelle :

  1. la serie est lue par decalage.charger_series, qui applique
     qualite.controler exactement comme pour les faits en base ;
  2. elle est decoupee par indicateurs.par_annee, avec la fenetre de
     indicateurs.FENETRES (campagnes completes pour les fenetres qui
     traversent le 31 decembre) ;
  3. chaque annee passe seule dans indicateurs.indicateurs_culture. Sur une
     seule annee, la moyenne que fait le module est la valeur de l'annee.

Invariant, verifie par test/test_indicateurs.py : la moyenne des valeurs
annuelles, arrondie a 0,1, est egale au fait ecrit dans sql/05.

Sorties, dans livrables/ :
  evolution-<indicateur>.csv  toutes les communes et cultures, une ligne par
                              commune, culture, modele et annee ;
  evolution-<indicateur>.svg  le graphique d'une commune et d'une culture.

    python courbes.py
    python courbes.py --commune 51454 --culture VIGNE --indicateur gdd
    python courbes.py --commune Brest --culture TOURNESOL
"""

import argparse
import csv
import math
import os
import sys
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import decalage as dec  # noqa: E402
import faits  # noqa: E402
import indicateurs as ind  # noqa: E402
from referentiel import (HORIZON_PROJ, HORIZON_REF, HORIZONS,  # noqa: E402
                         lire_communes)

RACINE = os.path.dirname(os.path.abspath(__file__))
DOSSIER_SORTIE = os.path.join(RACINE, "livrables")
CULTURES_CSV = os.path.join(RACINE, "data", "referentiel-cultures-v2.csv")

COLONNES = ("code_insee", "commune", "id_culture", "id_modele", "annee",
            "valeur", "unite", "id_horizon")

# Texte seul : aucun chiffre ici. Les valeurs, unites, seuils et fenetres
# viennent de indicateurs.py.
LIBELLES = {
    "gdd": "degres-jours de croissance",
    "gel": "jours de gel",
    "gel_dormance": "jours de gel pendant la dormance",
    "stress_thermique": "jours de stress thermique",
    "echaudage": "jours d'echaudage",
    "bilan_hydrique": "bilan hydrique (pluie moins ET0)",
}
MOIS = ("janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet",
        "aout", "septembre", "octobre", "novembre", "decembre")

SOURCE = "Open-Meteo Climate API (open-meteo.com), licence CC BY 4.0"

# Les deux modeles se distinguent sans la couleur : trait plein et rond
# contre trait tirete et carre. Couleurs bleu et orange (paire lisible par
# les daltoniens), en plus, jamais a la place.
STYLES = (
    {"couleur": "#0072B2", "tirets": None, "marqueur": "rond",
     "nom_trait": "trait plein, ronds"},
    {"couleur": "#C46200", "tirets": "8 5", "marqueur": "carre",
     "nom_trait": "trait tirete, carres creux"},
)


# ---------------------------------------------------------------------------
# Calcul : uniquement des appels a indicateurs.py et decalage.py.
# ---------------------------------------------------------------------------

def fenetre(id_culture, indicateur):
    """Mois de debut et de fin de l'indicateur, lus dans indicateurs.FENETRES."""
    cle = (id_culture, indicateur)
    if cle not in ind.FENETRES:
        possibles = sorted(i for c, i in ind.FENETRES if c == id_culture)
        raise ValueError(f"{id_culture} n'a pas de fenetre pour {indicateur}. "
                         f"Indicateurs possibles : {', '.join(possibles) or 'aucun'}.")
    debut, fin, _seuil = ind.FENETRES[cle]
    return debut, fin


def valeur_indicateur(serie, id_culture, indicateur, latitude):
    """(valeur, unite, nb_annees) de l'indicateur, telle que la base l'ecrit."""
    for nom, valeur, unite, nb in ind.indicateurs_culture(serie, id_culture, latitude,
                                                          avertir=False):
        if nom == indicateur:
            return valeur, unite, nb
    raise ValueError(f"indicateurs_culture ne calcule pas {indicateur} pour {id_culture}.")


def valeurs_annuelles(serie, id_culture, indicateur, latitude):
    """Liste [(annee, valeur)] et unite de l'indicateur, annee par annee.

    Chaque groupe de par_annee passe seul dans indicateurs_culture : la
    moyenne sur une annee est la valeur de cette annee. Une annee non
    calculable garde la valeur None, jamais 0. Pour une fenetre qui traverse
    le 31 decembre, l'annee est celle ou la campagne commence.
    """
    debut, fin = fenetre(id_culture, indicateur)
    resultat, unite = [], None
    for annee, jours in ind.par_annee(serie, debut, fin).items():
        valeur, unite, nb = valeur_indicateur(jours, id_culture, indicateur, latitude)
        # Garde-fou : un groupe doit etre une seule annee pour le module.
        if nb > 1:
            raise AssertionError(f"{annee} : {nb} annees dans un seul groupe")
        resultat.append((annee, valeur))
    return resultat, unite


def charger(code_insee):
    """horizon -> modele -> serie controlee, ou None si un export manque."""
    series = {h: dec.charger_series(code_insee, h, avertir=False)
              for h in (HORIZON_REF, HORIZON_PROJ)}
    if any(s is None for s in series.values()):
        return None
    return series


def lignes_commune(commune, series, cultures, indicateur):
    """Les lignes du CSV pour une commune, dans l'ordre culture, modele, annee."""
    lignes = []
    for id_culture in cultures:
        for id_modele in sorted(set(series[HORIZON_REF]) & set(series[HORIZON_PROJ])):
            for id_horizon in (HORIZON_REF, HORIZON_PROJ):
                valeurs, unite = valeurs_annuelles(series[id_horizon][id_modele], id_culture,
                                                   indicateur, commune["latitude"])
                for annee, valeur in valeurs:
                    lignes.append({"code_insee": commune["code_insee"],
                                   "commune": commune["nom"], "id_culture": id_culture,
                                   "id_modele": id_modele, "annee": annee,
                                   "valeur": valeur, "unite": unite,
                                   "id_horizon": id_horizon})
    return lignes


def ecrire_csv(lignes, chemin):
    """Ecrit le CSV. Une valeur non calculable reste une case vide, jamais 0."""
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", encoding="utf-8", newline="\n") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES, delimiter=";")
        ecrivain.writeheader()
        for l in lignes:
            ecrivain.writerow({c: ("" if l[c] is None else l[c]) for c in COLONNES})
    return chemin


def nom_culture(id_culture, chemin=CULTURES_CSV):
    """Nom lisible de la culture, colonne nom du referentiel des cultures."""
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        for l in csv.DictReader(f, delimiter=";"):
            if l["id_culture"] == id_culture:
                return l["nom"]
    return id_culture


# ---------------------------------------------------------------------------
# Graphique SVG, ecrit a la main.
# ---------------------------------------------------------------------------

def graduations(vmin, vmax, nombre=6):
    """Pas d'axe lisible (1, 2, 2,5 ou 5 fois une puissance de 10)."""
    etendue = (vmax - vmin) or abs(vmax) or 1.0
    brut = etendue / nombre
    puissance = 10 ** math.floor(math.log10(brut))
    pas =next(p * puissance for p in (1, 2, 2.5, 5, 10) if p * puissance >= brut)
    bas = (vmin // pas) * pas
    haut = -((-vmax) // pas) * pas
    valeurs, v = [], bas
    while v <= haut + pas / 1000:
        valeurs.append(round(v, 6))
        v += pas
    return valeurs, pas


def texte_nombre(v, pas=0.1):
    """Nombre affiche : entier si le pas est entier, sinon une decimale."""
    if float(pas).is_integer() and float(v).is_integer():
        return str(int(v))
    return f"{v:.1f}"


def marqueur(style, x, y):
    c = style["couleur"]
    if style["marqueur"] == "rond":
        return (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.8" fill="{c}" '
                f'stroke="#ffffff" stroke-width="1.2"/>')
    # Carre creux : un rond place a la meme valeur reste visible dedans.
    return (f'<rect x="{x - 5:.1f}" y="{y - 5:.1f}" width="10" height="10" '
            f'fill="none" stroke="{c}" stroke-width="2.2"/>')


def trait(style, points):
    tirets = f' stroke-dasharray="{style["tirets"]}"' if style["tirets"] else ""
    coords = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    return (f'<polyline points="{coords}" fill="none" stroke="{style["couleur"]}" '
            f'stroke-width="2.2"{tirets} stroke-linejoin="round"/>')


def segments(points_annee):
    """Coupe la liste [(annee, x, y ou None)] aux annees manquantes.

    Un trait ne relie que deux annees consecutives toutes deux calculees :
    une annee absente ou non calculable coupe la ligne.
    """
    morceaux, courant, precedente = [], [], None
    for annee, x, y in points_annee:
        if y is None or (precedente is not None and annee != precedente + 1):
            if len(courant) > 1:
                morceaux.append(courant)
            courant = []
        if y is not None:
            courant.append((x, y))
        precedente = annee
    if len(courant) > 1:
        morceaux.append(courant)
    return morceaux


def graphique(commune, id_culture, indicateur, annuelles, moyennes, unite, verdicts=None):
    """Renvoie le SVG d'une commune et d'une culture.

    annuelles : horizon -> modele -> [(annee, valeur)]
    moyennes  : horizon -> modele -> (valeur, nb_annees), les faits en base.
    verdicts  : horizon -> modele -> verdict de indicateurs.verdict, ou None.
    """
    verdicts = verdicts or {}
    largeur, hauteur = 960, 660
    gauche, droite, haut, bas = 92, 30, 172, 490
    ecart = 84                                   # rupture entre les panneaux
    panneau = (largeur - gauche - droite - ecart) / 2
    modeles = sorted(annuelles[HORIZON_REF])
    styles = dict(zip(modeles, STYLES))

    debut, fin = fenetre(id_culture, indicateur)
    traverse = debut > fin
    seuil = ind.CULTURES[id_culture]["gdd_maturite"] if indicateur == "gdd" else None
    culture = nom_culture(id_culture)
    libelle = LIBELLES.get(indicateur, indicateur)

    valeurs = [v for h in annuelles.values() for s in h.values() for _, v in s if v is not None]
    if not valeurs:
        raise ValueError("aucune valeur calculable : rien a tracer")
    bornes = valeurs + ([seuil] if seuil is not None else [])
    reperes, pas = graduations(min(bornes), max(bornes))
    ymin, ymax = reperes[0], reperes[-1]

    def y_de(v):
        return bas - (v - ymin) / (ymax - ymin) * (bas - haut)

    def x_de(id_horizon, annee):
        premiere = int(HORIZONS[id_horizon][0][:4])
        x0 = gauche if id_horizon == HORIZON_REF else gauche + panneau + ecart
        return x0 + 22 + (annee - premiere) * (panneau - 44) / 9

    periode = {h: f"{HORIZONS[h][0][:4]}-{HORIZONS[h][1][:4]}" for h in HORIZONS}
    titre = f"{culture} a {commune['nom']} : {libelle}, annee par annee"
    fenetre_txt = f"de {MOIS[debut - 1]} a {MOIS[fin - 1]}"
    if traverse:
        fenetre_txt += " de l'annee suivante"

    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{largeur}" height="{hauteur}" '
         f'viewBox="0 0 {largeur} {hauteur}" role="img" aria-labelledby="titre desc" '
         f'font-family="Segoe UI, Helvetica, Arial, sans-serif">']

    # Titre et description pour les lecteurs d'ecran.
    desc = [f"{libelle.capitalize()} cumules {fenetre_txt}, en {unite}, a {commune['nom']} "
            f"(INSEE {commune['code_insee']}), pour la culture {culture}. "
            f"Deux panneaux separes : {periode[HORIZON_REF]} et {periode[HORIZON_PROJ]} ; "
            f"les annees 2021 a 2040 n'ont pas ete telechargees et ne sont pas reliees."]
    for m in modeles:
        r, p = moyennes[HORIZON_REF][m][0], moyennes[HORIZON_PROJ][m][0]
        desc.append(f"Modele {m} ({styles[m]['nom_trait']}) : moyenne {r} {unite} sur "
                    f"{periode[HORIZON_REF]}, {p} {unite} sur {periode[HORIZON_PROJ]}.")
    if seuil is not None:
        desc.append(f"Seuil de maturite de la culture : {seuil} {unite}.")
    desc.append(f"Source : {SOURCE}, scenario d'emissions unique, environ RCP 8.5.")
    s.append(f'<title id="titre">{escape(titre)}</title>')
    s.append(f'<desc id="desc">{escape(" ".join(desc))}</desc>')
    s.append(f'<rect width="{largeur}" height="{hauteur}" fill="#ffffff"/>')

    # En-tete.
    s.append(f'<text x="{gauche - 70}" y="34" font-size="21" font-weight="700" '
             f'fill="#1a1a1a">{escape(titre)}</text>')
    unite_temps = "campagne" if traverse else "annee"
    if seuil is not None:
        sous_titre = (f"Fenetre {fenetre_txt}, une valeur par {unite_temps}. Le verdict compare "
                      f"la moyenne de la periode au seuil, pas une annee isolee.")
    else:
        sous_titre = (f"Fenetre {fenetre_txt}, une valeur par {unite_temps}. Indicateur "
                      f"d'alerte : il ne decide pas du verdict.")
    s.append(f'<text x="{gauche - 70}" y="58" font-size="13.5" fill="#444444">'
             f'{escape(sous_titre)}</text>')

    # Legende : un modele par ligne, echantillon de trait, marqueur, moyennes
    # (les faits en base) et, pour les degres-jours, le verdict du module.
    def moyenne_txt(h, m):
        v = moyennes[h][m][0]
        texte = "non calculable" if v is None else f"{v}"
        verdict = verdicts.get(h, {}).get(m)
        return f"{texte} ({verdict})" if verdict else texte

    for i, m in enumerate(modeles):
        y = 86 + i * 22
        st = styles[m]
        s.append(trait(st, [(gauche - 70, y), (gauche - 30, y)]))
        s.append(marqueur(st, gauche - 50, y))
        texte = (f"{m} ({st['nom_trait']}) : moyenne {moyenne_txt(HORIZON_REF, m)} sur "
                 f"{periode[HORIZON_REF]}, {moyenne_txt(HORIZON_PROJ, m)} sur "
                 f"{periode[HORIZON_PROJ]}, en {unite}")
        s.append(f'<text x="{gauche - 20}" y="{y + 4.5}" font-size="13" fill="#1a1a1a">'
                 f'{escape(texte)}</text>')

    # Panneaux, graduations et grille.
    for h in (HORIZON_REF, HORIZON_PROJ):
        x0 = gauche if h == HORIZON_REF else gauche + panneau + ecart
        nom = "Reference" if h == HORIZON_REF else "Projection"
        s.append(f'<rect x="{x0:.1f}" y="{haut}" width="{panneau:.1f}" height="{bas - haut}" '
                 f'fill="#f7f7f7" stroke="#bbbbbb"/>')
        s.append(f'<text x="{x0 + panneau / 2:.1f}" y="{haut - 8}" font-size="14" '
                 f'font-weight="700" text-anchor="middle" fill="#1a1a1a">'
                 f'{nom} {periode[h]}</text>')
        for v in reperes:
            y = y_de(v)
            s.append(f'<line x1="{x0:.1f}" y1="{y:.1f}" x2="{x0 + panneau:.1f}" y2="{y:.1f}" '
                     f'stroke="#dddddd" stroke-width="1"/>')
        premiere = int(HORIZONS[h][0][:4])
        for annee in range(premiere, premiere + 10):
            x = x_de(h, annee)
            s.append(f'<line x1="{x:.1f}" y1="{bas}" x2="{x:.1f}" y2="{bas + 5}" stroke="#555555"/>')
            s.append(f'<text x="{x:.1f}" y="{bas + 20}" font-size="12" text-anchor="middle" '
                     f'fill="#333333">{annee}</text>')

    # Axe des ordonnees, avec l'unite lue dans le module.
    for v in reperes:
        s.append(f'<text x="{gauche - 8}" y="{y_de(v) + 4:.1f}" font-size="12" '
                 f'text-anchor="end" fill="#333333">{texte_nombre(v, pas)}</text>')
    ym = (haut + bas) / 2
    s.append(f'<text x="22" y="{ym:.1f}" font-size="13" text-anchor="middle" fill="#1a1a1a" '
             f'transform="rotate(-90 22 {ym:.1f})">En {escape(unite)}, par '
             f'{"campagne" if traverse else "annee"}</text>')
    axe_x = "Annee de debut de campagne" if traverse else "Annee"
    s.append(f'<text x="{largeur / 2:.1f}" y="{bas + 40}" font-size="13" text-anchor="middle" '
             f'fill="#1a1a1a">{axe_x}</text>')

    # Rupture : aucune donnee entre les deux periodes.
    xr = gauche + panneau + ecart / 2
    for dx in (-6, 6):
        s.append(f'<line x1="{xr + dx - 5:.1f}" y1="{bas + 7}" x2="{xr + dx + 5:.1f}" '
                 f'y2="{bas - 7}" stroke="#555555" stroke-width="1.6"/>')
    # Texte de la rupture : en haut ou en bas du vide, loin du seuil.
    y_texte = haut + 24 if seuil is None or y_de(seuil) > ym else bas - 72
    for i, ligne in enumerate(("2021", "a 2040 :", "pas de", "donnees")):
        s.append(f'<text x="{xr:.1f}" y="{y_texte + i * 16:.1f}" font-size="12" '
                 f'text-anchor="middle" fill="#666666">{ligne}</text>')

    # Seuil de la culture : ligne de reference pointillee, etiquetee avec sa
    # valeur dans le vide entre les panneaux, et rappelee dans la legende.
    if seuil is not None:
        y = y_de(seuil)
        for h in (HORIZON_REF, HORIZON_PROJ):
            x0 = gauche if h == HORIZON_REF else gauche + panneau + ecart
            s.append(f'<line x1="{x0:.1f}" y1="{y:.1f}" x2="{x0 + panneau:.1f}" y2="{y:.1f}" '
                     f'stroke="#222222" stroke-width="1.8" stroke-dasharray="2 3"/>')
        s.append(f'<text x="{xr:.1f}" y="{y - 6:.1f}" font-size="12.5" font-weight="700" '
                 f'text-anchor="middle" fill="#222222">seuil</text>')
        s.append(f'<text x="{xr:.1f}" y="{y + 15:.1f}" font-size="12.5" font-weight="700" '
                 f'text-anchor="middle" fill="#222222">{seuil}</text>')
        yl = 86 + len(modeles) * 22
        s.append(f'<line x1="{gauche - 70}" y1="{yl}" x2="{gauche - 30}" y2="{yl}" '
                 f'stroke="#222222" stroke-width="1.8" stroke-dasharray="2 3"/>')
        etiquette = (f"Seuil de maturite : {seuil} {unite}. Verdict : viable si la "
                     f"moyenne de la periode l'atteint, insuffisant sinon")
        s.append(f'<text x="{gauche - 20}" y="{yl + 4.5}" font-size="13" fill="#1a1a1a">'
                 f'{escape(etiquette)}</text>')

    # Courbes : une par modele et par horizon, jamais d'un panneau a l'autre.
    for h in (HORIZON_REF, HORIZON_PROJ):
        for m in modeles:
            pts = [(a, x_de(h, a), None if v is None else y_de(v)) for a, v in annuelles[h][m]]
            s.append(f'<g class="serie" data-horizon="{h}" data-modele="{m}">')
            for morceau in segments(pts):
                s.append(trait(styles[m], morceau))
            for _a, x, y in pts:
                if y is not None:
                    s.append(marqueur(styles[m], x, y))
            s.append("</g>")

    # Pied : source, scenario, nombre d'annees de chaque periode.
    compte = {h: sorted({sum(1 for _, v in annuelles[h][m] if v is not None) for m in modeles})
              for h in annuelles}
    nb = " ; ".join(f"{periode[h]} : {' ou '.join(str(n) for n in compte[h])} "
                   f"{'campagnes' if traverse else 'annees'} calculees par modele"
                   for h in (HORIZON_REF, HORIZON_PROJ))
    pied = [f"Source : {SOURCE}. Un seul scenario d'emissions, environ RCP 8.5 ; deux modeles "
            f"climatiques.",
            f"{nb}.",
            "Les annees 2021 a 2040 n'ont pas ete telechargees : rien ne relie les deux periodes.",
            "Calcul : indicateurs.py, equipe 9. Une annee non calculable n'a pas de point, "
            "jamais un zero. Une annee seule n'est pas une prevision."]
    notes = []
    if seuil is None:
        notes.append("Pas de ligne de seuil : le verdict ne repose que sur les degres-jours, "
                     "aucune quantite tolerable de cet indicateur n'est sourcee.")
    if traverse:
        notes.append(f"Campagne N : de {MOIS[debut - 1]} N a {MOIS[fin - 1]} N+1.")
    if notes:
        pied.append(" ".join(notes))
    for i, ligne in enumerate(pied):
        s.append(f'<text x="{gauche - 70}" y="{bas + 66 + i * 18}" font-size="12" '
                 f'fill="#444444">{escape(ligne)}</text>')

    s.append("</svg>")
    return "\n".join(s) + "\n"


# ---------------------------------------------------------------------------
# Ligne de commande.
# ---------------------------------------------------------------------------

def trouver_commune(communes, texte):
    for c in communes:
        if texte in (c["code_insee"], c["nom"]) or texte.lower() == c["nom"].lower():
            return c
    raise ValueError(f"commune inconnue : {texte}. Communes : "
                     f"{', '.join(c['nom'] for c in communes)}.")


def main(arguments=None):
    p = argparse.ArgumentParser(description="Courbes d'evolution annee par annee (issue #103).")
    p.add_argument("--commune", default="51454", help="code INSEE ou nom (defaut : Reims)")
    p.add_argument("--culture", default="VIGNE", choices=faits.CULTURES_TRAITEES)
    p.add_argument("--indicateur", default="gdd")
    p.add_argument("--sortie", default=DOSSIER_SORTIE, help="dossier des livrables")
    a = p.parse_args(arguments)

    communes = lire_communes()
    try:
        choisie = trouver_commune(communes, a.commune)
        fenetre(a.culture, a.indicateur)
    except ValueError as e:
        print(f"ERREUR : {e}", file=sys.stderr)
        return 2

    # Le CSV couvre toutes les communes et toutes les cultures qui ont une
    # fenetre pour cet indicateur ; le SVG, la commune et la culture choisies.
    cultures = [c for c in faits.CULTURES_TRAITEES if (c, a.indicateur) in ind.FENETRES]
    lignes, manquantes, series_choisie = [], [], None
    for commune in communes:
        series = charger(commune["code_insee"])
        if series is None:
            manquantes.append(commune)
            continue
        lignes += lignes_commune(commune, series, cultures, a.indicateur)
        if commune is choisie:
            series_choisie = series

    if manquantes:
        print("Exports manquants, communes ignorees :", file=sys.stderr)
        for c in manquantes:
            print(f"  {c['code_insee']} {c['nom']}", file=sys.stderr)
    if series_choisie is None:
        print(f"ERREUR : pas d'export pour {choisie['nom']} dans data/export/. "
              f"Aucun graphique produit.", file=sys.stderr)
        return 2

    chemin_csv = ecrire_csv(lignes, os.path.join(a.sortie, f"evolution-{a.indicateur}.csv"))

    annuelles, moyennes, verdicts, unite = {}, {}, {}, None
    for h, par_modele in series_choisie.items():
        annuelles[h], moyennes[h], verdicts[h] = {}, {}, {}
        for m, serie in par_modele.items():
            annuelles[h][m], unite = valeurs_annuelles(serie, a.culture, a.indicateur,
                                                       choisie["latitude"])
            valeur, _u, nb = valeur_indicateur(serie, a.culture, a.indicateur,
                                               choisie["latitude"])
            moyennes[h][m] = (valeur, nb)
            # Le verdict ne porte que sur les degres-jours (decision du 7/12).
            if a.indicateur == "gdd":
                verdicts[h][m] = ind.verdict(serie, a.culture, choisie["latitude"])[1]

    chemin_svg = os.path.join(a.sortie, f"evolution-{a.indicateur}.svg")
    with open(chemin_svg, "w", encoding="utf-8", newline="\n") as f:
        f.write(graphique(choisie, a.culture, a.indicateur, annuelles, moyennes, unite,
                          verdicts))

    print(f"{len(lignes)} lignes ecrites dans {chemin_csv}")
    print(f"Graphique {choisie['nom']} / {a.culture} / {a.indicateur} ecrit dans {chemin_svg}")
    for h in (HORIZON_REF, HORIZON_PROJ):
        for m in sorted(moyennes[h]):
            print(f"  {h:<15} {m:<14} moyenne en base {moyennes[h][m][0]} {unite} "
                  f"sur {moyennes[h][m][1]} annees")
    return 1 if manquantes else 0


if __name__ == "__main__":
    sys.exit(main())
