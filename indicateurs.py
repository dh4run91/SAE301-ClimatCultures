"""Module de calcul des indicateurs agroclimatiques.

SAE 3.01 Climat & Cultures, equipe 9, pole DATA.

Le module lit une serie climatique journaliere (un ou plusieurs modeles) et
calcule, pour chaque culture, les indicateurs definis dans FENETRES : degres-
jours, jours de gel, jours de stress thermique et bilan hydrique.

Les seuils et les fenetres reprennent exactement les tables Dim_Culture et
Fenetre_Calcul de la base (sql/02-insertion-dimensions.sql).
"""

import csv
import json
import math
import os
import sys
from datetime import date, datetime, timedelta


# (id_culture, indicateur) -> (mois_debut, mois_fin, seuil_specifique)
# Copie de la table Fenetre_Calcul. Un seuil a None renvoie a celui de CULTURES.
FENETRES = {
    ("BLE_TENDRE_H", "gdd"):             (10, 7, None),
    ("BLE_TENDRE_H", "gel"):             (3, 5, -4.0),
    ("BLE_TENDRE_H", "echaudage"):       (4, 6, None),
    ("BLE_TENDRE_H", "bilan_hydrique"):  (4, 10, None),
    ("MAIS_GRAIN",   "gdd"):             (4, 10, None),
    ("MAIS_GRAIN",   "gel"):             (9, 10, 0.0),
    ("MAIS_GRAIN",   "stress_thermique"):(7, 8, None),
    ("MAIS_GRAIN",   "bilan_hydrique"):  (4, 10, None),
    ("VIGNE",        "gdd"):             (4, 9, None),
    ("VIGNE",        "gel"):             (3, 5, -2.0),
    ("VIGNE",        "gel_dormance"):    (11, 2, -8.0),
    ("VIGNE",        "stress_thermique"):(7, 8, None),
    ("VIGNE",        "bilan_hydrique"):  (4, 10, None),
    ("TOURNESOL",    "gdd"):             (4, 9, None),
    ("TOURNESOL",    "gel"):             (4, 5, -1.0),
    ("TOURNESOL",    "stress_thermique"):(7, 8, None),
    ("TOURNESOL",    "bilan_hydrique"):  (4, 10, None),
}


# Seuils agronomiques des cultures du MVP, copie de Dim_Culture.
# op_gel et op_stress : sens de la comparaison au seuil, lus dans les sources
# (colonnes operateur_gel et operateur_stress de data/referentiel-cultures-v2.csv,
# issue #75). Ils ne sont pas dans Dim_Culture : le SQL ne les porte pas.
CULTURES = {
    "BLE_TENDRE_H": {"t_base": 0.0,  "t_plafond": None, "gel": -4.0, "stress": 30.0, "gdd_maturite": 2150,
                     "op_gel": "<",           "op_stress": ">"},
    "MAIS_GRAIN":   {"t_base": 6.0,  "t_plafond": 30.0, "gel":  0.0, "stress": 35.0, "gdd_maturite": 1600,
                     "op_gel": "<",           "op_stress": ">="},
    "VIGNE":        {"t_base": 10.0, "t_plafond": None, "gel": -2.0, "stress": 35.0, "gdd_maturite": 1300,
                     "op_gel": "indetermine", "op_stress": ">="},
    "TOURNESOL":    {"t_base": 6.0,  "t_plafond": None, "gel": -1.0, "stress": 34.0, "gdd_maturite": 1600,
                     "op_gel": "indetermine", "op_stress": "indetermine"},
}

# Les quatre sens de comparaison acceptes : jour compte si la valeur mesuree
# est (<, <=, >, >=) au seuil.
COMPARAISONS = {
    "<":  lambda valeur, seuil: valeur < seuil,
    "<=": lambda valeur, seuil: valeur <= seuil,
    ">":  lambda valeur, seuil: valeur > seuil,
    ">=": lambda valeur, seuil: valeur >= seuil,
}

