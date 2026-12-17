"""Restitution du sprint 1 : la fourchette entre modeles, lue en base.

SAE 3.01 Climat & Cultures, equipe 9, pole DATA.

Interroge la vue V_Fourchette_Region et le detail par modele (requete en
etoile sur Fact_Indicateur et ses dimensions), affiche les tableaux et les
ecrit dans docs/restitution-sprint1.md, consultable sans base de donnees.

La verification a la main relit le CSV de test directement, sans passer
par indicateurs.py : elle ne recalcule pas la valeur avec le module teste.
Le CSV relu est celui de l'horizon affiche (HORIZON_DEFAUT, dix ans).

Lancement, depuis la racine du projet, apres chargement de la base par les
fichiers sql/01 a sql/05 (sql/05 est produit par python decalage.py --sql) :

    python restitution.py
"""

import csv
import os
import sys
from datetime import date

from faits import connecter, COMMUNE_DEFAUT, HORIZON_DEFAUT, CULTURES_TRAITEES

RACINE = os.path.dirname(os.path.abspath(__file__))
# Serie de Reims sur l'horizon HORIZON_DEFAUT (PROJ_2041_2050), dix ans : la
# meme periode que les faits lus en base, pour comparer moyenne a moyenne.
CSV_TEST = os.path.join(RACINE, "data", "test", "series-reims-2041-2050-projection.csv")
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
# Dim_Culture, pas d'une constante du script. Le verdict reprend la regle et
# les mots de indicateurs.verdict() : viable si gdd >= seuil, sinon insuffisant.
# Un gdd NULL n'est jamais insuffisant : en SQL, NULL >= seuil est inconnu et
# tomberait dans le ELSE. Il est donc teste en premier, comme dans decalage.py.
SQL_GDD = (
    "SELECT cu.id_culture, m.id_modele, f.valeur AS gdd, "
    "cu.gdd_maturite_cj AS seuil, "
    "f.valeur - cu.gdd_maturite_cj AS ecart_au_seuil, "
    "CASE WHEN f.valeur IS NULL THEN 'non calculable' "
    "WHEN f.valeur >= cu.gdd_maturite_cj THEN 'viable' "
    "ELSE 'insuffisant' END AS verdict "
    "FROM Fact_Indicateur f "
    "JOIN Dim_Commune c  ON c.id_commune  = f.id_commune "
    "JOIN Dim_Culture cu ON cu.id_culture = f.id_culture "
    "JOIN Dim_Temps   t  ON t.id_horizon  = f.id_horizon "
    "JOIN Dim_Modele  m  ON m.id_modele   = f.id_modele "
    "WHERE f.indicateur = 'gdd' "
    "AND c.id_commune = %(id_commune)s AND t.id_horizon = %(id_horizon)s "
    "ORDER BY cu.id_culture DESC, f.valeur"   # VIGNE d'abord, c'est le cas qui compte
)

# Requete 3 : la valeur stockee, a comparer avec le comptage a la main.
SQL_VIGNE_GEL = (
    "SELECT id_modele, valeur FROM Fact_Indicateur "
    "WHERE id_culture = 'VIGNE' AND indicateur = 'gel' "
    "AND id_commune = %(id_commune)s AND id_horizon = %(id_horizon)s "
    "ORDER BY id_modele"
)


