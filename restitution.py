"""Restitution du sprint 1 : la fourchette entre modeles, lue en base.

SAE 3.01 Climat & Cultures, equipe 9, pole DATA.

Interroge la vue V_Fourchette_Region et le detail par modele (requete en
etoile sur Fact_Indicateur et ses dimensions), affiche les tableaux et les
ecrit dans docs/restitution-sprint1.md, consultable sans base de donnees.

La verification a la main relit le CSV de test directement, sans passer
par indicateurs.py : elle ne recalcule pas la valeur avec le module teste.

Lancement, depuis la racine du projet, apres python faits.py --ecrire :

    python restitution.py
"""

import csv
import os
import sys
from datetime import date

from faits import connecter, COMMUNE_DEFAUT, HORIZON_DEFAUT

RACINE = os.path.dirname(os.path.abspath(__file__))
CSV_TEST = os.path.join(RACINE, "data", "test", "series-reims-2049-complete.csv")
SORTIE = os.path.join(RACINE, "docs", "restitution-sprint1.md")

# Requete 1 : la vue d'agregation regionale (sql/04-agregation-region.sql).
SQL_REGION = (
    "SELECT nom_region, id_culture, indicateur, unite, valeur_min, valeur_max, "
    "ecart, nb_communes, nb_modeles "
    "FROM V_Fourchette_Region "
    "WHERE id_region = %(id_region)s AND id_horizon = %(id_horizon)s "
    "ORDER BY id_culture, indicateur"
)

# Requete 2 : le detail par modele, en etoile. Le seuil de maturite vient de
# Dim_Culture, pas d'une constante du script.
SQL_VIGNE_GDD = (
    "SELECT c.nom AS commune, t.libelle AS horizon, m.nom_complet AS modele, "
    "f.valeur, cu.gdd_maturite_cj AS seuil, "
    "CASE WHEN f.valeur >= cu.gdd_maturite_cj THEN 'maturite atteinte' "
    "ELSE 'maturite non atteinte' END AS verdict "
    "FROM Fact_Indicateur f "
    "JOIN Dim_Commune c  ON c.id_commune  = f.id_commune "
    "JOIN Dim_Culture cu ON cu.id_culture = f.id_culture "
    "JOIN Dim_Temps   t  ON t.id_horizon  = f.id_horizon "
    "JOIN Dim_Modele  m  ON m.id_modele   = f.id_modele "
    "WHERE f.id_culture = 'VIGNE' AND f.indicateur = 'gdd' "
    "AND f.id_commune = %(id_commune)s AND f.id_horizon = %(id_horizon)s "
    "ORDER BY f.valeur"
)

# Requete 3 : la valeur stockee, a comparer avec le comptage a la main.
SQL_VIGNE_GEL = (
    "SELECT id_modele, valeur FROM Fact_Indicateur "
    "WHERE id_culture = 'VIGNE' AND indicateur = 'gel' "
    "AND id_commune = %(id_commune)s AND id_horizon = %(id_horizon)s "
    "ORDER BY id_modele"
)


def tableau_md(entetes, lignes):
    """Construit un tableau markdown. None s'affiche NULL."""
    def cellule(v):
        return "NULL" if v is None else str(v)
    texte = "| " + " | ".join(entetes) + " |\n"
    texte += "|" + "|".join("---" for _ in entetes) + "|\n"
    for l in lignes:
        texte += "| " + " | ".join(cellule(v) for v in l) + " |\n"
    return texte


def gel_a_la_main(chemin, seuil=-2.0, mois=(3, 4, 5)):
    """Relit le CSV et renvoie, par modele, les jours ou t_min < seuil.

    Lecture directe du fichier, sans indicateurs.py. Renvoie aussi le nombre
    de jours ou t_min vaut exactement le seuil : s'il est nul, le choix entre
    < et <= ne change rien.
    """
    jours, egal = {}, 0
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        for l in csv.DictReader(f, delimiter=";"):
            modele = l["id_modele"].strip()
            jours.setdefault(modele, [])
            d = date.fromisoformat(l["date"].strip())
            t_min = l["t_min"].strip()
            if d.month in mois and t_min and float(t_min) < seuil:
                jours[modele].append((d, float(t_min)))
            if d.month in mois and t_min and float(t_min) == seuil:
                egal += 1
    return jours, egal


