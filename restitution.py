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
    < et <= ne change rien.
    """
    jours, egal = {}, 0
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        lecteur = csv.DictReader(f, delimiter=";")
        for l in lecteur:
            modele = l["id_modele"].strip()
            jours.setdefault(modele, [])
            d = date.fromisoformat(l["date"].strip())
            t_min = l["t_min"].strip()
            if d.month in mois and t_min and float(t_min) < seuil:
                # line_num : numero de la ligne dans le fichier, en-tete compris,
                # pour la retrouver a l'oral dans un editeur.
                jours[modele].append((d, float(t_min), lecteur.line_num))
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
        curseur.execute(SQL_GDD, parametres)
        gdd = curseur.fetchall()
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
    md += (f"Genere par `python restitution.py` le {date.today()}.\n\n"
           f"**Route des chiffres** : lus dans la base MySQL locale (WampServer), "
           f"remplie par `python faits.py --ecrire`, par trois requetes SQL ecrites "
           f"dans `restitution.py`. Aucun chiffre de ce fichier n'est saisi a la main, "
           f"sauf la verification de la section 3, qui relit le CSV.\n\n"
           f"Perimetre : une commune (Reims, `{COMMUNE_DEFAUT}`), un horizon "
           f"(`{HORIZON_DEFAUT}`, annee 2049 seule), deux modeles, deux cultures "
           f"(`MAIS_GRAIN`, `VIGNE`), soit {nb_total} faits. C'est le perimetre "
           f"voulu : seules ces deux cultures ont tous leurs seuils sources.\n\n")

    md += "## 1. Fourchette entre modeles, region Grand Est\n\n"
    md += ("Requete sur la vue `V_Fourchette_Region` (`sql/04-agregation-region.sql`). "
           "La region n'est representee ici que par Reims (`nb_communes` = 1) : la "
           "fourchette est donc uniquement l'ecart entre les deux modeles.\n\n")
    md += tableau_md(["region", "culture", "indicateur", "unite", "min", "max",
                      "ecart", "nb_communes", "nb_modeles"], region)
    md += ("\n**Deux limites de la vue, a connaitre** (signalees, pas corrigees : "
           "elles sont coherentes avec son role de fourchette regionale) :\n\n"
           "- Elle groupe sans `id_modele` : on lit un min et un max, mais pas "
           "quel modele donne lequel. L'identite des modeles est perdue par "
           "construction. La section 2 la retrouve par une requete en etoile.\n"
           f"- Elle porte `WHERE valeur IS NOT NULL` : elle ne voit que "
           f"{nb_total - nb_null} faits sur {nb_total}. Les {nb_null} faits exclus "
           f"sont les `gel_dormance` de la vigne, NULL parce que leur fenetre "
           f"(novembre a fevrier) se moyenne par campagne complete et que la "
           f"serie, 2049 seule, n'en contient aucune.\n")

    md += "\n## 2. La vigne : le verdict depend du modele\n\n"
    md += ("Requete en etoile : `Fact_Indicateur` jointe a `Dim_Commune`, "
           "`Dim_Culture`, `Dim_Temps` et `Dim_Modele`. Le seuil de maturite "
           "vient de `Dim_Culture.gdd_maturite_cj`. Verdict : viable si les "
           "degres-jours atteignent le seuil, insuffisant s'ils ne l'atteignent "
           "pas, non calculable si la valeur est absente (meme regle que "
           "`indicateurs.verdict`).\n\n")
    md += tableau_md(["culture", "modele", "degres-jours", "seuil",
                      "ecart au seuil", "verdict"],
                     [(c, m, v, s, ecart_lisible(e), vd) for c, m, v, s, e, vd in gdd])

    vigne = [l for l in gdd if l[0] == "VIGNE"]
    mais = [l for l in gdd if l[0] == "MAIS_GRAIN"]
    if len(vigne) == 2 and all(l[4] is not None for l in vigne):
        bas, haut = vigne   # tries par valeur croissante
        md += (f"\nPour la vigne, {bas[1]} donne {bas[2]} degres-jours, soit "
               f"{bas[4]:+.1f} par rapport au seuil de {bas[3]} : insuffisant. "
               f"{haut[1]} donne {haut[2]}, soit {haut[4]:+.1f} : viable. "
               f"**Le verdict s'inverse selon le modele**, et les deux modeles sont "
               f"a {haut[2] - bas[2]:.1f} degres-jours l'un de l'autre. Ils ne sont "
               f"pas proches : leur ecart est assez large pour enjamber le seuil. "
               f"C'est ce qu'une fourchette entre modeles doit montrer : un chiffre "
               f"unique aurait cache ce desaccord.\n")
    if len(mais) == 2 and all(l[4] is not None for l in mais):
        md += (f"\nLe mais, lui, est viable chez les deux modeles, a "
               f"{min(l[4] for l in mais):+.1f} et {max(l[4] for l in mais):+.1f} "
               f"degres-jours du seuil de {mais[0][3]} : ici le desaccord entre "
               f"modeles ne change pas la conclusion.\n")

    md += "\n## 3. Verification a la main\n\n"
    md += ("Indicateur : jours de gel de la vigne au debourrement, mars a mai, "
           "t_min strictement inferieure a -2 °C (`Fenetre_Calcul`, ligne "
           "`VIGNE` / `gel`).\n\n"
           "Le comptage ci-dessous relit le CSV `data/test/series-reims-2049-complete.csv` "
           "directement, sans passer par `indicateurs.py`. Pour le refaire sans "
           "programme : ouvrir le CSV, filtrer les mois 03 a 05, chercher les "
           "t_min (5e colonne) sous -2.\n\n")
    lignes_verif = []
    for modele in sorted(gel_main):
        dates = ", ".join(f"{d.isoformat()}, t_min {t}, ligne {n} du CSV"
                          for d, t, n in gel_main[modele]) or "aucun"
        lignes_verif.append((modele, len(gel_main[modele]), dates, gel_base.get(modele)))
    md += tableau_md(["modele", "jours comptes a la main", "jours concernes",
                      "valeur en base"], lignes_verif)
    md += ("\nPour montrer la ligne a l'oral, depuis la racine du projet :\n\n"
           "```\n"
           "findstr \"2049-03-01\" data\\test\\series-reims-2049-complete.csv   (Windows)\n"
           "grep 2049-03-01 data/test/series-reims-2049-complete.csv           (Linux, macOS, Git Bash)\n"
           "```\n")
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
