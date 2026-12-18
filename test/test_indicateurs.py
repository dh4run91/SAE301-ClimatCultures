"""Verification automatique des valeurs attendues du jeu de test.

SAE 3.01 Climat & Cultures, equipe 9, pole DATA.

Ce script verifie que les fonctions de indicateurs.py retrouvent exactement
les valeurs annoncees dans data/test/README.md, ainsi que les chiffres cites
dans les commentaires des scripts SQL.

Lancement, depuis la racine du projet :

    python test/test_indicateurs.py

Le script fonctionne aussi avec pytest, s'il est installe :

    pytest test/
"""

import io
import json
import os
import subprocess
import sys
import tempfile
import copy
import csv
from contextlib import redirect_stderr
from datetime import date, timedelta

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)

import indicateurs as ind  # noqa: E402
import faits  # noqa: E402
import decalage as dec  # noqa: E402
import restitution  # noqa: E402
import qualite  # noqa: E402
import controle_seuils as cs  # noqa: E402

MARS = os.path.join(RACINE, "data", "test", "series-reims-mars-2049.csv")
ANNEE = os.path.join(RACINE, "data", "test", "series-reims-2049-complete.csv")
MANQUANTES = os.path.join(RACINE, "data", "test", "series-reims-2049-mars-valeurs-manquantes.csv")
ETE = os.path.join(RACINE, "data", "test", "series-reims-2049-ete-sans-gel.csv")
CORROMPUE = os.path.join(RACINE, "data", "test", "series-reims-2049-mars-corrompue.csv")
SERIES_PROPRES = [os.path.join(RACINE, "data", "test", n) for n in (
    "series-reims-mars-2049.csv", "series-reims-2049-mars-valeurs-manquantes.csv",
    "series-reims-2049-ete-sans-gel.csv", "series-reims-2049-complete.csv",
    "series-reims-2011-2020-reference.csv", "series-reims-2041-2050-projection.csv")]

MRI = "MRI_AGCM3_2_S"
CMCC = "CMCC_CM2_VHR4"

# Le README raisonne sur une fenetre mars a mai : tout l'extrait est retenu.
MARS_A_MAI = (3, 5)


def _mars():
    return ind.lire_csv_contrat(MARS)


def _annee():
    return ind.lire_csv_contrat(ANNEE)


def _manquantes():
    return ind.lire_csv_contrat(MANQUANTES)


def _ete():
    return ind.lire_csv_contrat(ETE)


def test_taille_des_jeux():
    """730 lignes pour l'annee, 62 pour mars, 62 pour mars a trous, 184 pour l'ete."""
    annee, mars, manquantes, ete = _annee(), _mars(), _manquantes(), _ete()
    assert len(annee[MRI]) == 365 and len(annee[CMCC]) == 365
    assert len(mars[MRI]) == 31 and len(mars[CMCC]) == 31
    assert len(manquantes[MRI]) == 31 and len(manquantes[CMCC]) == 31
    assert len(ete[MRI]) == 92 and len(ete[CMCC]) == 92


def test_jours_de_gel_selon_le_seuil():
    """README : 0 / 1 / 4 chez MRI et 0 / 0 / 0 chez CMCC."""
    s = _mars()
    attendu = {MRI: (0, 1, 4), CMCC: (0, 0, 0)}
    for modele, valeurs in attendu.items():
        obtenu = tuple(ind.jours_de_gel(s[modele], seuil, *MARS_A_MAI)
                       for seuil in (-4.0, -2.0, 0.0))
        assert obtenu == valeurs, (modele, obtenu, valeurs)


def test_degres_jours_selon_base_et_plafond():
    """README : ble base 0, mais base 6 plafond 30, vigne base 10."""
    s = _mars()
    attendu = {MRI: (218.6, 53.5, 7.7), CMCC: (291.5, 105.8, 24.3)}
    for modele, valeurs in attendu.items():
        obtenu = (ind.degres_jours(s[modele], 0.0, None, *MARS_A_MAI),
                  ind.degres_jours(s[modele], 6.0, 30.0, *MARS_A_MAI),
                  ind.degres_jours(s[modele], 10.0, None, *MARS_A_MAI))
        assert obtenu == valeurs, (modele, obtenu, valeurs)


def test_cumul_precipitations():
    """README : 72,6 mm chez MRI et 80,3 mm chez CMCC sur mars 2049."""
    s = _mars()
    assert ind.cumul_precipitations(s[MRI], *MARS_A_MAI) == 72.6
    assert ind.cumul_precipitations(s[CMCC], *MARS_A_MAI) == 80.3


def test_chiffres_cites_dans_le_sql():
    """Commentaires de 01-creation-base.sql et 02-insertion-dimensions.sql."""
    s = _annee()
    # 28 et 11 jours de gel sur l'annee entiere, dont 22 en janvier-fevrier chez MRI
    assert ind.jours_de_gel(s[MRI], 0.0, 1, 12) == 28
    assert ind.jours_de_gel(s[CMCC], 0.0, 1, 12) == 11
    assert ind.jours_de_gel(s[MRI], 0.0, 1, 2) == 22
    # Avec la fenetre du debourrement et son seuil, l'ecart tombe a 1 contre 0
    assert ind.jours_de_gel(s[MRI], -2.0, 3, 5) == 1
    assert ind.jours_de_gel(s[CMCC], -2.0, 3, 5) == 0
    # 16 et 28 jours au-dessus de 30 degres
    assert ind.jours_echaudage(s[MRI], 30.0, 1, 12) == 16
    assert ind.jours_echaudage(s[CMCC], 30.0, 1, 12) == 28


def test_aucun_jour_sous_moins_4_chez_cmcc():
    """Cas limite : CMCC n'a aucun jour a -4 degres ou moins sur l'annee 2049.

    Ce n'est pas une annee sans gel : le minimum de CMCC est -2,5 degres, donc
    a -2 il compte des jours. Le resultat depend du seuil autant que du modele.
    Le resultat attendu est l'entier 0, pas None : None signifierait « non
    calculable ».
    """
    s = _annee()
    assert ind.jours_de_gel(s[CMCC], -4.0, 1, 12) == 0
    faits = dict((nom, v) for nom, v, *_ in
                 ind.indicateurs_culture(s[CMCC], "BLE_TENDRE_H", 49.2535, avertir=False))
    assert faits["gel"] == 0 and faits["gel"] is not None


def test_valeur_manquante_jamais_lue_comme_zero():
    """Contrat d'interface : une case vide n'est jamais lue comme un zero.

    series-reims-2049-mars-valeurs-manquantes.csv reprend mars 2049 avec
    cinq cases videes chez MRI : t_max du 1er et du 5 mars, t_min du 3 et du
    4 mars, precip du 7 mars (19,16 dans l'export).
    """
    s = _manquantes()[MRI]
    jour = {j["date"].day: j for j in s}
    assert jour[7]["precip"] is None
    assert jour[1]["t_max"] is None and jour[5]["t_max"] is None
    assert jour[3]["t_min"] is None and jour[4]["t_min"] is None


def test_precipitation_vide_ignoree_dans_le_cumul():
    """La pluie vide du 7 mars n'entre pas dans le cumul : 72,6 - 19,16 = 53,4."""
    s = _manquantes()[MRI]
    assert ind.cumul_precipitations(s, *MARS_A_MAI) == 53.4


def test_tmax_vide_tmin_valide_compte_pour_le_gel():
    """1er mars : t_max vide mais t_min a -3,1. Le jour compte a -2 degres."""
    s = _manquantes()[MRI]
    assert ind.jours_de_gel(s, -2.0, *MARS_A_MAI) == 1


def test_tmin_vide_jamais_lue_comme_zero():
    """3 et 4 mars : t_min vide (0,4 dans l'export). Lue comme 0, le gel
    a 0 degre passerait de 4 a 6."""
    s = _manquantes()[MRI]
    assert ind.jours_de_gel(s, 0.0, *MARS_A_MAI) == 4


def test_modele_sans_lacune_intact():
    """CMCC n'a aucune case vide : toujours 0 jour de gel a 0 degre en mars."""
    s = _manquantes()[CMCC]
    assert ind.jours_de_gel(s, 0.0, *MARS_A_MAI) == 0


def test_fenetre_vide_zero_et_avertissement():
    """La serie d'ete ne couvre pas mars a mai : 0 jour, et un avertissement."""
    s = _ete()[MRI]
    tampon = io.StringIO()
    with redirect_stderr(tampon):
        averti = ind.avertir_si_fenetre_non_couverte(s, *MARS_A_MAI, "test")
    assert ind.jours_de_gel(s, 0.0, *MARS_A_MAI) == 0
    assert averti is True


def test_sans_controle_les_lacunes_restent_ignorees():
    """Sans couverture_min, le comportement historique est inchange.

    Remplace test_comportement_actuel_lacunes_a_corriger_j3 : le controle de
    couverture est arrive, ce test fige maintenant le seul cas ou il ne joue
    pas (couverture_min absent). Les jours incomplets sont ignores, sans signal.
    """
    s = _manquantes()[MRI]
    assert len(s) == 31
    assert ind.cumul_precipitations(s, *MARS_A_MAI) == 53.4
    assert ind.degres_jours(s, 0.0, None, *MARS_A_MAI) == 203.4


def test_parts_renseignees_du_fichier_a_lacunes():
    """MRI, mars : 31 jours. t_min vide 2 fois, t_max 2 fois, pluie 1 fois,
    et 4 jours n'ont pas leurs deux temperatures (1, 3, 4 et 5 mars)."""
    s = _manquantes()[MRI]
    assert abs(ind.part_renseignee(s, ("t_min",), *MARS_A_MAI) - 29 / 31) < 1e-9
    assert abs(ind.part_renseignee(s, ("t_max",), *MARS_A_MAI) - 29 / 31) < 1e-9
    assert abs(ind.part_renseignee(s, ("precip",), *MARS_A_MAI) - 30 / 31) < 1e-9
    assert abs(ind.part_renseignee(s, ("t_min", "t_max"), *MARS_A_MAI) - 27 / 31) < 1e-9


def test_pluie_couverture_96_8_pour_cent():
    """1 jour sans pluie sur 31 = 96,8 %. A 95 % le cumul est calcule, a 97 %
    il devient None."""
    s = _manquantes()[MRI]
    assert ind.cumul_precipitations(s, *MARS_A_MAI, couverture_min=0.95) == 53.4
    assert ind.cumul_precipitations(s, *MARS_A_MAI, couverture_min=0.97) is None