# Sens employe quand la source ne le dit pas (operateur « indetermine »).
# Ce n'est pas un sens source : c'est le sens strict du guide du cours, choisi
# par coherence. Dans les deux cas c'est le sens le plus optimiste, qui compte
# le moins de jours : il ne vient pas d'un choix de prudence.
REPLI_GEL = "<"
REPLI_STRESS = ">"


def comparateur(operateur, repli):
    """Renvoie la fonction de comparaison correspondant a un operateur.

    « indetermine » donne le sens de repli. Tout autre texte que <, <=, > ou
    >= (case vide comprise) leve ValueError : un sens inconnu ne doit pas
    etre remplace en silence.
    """
    if operateur == "indetermine":
        operateur = repli
    if operateur not in COMPARAISONS:
        raise ValueError(f"operateur inconnu : {operateur!r}. "
                         f"Valeurs acceptees : {', '.join(COMPARAISONS)} ou indetermine.")
    return COMPARAISONS[operateur]


def en_float(valeur):
    """Convertit une case en float, ou renvoie None si elle est vide ou illisible."""
    try:
        return float(valeur)
    except (ValueError, TypeError):
        return None


def mois_de_fenetre(mois_debut, mois_fin):
    """Renvoie la liste des mois couverts par une fenetre, dans l'ordre.

    Une fenetre peut passer par decembre : (11, 2) donne [11, 12, 1, 2].
    """
    if mois_debut <= mois_fin:
        return list(range(mois_debut, mois_fin + 1))
    return list(range(mois_debut, 13)) + list(range(1, mois_fin + 1))


def dans_fenetre(mois, mois_debut, mois_fin):
    """Indique si un mois (1 a 12) tombe dans la fenetre [mois_debut, mois_fin].

    Une fenetre dont le debut est apres la fin, comme (10, 7), passe par
    decembre : elle couvre octobre a decembre puis janvier a juillet.
    """
    if mois_debut <= mois_fin:
        return mois_debut <= mois <= mois_fin
    return mois >= mois_debut or mois <= mois_fin


def filtrer(serie, mois_debut, mois_fin):
    """Garde uniquement les jours de la serie qui tombent dans la fenetre."""
    return [j for j in serie if dans_fenetre(j["date"].month, mois_debut, mois_fin)]


def avertir_si_annee_unique(serie, mois_debut, mois_fin, etiquette=""):
    """Avertit si une fenetre a cheval sur deux annees est calculee sur une seule.

    Sur une seule annee, une fenetre comme octobre-juillet melange la fin et le
    debut de la meme annee civile : ce n'est pas un cycle de culture reel.
    Renvoie True si un avertissement a ete emis.
    """
    if mois_debut <= mois_fin:
        return False
    annees = {j["date"].year for j in serie}
    if len(annees) < 2:
        print(f"  ATTENTION {etiquette}: fenetre {mois_debut}-{mois_fin} a cheval sur "
              f"deux annees, mais la serie n en couvre qu une ({annees.pop()}). "
              f"Aucune campagne complete, l indicateur sera non calculable.", file=sys.stderr)
        return True
    return False


def avertir_si_fenetre_non_couverte(serie, mois_debut, mois_fin, etiquette=""):
    """Avertit si des mois de la fenetre sont absents de la serie.

    Sans cet avertissement, une fenetre vide donne 0 degre-jour et un verdict
    « insuffisant », ce qui ressemble a un resultat alors que ce n'en est pas un.
    Renvoie True si un avertissement a ete emis.
    """
    presents = {j["date"].month for j in serie}
    manquants = [m for m in mois_de_fenetre(mois_debut, mois_fin) if m not in presents]
    if manquants:
        print(f"  ATTENTION {etiquette}: la serie ne couvre pas les mois "
              f"{', '.join(str(m) for m in manquants)} de la fenetre "
              f"{mois_debut}-{mois_fin}. Le resultat est incomplet.", file=sys.stderr)
        return True
    return False


