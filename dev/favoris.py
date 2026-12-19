"""Favoris d'un compte : une combinaison commune × culture, propre à chaque compte."""
from dev import comptes


def lister(id_compte):
    """Favoris du compte, avec les noms à afficher, triés par commune puis par culture."""
    with comptes.transaction() as cur:
        cur.execute('''SELECT f.id_commune, c.nom AS commune, c.nom_region, f.id_culture, k.nom AS culture
            FROM Favori f
            JOIN Dim_Commune c ON c.id_commune = f.id_commune
            JOIN Dim_Culture k ON k.id_culture = f.id_culture
            WHERE f.id_compte = %s
            ORDER BY c.nom, k.nom''', (id_compte,))
        return cur.fetchall()


def existe(id_compte, id_commune, id_culture):
    with comptes.transaction() as cur:
        cur.execute('SELECT id_favori FROM Favori WHERE id_compte = %s AND id_commune = %s AND id_culture = %s',
                    (id_compte, id_commune, id_culture))
        return bool(cur.fetchall())


def ajouter(id_compte, id_commune, id_culture):
    """Ajoute le favori. Renvoie False s'il existait déjà, sans créer de doublon."""
    try:
        with comptes.transaction() as cur:
            cur.execute('SELECT id_favori FROM Favori WHERE id_compte = %s AND id_commune = %s AND id_culture = %s',
                        (id_compte, id_commune, id_culture))
            if cur.fetchall():
                return False
            cur.execute('INSERT INTO Favori (id_compte, id_commune, id_culture) VALUES (%s, %s, %s)',
                        (id_compte, id_commune, id_culture))
            return True
    except Exception as exc:
        # Deux clics simultanés : la contrainte d'unicité (sql/08) refuse le second.
        if getattr(exc, 'errno', None) == 1062:
            return False
        raise


def retirer(id_compte, id_commune, id_culture):
    """Retire le favori du compte. Renvoie False s'il n'existait pas."""
    with comptes.transaction() as cur:
        cur.execute('DELETE FROM Favori WHERE id_compte = %s AND id_commune = %s AND id_culture = %s',
                    (id_compte, id_commune, id_culture))
        return cur.rowcount == 1
