"""Controle de coherence des seuils des cultures.

SAE 3.01 Climat & Cultures, equipe 9, pole DATA.

Compare, pour les huit colonnes de seuils des dix cultures du referentiel
(t_base, t_plafond, gdd_maturite, gel, besoin_eau, t_opt_min, t_opt_max,
stress), les valeurs trouvees dans :
  1. data/referentiel-cultures-v2.csv
  2. sql/02-insertion-dimensions.sql (INSERT INTO Dim_Culture)

Pour les quatre cultures du MVP, une troisieme source s'ajoute, sur les cinq
colonnes que le module porte (t_base, t_plafond, gdd_maturite, gel, stress) :
  3. indicateurs.py (dictionnaire CULTURES)
Les six autres cultures n'y figurent pas : elles sont comparees a deux sources.
Une culture presente dans une source et absente d'une autre est un ecart.

Avec l'option --base, il ajoute une source pour les dix cultures :
  4. la table Dim_Culture de la base MySQL (parametres dans .env)

Il compare aussi le sens de la comparaison (operateur_gel, operateur_stress du
CSV, op_gel et op_stress du module). Le SQL et la base ne portent pas ces
colonnes.

Lecture seule : ce script ne modifie aucun fichier ni aucune table.

Lancement, depuis la racine du projet :

    python controle_seuils.py           compare les fichiers, sans base
    python controle_seuils.py --base    compare aussi la table Dim_Culture

Code de sortie : 0 si les sources concordent, 1 sinon, 2 si la base est
injoignable.
"""

import csv
import os
import re
import sys

RACINE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, RACINE)

import indicateurs as ind  # noqa: E402

CHEMIN_CSV = os.path.join(RACINE, "data", "referentiel-cultures-v2.csv")
CHEMIN_SQL = os.path.join(RACINE, "sql", "02-insertion-dimensions.sql")

# nom du champ commun -> colonne du CSV (et de Dim_Culture, qui porte les memes noms)
COLONNES_CSV = {
    "t_base": "t_base_c",
    "t_plafond": "t_plafond_gdd_c",
    "gdd_maturite": "gdd_maturite_cj",
    "gel": "seuil_gel_c",
    "besoin_eau": "besoin_eau_mm",
    "t_opt_min": "t_opt_min_c",
    "t_opt_max": "t_opt_max_c",
    "stress": "seuil_stress_thermique_c",
}

# Les champs que le dictionnaire CULTURES de indicateurs.py porte aussi. Le
# calcul n'utilise ni le besoin en eau ni les temperatures optimales.
CHAMPS_MODULE = ("t_base", "t_plafond", "gdd_maturite", "gel", "stress")

# nom du champ du module -> colonne du CSV, pour les operateurs de comparaison.
OPERATEURS_CSV = {
    "op_gel": "operateur_gel",
    "op_stress": "operateur_stress",
}

# Un nombre SQL : entier, decimal, negatif, ou NULL.
NOMBRE = r"(-?\d+(?:\.\d+)?|NULL)"

# Debut d'une ligne de l'INSERT Dim_Culture : identifiant, nom, type, puis
# t_base, t_plafond, gdd_maturite, seuil_gel, besoin_eau, t_opt_min, t_opt_max,
# seuil_stress.
MOTIF_LIGNE_SQL = re.compile(
    r"\('([A-Z_]+)',\s*'(?:[^']|'')*',\s*'[a-z_]+',\s*"
    + r",\s*".join([NOMBRE] * 8)
)


def en_nombre(texte):
    """Convertit un texte en float, ou None si vide ou NULL."""
    if texte is None:
        return None
    texte = str(texte).strip()
    if texte == "" or texte.upper() == "NULL":
        return None
    return float(texte.replace(",", "."))


def lire_csv():
    """Renvoie {id_culture: {champ: valeur}} depuis le referentiel CSV."""
    resultat = {}
    with open(CHEMIN_CSV, encoding="utf-8-sig", newline="") as f:
        for ligne in csv.DictReader(f, delimiter=";"):
            resultat[ligne["id_culture"]] = {
                champ: en_nombre(ligne[colonne])
                for champ, colonne in COLONNES_CSV.items()
            }
    return resultat


def lire_operateurs_csv():
    """Renvoie {id_culture: {champ: texte}} pour les operateurs du referentiel.

    Une colonne absente du CSV donne « absent » ; une case vide donne « vide ».
    """
    resultat = {}
    with open(CHEMIN_CSV, encoding="utf-8-sig", newline="") as f:
        for ligne in csv.DictReader(f, delimiter=";"):
            resultat[ligne["id_culture"]] = {
                champ: (ligne[colonne].strip() or "vide") if colonne in ligne else "absent"
                for champ, colonne in OPERATEURS_CSV.items()
            }
    return resultat


def lire_sql():
    """Renvoie {id_culture: {champ: valeur}} depuis le script SQL."""
    with open(CHEMIN_SQL, encoding="utf-8") as f:
        texte = f.read()
    resultat = {}
    for m in MOTIF_LIGNE_SQL.finditer(texte):
        (id_culture, t_base, t_plafond, gdd, gel, eau,
         opt_min, opt_max, stress) = m.groups()
        resultat[id_culture] = {
            "t_base": en_nombre(t_base),
            "t_plafond": en_nombre(t_plafond),
            "gdd_maturite": en_nombre(gdd),
            "gel": en_nombre(gel),
            "besoin_eau": en_nombre(eau),
            "t_opt_min": en_nombre(opt_min),
            "t_opt_max": en_nombre(opt_max),
            "stress": en_nombre(stress),
        }
    return resultat


