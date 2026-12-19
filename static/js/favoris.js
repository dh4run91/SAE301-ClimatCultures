/* Bouton de favoris de la page des résultats : l'action se fait sans quitter la page. */
(function () {
  'use strict';

  function presenter(favori) {
    return favori
      ? {action: 'retirer', libelle: '★ Dans vos favoris · Retirer', message: 'Ajouté à vos favoris.', lienVisible: true}
      : {action: 'ajouter', libelle: '☆ Ajouter aux favoris', message: 'Retiré de vos favoris.', lienVisible: false};
  }

  function brancher(zone) {
    const formulaire = zone.querySelector('[data-favori-form]');
    if (!formulaire || !window.fetch) return;
    const bouton = formulaire.querySelector('button');
    const lien = zone.querySelector('[data-favori-lien]');
    const message = zone.querySelector('[data-favori-message]');
    formulaire.addEventListener('submit', function (evenement) {
      evenement.preventDefault();
      bouton.disabled = true;
      fetch(formulaire.action, {method: 'POST', body: new FormData(formulaire),
                                headers: {Accept: 'application/json'}, credentials: 'same-origin'})
        .then(function (reponse) {
          return reponse.json().catch(function () { return {}; }).then(function (donnees) {
            if (!reponse.ok || typeof donnees.favori !== 'boolean') {
              const echec = new Error(donnees.erreur || '');
              echec.affichable = Boolean(donnees.erreur);
              throw echec;
            }
            const etat = presenter(donnees.favori);
            formulaire.action = formulaire.dataset[etat.action];
            bouton.textContent = etat.libelle;
            lien.hidden = !etat.lienVisible;
            message.textContent = etat.message;
          });
        })
        .catch(function (echec) {
          message.textContent = echec.affichable ? echec.message : 'Action impossible pour le moment. Réessayez.';
        })
        .then(function () { bouton.disabled = false; });
    });
  }

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = {presenter: presenter};
  } else {
    document.querySelectorAll('[data-favori-zone]').forEach(brancher);
  }
})();
