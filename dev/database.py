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


def compte_par_email(email):
    lignes = lire(
        'SELECT id_compte, email, mot_de_passe FROM Compte WHERE email = %s',
        (email,)
    )
    return lignes[0] if lignes else None


def creer_compte(email, empreinte):
    conn = connecter()
    try:
        cur = conn.cursor()
        cur.execute(
            'INSERT INTO Compte (email, mot_de_passe, date_creation) VALUES (%s, %s, %s)',
            (email, empreinte, __import__('datetime').datetime.now())
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def creer_session_visiteur():
    import uuid
    from datetime import datetime, timedelta
    identifiant = str(uuid.uuid4())
    conn = connecter()
    try:
        cur = conn.cursor()
        maintenant = datetime.now()
        cur.execute(
            'INSERT INTO Session_Visiteur (id_session, date_creation, date_expiration) VALUES (%s, %s, %s)',
            (identifiant, maintenant, maintenant + timedelta(days=30))
        )
        conn.commit()
        return identifiant
    finally:
        conn.close()


def supprimer_session_visiteur(identifiant):
    if not identifiant:
        return
    conn = connecter()
    try:
        cur = conn.cursor()
        cur.execute('DELETE FROM Session_Visiteur WHERE id_session = %s', (identifiant,))
        conn.commit()
    finally:
        conn.close()


def actualiser_visite_compte(id_compte):
    conn = connecter()
    try:
        cur = conn.cursor()
        cur.execute('UPDATE Compte SET derniere_visite = %s WHERE id_compte = %s',
                    (__import__('datetime').datetime.now(), id_compte))
        conn.commit()
    finally:
        conn.close()