def test_gel_et_echaudage_sous_la_couverture_renvoient_none():
    """29 jours sur 31 ont une t_min (93,5 %) : calcule a 90 %, None a 95 %."""
    s = _manquantes()[MRI]
    assert ind.jours_de_gel(s, -2.0, *MARS_A_MAI, "<=", couverture_min=0.90) == 1
    assert ind.jours_de_gel(s, -2.0, *MARS_A_MAI, "<=", couverture_min=0.95) is None
    assert ind.jours_echaudage(s, 5.0, *MARS_A_MAI, ">", couverture_min=0.90) is not None
    assert ind.jours_echaudage(s, 5.0, *MARS_A_MAI, ">", couverture_min=0.95) is None


def test_bilan_sous_la_couverture_renvoie_trois_none():
    """27 jours sur 31 ont les deux temperatures (87,1 %) : le bilan est
    calcule a 80 %, et (None, None, None) a 90 %. La pluie, elle, est a 96,8 %."""
    s = _manquantes()[MRI]
    bilan, pluie, et0 = ind.bilan_hydrique(s, 49.2535, *MARS_A_MAI, couverture_min=0.80)
    assert None not in (bilan, pluie, et0) and pluie == 53.4
    assert ind.bilan_hydrique(s, 49.2535, *MARS_A_MAI, couverture_min=0.90) == (None, None, None)


def test_pluie_du_bilan_egale_au_cumul():
    """La pluie du bilan (53,4 = 72,6 - 19,16) est celle du cumul : la pluie
    vide du 7 mars n'y entre pas. Attention : ce test ne detecterait pas un
    retour de `or 0.0`, numeriquement equivalent a ignorer la case. Ce qui
    protege un bilan trop sec, c'est la couverture (test precedent)."""
    s = _manquantes()[MRI]
    assert ind.bilan_hydrique(s, 49.2535, *MARS_A_MAI)[1] == 53.4


def test_degres_jours_sous_la_couverture_renvoie_none():
    s = _manquantes()[MRI]
    assert ind.degres_jours(s, 0.0, None, *MARS_A_MAI, couverture_min=0.80) == 203.4
    assert ind.degres_jours(s, 0.0, None, *MARS_A_MAI, couverture_min=0.90) is None


def test_modele_sans_lacune_passe_la_couverture_totale():
    """CMCC n'a aucune case vide : couverture 100 %, rien ne devient None."""
    s = _manquantes()[CMCC]
    assert ind.jours_de_gel(s, 0.0, *MARS_A_MAI, "<", couverture_min=1.0) == 0
    assert ind.cumul_precipitations(s, *MARS_A_MAI, couverture_min=1.0) is not None


def test_fenetre_non_couverte_donne_none_dans_les_faits():
    """Juin a aout, fenetre mars a mai : sans controle le gel vaut 0 ; dans les
    faits (couverture_min actif) il vaut None, pas 0."""
    s = _ete()[MRI]
    assert ind.jours_de_gel(s, -2.0, *MARS_A_MAI) == 0
    faits = {nom: v for nom, v, *_ in ind.indicateurs_culture(s, "VIGNE", 49.2535, avertir=False)}
    assert faits["gel"] is None


def test_annee_non_calculable_ecartee_de_la_moyenne():
    """2041 complete (4 jours de gel), 2042 avec 4 t_min vides sur 5 : 2042
    passe sous la couverture et n'entre ni dans la moyenne ni dans nb_annees."""
    serie = (_jours_mars(2041, [-3.0, -3.0, -3.0, -3.0, 5.0])
             + _jours_mars(2042, [None, None, None, None, -3.0]))
    valeur, n = ind.moyenne_sur_annees(
        serie, lambda j: ind.jours_de_gel(j, -2.0, 3, 5, "<", couverture_min=0.8))
    assert (valeur, n) == (4.0, 1)
    valeur, n = ind.moyenne_sur_annees(
        _jours_mars(2042, [None] * 5), lambda j: ind.jours_de_gel(j, -2.0, 3, 5, "<", 0.8))
    assert (valeur, n) == (None, 0)


def test_lecteur_garde_la_ligne_sans_aucune_temperature():
    """Une ligne sans t_min ni t_max reste dans la serie, avec None : sans elle
    on ne peut pas compter ce qui manque."""
    with tempfile.TemporaryDirectory() as dossier:
        chemin = os.path.join(dossier, "trou.csv")
        with open(chemin, "w", encoding="utf-8") as f:
            f.write("id_commune;date;id_horizon;id_modele;t_min;t_max;t_moy;precip\n")
            f.write("51454;2049-03-01;PROJ_2041_2050;MRI_AGCM3_2_S;1.0;5.0;3.0;2.0\n")
            f.write("51454;2049-03-02;PROJ_2041_2050;MRI_AGCM3_2_S;;;;\n")
        s = ind.lire_csv_contrat(chemin)[MRI]
    assert len(s) == 2
    assert s[1]["t_min"] is None and s[1]["t_max"] is None and s[1]["precip"] is None


def test_lire_json_sans_modele_leve_une_erreur():
    """Cles sans suffixe de modele, comme dans le cache de DEV : erreur, pas {}.

    Le fichier est vide de donnees : seul le nom des cles compte ici.
    """
    daily = {"time": [], "temperature_2m_min": [], "temperature_2m_max": [],
             "temperature_2m_mean": [], "precipitation_sum": []}
    with tempfile.TemporaryDirectory() as dossier:
        chemin = os.path.join(dossier, "sans_suffixe.json")
        with open(chemin, "w", encoding="utf-8") as f:
            json.dump({"latitude": 49.3, "elevation": 94.0, "daily": daily}, f)
        try:
            ind.lire_json(chemin)
        except ValueError as e:
            assert "temperature_2m_min_<modele>" in str(e)
        else:
            assert False, "lire_json aurait du lever ValueError"


def test_main_serie_vide_message_et_pas_de_plantage():
    """Un CSV au format du contrat sans aucune ligne : code 1, message, pas de trace."""
    with tempfile.TemporaryDirectory() as dossier:
        chemin = os.path.join(dossier, "vide.csv")
        with open(chemin, "w", encoding="utf-8") as f:
            f.write("id_commune;date;id_horizon;id_modele;t_min;t_max;t_moy;precip\n")
        r = subprocess.run([sys.executable, os.path.join(RACINE, "indicateurs.py"), chemin],
                           capture_output=True, text=True)
    assert r.returncode == 1, r.returncode
    assert "aucune serie lisible" in r.stderr
    assert "Traceback" not in r.stderr


def test_fenetre_a_cheval_sur_deux_annees():
    """La fenetre (11, 2) couvre novembre, decembre, janvier et fevrier."""
    assert ind.mois_de_fenetre(11, 2) == [11, 12, 1, 2]
    assert ind.dans_fenetre(12, 11, 2) and ind.dans_fenetre(1, 11, 2)
    assert not ind.dans_fenetre(3, 11, 2)


def _jours_mars(annee, t_mins):
    """Une serie minimale : un jour de mars par valeur de t_min donnee."""
    from datetime import date
    return [{"date": date(annee, 3, i + 1), "t_min": tm, "t_max": 10.0, "precip": 1.0}
            for i, tm in enumerate(t_mins)]


def test_moyenne_sur_deux_annees_et_nb_annees():
    """4 jours de gel en 2041, 2 en 2042 : la moyenne est 3, sur 2 annees."""
    serie = (_jours_mars(2041, [-3.0, -3.0, -3.0, -3.0, 5.0])
             + _jours_mars(2042, [-3.0, -3.0, 5.0, 5.0, 5.0]))
    valeur, n = ind.moyenne_sur_annees(
        serie, lambda j: ind.jours_de_gel(j, -2.0, *MARS_A_MAI))
    assert (valeur, n) == (3.0, 2)


def test_une_seule_annee_valeur_inchangee_et_nb_annees_egal_1():
    """Jeu de test sur 2049 seule : la valeur ne change pas, nb_annees vaut 1."""
    s = _annee()[MRI]
    direct = ind.jours_de_gel(s, -2.0, 3, 5)
    valeur, n = ind.moyenne_sur_annees(s, lambda j: ind.jours_de_gel(j, -2.0, 3, 5))
    assert valeur == direct and n == 1
    faits = {nom: (v, u, nb) for nom, v, u, nb in
             ind.indicateurs_culture(s, "VIGNE", 49.2535, avertir=False)}
    assert faits["gel"][0] == ind.jours_de_gel(s, -2.0, 3, 5)
    # Novembre-fevrier sur 2049 seule : aucune campagne complete (issue #102).
    assert (faits["gel_dormance"][0], faits["gel_dormance"][2]) == (None, 0)
    assert all(nb == 1 for nom, (_, _, nb) in faits.items() if nom != "gel_dormance")


def test_serie_vide_non_calculable_pas_zero():
    """Aucune annee : None et 0 annee, jamais un 0 qui passerait pour un resultat."""
    assert ind.moyenne_sur_annees([], lambda j: 0) == (None, 0)


def _jours_en(mois, t_mins=None, t_maxs=None):
    """Une serie minimale de 2049 : un jour du mois donne par valeur."""
    from datetime import date
    valeurs = t_mins if t_mins is not None else t_maxs
    return [{"date": date(2049, mois, i + 1),
             "t_min": t_mins[i] if t_mins is not None else 5.0,
             "t_max": t_maxs[i] if t_maxs is not None else 10.0,
             "precip": 0.0} for i in range(len(valeurs))]


def test_gel_jour_pose_sur_le_seuil():
    """Un jour a exactement -4,0 : compte avec <=, pas avec <.

    Valeurs choisies a la main : -4,1 est sous le seuil, -4,0 est dessus,
    -3,9 et 0,0 sont au-dessus. Strict : 1 jour. Large : 2 jours.
    """
    s = _jours_en(3, t_mins=[-4.1, -4.0, -3.9, 0.0])
    assert ind.jours_de_gel(s, -4.0, *MARS_A_MAI) == 1
    assert ind.jours_de_gel(s, -4.0, *MARS_A_MAI, "<") == 1
    assert ind.jours_de_gel(s, -4.0, *MARS_A_MAI, "<=") == 2
    assert ind.jours_de_gel(s, -4.0, *MARS_A_MAI, "indetermine") == 1


