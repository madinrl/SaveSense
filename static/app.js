import { showLanding } from './js/landing.js';

const launchParams = new URLSearchParams(location.search);
const isHome = !['view', 'share_draft', 'share_error'].some(key => launchParams.has(key));
showLanding(isHome);
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/share-worker.js').catch(() => {});
}
if (!isHome) {
  document.querySelector('#local-workspace').hidden = false;
  await import('./js/workspace.js');
}
