const $ = id => document.getElementById(id);
for (const button of document.querySelectorAll('[data-page]')) {
  button.addEventListener('click', () => {
    for (const other of document.querySelectorAll('[data-page]')) {
      $(other.dataset.page).hidden = other !== button;
      if (other === button) other.setAttribute('aria-current', 'page');
      else other.removeAttribute('aria-current');
    }
  });
}
const format = new Intl.DateTimeFormat('fr-FR', {dateStyle:'short', timeStyle:'short', timeZone:'Europe/Paris'});
try {
  const response = await fetch('/api/demo');
  if (!response.ok) throw new Error('HTTP '+response.status);
  const data = await response.json();
  $('count').textContent = data.event_count;
  $('period').textContent = `${data.window_start} → ${data.window_end_inclusive}`;
  $('next').textContent = format.format(new Date(data.next_scheduled_at));
  $('status').textContent = 'Données de démonstration chargées.';
} catch {
  $('status').textContent = 'Impossible de charger les statistiques.';
}
