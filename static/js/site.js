document.addEventListener('submit', (event) => {
  const button = event.target.querySelector('button[type="submit"][data-loading-label]');
  if (!button || button.disabled) return;
  button.dataset.originalLabel = button.innerHTML;
  button.innerHTML = button.dataset.loadingLabel;
  button.disabled = true;
});
