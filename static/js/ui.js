import { $, reducedMotion } from './state.js';

const paths = {
  upload: '<path d="M12 15V3m-5 5 5-5 5 5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5"/>',
  theme: '<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16Z" fill="currentColor"/>',
  favorite: '<path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1 6.2-5.5-2.9-5.5 2.9 1-6.2L3 9.6l6.2-.9Z"/>',
  bookmark: '<path d="M6 3h12v18l-6-4-6 4V3Z"/>',
  library: '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16m4-11h4m-4 5h4"/>',
  folder: '<path d="M3 6a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  compare: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M12 5v14m-6-9h3m6 0h3m-12 4h3m6 0h3"/>',
  archive: '<rect x="3" y="4" width="18" height="5" rx="1"/><path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9m-9 4h4"/>',
  edit: '<path d="M4 20h4l12-12-4-4L4 16v4Zm10-14 4 4"/>',
  download: '<path d="M12 3v12m-4-4 4 4 4-4M4 16v4h16v-4"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  browser: '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M3 9h18m-14-2h.01m3 0h.01"/>',
  bell: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9m-8 12h4"/>',
  user: '<circle cx="12" cy="8" r="3"/><path d="M5 21v-2a4 4 0 0 1 4-4h6a4 4 0 0 1 4 4v2"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  spark: '<path d="M12 2c.8 6 4 9.2 10 10-6 .8-9.2 4-10 10-.8-6-4-9.2-10-10 6-.8 9.2-4 10-10Z"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  link: '<path d="M10 13a4 4 0 0 0 5.7.3l3.5-3.5a4 4 0 0 0-5.7-5.7l-2 2m2.5 4.9a4 4 0 0 0-5.7-.3l-3.5 3.5a4 4 0 0 0 5.7 5.7l2-2"/>',
  note: '<path d="M5 3h14v18H5zM8 8h8m-8 4h8m-8 4h4"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="9" r="1.5"/><path d="m4 17 4-4 3 3 5-5 4 4"/>',
  file: '<path d="M6 3h8l4 4v14H6zM14 3v5h4m-9 5h6m-6 4h6"/>',
  arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
  diagonal: '<path d="M6 18 18 6M8 6h10v10"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
};
let toastTimer;
let toastVersion = 0;
export function icon(name) {
  return '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">' + paths[name] + '</svg>';
}

export function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, char => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[char]);
}
export function notify(message, tone = 'success') {
  const toast = $('#toast');
  const version = ++toastVersion;
  const check = '<svg class="toast-check" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="m5 12 4 4"/><path d="M9 16 19 6"/></svg>';
  toast.dataset.tone = tone;
  toast.innerHTML = (tone === 'success' ? check : '') + '<span>' + escapeHtml(message) + '</span>';
  toast.classList.remove('toast-leaving');
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(async () => {
    await playExit(toast, 'toast-leaving');
    if (version === toastVersion) toast.hidden = true;
  }, 4200);
}

export const emptyArt = '<svg class="empty-art" viewBox="0 0 66 56" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="16" width="41" height="32" rx="7"/><path d="M15 16v-3a5 5 0 0 1 5-5h14m-15 20h21m-21 8h14" stroke-linecap="round"/><path class="empty-spark" d="M51 4q0 8 8 8-8 0-8 8 0-8-8-8 8 0 8-8Z"/></svg>';

export function empty(title, message, action = '') {
  return '<div class="empty">' + emptyArt + '<strong>' + escapeHtml(title) + '</strong><span>' +
    escapeHtml(message) + '</span>' + action + '</div>';
}

export function statusPill(status) {
  const labels = { pending: 'Reading text', failed: 'Text recognition failed', ready: 'Text indexed' };
  return Object.hasOwn(labels, status) ? '<span class="status-pill item-status" data-status="' + status + '">' + labels[status] + '</span>' : '';
}

export function playExit(element, className) {
  if (!element || reducedMotion.matches || !element.getAnimations) return Promise.resolve();
  element.classList.add(className);
  return Promise.allSettled(element.getAnimations().map(animation => animation.finished));
}

export function showSkeletons(replace = false) {
  const grid = $('#items');
  grid.setAttribute('aria-busy', 'true');
  if (!replace && grid.firstElementChild) return;
  const card = '<div class="skeleton-card" aria-hidden="true"><span class="skeleton-line"></span><span class="skeleton-line"></span><span class="skeleton-line"></span></div>';
  grid.innerHTML = card.repeat(3);
}
export function setStagger(elements) {
  Array.from(elements).forEach((element, index) => element.style.setProperty('--i', Math.min(index, 10)));
}

export function revealItems() {
  const cards = $('#items').querySelectorAll('.item-card');
  setStagger(cards);
  for (const card of cards) card.classList.add('card-enter');
}