def verifier_fenetres(serie, id_culture):
    """Emet, une seule fois par culture, les avertissements sur ses fenetres."""
    for (culture, nom), (debut, fin, _) in FENETRES.items():
        if culture != id_culture:
            continue
        etiquette = f"{id_culture} / {nom}"
        avertir_si_annee_unique(serie, debut, fin, etiquette)
        avertir_si_fenetre_non_couverte(serie, debut, fin, etiquette)


# Part minimale de jours renseignes dans une fenetre pour calculer un indicateur.
# Sous ce seuil, l'indicateur vaut None (non calculable), jamais 0.
#
# CHOIX D'EQUIPE : 80 %, plus strict que l'OMM en volume. WMO-No. 1203
# (2017), section 4.4.1 p. 7-8, ecarte une valeur mensuelle a partir de
# 11 jours manquants (environ 68 % de couverture sur 31 jours). Le 80 % de
# la section 4.4.2 de l'OMM concerne les annees, pas les jours : sans rapport.
#
# Limites connues :
#  - l'OMM ajoute un critere de 5 jours consecutifs manquants ou plus ; on ne
#    mesure qu'une proportion sur la fenetre, pas les trous d'affilee ;
#  - l'OMM ne calcule pas une somme s'il manque une seule observation ; on
#    applique le meme seuil aux sommes (pluie, degres-jours) et aux comptages ;
#  - la regle de l'OMM est mensuelle, la notre porte sur toute la fenetre.
COUVERTURE_MIN = 0.8

def part_renseignee(serie, champs, mois_debut, mois_fin):
    """Part des jours de la fenetre dont tous les champs donnes sont renseignes.

    Renvoie un nombre entre 0 et 1. Une fenetre sans aucun jour donne 0.0 :
    rien n'est renseigne, le resultat ne mesure rien.
    """
    jours = filtrer(serie, mois_debut, mois_fin)
    if not jours:
        return 0.0
    return sum(1 for j in jours if all(j[c] is not None for c in champs)) / len(jours)


def couverture_insuffisante(serie, champs, mois_debut, mois_fin, couverture_min):
    """Vrai si la part de jours renseignes passe sous couverture_min.

    Avec couverture_min a None, aucun controle : comportement historique.
    """
    if couverture_min is None:
        return False
    return part_renseignee(serie, champs, mois_debut, mois_fin) < couverture_min


def degres_jours(serie, t_base, t_plafond=None, mois_debut=1, mois_fin=12,
                 couverture_min=None):
    """Somme des degres-jours sur la fenetre.

    Contribution d'un jour : max((t_min + min(t_max, plafond)) / 2 - t_base, 0).
    Sans plafond, t_max est pris tel quel. Une journee froide ne retire jamais
    de degres-jours. Un jour dont t_min ou t_max manque est saute. Si la part
    de jours ayant les deux temperatures passe sous couverture_min, renvoie
    None. Resultat arrondi a 0,1.
    """
    if couverture_insuffisante(serie, ("t_min", "t_max"), mois_debut, mois_fin, couverture_min):
        return None
    total = 0.0
    for j in filtrer(serie, mois_debut, mois_fin):
        if j["t_min"] is None or j["t_max"] is None:
            continue
        tmax = j["t_max"] if t_plafond is None else min(j["t_max"], t_plafond)
        total += max((j["t_min"] + tmax) / 2.0 - t_base, 0.0)
    return round(total, 1)


def jours_de_gel(serie, seuil, mois_debut, mois_fin, operateur="<", couverture_min=None):
    """Nombre de jours de la fenetre ou t_min est au seuil dans le sens operateur.

    Par defaut le gel compte en strict : t_min < seuil. L'operateur (<, <=,
    ou indetermine, qui donne <) vient de CULTURES. Un jour sans t_min n'est
    pas compte ; sa t_max n'intervient pas ici. Si la part de jours ayant une
    t_min passe sous couverture_min, renvoie None : non calculable, pas 0.
    """
    if couverture_insuffisante(serie, ("t_min",), mois_debut, mois_fin, couverture_min):
        return None
    compte = comparateur(operateur, REPLI_GEL)
    return sum(1 for j in filtrer(serie, mois_debut, mois_fin)
               if j["t_min"] is not None and compte(j["t_min"], seuil))


