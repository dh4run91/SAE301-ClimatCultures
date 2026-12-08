"""Décalage des zones de culture entre 2011-2020 et 2041-2050 (issue #106).

Croise les 16 communes de référence et les cultures du MVP pour dire où une
culture devient viable et où elle cesse de l'être, sur les deux modèles.

Le verdict d'un horizon n'est pas redéfini ici : c'est celui de
indicateurs.verdict(), qui compare les degrés-jours accumulés à
gdd_maturite de Dim_Culture. Décision d'équipe du 7 décembre : le verdict
tranche sur les degrés-jours seuls. Le gel, le stress thermique et le bilan
hydrique sont affichés à côté sans décider, parce que les seuils sourcés sont
des températures et non des nombres de jours tolérables : fixer « au-delà de
N jours de gel, non viable » reviendrait à inventer N, ce que la règle du
projet interdit.

Un seul scénario d'émissions, environ RCP 8.5, celui de l'API Open-Meteo
(docs/J1-variables-meteo-necessaires.md, section 6). Deux modèles pour un
scénario mesurent le désaccord entre modèles, pas l'incertitude sur les
émissions. Le résultat se lit « sous ce scénario », jamais comme une prévision.

Un GDD non calculable ne vaut pas « non viable ». Il donne la classe
« non calculable », jamais un verdict négatif.

Entrée : les 32 fichiers de data/export/ produits par exporter_communes.py.
Sortie : un tableau de synthèse, livrables/decalage-zones-2050.csv, et avec
--sql la régénération de sql/05-insertion-faits.sql pour les 16 communes.

    python decalage.py
    python decalage.py --sql
"""

import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import faits
import indicateurs as ind
import qualite
from referentiel import (HORIZON_PROJ, HORIZON_REF, chemin_export,
                         lire_communes)

RACINE = os.path.dirname(os.path.abspath(__file__))
SORTIE_CSV = os.path.join(RACINE, "livrables", "decalage-zones-2050.csv")

# Les quatre classes demandées par l'issue, plus la cinquième qu'impose
# l'honnêteté : un indicateur non calculable n'est pas un verdict.
CLASSES = {
    ("insuffisant", "viable"): "devient viable",
    ("viable", "viable"): "reste viable",
    ("viable", "insuffisant"): "cesse d'etre viable",
    ("insuffisant", "insuffisant"): "reste non viable",
}
NON_CALCULABLE = "non calculable"

# Un seul scenario d'emissions, environ RCP 8.5
# (docs/J1-variables-meteo-necessaires.md, section 6). Repete sur chaque ligne
# pour que le tableau se lise seul, comme seuil_gdd.
SCENARIO = "RCP8.5 (approx)"

COLONNES = ("code_insee", "commune", "id_culture", "id_modele",
            "gdd_ref", "gdd_proj", "seuil_gdd", "ecart_gdd",
            "verdict_ref", "verdict_proj", "classement", "concordance",
            "gel_proj", "gel_dormance_proj", "stress_proj", "echaudage_proj",
            "bilan_hydrique_proj", "nb_annees_ref", "nb_annees_proj", "scenario")

# Colonnes d'alerte : indicateur du module -> colonne du tableau. Toutes les
# cultures n'ont pas toutes ces fenêtres (indicateurs.FENETRES) : le blé tendre
# a un échaudage et pas de stress thermique, la vigne seule a un gel de
# dormance. Une case vide dit que la culture n'a pas cette fenêtre, elle ne
# dit jamais zéro.
ALERTES = {
    "gel": "gel_proj",
    "gel_dormance": "gel_dormance_proj",
    "stress_thermique": "stress_proj",
    "echaudage": "echaudage_proj",
    "bilan_hydrique": "bilan_hydrique_proj",
}


def charger_series(code_insee, id_horizon, avertir=True):
    """Renvoie modele -> jours controles par qualite, ou None si l'export manque.

    Le controle a lieu ici, une fois par commune, horizon et modele, et la
    serie controlee sert ensuite a tout : aux verdicts, aux alertes et aux
    faits. Sans ca, le tableau de synthese se calculerait sur la serie brute
    alors que faits.calculer_faits controle la sienne, et les deux livrables
    donneraient deux nombres differents pour la meme chose.

    qualite.controler ignore les valeurs deja a None, donc le second controle
    que fait calculer_faits ne trouve plus rien : on lui passe avertir=False
    pour ne pas repeter les memes anomalies une fois par culture.
    """
    chemin = chemin_export(code_insee, id_horizon)
    if not os.path.exists(chemin):
        return None

    series = {}
    for id_modele, serie in ind.lire_csv_contrat(chemin).items():
        serie, anomalies = qualite.controler(serie)
        if avertir:
            qualite.avertir(anomalies, f"{code_insee} {id_horizon} {id_modele}")
        series[id_modele] = serie
    return series


