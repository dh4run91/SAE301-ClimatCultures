"""Comptes et sessions révocables, sans données personnelles dans les logs."""
import re
from uuid import uuid4
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
import bcrypt
from faits import connecter

EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+", re.ASCII)


def email_valide(value):
    return len(value) <= 255 and len(value.partition('@')[0]) <= 64 and EMAIL.fullmatch(value) is not None


def password_valide(value, minimum=12):
    return minimum <= len(value) and len(value.encode('utf-8')) <= 72 and '\x00' not in value


def maintenant():
    return datetime.now(timezone.utc).replace(tzinfo=None)


@contextmanager
def transaction():
    conn = connecter()
    try:
        cur = conn.cursor(dictionary=True, prepared=True)
        try:
            yield cur
            conn.commit()
        finally:
            cur.close()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def creer(email, password):
    empreinte = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode('ascii')
    with transaction() as cur:
        cur.execute('INSERT INTO Compte (email, mot_de_passe, date_creation, derniere_visite) VALUES (%s,%s,%s,%s)',
                    (email, empreinte, maintenant(), maintenant()))
        return cur.lastrowid


# Empreinte factice pour éviter un retour immédiat si le compte est inconnu.
_DUMMY = bcrypt.hashpw(b'compte-inexistant', bcrypt.gensalt(rounds=12))


def authentifier(email, password):
    with transaction() as cur:
        cur.execute('SELECT id_compte, mot_de_passe FROM Compte WHERE email = %s', (email,))
        rows = cur.fetchall()
        row = rows[0] if rows else None
    try:
        ok = bcrypt.checkpw(password.encode(), row['mot_de_passe'].encode() if row else _DUMMY)
    except ValueError:
        ok = False
    return row['id_compte'] if row and ok else None


def ouvrir(id_compte, ancien=None):
    ident = str(uuid4()); now = maintenant()
    with transaction() as cur:
        if ancien:
            cur.execute('DELETE FROM Session_Visiteur WHERE id_session = %s', (ancien,))
        cur.execute('INSERT INTO Session_Visiteur (id_session, date_creation, date_expiration, id_compte) VALUES (%s,%s,%s,%s)',
                    (ident, now, now + timedelta(days=30), id_compte))
        cur.execute('UPDATE Compte SET derniere_visite = %s WHERE id_compte = %s', (now, id_compte))
    return ident


def lire_session(ident):
    with transaction() as cur:
        cur.execute('''SELECT c.id_compte, c.email, c.date_creation, c.derniere_visite
            FROM Session_Visiteur s JOIN Compte c ON c.id_compte=s.id_compte
            WHERE s.id_session=%s AND s.date_expiration>%s''', (ident, maintenant()))
        rows = cur.fetchall()
        row = rows[0] if rows else None
        if row:
            cur.execute('UPDATE Compte SET derniere_visite=%s WHERE id_compte=%s', (maintenant(), row['id_compte']))
        return row


def fermer(ident):
    with transaction() as cur:
        cur.execute('DELETE FROM Session_Visiteur WHERE id_session=%s', (ident,))


def limiter(cle):
    """Maximum 10 tentatives par fenêtre de 15 minutes, partagé entre workers."""
    now = maintenant(); fenetre = now.replace(minute=now.minute // 15 * 15, second=0, microsecond=0)
    with transaction() as cur:
        cur.execute('DELETE FROM Auth_Limite WHERE expiration <= %s', (now,))
        cur.execute('''INSERT INTO Auth_Limite (cle, expiration, tentatives) VALUES (%s,%s,1)
            ON DUPLICATE KEY UPDATE tentatives=tentatives+1''', (cle, fenetre+timedelta(minutes=15)))
        cur.execute('SELECT tentatives FROM Auth_Limite WHERE cle=%s', (cle,))
        return cur.fetchall()[0]['tentatives'] <= 10


def verifier_mot_de_passe(id_compte, password):
    with transaction() as cur:
        cur.execute('SELECT mot_de_passe FROM Compte WHERE id_compte=%s', (id_compte,))
        rows = cur.fetchall()
    try:
        return bool(rows and bcrypt.checkpw(password.encode(), rows[0]['mot_de_passe'].encode()))
    except ValueError:
        return False


def modifier_email(id_compte, email):
    with transaction() as cur:
        cur.execute('UPDATE Compte SET email=%s WHERE id_compte=%s', (email, id_compte))


def supprimer(id_compte):
    with transaction() as cur:
        cur.execute('DELETE FROM Compte WHERE id_compte=%s', (id_compte,))


def exporter(id_compte):
    with transaction() as cur:
        cur.execute('SELECT email, date_creation, derniere_visite FROM Compte WHERE id_compte=%s', (id_compte,))
        rows = cur.fetchall()
        if not rows:
            return None
        resultat = rows[0]
        cur.execute('SELECT id_commune, id_culture FROM Favori WHERE id_compte=%s', (id_compte,))
        resultat['favoris'] = cur.fetchall()
        return resultat