def jours_echaudage(serie, seuil, mois_debut, mois_fin, operateur=">", couverture_min=None):
    """Nombre de jours de la fenetre ou t_max est au seuil dans le sens operateur.

    Par defaut le stress compte en strict : t_max > seuil. L'operateur (>, >=,
    ou indetermine, qui donne >) vient de CULTURES. Sert a la fois pour
    l'echaudage du ble et pour le stress thermique. Un jour sans t_max n'est
    pas compte ; sa t_min n'intervient pas ici. Si la part de jours ayant une
    t_max passe sous couverture_min, renvoie None : non calculable, pas 0.
    """
    if couverture_insuffisante(serie, ("t_max",), mois_debut, mois_fin, couverture_min):
        return None
    compte = comparateur(operateur, REPLI_STRESS)
    return sum(1 for j in filtrer(serie, mois_debut, mois_fin)
               if j["t_max"] is not None and compte(j["t_max"], seuil))


def cumul_precipitations(serie, mois_debut, mois_fin, couverture_min=None):
    """Cumul des precipitations de la fenetre, en mm, valeurs manquantes ignorees.

    Si la part de jours ayant une pluie renseignee passe sous couverture_min,
    renvoie None : un cumul sur trop peu de jours sous-estime la pluie.
    """
    if couverture_insuffisante(serie, ("precip",), mois_debut, mois_fin, couverture_min):
        return None
    return round(sum(j["precip"] for j in filtrer(serie, mois_debut, mois_fin)
                     if j["precip"] is not None), 1)


def rayonnement_extraterrestre(latitude_deg, jour_annee):
    """Rayonnement extraterrestre Ra en MJ/m2/jour (FAO-56, equation 21).

    latitude_deg : latitude en degres decimaux ; jour_annee : 1 a 366.
    """
    GSC = 0.0820
    phi = math.radians(latitude_deg)
    dr = 1 + 0.033 * math.cos(2 * math.pi * jour_annee / 365.0)
    delta = 0.409 * math.sin(2 * math.pi * jour_annee / 365.0 - 1.39)

    x = -math.tan(phi) * math.tan(delta)
    x = max(-1.0, min(1.0, x))
    omega = math.acos(x)

    return (24 * 60 / math.pi) * GSC * dr * (
        omega * math.sin(phi) * math.sin(delta)
        + math.cos(phi) * math.cos(delta) * math.sin(omega))


def et0_hargreaves(t_min, t_max, latitude_deg, jour_annee):
    """Evapotranspiration de reference ET0 en mm/jour (formule de Hargreaves).

    Ra est converti en mm d'eau equivalents (facteur 0,408). Renvoie None si
    une des deux temperatures manque, ou si t_max < t_min, ce qui signale une
    donnee incoherente.
    """
    if t_min is None or t_max is None:
        return None
    if t_max < t_min:
        return None
    ra_mm = rayonnement_extraterrestre(latitude_deg, jour_annee) * 0.408
    t_moy = (t_min + t_max) / 2.0
    return 0.0023 * (t_moy + 17.8) * math.sqrt(t_max - t_min) * ra_mm


