"""Données de la page d'accueil : compteurs lus en base, favoris du compte connecté."""
import logging

import faits
from dev import database, favoris
from dev.client_openmeteo import MODELES_CONTRAT

journal = logging.getLogger(__name__)
MAX_FAVORIS = 3


def charger(compte):
    """Chaque bloc échoue seul : sans base, la page reste un texte avec les liens d'accès."""
    donnees = {'communes': None, 'cultures': None, 'regions': None, 'modeles': len(MODELES_CONTRAT), 'favoris': None}
    try:
        communes, cultures = database.selections()
        donnees.update(communes=communes, regions=len({c['nom_region'] for c in communes}),
                       cultures=[c for c in cultures if c['id_culture'] in faits.CULTURES_TRAITEES])
    except Exception as exc:
        journal.warning('Compteurs de l\'accueil indisponibles (%s)', type(exc).__name__)
    if compte:
        try:
            donnees['favoris'] = favoris.lister(compte['id_compte'])[:MAX_FAVORIS]
        except Exception as exc:
            journal.warning('Favoris de l\'accueil indisponibles (%s)', type(exc).__name__)
    return donnees
