export function showLanding(isHome) {
  document.querySelector('#public-landing').hidden = !isHome;
  if (isHome) {
    document.title = 'SaveSense — Your personal library';
    for (const card of document.querySelectorAll('.save-stream .scrap')) {
      const flight = card.cloneNode(true);
      flight.classList.add('flight');
      card.before(flight);
    }
  }
}
