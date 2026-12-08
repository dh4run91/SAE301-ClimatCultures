"""Controle des valeurs presentes mais fausses.

SAE 3.01 Climat & Cultures, equipe 9, pole DATA.

Le controle de couverture (indicateurs.COUVERTURE_MIN) repere les jours sans
valeur. Celui-ci repere les jours dont la valeur existe mais ne peut pas etre
vraie. Il s'applique a une serie telle que la renvoie
indicateurs.lire_csv_contrat : une liste de jours, chaque jour etant un
dictionnaire avec les cles date, t_min, t_max et precip. t_moy n'est pas lue.

Quatre regles, deux decisions :

- ECARTE : la valeur est remplacee par None. Le jour compte alors comme
  manquant pour le controle de couverture, et jamais comme 0.
    * t_min > t_max : on ne sait pas laquelle est fausse, les deux sont ecartees ;
    * temperature hors de BORNES_TEMPERATURE ou pluie hors de BORNES_PLUIE
      (-999 est la valeur de remplissage classique) ;
    * SERIE_CONSTANTE_JOURS jours de suite ou t_min et t_max ne bougent pas
      d'un jour a l'autre : signature d'un defaut de l'API, jamais vue sur
      les series versionnees (maximum 2 jours de suite).
- SIGNALE : la valeur est gardee, l'anomalie est rapportee.
    * saut de plus de SAUT_MAX degres d'un jour au suivant sur t_min ou
      t_max : un front peut le provoquer, et ecarter un extreme reel
      fausserait justement les indicateurs de gel et de stress.

Les seuils ont ete calibres sur les series versionnees de data/test/ (voir
data/test/README.md) : les six fichiers propres, 15 648 jours-modeles, ne
declenchent aucune anomalie. Ce sont des choix d'equipe, pas des normes.
"""

import sys
from datetime import timedelta

# Records mondiaux : -89,2 degres (Vostok, 1983) et 56,7 degres (Furnace Creek,
# 1913), arrondis. Au-dela, la valeur est impossible ; en dessous, elle peut
# etre rare sans etre fausse.
BORNES_TEMPERATURE = (-90.0, 60.0)
# Pluie d'un jour, en mm : negative est impossible, 2000 depasse le record
# mondial sur 24 heures (environ 1825 mm).
BORNES_PLUIE = (0.0, 2000.0)
# Plus grand ecart d'un jour a l'autre sur les series propres : 17,2 degres.
SAUT_MAX = 25.0
# Plus longue suite de jours identiques sur les series propres : 2.
SERIE_CONSTANTE_JOURS = 5

ECARTE = "ecarte"
SIGNALE = "signale"


def _anomalie(type_, action, jour, champs, detail, date_fin=None):
    return {"type": type_, "action": action, "date": jour["date"],
            "date_fin": date_fin or jour["date"], "champs": champs, "detail": detail}


def controler(serie):
    """Controle une serie. Renvoie (serie_corrigee, anomalies).

    La serie d'entree n'est jamais modifiee : serie_corrigee en est une copie
    ou les valeurs ecartees valent None. anomalies est la liste des
    anomalies, dans l'ordre : valeurs impossibles, series constantes, sauts.
    """
    jours = [dict(j) for j in serie]
    anomalies = []

    # 1. Valeurs impossibles, jour par jour.
    bas, haut = BORNES_TEMPERATURE
    for j in jours:
        for champ in ("t_min", "t_max"):
            v = j[champ]
            if v is not None and not bas <= v <= haut:
                anomalies.append(_anomalie(
                    "temperature_hors_bornes", ECARTE, j, (champ,),
                    f"{champ} = {v} hors de [{bas}, {haut}]"))
                j[champ] = None
        p = j["precip"]
        if p is not None and not BORNES_PLUIE[0] <= p <= BORNES_PLUIE[1]:
            anomalies.append(_anomalie(
                "pluie_hors_bornes", ECARTE, j, ("precip",),
                f"precip = {p} hors de [{BORNES_PLUIE[0]}, {BORNES_PLUIE[1]}]"))
            j["precip"] = None
        if j["t_min"] is not None and j["t_max"] is not None and j["t_min"] > j["t_max"]:
            anomalies.append(_anomalie(
                "t_min_superieure_t_max", ECARTE, j, ("t_min", "t_max"),
                f"t_min = {j['t_min']} > t_max = {j['t_max']}"))
            j["t_min"] = j["t_max"] = None

    # 2. Series constantes : jours consecutifs (dates qui se suivent), t_min et
    # t_max presentes et identiques d'un jour au suivant.
    debut = 0
    while debut < len(jours):
        fin = debut
        while (fin + 1 < len(jours)
               and _meme_couple(jours[fin], jours[fin + 1])):
            fin += 1
        if fin - debut + 1 >= SERIE_CONSTANTE_JOURS:
            anomalies.append(_anomalie(
                "serie_constante", ECARTE, jours[debut], ("t_min", "t_max"),
                f"{fin - debut + 1} jours de suite a t_min = {jours[debut]['t_min']} "
                f"et t_max = {jours[debut]['t_max']}", date_fin=jours[fin]["date"]))
            for j in jours[debut:fin + 1]:
                j["t_min"] = j["t_max"] = None
        debut = fin + 1

    # 3. Sauts, sur les valeurs gardees.
    for veille, j in zip(jours, jours[1:]):
        if j["date"] - veille["date"] != timedelta(days=1):
            continue
        for champ in ("t_min", "t_max"):
            a, b = veille[champ], j[champ]
            if a is not None and b is not None and abs(b - a) > SAUT_MAX:
                anomalies.append(_anomalie(
                    "saut", SIGNALE, j, (champ,),
                    f"{champ} passe de {a} a {b} en un jour (plus de {SAUT_MAX})"))

    return jours, anomalies


def _meme_couple(a, b):
    """Vrai si deux jours qui se suivent ont les memes t_min et t_max renseignees."""
    return (a["t_min"] is not None and a["t_max"] is not None
            and (b["date"] - a["date"]) == timedelta(days=1)
            and a["t_min"] == b["t_min"] and a["t_max"] == b["t_max"])


def avertir(anomalies, etiquette=""):
    """Ecrit les anomalies sur la sortie d'erreur. Renvoie leur nombre."""
    for a in anomalies:
        quand = str(a["date"]) if a["date_fin"] == a["date"] else f"{a['date']} au {a['date_fin']}"
        print(f"  ATTENTION {etiquette}: {quand}, {a['detail']} "
              f"({'valeur ecartee' if a['action'] == ECARTE else 'valeur gardee'}).",
              file=sys.stderr)
    return len(anomalies)


def main():
    """python qualite.py fichier.csv : liste les anomalies de chaque modele."""
    import indicateurs as ind
    if len(sys.argv) != 2:
        print("Usage : python qualite.py fichier.csv")
        return 2
    total = 0
    for modele, serie in ind.lire_csv_contrat(sys.argv[1]).items():
        _, anomalies = controler(serie)
        print(f"{modele} : {len(serie)} jours, {len(anomalies)} anomalie(s)")
        for a in anomalies:
            quand = str(a["date"]) if a["date_fin"] == a["date"] else f"{a['date']} au {a['date_fin']}"
            print(f"  {quand}  {a['type']:<24} {a['action']:<8} {a['detail']}")
        total += len(anomalies)
    return 0 if total == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