def bilan_hydrique(serie, latitude_deg, mois_debut, mois_fin, couverture_min=None):
    """Bilan pluie moins ET0 sur la fenetre.

    Renvoie le triplet (bilan, pluie, et0) en mm, arrondis a 0,1. Une pluie
    manquante n'entre pas dans la somme : elle n'est pas lue comme un zero. Un
    jour dont une temperature manque garde sa pluie mais n'apporte pas d'ET0.
    Si la part de jours avec pluie, ou la part de jours avec les deux
    temperatures, passe sous couverture_min, renvoie (None, None, None).
    """
    if (couverture_insuffisante(serie, ("precip",), mois_debut, mois_fin, couverture_min)
            or couverture_insuffisante(serie, ("t_min", "t_max"), mois_debut, mois_fin,
                                       couverture_min)):
        return None, None, None
    pluie = et0 = 0.0
    for j in filtrer(serie, mois_debut, mois_fin):
        if j["precip"] is not None:
            pluie += j["precip"]
        e = et0_hargreaves(j["t_min"], j["t_max"], latitude_deg, j["date"].timetuple().tm_yday)
        if e is not None:
            et0 += e
    return round(pluie - et0, 1), round(pluie, 1), round(et0, 1)


def campagne(jour, mois_debut, mois_fin):
    """Annee de rattachement d'un jour pour une fenetre donnee.

    Fenetre normale (mois_debut <= mois_fin) : l'annee civile du jour.
    Fenetre qui traverse le 31 decembre, comme (11, 2) : le jour appartient a
    la campagne qui a commence. Novembre 2049 et fevrier 2050 sont tous deux
    dans la campagne 2049.
    """
    annee = jour.year
    if mois_debut > mois_fin and jour.month < mois_debut:
        return annee - 1
    return annee


def campagne_complete(annee, jours, mois_debut, mois_fin):
    """Vrai si la campagne contient le premier et le dernier jour de sa fenetre.

    Exemple pour (11, 2) et la campagne 2049 : il faut le 1er novembre 2049 et
    le 28 (ou 29) fevrier 2050. Sert a ecarter les campagnes coupees par le
    debut ou la fin de la serie.
    """
    premier = date(annee, mois_debut, 1)
    # Dernier jour de mois_fin dans l'annee suivante : la veille du 1er du mois
    # d'apres. Appelee seulement si mois_debut > mois_fin, donc mois_fin <= 11.
    dernier = date(annee + 1, mois_fin + 1, 1) - timedelta(days=1)
    dates = {j["date"] for j in jours}
    return premier in dates and dernier in dates


def par_annee(serie, mois_debut=1, mois_fin=12):
    """Decoupe une serie en {annee: jours}, les annees dans l'ordre.

    Fenetre normale (par defaut, janvier a decembre) : groupement par annee
    civile, sans autre controle.
    Fenetre qui traverse le 31 decembre : groupement par campagne (voir
    campagne()), et seules les campagnes completes sont gardees. Une campagne
    tronquee au debut ou a la fin de la serie disparait : elle n'entre ni dans
    la moyenne ni dans nb_annees.
    """
    annees = {}
    for j in serie:
        annees.setdefault(campagne(j["date"], mois_debut, mois_fin), []).append(j)
    if mois_debut > mois_fin:
        annees = {a: jours for a, jours in annees.items()
                  if campagne_complete(a, jours, mois_debut, mois_fin)}
    return dict(sorted(annees.items()))


def moyenne_sur_annees(serie, calcul, mois_debut=1, mois_fin=12):
    """Calcule un indicateur annee par annee, puis en fait la moyenne.

    calcul recoit les jours d'une seule annee et renvoie un nombre, ou None si
    l'annee n'est pas calculable (couverture insuffisante). Une annee None est
    ecartee de la moyenne et du compte. Dans une projection, une annee n'est
    pas une prevision : c'est une annee plausible parmi d'autres, seule la
    moyenne sur plusieurs annees a un sens.
    mois_debut et mois_fin sont ceux de la fenetre de l'indicateur : si elle
    traverse le 31 decembre, « annee » veut dire campagne complete (par_annee).
    Renvoie (moyenne arrondie a 0,1, nombre d'annees moyennees). Aucune annee
    calculable, ou serie vide : (None, 0), jamais 0.
    """
    groupes = par_annee(serie, mois_debut, mois_fin).values()
    valeurs = [v for v in (calcul(jours) for jours in groupes)
               if v is not None]
    if not valeurs:
        return None, 0
    return round(sum(valeurs) / len(valeurs), 1), len(valeurs)


