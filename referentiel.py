"""Référentiel partagé : les 16 communes et les 2 horizons du projet.

Deux scripts en ont besoin, l'un avec le réseau et l'autre sans :
exporter_communes.py pour savoir quoi appeler, decalage.py pour savoir quoi
comparer. Les mettre ici évite que la chaîne de calcul, qui doit tourner sans
rien installer, dépende du client API et donc de requests.

Aucune coordonnée n'est saisie ici : elles viennent de
data/communes-reference.csv, vérifiées le 21/09/2026 contre l'API Géo
(geo.api.gouv.fr), colonne par colonne avec son URL dans le fichier.
"""

import csv
import os

RACINE = os.path.dirname(os.path.abspath(__file__))
COMMUNES_CSV = os.path.join(RACINE, "data", "communes-reference.csv")
DOSSIER_EXPORT = os.path.join(RACINE, "data", "export")

# Bornes des deux horizons de Dim_Temps (sql/02-insertion-dimensions.sql).
HORIZONS = {
    "REF_2011_2020": ("2011-01-01", "2020-12-31"),
    "PROJ_2041_2050": ("2041-01-01", "2050-12-31"),
}

HORIZON_REF = "REF_2011_2020"
HORIZON_PROJ = "PROJ_2041_2050"


def lire_communes(chemin=COMMUNES_CSV):
    """Renvoie la liste des communes de référence : code INSEE, nom, lat, lon.

    Le code INSEE reste du texte pour conserver le zéro initial de Briançon
    (05023). Le fichier porte un BOM, d'où utf-8-sig.
    """
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        lignes = list(csv.DictReader(f, delimiter=";"))

    communes = []
    for l in lignes:
        code = (l.get("code_insee") or "").strip()
        if not code:
            continue
        communes.append({
            "code_insee": code,
            "nom": (l.get("nom") or "").strip(),
            "latitude": float(l["latitude"]),
            "longitude": float(l["longitude"]),
        })
    return communes


def chemin_export(code_insee, id_horizon):
    """Chemin du CSV que exporter_communes.py produit pour cette sélection."""
    debut, fin = HORIZONS[id_horizon]
    return os.path.join(DOSSIER_EXPORT, f"series-{code_insee}-{debut}-{fin}.csv")