def test_stress_jour_pose_sur_le_seuil():
    """Un jour a exactement 35,0 : compte avec >=, pas avec >.

    34,9 est sous le seuil, 35,0 est dessus, 35,1 est au-dessus. Strict : 1
    jour. Large : 2 jours.
    """
    s = _jours_en(7, t_maxs=[34.9, 35.0, 35.1])
    assert ind.jours_echaudage(s, 35.0, 7, 8) == 1
    assert ind.jours_echaudage(s, 35.0, 7, 8, ">") == 1
    assert ind.jours_echaudage(s, 35.0, 7, 8, ">=") == 2
    assert ind.jours_echaudage(s, 35.0, 7, 8, "indetermine") == 1


def test_operateur_inconnu_leve_une_erreur():
    """Un sens inconnu ou vide n'est jamais remplace en silence."""
    s = _jours_en(3, t_mins=[-5.0])
    for mauvais in ("=>", "", None, "egal"):
        for fonction in (ind.jours_de_gel, ind.jours_echaudage):
            try:
                fonction(s, 0.0, 3, 5, mauvais)
            except ValueError as e:
                assert "operateur inconnu" in str(e)
            else:
                assert False, f"{fonction.__name__} : {mauvais!r} aurait du lever ValueError"


def test_operateurs_des_cultures_dans_indicateurs_culture():
    """Chaque culture compte au bord de son seuil selon son operateur CULTURES.

    Un seul jour pose exactement sur le seuil, dans la fenetre de l'indicateur.
    Ble gel (<) et echaudage (>) : 0. Mais gel (<) : 0, mais stress (>=) : 1.
    Vigne gel (indetermine, donc <) : 0, vigne stress (>=) : 1.
    """
    def faits(serie, id_culture):
        return {nom: v for nom, v, *_ in
                ind.indicateurs_culture(serie, id_culture, 49.2535, avertir=False)}

    assert faits(_jours_en(3, t_mins=[-4.0]), "BLE_TENDRE_H")["gel"] == 0
    assert faits(_jours_en(5, t_maxs=[30.0]), "BLE_TENDRE_H")["echaudage"] == 0
    assert faits(_jours_en(9, t_mins=[0.0]), "MAIS_GRAIN")["gel"] == 0
    assert faits(_jours_en(7, t_maxs=[35.0]), "MAIS_GRAIN")["stress_thermique"] == 1
    assert faits(_jours_en(4, t_mins=[-2.0]), "VIGNE")["gel"] == 0
    assert faits(_jours_en(7, t_maxs=[35.0]), "VIGNE")["stress_thermique"] == 1


def test_operateurs_valides_pour_toutes_les_cultures():
    """op_gel et op_stress de CULTURES sont tous lisibles par comparateur()."""
    for id_culture, seuils in ind.CULTURES.items():
        ind.comparateur(seuils["op_gel"], ind.REPLI_GEL)
        ind.comparateur(seuils["op_stress"], ind.REPLI_STRESS)


# Fenetres qui traversent le 31 decembre (issue #102). Series synthetiques :
# le jeu de reference ne couvre que 2049, il ne contient aucune campagne
# complete. Toutes les valeurs attendues sont comptees a la main.

def _jours_du(debut, fin, t_min, t_max):
    """Une serie d'un jour par date, de debut a fin inclus, temperatures fixes."""
    from datetime import timedelta
    serie, d = [], debut
    while d <= fin:
        serie.append({"date": d, "t_min": t_min, "t_max": t_max, "precip": 0.0})
        d += timedelta(days=1)
    return serie


def test_campagne_rattache_au_debut():
    """Novembre 2049 et fevrier 2050 sont dans la campagne 2049. Fenetre
    normale : l'annee civile."""
    from datetime import date
    assert ind.campagne(date(2049, 11, 1), 11, 2) == 2049
    assert ind.campagne(date(2050, 2, 28), 11, 2) == 2049
    assert ind.campagne(date(2050, 2, 28), 3, 5) == 2050


def test_dix_annees_civiles_neuf_campagnes():
    """2041 a 2050, fenetre novembre-fevrier, t_min -10 tous les jours.

    Campagnes 2040 (janvier-fevrier 2041 seuls) et 2050 (novembre-decembre
    2050 seuls) tronquees : restent 2041 a 2049, soit 9.
    Gel sous -8 : 30 + 31 + 31 + 28 = 120 jours par campagne, 121 si fevrier
    a 29 jours (fevrier 2044 et 2048, campagnes 2043 et 2047).
    Moyenne : (9 x 120 + 2) / 9 = 1082 / 9 = 120,2.
    """
    from datetime import date
    serie = _jours_du(date(2041, 1, 1), date(2050, 12, 31), -10.0, 0.0)
    assert list(ind.par_annee(serie, 11, 2)) == list(range(2041, 2050))
    valeur, n = ind.moyenne_sur_annees(
        serie, lambda j: ind.jours_de_gel(j, -8.0, 11, 2), 11, 2)
    assert (valeur, n) == (120.2, 9)


def test_premiere_campagne_tronquee_ecartee():
    """Du 1er decembre 2048 au 28 fevrier 2050, t_min -10 tous les jours.

    Campagne 2048 sans novembre : ecartee. Campagne 2049 complete : 120 jours
    de gel (30 + 31 + 31 + 28). Si 2048 etait gardee (31 + 31 + 28 = 90), la
    moyenne tomberait a 105,0 sur 2 campagnes.
    """
    from datetime import date
    serie = _jours_du(date(2048, 12, 1), date(2050, 2, 28), -10.0, 0.0)
    valeur, n = ind.moyenne_sur_annees(
        serie, lambda j: ind.jours_de_gel(j, -8.0, 11, 2), 11, 2)
    assert (valeur, n) == (120.0, 1)


def test_fenetre_normale_groupee_par_annee_civile():
    """Mars-mai : rien ne change. Memes groupes qu'avant, et une annee qui
    n'a que 5 jours de mars n'est pas ecartee (pas de controle de completude).
    Memes chiffres que test_moyenne_sur_deux_annees_et_nb_annees."""
    serie = (_jours_mars(2041, [-3.0, -3.0, -3.0, -3.0, 5.0])
             + _jours_mars(2042, [-3.0, -3.0, 5.0, 5.0, 5.0]))
    assert ind.par_annee(serie, 3, 5) == ind.par_annee(serie)
    assert list(ind.par_annee(serie, 3, 5)) == [2041, 2042]
    valeur, n = ind.moyenne_sur_annees(
        serie, lambda j: ind.jours_de_gel(j, -2.0, 3, 5), 3, 5)
    assert (valeur, n) == (3.0, 2)


def test_ble_octobre_juillet_par_campagne():
    """Fenetre du ble, octobre a juillet, du 1er janvier 2048 au 31 decembre 2050.

    t_min = t_max = 1, base 0 : 1 degre-jour par jour. Campagnes 2047
    (janvier-juillet 2048) et 2050 (octobre-decembre 2050) tronquees.
    Restent 2048 et 2049 : octobre-decembre 92 jours + janvier-juillet 212
    jours (fevrier 2049 et 2050 a 28 jours) = 304 degres-jours chacune.
    """
    from datetime import date
    serie = _jours_du(date(2048, 1, 1), date(2050, 12, 31), 1.0, 1.0)
    valeur, n = ind.moyenne_sur_annees(
        serie, lambda j: ind.degres_jours(j, 0.0, None, 10, 7, ind.COUVERTURE_MIN), 10, 7)
    assert (valeur, n) == (304.0, 2)


# Tests de faits.py (issue #80). Perdus a la fusion des PR #90 et #91,
# repris du commit 1a78af9 et adaptes aux quadruplets de indicateurs_culture.

def _faits_annee():
    """Les faits du mais et de la vigne sur l'annee 2049, avertissements masques."""
    s = _annee()
    lignes = []
    with redirect_stderr(io.StringIO()):
        for culture in faits.CULTURES_TRAITEES:
            lignes += faits.calculer_faits("51454", culture, "PROJ_2041_2050", s, 49.2535)
    return lignes


def test_faits_50_lignes():
    """Mais 6, vigne 7, ble 6, tournesol 6 indicateurs, sur 2 modeles : 50 lignes."""
    assert len(_faits_annee()) == 50


def test_faits_gdd_ble_a_none():
    """Ble, une seule annee : fenetre gdd octobre-juillet sans campagne complete, NULL.

    Depuis #102, le gdd du ble est calcule par campagne (octobre a juillet).
    Sur la seule annee 2049, aucune campagne n'est complete : NULL, jamais 0.
    """
    lignes = [l for l in _faits_annee()
              if l["id_culture"] == "BLE_TENDRE_H" and l["indicateur"] == "gdd"]
    assert len(lignes) == 2
    for l in lignes:
        assert (l["valeur"], l["nb_annees"]) == (None, None), l


def test_seuils_ble_tournesol_96():
    """Seuils tranches au 03/12/2026 (#96), avec leurs sources dans sources-seuils.csv."""
    def calcul(serie, id_culture):
        return {nom: v for nom, v, *_ in
                ind.indicateurs_culture(serie, id_culture, 49.2535, avertir=False)}

    ble, tour = ind.CULTURES["BLE_TENDRE_H"], ind.CULTURES["TOURNESOL"]
    assert (ble["gdd_maturite"], ble["t_plafond"]) == (2800, 25.0)
    assert (tour["gel"], tour["stress"], tour["op_stress"]) == (-2.0, 31.0, ">")
    assert ind.FENETRES[("TOURNESOL", "gel")][2] == -2.0
    # 31 exactement ne compte pas (strict : "higher than 31 C"), 31.1 compte.
    assert calcul(_jours_en(7, t_maxs=[31.0]), "TOURNESOL")["stress_thermique"] == 0
    assert calcul(_jours_en(7, t_maxs=[31.1]), "TOURNESOL")["stress_thermique"] == 1


def test_faits_gel_dormance_vigne_a_none():
    """Fenetre novembre-fevrier, a cheval sur deux annees : NULL, jamais 0."""
    lignes = [l for l in _faits_annee() if l["indicateur"] == "gel_dormance"]
    assert len(lignes) == 2
    for l in lignes:
        assert l["valeur"] is None, l
        assert l["nb_annees"] is None, l