def main():
    id_region = "44"   # Grand Est, region de Reims dans Dim_Commune
    parametres = {"id_region": id_region, "id_commune": COMMUNE_DEFAUT,
                  "id_horizon": HORIZON_DEFAUT}

    connexion = connecter()
    try:
        curseur = connexion.cursor()
        curseur.execute(SQL_REGION, parametres)
        region = curseur.fetchall()
        curseur.execute(SQL_VIGNE_GDD, parametres)
        vigne = curseur.fetchall()
        curseur.execute(SQL_VIGNE_GEL, parametres)
        gel_base = dict(curseur.fetchall())
        curseur.execute("SELECT COUNT(*), SUM(valeur IS NULL) FROM Fact_Indicateur")
        nb_total, nb_null = curseur.fetchone()
    finally:
        connexion.close()

    if not region:
        print("V_Fourchette_Region est vide : lancer d'abord python faits.py --ecrire.")
        return 1

    gel_main, egal = gel_a_la_main(CSV_TEST)

    md = "# Restitution du sprint 1\n\n"
    md += (f"Genere par `python restitution.py` le {date.today()}, a partir de la base "
           f"remplie par `python faits.py --ecrire`.\n\n"
           f"Perimetre : une commune (Reims, `{COMMUNE_DEFAUT}`), un horizon "
           f"(`{HORIZON_DEFAUT}`, annee 2049 seule), deux modeles, deux cultures "
           f"(`MAIS_GRAIN`, `VIGNE`).\n\n")

    md += "## 1. Fourchette entre modeles, region Grand Est\n\n"
    md += ("Requete sur la vue `V_Fourchette_Region`. La region n'est representee "
           "ici que par Reims (`nb_communes` = 1) : la fourchette est donc "
           "uniquement l'ecart entre les deux modeles.\n\n"
           f"La vue porte `WHERE valeur IS NOT NULL` : elle agrege "
           f"{nb_total - nb_null} faits sur les {nb_total} de la table. Les "
           f"{nb_null} faits NULL sont les `gel_dormance` de la vigne, non "
           f"calculables sur une seule annee (fenetre novembre-fevrier).\n\n")
    md += tableau_md(["region", "culture", "indicateur", "unite", "min", "max",
                      "ecart", "nb_communes", "nb_modeles"], region)

    md += "\n## 2. La vigne : le verdict depend du modele\n\n"
    md += ("Requete en etoile : `Fact_Indicateur` jointe a `Dim_Commune`, "
           "`Dim_Culture`, `Dim_Temps` et `Dim_Modele`. Le seuil de maturite "
           "vient de `Dim_Culture.gdd_maturite_cj`.\n\n")
    md += tableau_md(["commune", "horizon", "modele", "degres-jours", "seuil",
                      "verdict"], vigne)
    if len(vigne) == 2:
        bas, haut = vigne[0], vigne[1]
        md += (f"\nAvec {bas[2]}, la vigne reste a {bas[4] - bas[3]:.1f} degres-jours "
               f"sous le seuil de {bas[4]}. Avec {haut[2]}, elle le depasse de "
               f"{haut[3] - haut[4]:.1f}. Selon le modele retenu, la conclusion "
               f"s'inverse. C'est ce que la fourchette sert a montrer : afficher un "
               f"seul modele donnerait une fausse certitude.\n")

    md += "\n## 3. Verification a la main\n\n"
    md += ("Indicateur : jours de gel de la vigne au debourrement, mars a mai, "
           "t_min strictement inferieure a -2 °C (`Fenetre_Calcul`, ligne "
           "`VIGNE` / `gel`).\n\n"
           "Le comptage ci-dessous relit le CSV `data/test/series-reims-2049-complete.csv` "
           "directement, sans passer par `indicateurs.py`. Pour le refaire sans "
           "ordinateur : ouvrir le CSV, filtrer les mois 03 a 05, chercher les "
           "t_min sous -2.\n\n")
    lignes_verif = []
    for modele in sorted(gel_main):
        dates = ", ".join(f"{d.isoformat()} (t_min {t})" for d, t in gel_main[modele]) or "aucun"
        lignes_verif.append((modele, len(gel_main[modele]), dates, gel_base.get(modele)))
    md += tableau_md(["modele", "jours comptes a la main", "jours concernes",
                      "valeur en base"], lignes_verif)
    concorde = all(b is not None and float(b) == n for _, n, _, b in lignes_verif)
    if egal == 0:
        md += ("\nAucune t_min ne vaut exactement -2,0 sur la fenetre : le choix entre "
               "< et <= ne change pas le resultat.\n\n")
    else:
        md += (f"\n{egal} t_min valent exactement -2,0 sur la fenetre : le resultat "
               f"depend du choix entre < et <=.\n\n")
    md += ("Resultat : le comptage a la main et la base " +
           ("concordent.\n" if concorde else "**ne concordent pas**.\n"))

    with open(SORTIE, "w", encoding="utf-8", newline="\n") as f:
        f.write(md)
    print(md)
    print(f"Ecrit dans {SORTIE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
