"""Compare sql/05-insertion-faits.sql a sa version commitee, hors dates.

Regenerer le fichier un autre jour change ses 1601 lignes : l'en-tete porte la
date de generation et chaque INSERT porte sa colonne date_calcul. Un git diff
ordinaire signale donc tout le fichier et n'apprend rien. Ce script remplace
toute date par un marqueur avant de comparer, et dit si les faits eux-memes
ont bouge.

Sert a verifier qu'un changement de code ne change pas les faits, ou au
contraire a mesurer de combien il les change.

    python comparer_faits.py                 # contre HEAD
    python comparer_faits.py origin/main     # contre une autre reference
"""

import re
import subprocess
import sys

FICHIER = "sql/05-insertion-faits.sql"
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

# Cle d'un fait : les cinq colonnes qui l'identifient dans Fact_Indicateur.
INSERTION = re.compile(
    r"VALUES \('([^']*)', '([^']*)', '([^']*)', '([^']*)', '([^']*)', "
    r"([^,]*), '([^']*)', ([^,]*), ")


def sans_dates(texte):
    return DATE.sub("DATE", texte)


def faits(texte):
    """Renvoie cle -> (valeur, nb_annees) pour chaque INSERT du fichier."""
    trouves = {}
    for l in texte.splitlines():
        m = INSERTION.search(l)
        if m:
            trouves[m.group(1, 2, 3, 4, 5)] = (m.group(6), m.group(8))
    return trouves


def main():
    reference = sys.argv[1] if len(sys.argv) > 1 else "HEAD"

    r = subprocess.run(["git", "show", f"{reference}:{FICHIER}"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(f"Impossible de lire {FICHIER} dans {reference} :\n{r.stderr.strip()}",
              file=sys.stderr)
        return 2
    avant = r.stdout
    try:
        with open(FICHIER, encoding="utf-8") as f:
            apres = f.read()
    except OSError as e:
        print(f"Impossible de lire {FICHIER} sur le disque : {e}", file=sys.stderr)
        return 2

    if sans_dates(avant) == sans_dates(apres):
        print(f"Identique a {reference} hors dates : aucun fait n'a change.")
        print("Le git diff que tu vois ne porte que sur la date de generation")
        print("et sur les colonnes date_calcul. Rien a verifier.")
        return 0

    a, b = faits(avant), faits(apres)
    disparus = sorted(set(a) - set(b))
    apparus = sorted(set(b) - set(a))
    changes = sorted(k for k in set(a) & set(b) if a[k] != b[k])

    print(f"Differences reelles avec {reference} :")
    print(f"  {len(a)} faits avant, {len(b)} apres")
    print(f"  {len(apparus)} apparus, {len(disparus)} disparus, {len(changes)} modifies")

    for titre, liste in (("apparus", apparus), ("disparus", disparus)):
        for k in liste[:10]:
            print(f"  {titre} : {' '.join(k)}")
        if len(liste) > 10:
            print(f"  ... et {len(liste) - 10} autres {titre}")

    for k in changes[:20]:
        print(f"  modifie : {' '.join(k)}")
        print(f"            valeur {a[k][0]} -> {b[k][0]}, "
              f"nb_annees {a[k][1]} -> {b[k][1]}")
    if len(changes) > 20:
        print(f"  ... et {len(changes) - 20} autres faits modifies")

    return 1


if __name__ == "__main__":
    sys.exit(main())