def mesurer(serie, id_culture, latitude):
    """Tous les indicateurs d'un horizon, avec leur nombre d'années moyennées.

    Renvoie un dictionnaire indicateur -> (valeur, nb_annees), exactement ce
    que faits.calculer_faits écrira dans Fact_Indicateur. Les alertes (gel,
    stress thermique, bilan hydrique) qualifient le verdict sans le décider.
    """
    return {nom: (valeur, nb) for nom, valeur, _unite, nb
            in ind.indicateurs_culture(serie, id_culture, latitude, avertir=False)}


def classer(verdict_ref, verdict_proj):
    """Classe un couple de verdicts dans l'une des cinq classes."""
    if verdict_ref is None or verdict_proj is None:
        return NON_CALCULABLE
    return CLASSES[(verdict_ref, verdict_proj)]


def concordance(classements):
    """« concordant » si les modèles donnent la même classe, sinon « discordant ».

    L'issue #106 le demande explicitement : un décalage n'est crédible que si
    les deux modèles le donnent. Un seul modèle ne suffit pas à l'annoncer.
    """
    return "concordant" if len(set(classements)) == 1 else "discordant"


def comparer_commune(commune, series_ref, series_proj):
    """Compare les deux horizons d'une commune, culture par culture et modèle
    par modèle. Renvoie une liste de dictionnaires aux colonnes de COLONNES.
    """
    lignes = []
    for id_culture in faits.CULTURES_TRAITEES:
        seuil = ind.CULTURES[id_culture]["gdd_maturite"]
        par_modele = {}

        for id_modele in sorted(set(series_ref) & set(series_proj)):
            gdd_ref, v_ref = ind.verdict(series_ref[id_modele], id_culture,
                                         commune["latitude"])
            gdd_proj, v_proj = ind.verdict(series_proj[id_modele], id_culture,
                                           commune["latitude"])
            mes_ref = mesurer(series_ref[id_modele], id_culture, commune["latitude"])
            mes_proj = mesurer(series_proj[id_modele], id_culture, commune["latitude"])
            nb_ref = mes_ref.get("gdd", (None, None))[1]
            nb_proj = mes_proj.get("gdd", (None, None))[1]

            ligne = {
                "code_insee": commune["code_insee"],
                "commune": commune["nom"],
                "id_culture": id_culture,
                "id_modele": id_modele,
                "gdd_ref": gdd_ref,
                "gdd_proj": gdd_proj,
                "seuil_gdd": seuil,
                "ecart_gdd": (None if gdd_ref is None or gdd_proj is None
                              else round(gdd_proj - gdd_ref, 1)),
                "verdict_ref": v_ref,
                "verdict_proj": v_proj,
                "classement": classer(v_ref, v_proj),
                "nb_annees_ref": nb_ref,
                "nb_annees_proj": nb_proj,
                "scenario": SCENARIO,
            }
            for indicateur, colonne in ALERTES.items():
                ligne[colonne] = mes_proj.get(indicateur, (None, None))[0]
            par_modele[id_modele] = ligne

        # Un décalage n'est crédible que si les deux modèles le donnent.
        accord = concordance([l["classement"] for l in par_modele.values()])
        for ligne in par_modele.values():
            ligne["concordance"] = accord
        lignes += [par_modele[m] for m in sorted(par_modele)]
    return lignes


def ecrire_csv(lignes, chemin=SORTIE_CSV):
    """Écrit le tableau de synthèse. Une valeur non calculable reste une case
    vide, jamais un zéro, comme l'exige le contrat d'interface.
    """
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", encoding="utf-8", newline="\n") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES, delimiter=";",
                                  extrasaction="ignore")
        ecrivain.writeheader()
        for l in lignes:
            ecrivain.writerow({c: ("" if l.get(c) is None else l[c])
                               for c in COLONNES})
    return chemin


