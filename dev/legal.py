"""Pages légales : mentions légales et données personnelles."""
import os

from flask import Blueprint, render_template

from dev import comptes

bp = Blueprint('legal', __name__)

MISE_A_JOUR = '19 décembre 2026'


def contact():
    """Adresse de contact lue dans .env (CONTACT_RGPD), vide si absente ou invalide."""
    valeur = os.getenv('CONTACT_RGPD', '').strip()
    return valeur if comptes.email_valide(valeur) else ''


def journaux_jours():
    """Durée de conservation des journaux réglée chez l'hébergeur, None si non renseignée."""
    valeur = os.getenv('JOURNAUX_CONSERVATION_JOURS', '').strip()
    if valeur.isdigit() and 1 <= int(valeur) <= 3650:
        return int(valeur)
    return None


@bp.get('/mentions-legales')
def mentions():
    return render_template('mentions_legales.html', contact=contact(), mise_a_jour=MISE_A_JOUR)


@bp.get('/donnees-personnelles')
def donnees():
    return render_template('donnees_personnelles.html', contact=contact(),
                           journaux_jours=journaux_jours(), mise_a_jour=MISE_A_JOUR)
