const form = document.getElementById('analyse-form');
form?.addEventListener('submit', () => {
  form.querySelector('button').disabled = true;
  document.getElementById('attente').hidden = false;
});
window.addEventListener('pageshow', () => { if(form){form.querySelector('button').disabled=false; document.getElementById('attente').hidden=true;} });