def afficher(lignes):
    """Tableau des seuls changements de verdict, puis bilan par classe."""
    changements = [l for l in lignes
                   if l["classement"] in ("devient viable", "cesse d'etre viable")]

    print(f"{'commune':<18} {'culture':<13} {'modele':<14} {'gdd ref':>8} "
          f"{'gdd 2050':>9} {'seuil':>6} {'ecart':>7} {'classement':<20} concordance")
    for l in sorted(changements, key=lambda l: (l["commune"], l["id_culture"],
                                                l["id_modele"])):
        print(f"{l['commune']:<18} {l['id_culture']:<13} {l['id_modele']:<14} "
              f"{l['gdd_ref']:>8} {l['gdd_proj']:>9} {l['seuil_gdd']:>6} "
              f"{l['ecart_gdd']:>7} {l['classement']:<20} {l['concordance']}")
    if not changements:
        print("(aucun changement de verdict)")

    print()
    for classe in list(CLASSES.values()) + [NON_CALCULABLE]:
        couples = {(l["code_insee"], l["id_culture"]) for l in lignes
                   if l["classement"] == classe and l["concordance"] == "concordant"}
        discordants = {(l["code_insee"], l["id_culture"]) for l in lignes
                       if l["classement"] == classe and l["concordance"] == "discordant"}
        print(f"{classe:<22} {len(couples):>3} couples concordants, "
              f"{len(discordants):>3} discordants")

    credibles = sorted({(l["commune"], l["id_culture"], l["classement"])
                        for l in changements if l["concordance"] == "concordant"})
    print()
    if credibles:
        print("Changements donnés par les deux modèles :")
        for nom, culture, classe in credibles:
            print(f"  {nom} : {culture} {classe}")
    else:
        print("Aucun changement de verdict n'est donné par les deux modèles.")
    print()
    print("Rappel : un seul scénario d'émissions, environ RCP 8.5. Verdict sur les")
    print("degrés-jours seuls : gel, stress et bilan hydrique sont des alertes.")


def main():
    options = sys.argv[1:]
    communes = lire_communes()

    # Garde-fou : sql/05-insertion-faits.sql est un fichier versionné qui doit
    # porter les 16 communes. Le régénérer sur un sous-ensemble le remplacerait
    # par un fichier incomplet, sans que rien ne le signale ensuite.
    if "--sql" in options:
        absents = [c for c in communes
                   if not os.path.exists(chemin_export(c["code_insee"], HORIZON_REF))
                   or not os.path.exists(chemin_export(c["code_insee"], HORIZON_PROJ))]
        if absents:
            print(f"--sql refusé : {len(absents)} communes sur {len(communes)} "
                  f"n'ont pas leurs deux exports.", file=sys.stderr)
            for c in absents:
                print(f"  {c['code_insee']} {c['nom']}", file=sys.stderr)
            print("Régénérer sql/05-insertion-faits.sql sur un sous-ensemble "
                  "effacerait les faits des autres communes.\n"
                  "Lance d'abord : python exporter_communes.py", file=sys.stderr)
            return 2

    lignes, manquants, tous_faits = [], [], []
    for commune in communes:
        series_ref = charger_series(commune["code_insee"], HORIZON_REF)
        series_proj = charger_series(commune["code_insee"], HORIZON_PROJ)
        if series_ref is None or series_proj is None:
            manquants.append(commune)
            continue
        lignes += comparer_commune(commune, series_ref, series_proj)

        if "--sql" in options:
            for id_horizon, series in ((HORIZON_REF, series_ref),
                                       (HORIZON_PROJ, series_proj)):
                for id_culture in faits.CULTURES_TRAITEES:
                    # avertir=False : les series sont deja controlees par
                    # charger_series, qui a signale les anomalies une fois.
                    tous_faits += faits.calculer_faits(
                        commune["code_insee"], id_culture, id_horizon,
                        series, commune["latitude"], avertir=False)

    if manquants:
        print("Exports manquants, communes ignorées :", file=sys.stderr)
        for c in manquants:
            print(f"  {c['code_insee']} {c['nom']}", file=sys.stderr)
        print("Lance d'abord : python exporter_communes.py\n", file=sys.stderr)

    if not lignes:
        print("Aucune commune exploitable.", file=sys.stderr)
        return 2

    afficher(lignes)
    print()
    print(f"{len(lignes)} lignes de comparaison, "
          f"{len(communes) - len(manquants)} communes sur {len(communes)}.")
    print(f"Tableau écrit dans {ecrire_csv(lignes)}.")

    if "--sql" in options:
        chemin = os.path.join(RACINE, "sql", "05-insertion-faits.sql")
        n = faits.exporter_sql(tous_faits, chemin, "python decalage.py --sql")
        print(f"{n} INSERT écrits dans {chemin}.")

    return 1 if manquants else 0


if __name__ == "__main__":
    sys.exit(main())