def lire_base():
    """Renvoie {id_culture: {champ: valeur}} depuis la table Dim_Culture.

    Meme forme que lire_sql(). Les colonnes de Dim_Culture portent les memes
    noms que celles du CSV (t_base_c, t_plafond_gdd_c...), donc COLONNES_CSV
    sert aussi ici.
    """
    # Import ici et pas en tete de fichier : sans --base, le script ne doit
    # ni importer mysql.connector ni se connecter. faits.connecter() fait
    # deja l'import paresseux du connecteur et la lecture du .env.
    import faits

    colonnes = ", ".join(COLONNES_CSV.values())
    requete = f"SELECT id_culture, {colonnes} FROM Dim_Culture"
    connexion = faits.connecter()
    try:
        curseur = connexion.cursor()
        curseur.execute(requete)
        resultat = {}
        for ligne in curseur.fetchall():
            id_culture = ligne[0]
            # ligne[1:] suit l'ordre de COLONNES_CSV. MySQL renvoie des
            # Decimal ou None : en_nombre les ramene a float ou None, comme
            # pour les autres sources.
            resultat[id_culture] = {
                champ: en_nombre(valeur)
                for champ, valeur in zip(COLONNES_CSV, ligne[1:])
            }
        return resultat
    finally:
        connexion.close()


def lire_module():
    """Renvoie {id_culture: {champ: valeur}} depuis le dictionnaire CULTURES."""
    return {
        id_culture: {champ: en_nombre(valeurs[champ]) for champ in CHAMPS_MODULE}
        for id_culture, valeurs in ind.CULTURES.items()
    }


def controler_operateurs():
    """Compare les operateurs du CSV a ceux du module. Renvoie le nombre d'ecarts."""
    csv_ops = lire_operateurs_csv()
    nb_ecarts = 0
    for id_culture, valeurs in ind.CULTURES.items():
        print(f"=== operateurs {id_culture} " + "=" * (28 - len(id_culture)))
        for champ in OPERATEURS_CSV:
            module = valeurs[champ]
            fichier = csv_ops.get(id_culture, {}).get(champ, "absent")
            if module == fichier:
                etat = "OK     "
            else:
                etat = "ECART  "
                nb_ecarts += 1
            print(f"{etat}{champ:<13} csv={fichier}  module={module}  sql=non porte")
        print()
    return nb_ecarts


def montrer(valeur):
    return "vide" if valeur is None else f"{valeur:g}"


def comparer(sources):
    """Compare les sources, culture par culture et champ par champ.

    sources : {nom_de_source: {id_culture: {champ: valeur}}}. La source
    « module » ne porte que CHAMPS_MODULE et que les cultures du MVP : pour
    les autres, elle est simplement ignoree. Toute autre source doit porter
    toutes les cultures et tous les champs : une culture absente d'une source
    s'y lit « absent » et compte comme un ecart.

    Renvoie (blocs, nb_ecarts, nb_valeurs). blocs est une liste de
    (id_culture, perimetre, [(etat, champ, detail), ...]) dans l'ordre du
    CSV, puis les cultures qui n'y sont pas. nb_valeurs compte les couples
    (culture, champ) compares.
    """
    ordre = list(sources["csv"])
    for donnees in sources.values():
        ordre += [c for c in donnees if c not in ordre]

    blocs, nb_ecarts, nb_valeurs = [], 0, 0
    for id_culture in ordre:
        en_module = id_culture in sources.get("module", {})
        lignes = []
        for champ in COLONNES_CSV:
            valeurs = {}
            for nom, donnees in sources.items():
                if nom == "module" and (not en_module or champ not in CHAMPS_MODULE):
                    continue
                valeurs[nom] = (donnees[id_culture][champ]
                                if id_culture in donnees else "absent")
            nb_valeurs += 1
            if len({str(v) for v in valeurs.values()}) == 1:
                etat = "OK     "
            else:
                etat = "ECART  "
                nb_ecarts += 1
            detail = "  ".join(
                f"{nom}={v if isinstance(v, str) else montrer(v)}"
                for nom, v in valeurs.items()
            )
            lignes.append((etat, champ, detail))
        blocs.append((id_culture, "MVP" if en_module else "hors MVP", lignes))
    return blocs, nb_ecarts, nb_valeurs


def main():
    sources = {"csv": lire_csv(), "sql": lire_sql(), "module": lire_module()}

    # La base n'est lue que sur demande : sans --base, aucun import MySQL,
    # aucune connexion. Le script tourne alors sur une machine sans base.
    if "--base" in sys.argv[1:]:
        try:
            sources["base"] = lire_base()
        except Exception as erreur:
            # Connecteur absent, variable manquante dans .env, base
            # injoignable, mauvais identifiants : on le dit en une ligne
            # au lieu d'afficher une trace Python.
            print(f"Lecture de Dim_Culture impossible : {type(erreur).__name__}: {erreur}")
            print("Verifier .env (DB_HOST, DB_USER, DB_PASSWORD, DB_NAME) "
                  "et que mysql-connector-python est installe.")
            return 2

    blocs, nb_ecarts, nb_valeurs = comparer(sources)
    for id_culture, perimetre, lignes in blocs:
        titre = f"{id_culture} ({perimetre})"
        print(f"=== {titre} " + "=" * max(3, 44 - len(titre)))
        for etat, champ, detail in lignes:
            print(f"{etat}{champ:<13} {detail}")
        print()

    nb_ecarts += controler_operateurs()

    fichiers = "CSV et SQL" + (" et table Dim_Culture" if "base" in sources else "")
    if nb_ecarts == 0:
        print(f"Les sources concordent : {len(blocs)} cultures, {nb_valeurs} valeurs "
              f"comparees entre {fichiers}, plus le module pour les "
              f"{len(sources['module'])} cultures du MVP.")
        return 0
    print(f"{nb_ecarts} ecart(s) a reporter dans tous les endroits qui portent les seuils.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