def indicateurs_culture(serie, id_culture, latitude_deg, avertir=True):
    """Calcule tous les indicateurs d'une culture sur une serie.

    Renvoie une liste de quadruplets (indicateur, valeur, unite, nb_annees),
    dans l'ordre d'affichage. La valeur est la moyenne de l'indicateur calcule
    annee par annee, et nb_annees le nombre d'annees moyennees. Si avertir vaut True, les avertissements sur les fenetres
    sont emis ; main() les emet une seule fois par culture et passe False.
    """
    seuils = CULTURES[id_culture]
    faits = []

    if avertir:
        verifier_fenetres(serie, id_culture)

    def fenetre(nom):
        return FENETRES.get((id_culture, nom))

    f = fenetre("gdd")
    if f:
        valeur, n = moyenne_sur_annees(
            serie, lambda j: degres_jours(j, seuils["t_base"], seuils["t_plafond"], f[0], f[1],
                         COUVERTURE_MIN), f[0], f[1])
        faits.append(("gdd", valeur, "degres-jours", n))

    for nom in ("gel", "gel_dormance"):
        f = fenetre(nom)
        if f:
            seuil = f[2] if f[2] is not None else seuils["gel"]
            valeur, n = moyenne_sur_annees(
                serie, lambda j: jours_de_gel(j, seuil, f[0], f[1], seuils["op_gel"], COUVERTURE_MIN),
                f[0], f[1])
            faits.append((nom, valeur, "jours", n))

    for nom, cle in (("echaudage", "stress"), ("stress_thermique", "stress")):
        f = fenetre(nom)
        if f:
            seuil = f[2] if f[2] is not None else seuils[cle]
            valeur, n = moyenne_sur_annees(
                serie, lambda j: jours_echaudage(j, seuil, f[0], f[1], seuils["op_" + cle],
                                COUVERTURE_MIN), f[0], f[1])
            faits.append((nom, valeur, "jours", n))

    f = fenetre("bilan_hydrique")
    if f:
        for nom, rang, unite in (("bilan_hydrique", 0, "mm"),
                                 ("precipitations", 1, "mm"),
                                 ("et0_hargreaves", 2, "mm")):
            valeur, n = moyenne_sur_annees(
                serie, lambda j, r=rang: bilan_hydrique(j, latitude_deg, f[0], f[1], COUVERTURE_MIN)[r],
                f[0], f[1])
            faits.append((nom, valeur, unite, n))

    return faits


def verdict(serie, id_culture, latitude_deg):
    """Compare les degres-jours de la culture a ceux necessaires a maturite.

    Renvoie (gdd, "viable" ou "insuffisant"), ou (None, None) si la culture
    n'a pas de fenetre de degres-jours.
    """
    f = FENETRES.get((id_culture, "gdd"))
    if not f:
        return None, None
    s = CULTURES[id_culture]
    gdd, _ = moyenne_sur_annees(
        serie, lambda j: degres_jours(j, s["t_base"], s["t_plafond"], f[0], f[1], COUVERTURE_MIN),
        f[0], f[1])
    if gdd is None:
        return None, None
    return gdd, ("viable" if gdd >= s["gdd_maturite"] else "insuffisant")


