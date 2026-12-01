"""Lecture des dimensions et des faits (requêtes paramétrées)."""
from faits import connecter


def lire(sql, params=()):
    conn = connecter()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params)
        return cur.fetchall()
    finally:
        conn.close()


def selections():
    return (lire('SELECT id_commune, nom, nom_region FROM Dim_Commune ORDER BY nom'),
            lire("SELECT id_culture, nom FROM Dim_Culture WHERE perimetre = 'MVP' ORDER BY nom"))


def selection(commune, culture):
    villes = lire('SELECT * FROM Dim_Commune WHERE id_commune = %s', (commune,))
    cultures = lire("SELECT * FROM Dim_Culture WHERE id_culture = %s AND perimetre = 'MVP'", (culture,))
    return (villes[0] if villes else None, cultures[0] if cultures else None)


def horizons():
    return lire('SELECT * FROM Dim_Temps ORDER BY annee_debut')


def resultats(commune, culture):
    return lire('''SELECT f.*, t.libelle, t.annee_debut, t.annee_fin
        FROM Fact_Indicateur f JOIN Dim_Temps t ON t.id_horizon = f.id_horizon
        WHERE f.id_commune = %s AND f.id_culture = %s
        ORDER BY t.annee_debut, f.indicateur, f.id_modele''', (commune, culture))
