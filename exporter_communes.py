"""Exporte les séries climatiques des 16 communes de référence sur les 2 horizons.

Pilote de dev/client_openmeteo.exporter_series_csv. Produit 32 fichiers dans
data/export/, un par couple commune et horizon, chacun portant les deux
modèles du contrat. C'est l'entrée de restitution du décalage des zones de
culture (issue #106).

Les coordonnées viennent de data/communes-reference.csv, vérifiées le
21/09/2026 contre l'API Géo (geo.api.gouv.fr) : aucune n'est saisie ici.

Un fichier déjà présent est conservé et compté comme fait : le script est
relançable sans refaire les appels réseau. Une commune en erreur n'arrête pas
les suivantes, le bilan final les liste et le code de sortie vaut 1.

    python exporter_communes.py              # les 32 exports
    python exporter_communes.py --horizon REF_2011_2020
    python exporter_communes.py --commune 05023 --commune 51454
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dev import client_openmeteo as client
from referentiel import HORIZONS, lire_communes


def exporter_une(commune, id_horizon, ecraser=False):
    """Exporte une commune sur un horizon. Renvoie (etat, detail).

    etat vaut "ecrit", "deja" ou "echec". Un fichier déjà présent n'est pas
    remplacé : le garde-fou du client lève FileExistsError, qu'on lit comme
    un export déjà fait plutôt que comme une erreur.
    """
    debut, fin = HORIZONS[id_horizon]
    try:
        chemin = client.exporter_series_csv(
            id_commune=commune["code_insee"],
            latitude=commune["latitude"],
            longitude=commune["longitude"],
            start_date=debut,
            end_date=fin,
            id_horizon=id_horizon,
            ecraser=ecraser,
        )
        return "ecrit", str(chemin)
    except FileExistsError as exc:
        return "deja", str(exc).split(" existe deja")[0]
    except Exception as exc:
        return "echec", f"{type(exc).__name__}: {exc}"


def main():
    options = sys.argv[1:]
    ecraser = "--ecraser" in options

    horizons = [v for i, v in enumerate(options)
                if i > 0 and options[i - 1] == "--horizon"] or list(HORIZONS)
    for h in horizons:
        if h not in HORIZONS:
            print(f"Horizon inconnu : {h}. Connus : {', '.join(HORIZONS)}.",
                  file=sys.stderr)
            return 2

    codes = [v for i, v in enumerate(options)
             if i > 0 and options[i - 1] == "--commune"]
    communes = lire_communes()
    if codes:
        manquants = set(codes) - {c["code_insee"] for c in communes}
        if manquants:
            print(f"Codes INSEE absents du référentiel : {', '.join(sorted(manquants))}.",
                  file=sys.stderr)
            return 2
        communes = [c for c in communes if c["code_insee"] in codes]

    total = len(communes) * len(horizons)
    print(f"{total} exports à faire : {len(communes)} communes x {len(horizons)} horizons.")
    print("Deux appels Open-Meteo par export, un par modèle. "
          "Le cache évite de rappeler ce qui a déjà été demandé.\n")

    bilans = {"ecrit": [], "deja": [], "echec": []}
    n = 0
    for commune in communes:
        for id_horizon in horizons:
            n += 1
            etiquette = f"{commune['code_insee']} {commune['nom']} {id_horizon}"
            print(f"[{n}/{total}] {etiquette}", flush=True)
            etat, detail = exporter_une(commune, id_horizon, ecraser)
            bilans[etat].append((etiquette, detail))
            print(f"          {etat} : {detail}", flush=True)

    print()
    print(f"{len(bilans['ecrit'])} écrits, {len(bilans['deja'])} déjà présents, "
          f"{len(bilans['echec'])} en échec.")
    if bilans["echec"]:
        print("\nÉchecs à relancer :")
        for etiquette, detail in bilans["echec"]:
            print(f"  {etiquette} -> {detail}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