def lire_json(chemin):
    """Lit la reponse JSON de l'API Open-Meteo Climate.

    Renvoie (series, latitude, altitude), ou series associe a chaque modele la
    liste de ses jours. Une temperature manquante devient None ; un jour
    n'est ignore que si t_min et t_max manquent toutes les deux.

    Leve ValueError si aucune cle temperature_2m_min_<modele> n'est trouvee :
    un dictionnaire vide passerait pour un resultat.
    """
    with open(chemin, encoding="utf-8") as f:
        d = json.load(f)
    jours = d["daily"]["time"]
    modeles = sorted({k.replace("temperature_2m_min_", "")
                      for k in d["daily"] if k.startswith("temperature_2m_min_")})
    if not modeles:
        raise ValueError(
            f"{chemin} : aucun modele trouve. Cles attendues : "
            f"temperature_2m_min_<modele> et temperature_2m_max_<modele>. "
            f"Cles presentes : {', '.join(sorted(d['daily']))}.")
    series = {}
    for m in modeles:
        s = []
        tmin, tmax = d["daily"][f"temperature_2m_min_{m}"], d["daily"][f"temperature_2m_max_{m}"]
        pr = d["daily"].get(f"precipitation_sum_{m}", [None] * len(jours))
        for i, jour in enumerate(jours):
            t_min, t_max = en_float(tmin[i]), en_float(tmax[i])
            if t_min is None and t_max is None:
                continue
            s.append({"date": datetime.strptime(jour, "%Y-%m-%d").date(),
                      "t_min": t_min, "t_max": t_max, "precip": pr[i]})
        series[m] = s
    return series, d.get("latitude"), d.get("elevation")


def lire_csv_contrat(chemin):
    """Lit un CSV au format du contrat d'interface DEV vers DATA.

    Separateur point-virgule, dates ISO, une case vide pour une valeur
    manquante. t_min et t_max sont lues separement : une temperature vide
    devient None. Une ligne n'est jamais jetee, meme si les deux
    temperatures manquent : le jour reste dans la serie pour qu'on puisse
    compter ce qui manque (controle de couverture). Une pluie vide devient
    None. Renvoie un dictionnaire modele -> jours tries par date.
    """
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        lignes = list(csv.DictReader(f, delimiter=";"))

    series = {}
    for l in lignes:
        m = l["id_modele"].strip()
        t_min, t_max = en_float(l["t_min"]), en_float(l["t_max"])
        precip = l.get("precip", "").strip()
        series.setdefault(m, []).append({
            "date": date.fromisoformat(l["date"].strip()),
            "t_min": t_min, "t_max": t_max,
            "precip": float(precip) if precip else None})

    for s in series.values():
        s.sort(key=lambda j: j["date"])
    return series


def format_contrat(chemin):
    """Indique si le fichier est au format du contrat (en-tete id_commune;...)."""
    with open(chemin, encoding="utf-8-sig") as f:
        return f.readline().strip().lower().startswith("id_commune;")


def lire_csv_openmeteo(chemin):
    """Lit un CSV exporte depuis le site Open-Meteo.

    Ce format a des lignes de metadonnees avant l'en-tete « time; », et des
    dates au format JJ/MM/AAAA. Renvoie (series, latitude, None).
    """
    with open(chemin, encoding="utf-8") as f:
        brut = f.read().splitlines()
    meta = brut[1].split(";")
    latitude = float(meta[0])
    i_entete = next(i for i, l in enumerate(brut) if l.startswith("time;"))
    entete = brut[i_entete].split(";")

    cols = {}
    for i, c in enumerate(entete):
        for prefixe, cle in (("temperature_2m_min_", "t_min"),
                             ("temperature_2m_max_", "t_max"),
                             ("precipitation_sum_", "precip")):
            if c.startswith(prefixe):
                modele = c[len(prefixe):].split(" ")[0]
                cols.setdefault(modele, {})[cle] = i

    series = {m: [] for m in cols}
    for ligne in brut[i_entete + 1:]:
        champs = ligne.split(";")
        if not champs or not champs[0].strip():
            continue
        d = datetime.strptime(champs[0], "%d/%m/%Y").date()
        for m, c in cols.items():
            series[m].append({"date": d,
                              "t_min": float(champs[c["t_min"]]),
                              "t_max": float(champs[c["t_max"]]),
                              "precip": float(champs[c["precip"]]) if "precip" in c else None})
    return series, latitude, None


DEFAUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "data", "test", "series-reims-2049-complete.csv")