def test_faits_unites_viennent_du_module():
    """Chaque unite est celle que renvoie indicateurs_culture pour ce fait."""
    s = _annee()
    for l in _faits_annee():
        attendu = {nom: unite for nom, _, unite, _ in
                   ind.indicateurs_culture(s[l["id_modele"]], l["id_culture"],
                                           49.2535, avertir=False)}
        assert l["unite"] == attendu[l["indicateur"]], l


def test_faits_serie_de_deux_annees_nb_annees_du_module():
    """Serie 2048-2049 : acceptee, valeur et nb_annees sont ceux du module.

    Regression de la fusion des PR #90 et #91 : faits.py refusait toute serie
    de plus d'une annee et ecrivait nb_annees = 1 en dur.
    """
    s = _annee()[MRI]
    deux_ans = [dict(j, date=j["date"].replace(year=2048)) for j in s] + s
    for culture in faits.CULTURES_TRAITEES:
        with redirect_stderr(io.StringIO()):
            lignes = faits.calculer_faits("51454", culture, "PROJ_2041_2050",
                                          {MRI: deux_ans}, 49.2535)
        module = {nom: (v, nb) for nom, v, _, nb in
                  ind.indicateurs_culture(deux_ans, culture, 49.2535, avertir=False)}
        assert len(lignes) == len(module), (culture, len(lignes))
        for l in lignes:
            if l["indicateur"] == "gel_dormance":
                # Une seule campagne complete : novembre 2048 a fevrier 2049.
                # 0 jour sous -8 : lu dans le CSV, la t_min la plus basse de
                # MRI de novembre a fevrier est -7,3. Un vrai 0, pas None.
                assert (l["valeur"], l["nb_annees"]) == (0.0, 1), l
            elif culture == "BLE_TENDRE_H" and l["indicateur"] == "gdd":
                # Une seule campagne complete : octobre 2048 a juillet 2049.
                assert module["gdd"][1] == 1, l
                assert (l["valeur"], l["nb_annees"]) == module["gdd"], l
            else:
                assert module[l["indicateur"]][1] == 2, l
                assert (l["valeur"], l["nb_annees"]) == module[l["indicateur"]], l


# ---------------------------------------------------------------------------
# Reference 2011-2020 contre projection 2041-2050, sur donnees versionnees.
# Les deux series viennent du meme point (49.2535 / 4.0551), de la meme
# maille (104 m) et du meme jour d'export (3 decembre 2026). Les valeurs
# attendues ont ete recalculees a part, sans appeler indicateurs.py, voir
# data/test/README.md.
# ---------------------------------------------------------------------------

REFERENCE = os.path.join(RACINE, "data", "test", "series-reims-2011-2020-reference.csv")
PROJECTION = os.path.join(RACINE, "data", "test", "series-reims-2041-2050-projection.csv")
LATITUDE_REIMS = 49.2535

# (culture, indicateur du module) -> nom court utilise dans les tableaux
INDICATEURS_COMPARES = (
    ("MAIS_GRAIN", "gdd"), ("MAIS_GRAIN", "gel"), ("MAIS_GRAIN", "stress_thermique"),
    ("MAIS_GRAIN", "precipitations"),
    ("VIGNE", "gdd"), ("VIGNE", "gel"), ("VIGNE", "stress_thermique"),
)

# Valeur moyenne sur 10 ans, dans l'ordre de INDICATEURS_COMPARES.
ATTENDU_REFERENCE = {
    MRI:  (1954.5, 0.0, 2.2, 421.8, 1120.5, 1.1, 2.2),
    CMCC: (2031.6, 0.1, 1.1, 406.2, 1211.8, 2.9, 1.1),
}
ATTENDU_PROJECTION = {
    MRI:  (2226.0, 0.2, 2.9, 420.7, 1332.1, 0.7, 2.9),
    CMCC: (2365.5, 0.0, 4.3, 403.7, 1481.2, 0.4, 4.3),
}
# Les degres-jours et la pluie sont arrondis par annee puis moyennes par le
# module : la derniere decimale peut bouger de 0,1 sur un cas pose a mi-chemin
# (2031,645 donne 2031,7 dans le module). Les comptages de jours sont exacts.
TOLERANCE = {"gdd": 0.1, "precipitations": 0.1}

# Gel de dormance de la vigne, moyenne sur 9 campagnes completes (novembre a
# fevrier, sous -8 degres) : voir le README.
ATTENDU_GEL_DORMANCE = {
    ("reference", MRI): 1.4, ("reference", CMCC): 0.3,
    ("projection", MRI): 0.6, ("projection", CMCC): 0.0,
}


def _dix_ans(chemin):
    return ind.lire_csv_contrat(chemin)


def _indicateurs_compares(serie):
    """Renvoie [(valeur, nb_annees)] dans l'ordre de INDICATEURS_COMPARES."""
    resultat = []
    for culture, nom in INDICATEURS_COMPARES:
        faits_culture = {n: (v, nb) for n, v, _, nb in
                         ind.indicateurs_culture(serie, culture, LATITUDE_REIMS, avertir=False)}
        resultat.append(faits_culture[nom])
    return resultat


def test_series_dix_ans_taille_et_horizons():
    """Reference : 3653 jours par modele (trois 29 fevrier). Projection : 3652."""
    for chemin, jours, premier, dernier, horizon in (
            (REFERENCE, 3653, "2011-01-01", "2020-12-31", "REF_2011_2020"),
            (PROJECTION, 3652, "2041-01-01", "2050-12-31", "PROJ_2041_2050")):
        s = _dix_ans(chemin)
        for modele in (MRI, CMCC):
            assert len(s[modele]) == jours, (chemin, modele, len(s[modele]))
            assert s[modele][0]["date"].isoformat() == premier
            assert s[modele][-1]["date"].isoformat() == dernier
            # aucune case vide : couverture totale
            assert all(j["t_min"] is not None and j["t_max"] is not None
                       and j["precip"] is not None for j in s[modele])
        with open(chemin, encoding="utf-8") as f:
            horizons = {l.split(";")[2] for l in f.read().splitlines()[1:]}
        assert horizons == {horizon}, horizons


def test_reference_valeurs_attendues():
    """Maïs et vigne sur la reference 2011-2020, 10 annees moyennees."""
    s = _dix_ans(REFERENCE)
    for modele, attendu in ATTENDU_REFERENCE.items():
        obtenu = _indicateurs_compares(s[modele])
        for (culture, nom), (v, nb), a in zip(INDICATEURS_COMPARES, obtenu, attendu):
            assert nb == 10, (modele, culture, nom, nb)
            assert abs(v - a) <= TOLERANCE.get(nom, 1e-9) + 1e-9, (modele, culture, nom, v, a)


def test_projection_valeurs_attendues():
    """Maïs et vigne sur la projection 2041-2050, 10 annees moyennees."""
    s = _dix_ans(PROJECTION)
    for modele, attendu in ATTENDU_PROJECTION.items():
        obtenu = _indicateurs_compares(s[modele])
        for (culture, nom), (v, nb), a in zip(INDICATEURS_COMPARES, obtenu, attendu):
            assert nb == 10, (modele, culture, nom, nb)
            assert abs(v - a) <= TOLERANCE.get(nom, 1e-9) + 1e-9, (modele, culture, nom, v, a)


def test_comparaison_reference_contre_projection():
    """Les deux horizons se comparent, et le sens des ecarts est coherent.

    Projection moins reference, pour chaque modele : plus de degres-jours (le
    climat se rechauffe), moins de gel de printemps pour la vigne, plus de
    jours de stress thermique pour le maire. Les ecarts en degres-jours
    valent environ +270 a +335 pour le mais et +210 a +270 pour la vigne.
    """
    ref, proj = _dix_ans(REFERENCE), _dix_ans(PROJECTION)
    position = {cle: i for i, cle in enumerate(INDICATEURS_COMPARES)}
    for modele in (MRI, CMCC):
        r = _indicateurs_compares(ref[modele])
        p = _indicateurs_compares(proj[modele])
        ecart = lambda cle: p[position[cle]][0] - r[position[cle]][0]
        assert 250 <= ecart(("MAIS_GRAIN", "gdd")) <= 350, ecart(("MAIS_GRAIN", "gdd"))
        assert 200 <= ecart(("VIGNE", "gdd")) <= 300, ecart(("VIGNE", "gdd"))
        assert ecart(("VIGNE", "gel")) < 0, ecart(("VIGNE", "gel"))
        assert ecart(("MAIS_GRAIN", "stress_thermique")) > 0
        # le verdict de maturite du mais ne change pas : il est deja viable
        assert ind.verdict(ref[modele], "MAIS_GRAIN", LATITUDE_REIMS)[1] == "viable"
        assert ind.verdict(proj[modele], "MAIS_GRAIN", LATITUDE_REIMS)[1] == "viable"


def test_gel_dormance_neuf_campagnes_sur_dix_ans():
    """La fenetre de novembre a fevrier donne 9 campagnes completes, pas 10.

    La serie finit le 31 decembre : la campagne de l'automne 2020 (ou 2050)
    n'a ni janvier ni fevrier, elle est ecartee (issue #102). Sur une seule
    annee, ce fait serait NULL ; sur dix ans, il est calculable.
    """
    for horizon, chemin in (("reference", REFERENCE), ("projection", PROJECTION)):
        s = _dix_ans(chemin)
        for modele in (MRI, CMCC):
            vigne = {n: (v, nb) for n, v, _, nb in
                     ind.indicateurs_culture(s[modele], "VIGNE", LATITUDE_REIMS, avertir=False)}
            valeur, nb = vigne["gel_dormance"]
            assert nb == 9, (horizon, modele, nb)
            assert abs(valeur - ATTENDU_GEL_DORMANCE[(horizon, modele)]) < 1e-9, (horizon, modele, valeur)


def test_faits_de_l_horizon_de_reference():
    """L'horizon REF_2011_2020 donne 50 faits (4 cultures), tous calculables sur dix ans."""
    s = _dix_ans(REFERENCE)
    for culture in faits.CULTURES_TRAITEES:
        with redirect_stderr(io.StringIO()):
            lignes = faits.calculer_faits("51454", culture, "REF_2011_2020", s, LATITUDE_REIMS)
        assert all(l["id_horizon"] == "REF_2011_2020" for l in lignes)
        assert all(l["valeur"] is not None and l["nb_annees"] in (9, 10) for l in lignes), lignes
    total = sum(len(faits.calculer_faits("51454", c, "REF_2011_2020", s, LATITUDE_REIMS))
                for c in faits.CULTURES_TRAITEES)
    assert total == 50, total