def ecart_lisible(e):
    """Un ecart au seuil absent s'ecrit en mots, jamais en nombre signe.

    NULL dans Fact_Indicateur veut dire non calculable. SQL_GDD le distingue
    deja de 'insuffisant' : le rapport doit le distinguer aussi, sinon un
    format :+.1f leve une TypeError sur None.
    """
    return "non calculable" if e is None else f"{e:+.1f}"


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
    < et <= ne change rien. Renvoie enfin, par modele, le nombre d'annees
    distinctes qui ont des jours dans la fenetre : la base stocke une moyenne
    par annee, le comptage doit etre divise par ce nombre pour s'y comparer.

    Cette division n'est juste que pour une fenetre qui ne traverse pas le
    31 decembre (mars a mai) : une annee civile y est une campagne. Elle ne
    vaut pas pour gel_dormance (novembre a fevrier).
    """
    jours, egal, annees = {}, 0, {}
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        lecteur = csv.DictReader(f, delimiter=";")
        for l in lecteur:
            modele = l["id_modele"].strip()
            jours.setdefault(modele, [])
            annees.setdefault(modele, set())
            d = date.fromisoformat(l["date"].strip())
            if d.month in mois:
                annees[modele].add(d.year)
            t_min = l["t_min"].strip()
            if d.month in mois and t_min and float(t_min) < seuil:
                # line_num : numero de la ligne dans le fichier, en-tete compris,
                # pour la retrouver a l'oral dans un editeur.
                jours[modele].append((d, float(t_min), lecteur.line_num))
            if d.month in mois and t_min and float(t_min) == seuil:
                egal += 1
    return jours, egal, {m: len(a) for m, a in annees.items()}


def recit_verdicts(lignes):
    """Phrase sur une culture, a partir de ses lignes de SQL_GDD.

    lignes : (culture, modele, gdd, seuil, ecart, verdict), triees par gdd
    croissant. Les verdicts viennent de SQL_GDD, rien n'est recalcule ici.
    Renvoie "" si la culture n'a pas exactement deux modeles calculables.
    """
    if len(lignes) != 2 or any(l[4] is None for l in lignes):
        return ""
    bas, haut = lignes
    culture, seuil = bas[0], bas[3]
    if bas[5] != haut[5]:
        return (f"Pour `{culture}`, {bas[1]} donne {bas[2]} degres-jours, soit "
                f"{bas[4]:+.1f} par rapport au seuil de {seuil} : {bas[5]}. "
                f"{haut[1]} donne {haut[2]}, soit {haut[4]:+.1f} : {haut[5]}. "
                f"**Le verdict s'inverse selon le modele** : les deux modeles sont "
                f"a {haut[2] - bas[2]:.1f} degres-jours l'un de l'autre, un ecart "
                f"assez large pour enjamber le seuil. Un chiffre unique aurait "
                f"cache ce desaccord.\n")
    return (f"Pour `{culture}`, le verdict est {bas[5]} chez les deux modeles, a "
            f"{bas[4]:+.1f} et {haut[4]:+.1f} degres-jours du seuil de {seuil} : "
            f"le desaccord entre modeles ({haut[2] - bas[2]:.1f} degres-jours) "
            f"ne change pas la conclusion.\n")


def main():
    id_region = "44"   # Grand Est, region de Reims dans Dim_Commune
    parametres = {"id_region": id_region, "id_commune": COMMUNE_DEFAUT,
                  "id_horizon": HORIZON_DEFAUT}

    connexion = connecter()
    try:
        curseur = connexion.cursor()
        curseur.execute(SQL_REGION, parametres)
        region = curseur.fetchall()
        curseur.execute(SQL_GDD, parametres)
        gdd = curseur.fetchall()
        curseur.execute(SQL_VIGNE_GEL, parametres)
        gel_base = dict(curseur.fetchall())
        # Requete 4 : le contenu de la base, pour le paragraphe de provenance.
        curseur.execute("SELECT COUNT(*), SUM(valeur IS NULL), "
                        "COUNT(DISTINCT id_commune), COUNT(DISTINCT id_horizon), "
                        "COUNT(DISTINCT id_modele) FROM Fact_Indicateur")
        nb_total, nb_null, nb_communes, nb_horizons, nb_modeles = curseur.fetchone()
    finally:
        connexion.close()

    if not region:
        print("V_Fourchette_Region est vide : charger d'abord la base avec sql/01 "
              "a sql/05, dans l'ordre (sql/05 est produit par python decalage.py --sql).")
        return 1

    nb_null = int(nb_null or 0)
    gel_main, egal, nb_annees = gel_a_la_main(CSV_TEST)
    communes_region = max(l[7] for l in region)

    md = "# Restitution du sprint 1\n\n"
    md += (f"Genere par `python restitution.py` le {date.today()}.\n\n"
           f"**Route des chiffres** : lus dans la base MySQL locale (WampServer), "
           f"chargee par les fichiers `sql/01` a `sql/05`, dont "
           f"`sql/05-insertion-faits.sql` produit par `python decalage.py --sql`, "
           f"par quatre requetes SQL ecrites "
           f"dans `restitution.py`. Aucun chiffre de ce fichier n'est saisi a la main, "
           f"sauf la verification de la section 3, qui relit le CSV.\n\n"
           f"Contenu de la base : {nb_total} faits, {nb_communes} communes, "
           f"{nb_horizons} horizons de dix ans, {nb_modeles} modeles. Cultures "
           f"traitees par `faits.py` : "
           + ", ".join(f"`{c}`" for c in CULTURES_TRAITEES) + ".\n\n"
           f"Perimetre des tableaux : la region de Reims pour la section 1, la "
           f"commune de Reims (`{COMMUNE_DEFAUT}`) pour les sections 2 et 3, "
           f"toujours sur l'horizon `{HORIZON_DEFAUT}`.\n\n")

    md += "## 1. Fourchette entre modeles, region Grand Est\n\n"
    md += "Requete sur la vue `V_Fourchette_Region` (`sql/04-agregation-region.sql`). "
    if communes_region == 1:
        md += ("La region n'est representee ici que par une commune (`nb_communes` "
               "= 1) : la fourchette est donc uniquement l'ecart entre les "
               "modeles.\n\n")
    else:
        md += (f"La region est representee par {communes_region} communes "
               f"(`nb_communes`) : le min et le max portent sur toutes ces communes "
               f"et tous les modeles. La fourchette melange donc deux ecarts, celui "
               f"entre communes et celui entre modeles. La section 2 isole l'ecart "
               f"entre modeles sur une seule commune.\n\n")
    md += tableau_md(["region", "culture", "indicateur", "unite", "min", "max",
                      "ecart", "nb_communes", "nb_modeles"], region)
    md += ("\n**Deux limites de la vue, a connaitre** (signalees, pas corrigees : "
           "elles sont coherentes avec son role de fourchette regionale) :\n\n"
           "- Elle groupe sans `id_modele` : on lit un min et un max, mais pas "
           "quel modele donne lequel. L'identite des modeles est perdue par "
           "construction. La section 2 la retrouve par une requete en etoile.\n"
           f"- Elle porte `WHERE valeur IS NOT NULL` : un fait non calculable "
           f"n'entre ni dans le min ni dans le max. ")
    if nb_null == 0:
        md += (f"Aucun des {nb_total} faits n'est NULL aujourd'hui : le filtre "
               f"n'ecarte rien.\n")
    else:
        md += (f"Elle ne voit que {nb_total - nb_null} faits sur {nb_total} : "
               f"{nb_null} sont NULL, donc non calculables.\n")

    md += "\n## 2. Verdict par culture et par modele, a Reims\n\n"
    md += ("Requete en etoile : `Fact_Indicateur` jointe a `Dim_Commune`, "
           "`Dim_Culture`, `Dim_Temps` et `Dim_Modele`. Le seuil de maturite "
           "vient de `Dim_Culture.gdd_maturite_cj`. Verdict : viable si les "
           "degres-jours atteignent le seuil, insuffisant s'ils ne l'atteignent "
           "pas, non calculable si la valeur est absente (meme regle que "
           "`indicateurs.verdict`).\n\n")
    md += tableau_md(["culture", "modele", "degres-jours", "seuil",
                      "ecart au seuil", "verdict"],
                     [(c, m, v, s, ecart_lisible(e), vd) for c, m, v, s, e, vd in gdd])

    # Une phrase par culture, dans l'ordre de SQL_GDD (lignes deja triees par
    # culture puis par gdd croissant).
    for culture in dict.fromkeys(l[0] for l in gdd):
        recit = recit_verdicts([l for l in gdd if l[0] == culture])
        if recit:
            md += "\n" + recit
    md += ("\nPour une autre commune ou le verdict de la vigne s'inverse selon le "
           "modele, voir `livrables/decalage-zones-2050.csv` "
           "(produit par `decalage.py`), colonne `concordance`, ligne Lille. "
           "C'est la que la fourchette entre modeles change la conclusion.\n")

    md += "\n## 3. Verification a la main\n\n"
    md += ("Indicateur : jours de gel de la vigne au debourrement, mars a mai, "
           "t_min strictement inferieure a -2 °C (`Fenetre_Calcul`, ligne "
           "`VIGNE` / `gel`).\n\n"
           f"Le comptage ci-dessous relit le CSV `data/test/series-reims-2041-2050-projection.csv` "
           f"(Reims, `{HORIZON_DEFAUT}`, dix ans) directement, sans passer par "
           f"`indicateurs.py`. Pour le refaire sans programme : ouvrir le CSV, "
           f"filtrer les mois 03 a 05, chercher les t_min (5e colonne) sous -2.\n\n"
           "La base stocke une moyenne par annee. Le total compte a la main est donc "
           "divise par le nombre d'annees du fichier. Cette division simple est juste "
           "parce que la fenetre mars a mai ne traverse pas le 31 decembre : une "
           "annee civile y est exactement une campagne. Elle ne vaudrait pas pour "
           "`gel_dormance` (novembre a fevrier), qui n'est pas verifie ici.\n\n")
    lignes_verif = []
    for modele in sorted(gel_main):
        dates = ", ".join(f"{d.isoformat()}, t_min {t}, ligne {n} du CSV"
                          for d, t, n in gel_main[modele]) or "aucun"
        n = len(gel_main[modele])
        moyenne = round(n / nb_annees[modele], 1) if nb_annees[modele] else None
        lignes_verif.append((modele, n, nb_annees[modele], moyenne, dates,
                             gel_base.get(modele)))
    md += tableau_md(["modele", "jours comptes a la main", "annees",
                      "moyenne par an", "jours concernes", "valeur en base"],
                     lignes_verif)
    md += ("\nPour montrer la ligne a l'oral, depuis la racine du projet :\n\n"
           "```\n"
           "findstr \"2047-03-17\" data\\test\\series-reims-2041-2050-projection.csv   (Windows)\n"
           "grep 2047-03-17 data/test/series-reims-2041-2050-projection.csv           (Linux, macOS, Git Bash)\n"
           "```\n")
    concorde = all(b is not None and m is not None and float(b) == m
                   for _, _, _, m, _, b in lignes_verif)
    if egal == 0:
        md += ("\nAucune t_min ne vaut exactement -2,0 sur la fenetre : le choix entre "
               "< et <= ne change pas le resultat.\n\n")
    else:
        md += (f"\n{egal} t_min a exactement -2,0 sur la fenetre : le resultat "
               f"depend du choix entre < et <=. Le comptage ci-dessus suit le < "
               f"strict qu'applique `indicateurs.py` : pour la vigne, l'operateur "
               f"de gel est indetermine dans les sources (`op_gel`) et le module "
               f"retombe sur <.\n\n")
    md += ("Resultat : le comptage a la main et la base " +
           ("concordent.\n" if concorde else "**ne concordent pas**.\n"))

    with open(SORTIE, "w", encoding="utf-8", newline="\n") as f:
        f.write(md)
    print(md)
    print(f"Ecrit dans {SORTIE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