def usage():
    """Affiche l'aide de la ligne de commande et renvoie le code de sortie 1."""
    print("Module de calcul des indicateurs agroclimatiques.")
    print("SAE 3.01 Climat & Cultures, equipe 9, pole DATA.")
    print()
    print("Usage :  python indicateurs.py [fichier] [latitude]")
    print()
    print("Sans argument, le jeu de test par defaut est utilise :")
    print("  " + DEFAUT)
    print()
    print("Trois formats sont acceptes, detectes automatiquement :")
    print("  - JSON renvoye par l API Open-Meteo Climate")
    print("  - CSV au format du contrat d interface DEV vers DATA")
    print("  - CSV exporte depuis le site Open-Meteo")
    print()
    print("La latitude ne sert qu au calcul de l ET0. Par defaut, Reims.")
    return 1


def main():
    """Point d'entree : lit le fichier, puis affiche les indicateurs par culture."""
    if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help", "/?"):
        return usage()

    if len(sys.argv) > 1:
        chemin = sys.argv[1]
    elif os.path.exists(DEFAUT):
        chemin = DEFAUT
        print("Aucun fichier indique, jeu de test par defaut.")
        print("Pour en traiter un autre : python indicateurs.py <fichier>")
        print()
    else:
        print("Aucun fichier indique, et le jeu de test est introuvable :")
        print("  " + DEFAUT)
        print()
        return usage()

    latitude_arg = float(sys.argv[2]) if len(sys.argv) > 2 else 49.2535

    try:
        if chemin.lower().endswith(".json"):
            series, latitude, altitude = lire_json(chemin)
        elif format_contrat(chemin):
            series, latitude, altitude = lire_csv_contrat(chemin), latitude_arg, None
        else:
            series, latitude, altitude = lire_csv_openmeteo(chemin)
    except ValueError as e:
        print(f"ERREUR : {e}", file=sys.stderr)
        return 1

    if not series:
        print(f"ERREUR : {chemin} ne contient aucune serie lisible. "
              f"Aucun indicateur n'est calcule.", file=sys.stderr)
        return 1

    print(f"Fichier   : {chemin}")
    print(f"Latitude  : {latitude}" + (f"   altitude de la maille : {altitude} m" if altitude else ""))
    for m, s in series.items():
        print(f"Modele    : {m:<16} {len(s)} jours, du {s[0]['date']} au {s[-1]['date']}")
    print()

    premiere = next(iter(series.values()))
    for id_culture in ("VIGNE", "BLE_TENDRE_H", "MAIS_GRAIN", "TOURNESOL"):
        # Les modeles couvrent les memes dates : un seul controle par culture.
        sys.stdout.flush()
        verifier_fenetres(premiere, id_culture)
        sys.stderr.flush()

        print(f"=== {id_culture} " + "=" * (56 - len(id_culture)))
        faits_premiere = indicateurs_culture(premiere, id_culture, latitude, avertir=False)
        noms = [f[0] for f in faits_premiere]
        print(f"Moyenne sur {max(f[3] for f in faits_premiere)} annee(s) au plus")
        entete = f"{'indicateur':<18}" + "".join(f"{m[:14]:>16}" for m in series)
        print(entete)
        print("-" * len(entete))
        par_modele = {m: dict((f[0], (f[1], f[2])) for f in
                              indicateurs_culture(s, id_culture, latitude, avertir=False))
                      for m, s in series.items()}
        for nom in noms:
            ligne = f"{nom:<18}"
            for m in series:
                v, u = par_modele[m][nom]
                texte = "n/c" if v is None else v   # non calculable, jamais 0
                ligne += f"{texte:>12} {u[:3]:<3}"
            print(ligne)
        v = {m: verdict(s, id_culture, latitude) for m, s in series.items()}
        print(f"{'verdict':<18}" + "".join(f"{(v[m][1] or 'n/c'):>16}" for m in series))
        print()

    print("Rappel : un seul scenario d emissions, environ RCP 8.5. Les modeles")
    print("sous-estiment le gel d un facteur 2 environ. Les ecarts entre modeles")
    print("se lisent comme une fourchette, jamais comme un chiffre unique.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
