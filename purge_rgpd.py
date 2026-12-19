"""Purge RGPD : supprime les sessions et les fenêtres de limitation expirées.

À lancer chaque nuit par une tâche planifiée AlwaysData (Avancé > Tâches
planifiées), avec l'interpréteur du virtualenv :
    /home/COMPTE/CHEMIN/venv/bin/python /home/COMPTE/CHEMIN/purge_rgpd.py

Même effet que les deux DELETE de sql/07-purge-rgpd.sql. Le script ne
supprime AUCUN compte : il compte seulement ceux inactifs depuis plus de
24 mois, à traiter à la main après l'e-mail d'avertissement.
Code de sortie 0 si tout va bien, 1 sinon (AlwaysData envoie alors un e-mail).
"""
import sys

from faits import connecter


def purger(conn):
    """Supprime ce qui est expiré, valide la transaction et renvoie les compteurs."""
    cur = conn.cursor()
    cur.execute('DELETE FROM Session_Visiteur WHERE date_expiration <= UTC_TIMESTAMP()')
    sessions = cur.rowcount
    cur.execute('DELETE FROM Auth_Limite WHERE expiration <= UTC_TIMESTAMP()')
    limites = cur.rowcount
    cur.execute('SELECT COUNT(*) FROM Compte WHERE COALESCE(derniere_visite, date_creation) '
                '< UTC_TIMESTAMP() - INTERVAL 24 MONTH')
    inactifs = cur.fetchone()[0]
    conn.commit()
    return {'sessions': sessions, 'limites': limites, 'comptes_inactifs': inactifs}


def main():
    try:
        conn = connecter()
    except Exception as exc:
        print(f'Purge impossible : connexion refusée ({type(exc).__name__}).', file=sys.stderr)
        return 1
    try:
        resultat = purger(conn)
    except Exception as exc:
        conn.rollback()
        print(f'Purge annulée ({type(exc).__name__}).', file=sys.stderr)
        return 1
    finally:
        conn.close()
    print(f"Purge RGPD : {resultat['sessions']} session(s) et {resultat['limites']} fenêtre(s) "
          f"supprimée(s) ; {resultat['comptes_inactifs']} compte(s) inactif(s) depuis plus de "
          f"24 mois, à traiter à la main.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