def test_chaine_data_sans_dependance_a_installer():
    """La chaine de calcul s'importe sans requests, flask ni connecteur MySQL.

    Le README promet qu'il n'y a rien a installer pour cette suite. decalage.py
    a d'abord importe exporter_communes.py, qui tire dev/client_openmeteo.py et
    donc requests : le referentiel partage existe pour casser ce lien. Ce test
    empeche de le refaire.
    """
    code = ("import sys; import decalage, faits, indicateurs, referentiel; "
            "tiers = sorted(n for n in sys.modules if n.split('.')[0] in "
            "('requests', 'urllib3', 'flask', 'dotenv', 'mysql', 'pymysql')); "
            "print(','.join(tiers))")
    r = subprocess.run([sys.executable, "-c", code], cwd=RACINE,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "", f"modules tiers charges : {r.stdout.strip()}"


def test_restitution_ecart_absent_s_ecrit_en_mots():
    """Un ecart au seuil absent ne passe pas dans un format :+.1f.

    restitution.py etait le seul script sans test, et c'est celui ou le verdict
    sur NULL etait faux. SQL_GDD distingue maintenant le non calculable ; le
    rapport doit le distinguer aussi, sinon il leve une TypeError au lieu
    d'afficher.
    """
    assert restitution.ecart_lisible(None) == "non calculable"
    assert restitution.ecart_lisible(32.1) == "+32.1"
    assert "CASE WHEN f.valeur IS NULL THEN 'non calculable'" in restitution.SQL_GDD


def test_restitution_gel_a_la_main_compare_une_moyenne_sur_dix_ans():
    """La verification relit le fichier de l'horizon affiche, pas 2049 seule.

    Issue #117 : la base stocke une moyenne sur dix ans (0.4 chez CMCC, 0.7
    chez MRI, sql/05). Comparer un comptage d'une seule annee a cette moyenne
    ne pouvait que conclure au desaccord. Fenetre mars a mai : une annee
    civile est une campagne, la moyenne est une simple division.
    """
    assert restitution.CSV_TEST.endswith("series-reims-2041-2050-projection.csv")
    assert faits.HORIZON_DEFAUT == "PROJ_2041_2050"
    jours, egal, annees = restitution.gel_a_la_main(restitution.CSV_TEST)
    assert annees == {"CMCC_CM2_VHR4": 10, "MRI_AGCM3_2_S": 10}
    assert len(jours["CMCC_CM2_VHR4"]) == 4 and len(jours["MRI_AGCM3_2_S"]) == 7
    # 2046-03-09, CMCC, t_min -2,0 : seul jour au seuil exact sur la fenetre.
    assert egal == 1
    # La date donnee pour findstr et grep est bien dans le fichier.
    with open(restitution.CSV_TEST, encoding="utf-8") as f:
        assert "51454;2047-03-17;PROJ_2041_2050;MRI_AGCM3_2_S;-3.8" in f.read()


def test_restitution_recit_suit_les_verdicts():
    """Le recit ne dit plus en dur que le verdict s'inverse (issue #117).

    Reims, vigne, 2041-2050 : viable chez les deux modeles. Lille : CMCC
    viable, MRI insuffisant. Les verdicts viennent de SQL_GDD, le recit les
    reprend sans recalculer.
    """
    reims = [("VIGNE", "MRI_AGCM3_2_S", 1332.1, 1300, 32.1, "viable"),
             ("VIGNE", "CMCC_CM2_VHR4", 1481.2, 1300, 181.2, "viable")]
    texte = restitution.recit_verdicts(reims)
    assert "viable chez les deux modeles" in texte
    assert "s'inverse" not in texte
    lille = [("VIGNE", "MRI_AGCM3_2_S", 1190.9, 1300, -109.1, "insuffisant"),
             ("VIGNE", "CMCC_CM2_VHR4", 1300.9, 1300, 0.9, "viable")]
    assert "s'inverse" in restitution.recit_verdicts(lille)
    # Un modele non calculable ou absent : pas de recit plutot qu'un faux.
    assert restitution.recit_verdicts([reims[0], reims[1][:4] + (None, "non calculable")]) == ""
    assert restitution.recit_verdicts(reims[:1]) == ""


def test_decalage_classe_les_quatre_cas_de_l_issue():
    """Les quatre classes demandees par l'issue #106 sortent des deux verdicts."""
    assert dec.classer("insuffisant", "viable") == "devient viable"
    assert dec.classer("viable", "viable") == "reste viable"
    assert dec.classer("viable", "insuffisant") == "cesse d'etre viable"
    assert dec.classer("insuffisant", "insuffisant") == "reste non viable"


def test_decalage_un_gdd_non_calculable_n_est_jamais_non_viable():
    """Un verdict absent donne « non calculable », pas un verdict negatif.

    C'est le piege de restitution.py : en SQL, NULL >= seuil est inconnu et le
    CASE tombe dans le ELSE, donc une valeur non calculable s'affiche comme
    insuffisante. Ici elle est classee a part, dans les deux sens.
    """
    assert dec.classer(None, "viable") == dec.NON_CALCULABLE
    assert dec.classer("viable", None) == dec.NON_CALCULABLE
    assert dec.classer(None, None) == dec.NON_CALCULABLE


def test_decalage_un_seul_modele_ne_suffit_pas():
    """Un decalage annonce par un seul modele est marque discordant."""
    assert dec.concordance(["devient viable", "devient viable"]) == "concordant"
    assert dec.concordance(["devient viable", "reste non viable"]) == "discordant"


def test_decalage_vigne_a_reims_devient_viable():
    """Le livrable de l'issue #106 : une commune ou une culture change de verdict.

    La vigne a Reims passe sous le seuil de 1300 degres-jours a maturite sur
    2011-2020 et le depasse sur 2041-2050, avec les deux modeles. Les valeurs
    sont celles des series versionnees de data/test/, pas d'un export local.
    """
    commune = {"code_insee": "51454", "nom": "Reims", "latitude": LATITUDE_REIMS}
    with redirect_stderr(io.StringIO()):
        lignes = dec.comparer_commune(commune, _dix_ans(REFERENCE), _dix_ans(PROJECTION))

    vigne = [l for l in lignes if l["id_culture"] == "VIGNE"]
    assert len(vigne) == 2, vigne
    for l in vigne:
        assert l["seuil_gdd"] == 1300, l
        assert l["verdict_ref"] == "insuffisant", l
        assert l["verdict_proj"] == "viable", l
        assert l["classement"] == "devient viable", l
        assert l["concordance"] == "concordant", l
        assert l["gdd_ref"] < 1300 <= l["gdd_proj"], l
        assert l["nb_annees_ref"] == 10 and l["nb_annees_proj"] == 10, l

    autres = {l["classement"] for l in lignes if l["id_culture"] != "VIGNE"}
    assert autres == {"reste viable"}, autres


def test_decalage_les_alertes_suivent_les_fenetres_de_la_culture():
    """Une culture sans fenetre d'alerte laisse la case vide, jamais un zero.

    Le ble tendre a un echaudage et pas de stress thermique, la vigne seule a
    un gel de dormance : c'est indicateurs.FENETRES qui en decide.
    """
    commune = {"code_insee": "51454", "nom": "Reims", "latitude": LATITUDE_REIMS}
    with redirect_stderr(io.StringIO()):
        lignes = dec.comparer_commune(commune, _dix_ans(REFERENCE), _dix_ans(PROJECTION))
    par_culture = {l["id_culture"]: l for l in lignes if l["id_modele"] == MRI}

    ble = par_culture["BLE_TENDRE_H"]
    assert ble["stress_proj"] is None, ble
    assert ble["echaudage_proj"] is not None, ble

    vigne = par_culture["VIGNE"]
    assert vigne["gel_dormance_proj"] is not None, vigne
    assert par_culture["MAIS_GRAIN"]["gel_dormance_proj"] is None, par_culture["MAIS_GRAIN"]
# ---------------------------------------------------------------------------
# Controle des valeurs presentes mais fausses (qualite.py).
# data/test/series-reims-2049-mars-corrompue.csv : mars 2049, MRI alteree a
# sept endroits, CMCC intacte. Voir data/test/README.md.
# ---------------------------------------------------------------------------

def _jour(numero, t_min=5.0, t_max=10.0, precip=0.0):
    return {"date": date(2049, 3, 1) + timedelta(days=numero - 1),
            "t_min": t_min, "t_max": t_max, "precip": precip}


def _resume(anomalies):
    """Liste (type, premier jour, dernier jour, action), jours de mars 2049."""
    return [(a["type"], a["date"].day, a["date_fin"].day, a["action"]) for a in anomalies]


def test_series_versionnees_propres_aucune_anomalie():
    """Les six fichiers propres ne declenchent rien : pas de fausse alerte."""
    for chemin in SERIES_PROPRES:
        for modele, serie in ind.lire_csv_contrat(chemin).items():
            corrigee, anomalies = qualite.controler(serie)
            assert anomalies == [], (os.path.basename(chemin), modele, anomalies[:2])
            assert corrigee == serie, (os.path.basename(chemin), modele)


def test_serie_corrompue_les_sept_anomalies_sont_detectees():
    """La serie volontairement corrompue est detectee, anomalie par anomalie."""
    s = ind.lire_csv_contrat(CORROMPUE)
    _, anomalies = qualite.controler(s[MRI])
    assert _resume(anomalies) == [
        ("t_min_superieure_t_max", 4, 4, "ecarte"),      # 11.4 > 8.4
        ("temperature_hors_bornes", 9, 9, "ecarte"),     # t_max = 99.9
        ("temperature_hors_bornes", 12, 12, "ecarte"),   # t_min = -999.0
        ("pluie_hors_bornes", 15, 15, "ecarte"),         # precip = -5.00
        ("serie_constante", 17, 21, "ecarte"),           # 5 jours a 5.0 / 10.2
        ("saut", 28, 28, "signale"),                     # t_max 11.0 -> 45.0
        ("saut", 29, 29, "signale"),                     # t_max 45.0 -> 15.8
    ], _resume(anomalies)
    _, anomalies_cmcc = qualite.controler(s[CMCC])
    assert anomalies_cmcc == [], anomalies_cmcc


def test_valeurs_ecartees_valent_none_et_la_serie_d_entree_reste_intacte():
    s = ind.lire_csv_contrat(CORROMPUE)
    avant = [dict(j) for j in s[MRI]]
    corrigee, _ = qualite.controler(s[MRI])
    assert s[MRI] == avant, "controler ne doit pas modifier la serie d'entree"
    par_jour = {j["date"].day: j for j in corrigee}
    assert par_jour[4]["t_min"] is None and par_jour[4]["t_max"] is None   # inversion : les deux
    assert par_jour[9]["t_max"] is None and par_jour[9]["t_min"] == 6.7    # seule la t_max
    assert par_jour[12]["t_min"] is None and par_jour[12]["t_max"] == 14.2
    assert par_jour[15]["precip"] is None and par_jour[15]["t_min"] == 1.4
    for n in range(17, 22):
        assert par_jour[n]["t_min"] is None and par_jour[n]["t_max"] is None, n
    assert par_jour[28]["t_max"] == 45.0, "un saut est signale, la valeur est gardee"


def test_valeur_ecartee_ne_compte_pas_comme_jour_de_gel():
    """Le -999 compte comme gel sans controle, jamais apres.

    Mars 2049, MRI corrompue, t_min < 0 : 1er mars (-3,1), 12 mars (-999,
    fausse) et 22 mars (-0,5). Les 20 et 21 mars, vrais jours de gel, ont ete
    remplaces par la serie constante : eux aussi sont ecartes.
    """
    brute = ind.lire_csv_contrat(CORROMPUE)[MRI]
    corrigee, _ = qualite.controler(brute)
    assert ind.jours_de_gel(brute, 0.0, 3, 3) == 3
    assert ind.jours_de_gel(corrigee, 0.0, 3, 3) == 2


def test_jours_ecartes_comptent_comme_manquants_pour_la_couverture():
    """7 jours sans t_min sur 31 : 77,4 % de couverture, sous les 80 %."""
    brute = ind.lire_csv_contrat(CORROMPUE)[MRI]
    corrigee, _ = qualite.controler(brute)
    assert ind.part_renseignee(brute, ("t_min",), 3, 3) == 1.0
    assert abs(ind.part_renseignee(corrigee, ("t_min",), 3, 3) - 24 / 31) < 1e-9
    assert ind.jours_de_gel(brute, 0.0, 3, 3, couverture_min=0.8) == 3
    assert ind.jours_de_gel(corrigee, 0.0, 3, 3, couverture_min=0.8) is None


def test_calculer_faits_ecarte_la_valeur_fausse_avant_le_calcul():
    """Un -999 isole au printemps ne change pas le gel de la vigne dans les faits."""
    propre = _annee()
    sale = {m: [dict(j) for j in s] for m, s in propre.items()}
    jour = next(j for j in sale[MRI] if j["date"] == date(2049, 4, 10))
    assert jour["t_min"] > -2.0
    jour["t_min"] = -999.0

    def gel(series):
        with redirect_stderr(io.StringIO()):
            lignes = faits.calculer_faits("51454", "VIGNE", "PROJ_2041_2050", series, 49.2535)
        return next(l["valeur"] for l in lignes
                    if l["id_modele"] == MRI and l["indicateur"] == "gel")

    brut = ind.indicateurs_culture(sale[MRI], "VIGNE", 49.2535, avertir=False)
    brut_gel = next(v for n, v, _, _ in brut if n == "gel")
    assert brut_gel == gel(propre) + 1, "sans controle le -999 compterait comme un gel"
    assert gel(sale) == gel(propre)


def test_limites_exactes_des_seuils():
    """Les seuils sont stricts : sur la limite, rien ; au-dela, detection."""
    assert qualite.SAUT_MAX == 25.0 and qualite.SERIE_CONSTANTE_JOURS == 5
    # saut de 25,0 : pas signale. De 25,1 : signale.
    _, a = qualite.controler([_jour(1, t_max=10.0), _jour(2, t_max=35.0)])
    assert a == []
    _, a = qualite.controler([_jour(1, t_max=10.0), _jour(2, t_max=35.1)])
    assert _resume(a) == [("saut", 2, 2, "signale")]
    # serie constante : 4 jours gardes, 5 jours ecartes
    quatre = [_jour(n) for n in range(1, 5)]
    corrigee, a = qualite.controler(quatre)
    assert a == [] and corrigee == quatre
    corrigee, a = qualite.controler([_jour(n) for n in range(1, 6)])
    assert _resume(a) == [("serie_constante", 1, 5, "ecarte")]
    assert all(j["t_min"] is None and j["t_max"] is None for j in corrigee)
    # une date qui manque interrompt la suite : 3 jours + 3 jours = pas une serie de 5
    deux_blocs = [_jour(n) for n in (1, 2, 3, 5, 6, 7)]
    assert qualite.controler(deux_blocs)[1] == []
    # bornes de temperature : incluses
    for jour, attendu in ((_jour(1, t_max=60.0), []),
                          (_jour(1, t_max=60.1), ["temperature_hors_bornes"]),
                          (_jour(1, t_min=-90.0, t_max=5.0), []),
                          (_jour(1, t_min=-90.1, t_max=5.0), ["temperature_hors_bornes"])):
        _, a = qualite.controler([jour])
        assert [x["type"] for x in a] == attendu, (jour, a)
    # pluie : 0,0 est une vraie valeur, -0,01 est impossible
    assert qualite.controler([_jour(1, precip=0.0)])[1] == []
    assert _resume(qualite.controler([_jour(1, precip=-0.01)])[1]) == [("pluie_hors_bornes", 1, 1, "ecarte")]
    # t_min == t_max n'est pas une inversion
    assert qualite.controler([_jour(1, t_min=7.0, t_max=7.0)])[1] == []


def test_valeurs_manquantes_ne_declenchent_rien_et_restent_none():
    """Une case vide est l'affaire du controle de couverture, pas de celui-ci."""
    serie = [_jour(1), _jour(2, t_min=None), _jour(3, t_max=None), _jour(4, precip=None)]
    corrigee, a = qualite.controler(serie)
    assert a == [] and corrigee == serie


def test_avertir_ecrit_sur_la_sortie_d_erreur():
    s = ind.lire_csv_contrat(CORROMPUE)
    _, anomalies = qualite.controler(s[MRI])
    tampon = io.StringIO()
    with redirect_stderr(tampon):
        n = qualite.avertir(anomalies, "51454 MRI")
    sortie = tampon.getvalue()
    assert n == 7
    assert "2049-03-17 au 2049-03-21" in sortie and "valeur ecartee" in sortie
    assert "valeur gardee" in sortie


def test_decalage_et_faits_donnent_le_meme_gdd():
    """Le GDD du tableau de synthese doit egaler le fait ecrit en base.

    decalage.charger_series controle la serie, et faits.calculer_faits
    controle aussi la sienne. Si l'un des deux ne le fait pas, les deux
    livrables donnent deux nombres pour la meme chose. C'est arrive le
    08/12/2026 : le tournesol a Brest lisait 1611.5 dans
    livrables/decalage-zones-2050.csv et 1598.8 dans sql/05, de part et
    d'autre du seuil de 1600, donc son classement changeait selon le
    fichier qu'on ouvrait.

    Un seul jour est faux ici, le 15 juin, dans la fenetre de degres-jours
    du mais (avril a octobre) : il doit etre ecarte des deux cotes.

    Les temperatures varient d'un jour au suivant, et ce n'est pas un detail :
    avec des valeurs constantes, qualite ecarte la serie entiere au titre de
    serie_constante, les deux GDD valent None et l'egalite verifiee devient
    None == None, vraie meme sans le jour faux. L'assertion gdd_tableau
    is not None garde cette porte fermee.
    """
    entete = "id_commune;date;id_horizon;id_modele;t_min;t_max;t_moy;precip\n"
    lignes = [entete]
    for n in range((date(2046, 1, 1) - date(2045, 1, 1)).days):
        j = date(2045, 1, 1) + timedelta(days=n)
        # t_min > t_max un seul jour : qualite doit ecarter les deux valeurs.
        if j == date(2045, 6, 15):
            t_min, t_max = 30.0, 10.0
        else:
            t_min, t_max = 10.0 + n % 3, 20.0 + n % 4
        lignes.append(f"51454;{j.isoformat()};{dec.HORIZON_PROJ};{MRI};"
                      f"{t_min};{t_max};15.0;0.0\n")

    vrai_chemin = dec.chemin_export
    with tempfile.TemporaryDirectory() as dossier:
        chemin = os.path.join(dossier, "serie.csv")
        with open(chemin, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(lignes)
        try:
            dec.chemin_export = lambda code, horizon: chemin
            controlees = dec.charger_series("51454", dec.HORIZON_PROJ,
                                            avertir=False)
        finally:
            dec.chemin_export = vrai_chemin

        brutes = ind.lire_csv_contrat(chemin)

    # Ce que le tableau de synthese affiche.
    gdd_tableau, _verdict = ind.verdict(controlees[MRI], "MAIS_GRAIN",
                                        LATITUDE_REIMS)
    # Ce que calculer_faits ecrit dans Fact_Indicateur, a partir du brut.
    faits_lignes = faits.calculer_faits("51454", "MAIS_GRAIN", dec.HORIZON_PROJ,
                                        brutes, LATITUDE_REIMS, avertir=False)
    gdd_base = [l["valeur"] for l in faits_lignes if l["indicateur"] == "gdd"]

    assert len(gdd_base) == 1, gdd_base
    # Sans ca, un None des deux cotes suffirait a faire passer le test.
    assert gdd_tableau is not None, "serie entierement ecartee : le test ne prouve rien"
    assert gdd_tableau == gdd_base[0], (gdd_tableau, gdd_base[0])

    # Et le jour faux a bien ete ecarte, sinon le test ne prouverait rien.
    faux = [j for j in controlees[MRI] if j["date"] == date(2045, 6, 15)]
    assert len(faux) == 1 and faux[0]["t_min"] is None and faux[0]["t_max"] is None
    gdd_brut, _ = ind.verdict(brutes[MRI], "MAIS_GRAIN", LATITUDE_REIMS)
    assert gdd_brut != gdd_tableau, "la serie brute donne le meme GDD : le jour faux ne compte pas"


# ---------------------------------------------------------------------------
# controle_seuils.py : le CSV et le SQL se comparent sur les dix cultures,
# huit colonnes de seuils chacune ; le module s'y ajoute pour les quatre du MVP.
# ---------------------------------------------------------------------------

def _etat(blocs, id_culture, champ):
    for ident, _, lignes in blocs:
        if ident == id_culture:
            return next(e.strip() for e, ch, _ in lignes if ch == champ)
    raise AssertionError(f"{id_culture} absente des resultats")


def _sources_reelles():
    return {"csv": cs.lire_csv(), "sql": cs.lire_sql(), "module": cs.lire_module()}


class _FichiersTemporaires:
    """Remplace CHEMIN_SQL et CHEMIN_CSV le temps d'un test, puis les remet."""

    def __init__(self, sql=None, ligne_csv=None):
        self.sql, self.ligne_csv = sql, ligne_csv

    def __enter__(self):
        self.ancien = (cs.CHEMIN_SQL, cs.CHEMIN_CSV)
        self.dossier = tempfile.TemporaryDirectory()
        if self.sql:
            avec = os.path.join(self.dossier.name, "dimensions.sql")
            with open(cs.CHEMIN_SQL, encoding="utf-8") as f:
                texte = f.read()
            ancien, nouveau = self.sql
            assert texte.count(ancien) == 1, ancien
            with open(avec, "w", encoding="utf-8") as f:
                f.write(texte.replace(ancien, nouveau))
            cs.CHEMIN_SQL = avec
        if self.ligne_csv:
            avec = os.path.join(self.dossier.name, "referentiel.csv")
            id_culture, colonne, valeur = self.ligne_csv
            with open(cs.CHEMIN_CSV, encoding="utf-8-sig", newline="") as f:
                lecteur = csv.DictReader(f, delimiter=";")
                champs, lignes = lecteur.fieldnames, list(lecteur)
            for ligne in lignes:
                if ligne["id_culture"] == id_culture:
                    ligne[colonne] = valeur
            with open(avec, "w", encoding="utf-8-sig", newline="") as f:
                ecrivain = csv.DictWriter(f, fieldnames=champs, delimiter=";")
                ecrivain.writeheader()
                ecrivain.writerows(lignes)
            cs.CHEMIN_CSV = avec
        return self

    def __exit__(self, *_):
        cs.CHEMIN_SQL, cs.CHEMIN_CSV = self.ancien
        self.dossier.cleanup()


def test_controle_seuils_dix_cultures_huit_colonnes_concordent():
    """80 valeurs (10 cultures x 8 colonnes) : CSV et SQL concordent aujourd'hui."""
    blocs, nb_ecarts, nb_valeurs = cs.comparer(_sources_reelles())
    assert nb_ecarts == 0, [(i, ch) for i, _, ls in blocs for e, ch, _ in ls if e.strip() == "ECART"]
    assert len(blocs) == 10 and nb_valeurs == 80, (len(blocs), nb_valeurs)
    perimetres = {i: p for i, p, _ in blocs}
    assert sorted(i for i, p in perimetres.items() if p == "MVP") == sorted(ind.CULTURES)
    assert sum(p == "hors MVP" for p in perimetres.values()) == 6


def test_controle_seuils_ecart_sql_sur_une_culture_hors_mvp():
    """Le seuil de gel de l'orge est change dans le SQL seulement : detecte."""
    with _FichiersTemporaires(sql=("   1900, -4, 450, 15, 20,", "   1900, -5, 450, 15, 20,")):
        blocs, nb_ecarts, _ = cs.comparer({"csv": cs.lire_csv(), "sql": cs.lire_sql()})
    assert nb_ecarts == 1, nb_ecarts
    assert _etat(blocs, "ORGE_H", "gel") == "ECART"
    assert _etat(blocs, "ORGE_H", "stress") == "OK"


def test_controle_seuils_ecart_csv_sur_une_culture_hors_mvp():
    """Le besoin en eau de l'olivier est change dans le CSV seulement : detecte."""
    with _FichiersTemporaires(ligne_csv=("OLIVIER", "besoin_eau_mm", "999")):
        blocs, nb_ecarts, _ = cs.comparer({"csv": cs.lire_csv(), "sql": cs.lire_sql()})
    assert nb_ecarts == 1, nb_ecarts
    assert _etat(blocs, "OLIVIER", "besoin_eau") == "ECART"


def test_controle_seuils_ecart_sur_une_colonne_que_le_module_ne_porte_pas():
    """Le besoin en eau du mais n'est pas dans CULTURES : CSV et SQL le gardent."""
    with _FichiersTemporaires(ligne_csv=("MAIS_GRAIN", "t_opt_max_c", "99")):
        blocs, nb_ecarts, _ = cs.comparer(_sources_reelles())
    assert nb_ecarts == 1, nb_ecarts
    assert _etat(blocs, "MAIS_GRAIN", "t_opt_max") == "ECART"
    ligne = next(d for i, _, ls in blocs if i == "MAIS_GRAIN" for e, ch, d in ls if ch == "t_opt_max")
    assert "module" not in ligne, ligne


def test_controle_seuils_garde_les_trois_sources_pour_le_mvp():
    """Une valeur du module qui s'ecarte du CSV et du SQL est toujours detectee."""
    ancien = copy.deepcopy(ind.CULTURES)
    try:
        ind.CULTURES["VIGNE"]["gel"] = -3.0
        blocs, nb_ecarts, _ = cs.comparer(_sources_reelles())
    finally:
        ind.CULTURES.clear()
        ind.CULTURES.update(ancien)
    assert nb_ecarts == 1, nb_ecarts
    assert _etat(blocs, "VIGNE", "gel") == "ECART"


def test_controle_seuils_culture_absente_ou_en_trop():
    """Une culture qui manque dans une source, ou qui n'existe que dans une, est un ecart."""
    sources = _sources_reelles()
    del sources["sql"]["OLIVIER"]
    _, nb_ecarts, _ = cs.comparer(sources)
    assert nb_ecarts == len(cs.COLONNES_CSV), nb_ecarts      # 8 colonnes, toutes en ecart
    sources = _sources_reelles()
    sources["sql"]["CULTURE_FANTOME"] = dict.fromkeys(cs.COLONNES_CSV, 1.0)
    blocs, nb_ecarts, _ = cs.comparer(sources)
    assert nb_ecarts == len(cs.COLONNES_CSV) and len(blocs) == 11, (nb_ecarts, len(blocs))
    # une culture du module qui n'est pas dans le CSV est aussi un ecart
    sources = _sources_reelles()
    sources["module"]["CULTURE_FANTOME"] = dict.fromkeys(cs.CHAMPS_MODULE, 1.0)
    _, nb_ecarts, _ = cs.comparer(sources)
    assert nb_ecarts == len(cs.CHAMPS_MODULE), nb_ecarts


class _FausseBase:
    """Remplace faits.connecter() : Dim_Culture rejouee depuis le CSV."""

    def __init__(self, modifie=None):
        self.requetes = []
        self.modifie = modifie or {}

    def cursor(self):
        return self

    def execute(self, requete):
        self.requetes.append(requete)

    def fetchall(self):
        lignes = []
        for id_culture, valeurs in cs.lire_csv().items():
            valeurs = {**valeurs, **self.modifie.get(id_culture, {})}
            lignes.append((id_culture, *[valeurs[champ] for champ in cs.COLONNES_CSV]))
        return lignes

    def close(self):
        pass


def test_controle_seuils_base_compare_les_dix_cultures():
    """Avec --base, la table Dim_Culture est lue sur les dix cultures et les huit colonnes."""
    ancien = faits.connecter
    try:
        fausse = _FausseBase()
        faits.connecter = lambda: fausse
        base = cs.lire_base()
        assert len(base) == 10
        for colonne in cs.COLONNES_CSV.values():
            assert colonne in fausse.requetes[0], colonne
        sources = {**_sources_reelles(), "base": base}
        blocs, nb_ecarts, nb_valeurs = cs.comparer(sources)
        assert nb_ecarts == 0 and nb_valeurs == 80, (nb_ecarts, nb_valeurs)
        # une modification a la main dans phpMyAdmin, sur une culture hors MVP
        faits.connecter = lambda: _FausseBase({"SOJA": {"t_base": 7.0}})
        blocs, nb_ecarts, _ = cs.comparer({**_sources_reelles(), "base": cs.lire_base()})
        assert nb_ecarts == 1 and _etat(blocs, "SOJA", "t_base") == "ECART", nb_ecarts
    finally:
        faits.connecter = ancien


def test_controle_seuils_en_ligne_de_commande():
    """Le script lance comme sur le poste de l'equipe : code 0, dix cultures."""
    r = subprocess.run([sys.executable, os.path.join(RACINE, "controle_seuils.py")],
                       capture_output=True, text=True, cwd=RACINE)
    assert r.returncode == 0, r.stdout[-300:] + r.stderr[-300:]
    assert "Les sources concordent : 10 cultures, 80 valeurs" in r.stdout, r.stdout[-200:]
    assert r.stdout.count("(hors MVP)") == 6 and r.stdout.count("(MVP)") == 4


# ---------------------------------------------------------------------------
# courbes.py (issue #103) : valeurs annee par annee d'un indicateur.
# Invariant central : la moyenne des valeurs annuelles, arrondie a 0,1, est le
# fait ecrit dans sql/05-insertion-faits.sql. Si l'egalite ne tombe pas, c'est
# que courbes.py a recalcule quelque chose a sa facon : corriger le calcul,
# jamais le test.
# ---------------------------------------------------------------------------

import courbes  # noqa: E402
import comparer_faits  # noqa: E402

FAITS_SQL = os.path.join(RACINE, "sql", "05-insertion-faits.sql")


def _faits_en_base():
    """cle (commune, culture, horizon, modele, indicateur) -> (valeur, nb_annees).

    Lu par comparer_faits.faits, le lecteur deja versionne de sql/05. NULL
    reste None, jamais 0.
    """
    with open(FAITS_SQL, encoding="utf-8-sig") as f:
        brut = comparer_faits.faits(f.read())
    return {cle: (None if v == "NULL" else float(v), int(n)) for cle, (v, n) in brut.items()}


def _verifier_invariant(code_insee, series, latitude, base, cultures=None):
    """Compare moyenne des valeurs annuelles et fait en base, pour toutes les
    cultures du MVP et tous leurs indicateurs a fenetre. Renvoie le nombre de
    faits compares et la liste des ecarts.
    """
    compares, ecarts = 0, []
    for id_culture in cultures or faits.CULTURES_TRAITEES:
        for (culture, indicateur) in ind.FENETRES:
            if culture != id_culture:
                continue
            for id_horizon, par_modele in series.items():
                for id_modele, serie in par_modele.items():
                    annuelles, _unite = courbes.valeurs_annuelles(serie, id_culture,
                                                                  indicateur, latitude)
                    valeurs = [v for _a, v in annuelles if v is not None]
                    moyenne = round(sum(valeurs) / len(valeurs), 1) if valeurs else None
                    attendu = base[(code_insee, id_culture, id_horizon, id_modele, indicateur)]
                    compares += 1
                    if (moyenne, len(valeurs)) != attendu:
                        ecarts.append((id_culture, indicateur, id_horizon, id_modele,
                                       moyenne, len(valeurs), attendu))
    return compares, ecarts


def _series_reims_versionnees():
    """Les series de Reims de data/test/, lues par decalage.charger_series.

    On detourne chemin_export vers les fichiers versionnes : la serie passe
    ainsi par le meme controle qualite que pour la base, et le test tourne
    sur toute machine, meme sans data/export/.
    """
    fichiers = {dec.HORIZON_REF: REFERENCE, dec.HORIZON_PROJ: PROJECTION}
    vrai_chemin = dec.chemin_export
    try:
        dec.chemin_export = lambda code, horizon: fichiers[horizon]
        return {h: dec.charger_series("51454", h, avertir=False) for h in fichiers}
    finally:
        dec.chemin_export = vrai_chemin


def test_courbes_moyenne_des_annees_egale_le_fait_en_base_vigne_reims():
    """Le test central de l'issue #103, sur le resultat principal du jalon.

    Vigne a Reims, degres-jours : la moyenne des dix valeurs annuelles de
    chaque modele et de chaque horizon redonne le fait de sql/05, au dixieme.
    """
    series = _series_reims_versionnees()
    base = _faits_en_base()
    attendus = {(dec.HORIZON_REF, CMCC): 1211.8, (dec.HORIZON_REF, MRI): 1120.5,
                (dec.HORIZON_PROJ, CMCC): 1481.2, (dec.HORIZON_PROJ, MRI): 1332.1}
    for (h, m), valeur in attendus.items():
        annuelles, unite = courbes.valeurs_annuelles(series[h][m], "VIGNE", "gdd",
                                                     LATITUDE_REIMS)
        valeurs = [v for _a, v in annuelles]
        assert unite == "degres-jours", unite
        assert len(valeurs) == 10 and None not in valeurs, annuelles
        # Des annees toutes egales feraient passer une moyenne recopiee.
        assert len(set(valeurs)) > 1, valeurs
        assert base[("51454", "VIGNE", h, m, "gdd")] == (valeur, 10)
        assert round(sum(valeurs) / len(valeurs), 1) == valeur, (h, m, valeurs)


def test_courbes_invariant_tous_indicateurs_reims_versionne():
    """Meme invariant sur les 4 cultures et tous leurs indicateurs a Reims.

    Couvre les fenetres qui traversent le 31 decembre : le gel de dormance de
    la vigne et les degres-jours du ble n'ont que 9 campagnes completes, et
    nb_annees en base vaut 9.
    """
    compares, ecarts = _verifier_invariant("51454", _series_reims_versionnees(),
                                           LATITUDE_REIMS, _faits_en_base())
    assert compares == 2 * 2 * sum(1 for c, _i in ind.FENETRES
                                   if c in faits.CULTURES_TRAITEES), compares
    assert not ecarts, ecarts[:5]


def test_courbes_invariant_sur_les_seize_communes_de_l_export():
    """Invariant sur tous les faits de sql/05 a valeur annuelle, depuis data/export/.

    data/export/ n'est pas versionne (.gitignore) : sur une machine sans
    exports, le test le dit et ne verifie rien de plus que les deux tests
    precedents.
    """
    from referentiel import DOSSIER_EXPORT, lire_communes
    if not os.path.isdir(DOSSIER_EXPORT) or not os.listdir(DOSSIER_EXPORT):
        print("       (data/export/ absent ou vide : invariant sur les 16 communes "
              "non verifie ici)")
        return
    communes = lire_communes()
    base = _faits_en_base()
    total, ecarts, sans_export = 0, [], []
    for c in communes:
        series = courbes.charger(c["code_insee"])
        if series is None:
            sans_export.append(c["code_insee"])
            continue
        n, e = _verifier_invariant(c["code_insee"], series, c["latitude"], base)
        total += n
        ecarts += [(c["code_insee"],) + x for x in e]
    assert not sans_export, f"exports incomplets : {sans_export}"
    assert total == 16 * 2 * 2 * sum(1 for cu, _i in ind.FENETRES
                                     if cu in faits.CULTURES_TRAITEES), total
    assert not ecarts, ecarts[:5]


def test_courbes_annee_non_calculable_reste_vide_jamais_zero():
    """Une annee sans couverture suffisante vaut None, et une case vide au CSV."""
    jours = []
    for annee in (2045, 2046):
        d = date(annee, 1, 1)
        while d.year == annee:
            # 2046 : temperatures absentes d'avril a septembre.
            vide = annee == 2046 and 4 <= d.month <= 9
            jours.append({"date": d, "t_min": None if vide else 12.0,
                          "t_max": None if vide else 24.0, "precip": 1.0})
            d += timedelta(days=1)
    annuelles, unite = courbes.valeurs_annuelles(jours, "VIGNE", "gdd", LATITUDE_REIMS)
    assert annuelles[0][0] == 2045 and annuelles[0][1] is not None, annuelles
    assert annuelles[1] == (2046, None), annuelles

    commune = {"code_insee": "51454", "nom": "Reims", "latitude": LATITUDE_REIMS}
    series = {dec.HORIZON_REF: {MRI: jours}, dec.HORIZON_PROJ: {MRI: jours}}
    lignes = courbes.lignes_commune(commune, series, ["VIGNE"], "gdd")
    with tempfile.TemporaryDirectory() as dossier:
        chemin = courbes.ecrire_csv(lignes, os.path.join(dossier, "evolution-gdd.csv"))
        with open(chemin, encoding="utf-8") as f:
            rangs = list(csv.DictReader(f, delimiter=";"))
    assert list(rangs[0]) == list(courbes.COLONNES), list(rangs[0])
    vides = [r for r in rangs if r["annee"] == "2046"]
    assert len(vides) == 2 and all(r["valeur"] == "" for r in vides), vides
    assert all(r["unite"] == "degres-jours" for r in rangs)


def _svg_reims():
    series = _series_reims_versionnees()
    annuelles, moyennes, verdicts = {}, {}, {}
    for h, par_modele in series.items():
        annuelles[h], moyennes[h], verdicts[h] = {}, {}, {}
        for m, serie in par_modele.items():
            annuelles[h][m], unite = courbes.valeurs_annuelles(serie, "VIGNE", "gdd",
                                                               LATITUDE_REIMS)
            v, _u, nb = courbes.valeur_indicateur(serie, "VIGNE", "gdd", LATITUDE_REIMS)
            moyennes[h][m] = (v, nb)
            verdicts[h][m] = ind.verdict(serie, "VIGNE", LATITUDE_REIMS)[1]
    commune = {"code_insee": "51454", "nom": "Reims", "latitude": LATITUDE_REIMS}
    return courbes.graphique(commune, "VIGNE", "gdd", annuelles, moyennes, unite, verdicts)


def test_courbes_svg_ne_relie_jamais_2020_a_2041():
    """Aucun trait ne passe d'un panneau a l'autre : 2021-2040 n'existe pas."""
    import xml.etree.ElementTree as ET
    racine = ET.fromstring(_svg_reims())
    ns = "{http://www.w3.org/2000/svg}"
    series = [g for g in racine.iter(ns + "g") if g.get("class") == "serie"]
    assert len(series) == 4, len(series)
    limites = {}
    for g in series:
        xs = [float(p.split(",")[0]) for pl in g.iter(ns + "polyline")
              for p in pl.get("points").split()]
        assert xs, g.attrib
        limites[g.get("data-horizon")] = limites.get(g.get("data-horizon"), []) + xs
    # Toutes les abscisses de la reference sont a gauche de toutes celles de
    # la projection, et aucune polyligne ne melange les deux groupes.
    assert max(limites[dec.HORIZON_REF]) < min(limites[dec.HORIZON_PROJ]), limites


def test_courbes_svg_se_lit_seul():
    """Titre et description, unite, seuil, source, scenario, modeles sans couleur."""
    import xml.etree.ElementTree as ET
    svg = _svg_reims()
    racine = ET.fromstring(svg)
    ns = "{http://www.w3.org/2000/svg}"
    assert racine.find(ns + "title") is not None and racine.find(ns + "desc") is not None
    desc = racine.find(ns + "desc").text
    for morceau in ("1211.8", "1120.5", "1481.2", "1332.1", "1300"):
        assert morceau in desc, morceau
    for morceau in ("degres-jours", "CC BY 4.0", "Open-Meteo Climate", "RCP 8.5",
                    "10 annees calculees par modele", "Seuil de maturite : 1300"):
        assert morceau in svg, morceau
    # Les modeles se distinguent sans la couleur : un trait plein et un
    # tirete, des ronds et des carres.
    traits = [pl.get("stroke-dasharray") for pl in racine.iter(ns + "polyline")]
    assert None in traits and "8 5" in traits, set(traits)
    assert len(list(racine.iter(ns + "circle"))) > 0 and len(list(racine.iter(ns + "rect"))) > 2
    # Ni rouge ni vert : la paire est bleu et orange.
    assert {st["couleur"] for st in courbes.STYLES} == {"#0072B2", "#C46200"}


if __name__ == "__main__":
    tests = [(nom, f) for nom, f in sorted(globals().items())
             if nom.startswith("test_") and callable(f)]
    echecs = 0
    for nom, f in tests:
        try:
            f()
            print(f"OK     {nom}")
        except AssertionError as e:
            echecs += 1
            print(f"ECHEC  {nom} : {e}")
    print()
    print(f"{len(tests) - echecs} / {len(tests)} tests reussis")
    sys.exit(1 if echecs else 0)
