const test=require('node:test'), assert=require('node:assert/strict');
const {presenter}=require('../static/js/favoris.js');
test('un favori ajouté propose de le retirer et montre le lien vers la liste',()=>{
  const e=presenter(true);
  assert.equal(e.action,'retirer');assert.equal(e.lienVisible,true);
  assert.match(e.libelle,/Retirer/);assert.match(e.message,/Ajouté/);
});
test('un favori retiré propose de l\'ajouter et cache le lien',()=>{
  const e=presenter(false);
  assert.equal(e.action,'ajouter');assert.equal(e.lienVisible,false);
  assert.match(e.libelle,/Ajouter aux favoris/);assert.match(e.message,/Retiré/);
});
