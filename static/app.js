const launchParams = new URLSearchParams(location.search);
const isHome = !['view', 'share_draft', 'share_error'].some(key => launchParams.has(key));
document.querySelector('#public-landing').hidden = !isHome;
if (isHome) {
  document.title = 'SaveSense — Your personal library';
  for (const card of document.querySelectorAll('.save-stream .scrap')) {
    const flight = card.cloneNode(true);
    flight.classList.add('flight');
    card.before(flight);
  }
}
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/share-worker.js').catch(() => {});
}
if (!isHome) {
  document.querySelector('#local-workspace').hidden = false;
  startWorkspace();
}

function startWorkspace() {
const paths = {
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
const types = {
  link: { label: 'Link', icon: 'link' },
  note: { label: 'Note', icon: 'note' },
  screenshot: { label: 'Screenshot', icon: 'image' },
  pdf: { label: 'PDF', icon: 'file' },
};
const $ = (selector, root = document) => root.querySelector(selector);
const dialog = $('#dialog');
const content = $('#dialog-content');
const searchInput = $('#search-input');
const collectionScope = $('#collection-scope');
const chatCollection = $('#chat-collection');
const compareSelectors = { left: $('#compare-left'), right: $('#compare-right') };
const state = {
  view: 'library', kind: 'all', items: [], reminders: [], searchId: 0, indexing: false,
  detail: null, chatScope: null, chatCollectionId: '', chatThreads: new Map(),
  chatMode: 'single', compare: { left: '', right: '' },
  suggestions: [], suggestionRequest: 0, ocrIndexing: false,
  reminderRequest: 0, dueKey: '', shownDue: new Set(),
  collections: [], collectionId: '', collectionsRequest: 0,
};
const dateLabel = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' });
const timeLabel = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });
let searchTimer;
let indexTimer;
let toastTimer;
let toastVersion = 0;
let lastChatMessage;
let dialogTrigger;
let restoreTicket = '';
let restoreInProgress = false;

function icon(name) {
  return '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">' + paths[name] + '</svg>';
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, char => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[char]);
}

async function api(path, method = 'GET', payload) {
  const options = { method };
  if (method === 'POST') {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify(payload ?? {});
  }
  const response = await fetch('/api/' + path, options);
  const result = await response.json();
  if (response.status === 401 && !path.startsWith('account/')) window.location.replace('/sign-in');
  if (!response.ok) throw new Error(result.error || 'SaveSense could not complete the request.');
  return result;
}

function notify(message, tone = 'success') {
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

const emptyArt = '<svg class="empty-art" viewBox="0 0 66 56" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="16" width="41" height="32" rx="7"/><path d="M15 16v-3a5 5 0 0 1 5-5h14m-15 20h21m-21 8h14" stroke-linecap="round"/><path class="empty-spark" d="M51 4q0 8 8 8-8 0-8 8 0-8-8-8 8 0 8-8Z"/></svg>';

function empty(title, message, action = '') {
  return '<div class="empty">' + emptyArt + '<strong>' + escapeHtml(title) + '</strong><span>' +
    escapeHtml(message) + '</span>' + action + '</div>';
}

function statusPill(status) {
  const labels = { pending: 'Reading text', failed: 'Text recognition failed', ready: 'Text indexed' };
  return Object.hasOwn(labels, status) ? '<span class="status-pill item-status" data-status="' + status + '">' + labels[status] + '</span>' : '';
}

function playExit(element, className) {
  if (!element || reducedMotion.matches || !element.getAnimations) return Promise.resolve();
  element.classList.add(className);
  return Promise.allSettled(element.getAnimations().map(animation => animation.finished));
}

function showSkeletons(replace = false) {
  const grid = $('#items');
  grid.setAttribute('aria-busy', 'true');
  if (!replace && grid.firstElementChild) return;
  const card = '<div class="skeleton-card" aria-hidden="true"><span class="skeleton-line"></span><span class="skeleton-line"></span><span class="skeleton-line"></span></div>';
  grid.innerHTML = card.repeat(3);
}

function selectedCollection() {
  return state.collections.find(collection => collection.id === state.collectionId);
}

function renderCollectionScope() {
  const collection = selectedCollection();
  collectionScope.value = collection?.id || '';
  $('#manage-collection').hidden = !collection;
  $('#ask-collection').hidden = !collection;
  searchInput.placeholder = state.view === 'library' && collection ?
    'Search in ' + collection.name + '…' : 'Search by words or description…';
}

function selectView(view) {
  const changed = state.view !== view;
  state.view = view;
  const collection = selectedCollection();
  $('#breadcrumb').textContent = { library: collection ? 'Library · ' + collection.name : 'Library',
    reminders: 'Reminders', chat: 'Ask' }[view];
  $('#library-view').hidden = view !== 'library';
  $('#reminders-view').hidden = view !== 'reminders';
  $('#chat-view').hidden = view !== 'chat';
  renderCollectionScope();
  if (view === 'chat') renderChat();
  document.querySelectorAll('.nav-button').forEach(button => {
    const active = button.dataset.view === view;
    button.classList.toggle('active', active);
    if (active) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  });
  if (changed) positionNavIndicator();
  if (changed && !viewTransition && !reducedMotion.matches) {
    const section = $('#' + view + '-view');
    section.classList.add('view-enter');
    section.addEventListener('animationend', () => section.classList.remove('view-enter'), { once: true });
  }
}

let viewTransition;
function navigateView(view) {
  if (state.view === view || reducedMotion.matches || !document.startViewTransition || viewTransition) {
    viewTransition?.skipTransition();
    viewTransition = null;
    selectView(view);
    return;
  }
  const transition = document.startViewTransition(() => {
    if (viewTransition === transition) selectView(view);
  });
  viewTransition = transition;
  const finish = () => { if (viewTransition === transition) viewTransition = null; };
  transition.finished.then(finish, finish);
}

function positionNavIndicator() {
  const button = $('.sidebar .nav-button.active');
  const marker = $('.nav-indicator');
  if (!button || !marker) return;
  const bounds = button.getBoundingClientRect();
  const nav = button.parentElement.getBoundingClientRect();
  marker.style.setProperty('--nav-x', (bounds.left - nav.left) + 'px');
  marker.style.setProperty('--nav-y', (bounds.top - nav.top) + 'px');
  marker.style.setProperty('--nav-width', bounds.width + 'px');
  marker.style.setProperty('--nav-height', bounds.height + 'px');
}


function linkDomain(item) {
  if (item.kind !== 'link' || !item.url) return '';
  try {
    return new URL(item.url).hostname.replace(/^www\./i, '');
  } catch {
    return '';
  }
}

function renderItems() {
  const query = searchInput.value.trim();
  const collection = selectedCollection();
  const filters = readLibraryFilters();
  const items = state.items.filter(item => matchesLibraryFilters(item, filters) &&
    (state.kind === 'all' || (state.kind === 'favorite' ? item.favorite : item.kind === state.kind)));
  $('#library-scope-label').textContent = collection ? (query ? 'Searching in ' + collection.name : 'Collection') : '';
  $('.library-sky').classList.toggle('is-searching', Boolean(query));
  $('#library-heading').textContent = query ? 'Search results' : collection?.name || 'My library';
  $('#item-count').textContent = items.length + (items.length === 1 ? ' item' : ' items');
  const grid = $('#items');
  grid.classList.remove('results-out');
  grid.innerHTML = items.map(item => {
    const type = types[item.kind];
    const match = item.page_match || item.ocr_match || item.semantic_match;
    const sourceLabel = item.page_match || match?.source === 'web' ? 'Page text' :
      match?.page && (item.kind === 'pdf' ? 'Page ' + match.page : 'Screenshot text');
    const resultLabel = item.page_match || item.ocr_match ? sourceLabel :
      ['Related match', sourceLabel].filter(Boolean).join(' · ');
    const id = escapeHtml(item.id);
    const preview = item.kind === 'screenshot' && item.mime?.startsWith('image/') ?
      '<img class="card-preview" src="/api/items/' + encodeURIComponent(item.id) +
      '/file" loading="lazy" decoding="async" alt="">' : '';
    const domain = linkDomain(item);
    const mark = domain ? escapeHtml(domain[0].toUpperCase()) : icon(type.icon);
    const description = match?.text || item.note || (preview ? '' : item.filename) || (!domain ? item.url : '');
    return '<button type="button" class="item-card" data-kind="' + item.kind + '" data-item="' + id + '">' +
      preview + '<span class="card-top"><span aria-hidden="true" class="item-icon ' + item.kind + '">' + mark + '</span>' +
      '<span class="card-source">' + escapeHtml(domain || type.label) + '</span>' +
      (item.favorite ? '<span class="favorite-star"><span class="sr-only">Favorite</span>' + icon('favorite') + '</span>' : '') +
      '</span><strong>' + escapeHtml(item.title) + '</strong>' +
      (description ? '<span class="item-desc">' + (match ? '<span class="match-label">' + resultLabel + ' · </span>' : '') +
        escapeHtml(description) + '</span>' : domain ? '<span class="list-domain" aria-hidden="true">' + escapeHtml(domain) + '</span>' : '') +
      (item.tags?.length ? '<span class="item-tags">' + item.tags.map(tag =>
        '<span>' + escapeHtml(tag) + '</span>').join('') + '</span>' : '') +
      statusPill(item.ocr_status) +
      '<span class="item-meta">' + (domain ? icon('link') + '<span class="sr-only">Link</span>' : '') +
      (item.sample ? '<span class="sample-label">Sample</span>' : '') +
      '<time datetime="' + escapeHtml(item.created) + '">' + dateLabel.format(new Date(item.created)) + '</time>' +
      icon('diagonal') + '</span></button>';
  }).join('') || empty(query ? 'No matching items' : 'Nothing here yet',
    Object.values(filters).some(Boolean) ? 'Change or clear the library filters.' :
    !query && state.kind === 'favorite' ? 'Open a saved item to add it to Favorites.' :
    query ? (state.indexing ? 'Try another description or wait for indexing to finish.' :
      collection ? 'Try another description or choose Entire library.' : 'Try another description or change the item filter.') :
      collection && state.kind === 'all' ? 'Save an item here, or choose Entire library and open an item to add it.' :
      'Save an item or choose another item type.',
    !query && state.kind === 'all' ? '<button class="button primary" data-save>Save an item</button>' :
      '<button class="button secondary" data-reset-library>Clear search and filters</button>');
  grid.removeAttribute('aria-busy');
  revealItems();
}

async function refreshItems({ background = false } = {}) {
  clearTimeout(indexTimer);
  const searchId = ++state.searchId;
  const query = searchInput.value.trim();
  const scope = state.collectionId;
  const grid = $('#items');
  const activeId = document.activeElement?.dataset.item;
  if (!background) showSkeletons();
  const exit = !background && grid.querySelector('.item-card') ? playExit(grid, 'results-out') : null;
  const skeletonTimer = exit && !activeId ? setTimeout(() => {
    if (searchId !== state.searchId) return;
    grid.classList.remove('results-out');
    showSkeletons(true);
  }, 300) : null;
  try {
    const params = new URLSearchParams({ q: query });
    if (scope) params.set('collection', scope);
    const result = await api('items?' + params);
    const items = Array.isArray(result) ? result : result.items;
    const indexing = Boolean(result.indexing || result.semantic_indexing);
    await exit;
    if (searchId !== state.searchId) return;
    const changed = indexing !== state.indexing || JSON.stringify(items) !== JSON.stringify(state.items);
    const wasOcrIndexing = state.ocrIndexing;
    state.ocrIndexing = Boolean(result.indexing);
    state.items = items;
    updateTagFilter(result.tags || []);
    state.indexing = indexing;
    $('#indexing-status').hidden = !indexing;
    if (indexing) {
      const message = result.indexing ? 'Reading attachment text…' : 'Preparing items for search by description…';
      if ($('#indexing-message').textContent !== message) $('#indexing-message').textContent = message;
    }
    if (!background || changed) {
      const focusedId = document.activeElement?.dataset.item;
      renderItems();
      if (focusedId) $('#items [data-item="' + CSS.escape(focusedId) + '"]')?.focus({ preventScroll: true });
    }
    const detail = state.detail;
    if (detail && detail.ocrStatus === 'pending') {
      await loadRecognizedText(detail);
    }
    if (background && (wasOcrIndexing || state.ocrIndexing)) refreshSuggestions();
    if (searchId === state.searchId && (indexing || state.detail?.ocrStatus === 'pending')) {
      indexTimer = setTimeout(() => refreshItems({ background: true }), 2000);
    }
  } catch (error) {
    if (searchId !== state.searchId) return;
    grid.classList.remove('results-out');
    grid.removeAttribute('aria-busy');
    grid.innerHTML = empty('Could not load your library', error.message,
      '<button class="button secondary" data-reload-library>Try again</button>');
    $('#item-count').textContent = '';
    $('#indexing-status').hidden = true;
  } finally {
    clearTimeout(skeletonTimer);
  }
}

async function refreshCollections({ quiet = false } = {}) {
  const request = ++state.collectionsRequest;
  try {
    const collections = await api('collections');
    if (request !== state.collectionsRequest || JSON.stringify(collections) === JSON.stringify(state.collections)) return;
    state.collections = collections;
    collectionScope.replaceChildren(new Option('Entire library', ''), ...collections.map(collection =>
      new Option(collection.name + ' (' + collection.item_count + ')', collection.id)));
    chatCollection.replaceChildren(new Option('Entire library', ''), ...collections.map(collection =>
      new Option(collection.name, collection.id)));
    for (const [side, select] of Object.entries(compareSelectors)) {
      select.replaceChildren(new Option('Choose a collection', ''), ...collections.map(collection =>
        new Option(collection.name, collection.id)));
      if (!collections.some(collection => collection.id === state.compare[side])) state.compare[side] = '';
    }
    if (state.chatCollectionId && !collections.some(collection => collection.id === state.chatCollectionId)) {
      state.chatThreads.delete('collection:' + state.chatCollectionId);
      state.chatCollectionId = '';
    }
    chatCollection.value = state.chatCollectionId;
    if (state.collectionId && !selectedCollection()) {
      if (state.view === 'library') {
        await selectCollection('');
      } else {
        state.collectionId = '';
        selectView(state.view);
        await refreshItems({ background: true });
      }
    } else {
      selectView(state.view);
      if (state.view === 'library') renderItems();
    }
  } catch (error) {
    if (!quiet && request === state.collectionsRequest) notify(error.message, 'error');
  }
}

async function selectCollection(id, { clearSearch = false } = {}) {
  state.collectionId = id;
  if (clearSearch) searchInput.value = '';
  clearTimeout(searchTimer);
  state.items = [];
  state.indexing = false;
  selectView('library');
  renderItems();
  $('#items').innerHTML = '<div class="empty">Loading saved items…</div>';
  await refreshItems();
}

function dueText(reminder) {
  return (!reminder.completed && Date.parse(reminder.due) <= Date.now() ? 'Due · ' : '') +
    timeLabel.format(new Date(reminder.due));
}

function renderReminders() {
  const open = state.reminders.filter(reminder => !reminder.completed);
  const done = state.reminders.filter(reminder => reminder.completed);
  $('#nav-count').hidden = !open.length;
  $('#nav-count').textContent = open.length;
  $('#upcoming').innerHTML = open.slice(0, 3).map(reminder =>
    '<button class="reminder-preview" data-view="reminders"><strong>' + escapeHtml(reminder.title) +
    '</strong><small>' + escapeHtml(dueText(reminder)) + '</small></button>'
  ).join('') || (state.suggestions.length ? '' :
    '<div class="upcoming-empty"><strong>No upcoming reminders</strong>Open any saved item to create a reminder from it.</div>');
  $('#reminders').innerHTML = reminderGroup('Open', open) + reminderGroup('Completed', done) ||
    (state.suggestions.length ? '' : empty('No reminders yet', 'Open a saved item to create a reminder.', '<button class="button secondary" data-view="library">Open library</button>'));
}

function reminderGroup(label, reminders) {
  if (!reminders.length) return '';
  return '<h2 class="reminder-group">' + label + '</h2><div class="reminder-list">' + reminders.map(reminder => {
    const overdue = !reminder.completed && Date.parse(reminder.due) <= Date.now();
    const action = reminder.completed
      ? '<button class="button secondary" data-reminder-action="reopen" data-reminder-id="' + reminder.id + '">Reopen</button>'
      : '<button class="button secondary" data-reminder-action="snooze" data-reminder-id="' + reminder.id + '">Snooze 1 hour</button>' +
        '<button class="button secondary" data-complete="' + reminder.id + '">' + icon('check') + ' Done</button>';
    return '<article class="reminder-row"><span class="item-icon">' + icon('bell') + '</span><div><strong>' +
      escapeHtml(reminder.title) + '</strong><p class="' + (overdue ? 'overdue' : '') + '">' +
      escapeHtml(dueText(reminder)) + '</p><p>From <button type="button" class="text-button" data-citation="' +
      reminder.item_id + '">' + escapeHtml(reminder.source) + '</button></p></div><div class="reminder-controls">' +
      '<a class="button secondary" href="/api/reminders/' + reminder.id + '/calendar">Export calendar</a>' + action + '</div></article>';
  }).join('') + '</div>';
}

function alertDueReminders(due) {
  const storageKey = 'savesense.due-alerts';
  let stored = [];
  try {
    const value = JSON.parse(localStorage.getItem(storageKey) || '[]');
    if (Array.isArray(value)) stored = value;
  } catch {
    // The page can still alert once per reminder when storage is unavailable.
  }
  const alreadyShown = new Set([...stored, ...state.shownDue]);
  const alertKey = reminder => reminder.id + ':' + reminder.due;
  const newlyDue = due.filter(reminder => !alreadyShown.has(alertKey(reminder)) && !alreadyShown.has(reminder.id));
  state.shownDue = new Set(due.map(alertKey));
  try {
    localStorage.setItem(storageKey, JSON.stringify([...state.shownDue]));
  } catch {
    // In-memory acknowledgment covers the current page.
  }
  if (newlyDue.length === 1) notify('Reminder due: ' + newlyDue[0].title);
  else if (newlyDue.length) notify(newlyDue.length + ' reminders are due.');
}

async function refreshReminders({ background = false } = {}) {
  const request = ++state.reminderRequest;
  try {
    const reminders = await api('reminders');
    if (request !== state.reminderRequest) return;
    const due = reminders.filter(reminder => !reminder.completed && Date.parse(reminder.due) <= Date.now());
    const dueKey = due.map(reminder => reminder.id).join(',');
    const changed = dueKey !== state.dueKey || JSON.stringify(reminders) !== JSON.stringify(state.reminders);
    state.reminders = reminders;
    state.dueKey = dueKey;
    if (!background || changed) renderReminders();
    alertDueReminders(due);
  } catch (error) {
    if (background || request !== state.reminderRequest) return;
    $('#reminders').innerHTML = empty('Could not load reminders', error.message);
    $('#upcoming').textContent = 'Could not load reminders.';
  }
}

function suggestionSource(suggestion) {
  return suggestion.title + (suggestion.page ? ' · Page ' + suggestion.page : '');
}

function suggestionCard(suggestion, compact = false) {
  const title = escapeHtml(suggestion.title);
  const page = suggestion.page ? ' · Page ' + suggestion.page : '';
  const review = '<button type="button" class="button ' + (compact ? 'secondary' : 'primary') +
    '" data-suggestion="' + suggestion.id + '" aria-label="Review reminder suggestion for ' + title + '">' +
    icon('bell') + ' Review reminder</button>';
  return '<article class="suggestion-card"><span class="suggestion-label">DEADLINE FOUND</span>' +
    '<strong>' + title + '</strong><small>' + escapeHtml(suggestion.date_label) + page + '</small>' +
    (compact ? '' : '<blockquote>' + escapeHtml(suggestion.quote) + '</blockquote>') +
    '<div class="suggestion-actions">' + review +
    (compact ? '' : '<button type="button" class="text-button" data-dismiss-suggestion="' + suggestion.id +
      '" aria-label="Dismiss reminder suggestion for ' + title + '">Dismiss</button>') + '</div></article>';
}

function renderItemSuggestions() {
  const region = $('#item-suggestions');
  if (!region) return;
  const matches = state.suggestions.filter(suggestion => suggestion.item_id === region.dataset.sourceItem);
  region.hidden = !matches.length;
  region.innerHTML = matches.map(suggestion => suggestionCard(suggestion)).join('');
}

async function refreshSuggestions() {
  const request = ++state.suggestionRequest;
  try {
    const suggestions = await api('suggestions');
    if (request !== state.suggestionRequest || JSON.stringify(suggestions) === JSON.stringify(state.suggestions)) return;
    state.suggestions = suggestions;
    const upcoming = $('#upcoming-suggestions');
    upcoming.hidden = !suggestions.length;
    upcoming.innerHTML = suggestions.slice(0, 1).map(suggestion => suggestionCard(suggestion, true)).join('');
    const reminders = $('#reminder-suggestions');
    reminders.hidden = !suggestions.length;
    reminders.innerHTML = suggestions.length ? '<h2 class="reminder-group">Suggested</h2><div class="reminder-list">' +
      suggestions.map(suggestion => suggestionCard(suggestion)).join('') + '</div>' : '';
    renderItemSuggestions();
    renderReminders();
  } catch (error) {
    if (request !== state.suggestionRequest) return;
    const reminders = $('#reminder-suggestions');
    reminders.hidden = false;
    reminders.innerHTML = empty('Could not load deadline suggestions', error.message);
  }
}

function openDialog(label, title, body) {
  delete dialog.dataset.kind;
  state.detail = null;
  const alreadyOpen = dialog.open;
  if (!alreadyOpen) dialogTrigger = document.activeElement;
  content.innerHTML = '<header class="dialog-heading"><div><p class="label">' + escapeHtml(label) + '</p><h2 id="dialog-title">' +
    escapeHtml(title) + '</h2></div><button type="button" class="icon-button" data-close aria-label="Close dialog">' +
    icon('close') + '</button></header>' + body;
  if (!alreadyOpen) dialog.showModal();
  else if (!reducedMotion.matches) $('.dialog-heading', content).classList.add('dialog-swapped');
  const initial = $('[data-initial]', content) || $('[data-close]', content);
  initial.focus();
}

function setFieldVisibility(form, wrapper, visible, required = false) {
  const field = $(wrapper, form);
  field.hidden = !visible;
  const input = $('input, textarea', field);
  input.disabled = !visible;
  input.required = required;
}

function showSave(shared = null) {
  let kind = Object.hasOwn(types, state.kind) ? state.kind : 'link';
  const collection = selectedCollection();
  let draft;
  const buttonLabel = state.collections.length ? 'Review save' : 'Save item';
  const options = Object.entries(types).map(([key, type]) =>
    '<button type="button" data-kind="' + key + '" aria-pressed="false">' + icon(type.icon) + type.label + '</button>'
  ).join('');
  openDialog('ADD TO LIBRARY', 'Save an item',
    '<form id="save-form"><div id="save-draft"><div class="type-picker" aria-label="Item type">' + options + '</div>' +
    '<label class="form-field">Title<input name="title" required maxlength="150" placeholder="Something you’ll recognize" data-initial></label>' +
    '<label class="form-field" id="url-field">URL<input name="url" type="url" maxlength="2048" placeholder="https://"></label>' +
    '<label class="form-field" id="file-field">Attachment<input name="attachment" type="file"><small id="file-help"></small></label>' +
    '<label class="form-field"><span id="note-label">Personal note</span><textarea name="note" maxlength="20000" rows="3" placeholder="Add words you might search for later"></textarea></label>' +
    '</div><div id="save-review" hidden></div>' +
    '<p class="form-error" role="alert"></p><div class="dialog-actions"><button type="button" class="button secondary" data-close>Cancel</button>' +
    '<button type="button" class="button secondary" id="back-to-save" hidden>Back</button>' +
    '<button class="button primary" type="submit">' + icon('bookmark') + ' <span id="save-button-label">' +
    buttonLabel + '</span></button></div></form>');
  const form = $('#save-form');
  const setKind = nextKind => {
    kind = nextKind;
    dialog.dataset.kind = kind;
    for (const button of form.querySelectorAll('[data-kind]')) {
      const active = button.dataset.kind === kind;
      button.classList.toggle('active', active);
      button.setAttribute('aria-pressed', String(active));
    }
    setFieldVisibility(form, '#url-field', kind === 'link', kind === 'link');
    const attachment = kind === 'pdf' || kind === 'screenshot';
    setFieldVisibility(form, '#file-field', attachment, attachment);
    form.elements.attachment.accept = kind === 'pdf' ? 'application/pdf,.pdf' : 'image/png,image/jpeg,image/webp';
    $('#file-help', form).textContent = kind === 'pdf' ? 'PDF · up to 8 MB' : 'PNG, JPEG, or WebP · up to 8 MB';
    $('#note-label', form).textContent = kind === 'note' ? 'Note' : 'Personal note (optional)';
    form.elements.note.required = kind === 'note';
  };
  setKind(kind);
  if (shared) {
    const file = shared.file;
    const pdf = file && (file.type === 'application/pdf' || /\.pdf$/i.test(file.name));
    setKind(file ? (pdf ? 'pdf' : 'screenshot') : shared.url ? 'link' : 'note');
    form.elements.title.value = (shared.title || file?.name || shared.url || shared.text).slice(0, 150);
    form.elements.url.value = shared.url;
    form.elements.note.value = shared.text;
    if (file) {
      const transfer = new DataTransfer();
      transfer.items.add(file);
      form.elements.attachment.files = transfer.files;
    }
  }
  form.addEventListener('click', event => {
    const button = event.target.closest('[data-kind]');
    if (!button || button.dataset.kind === kind) return;
    form.elements.attachment.value = '';
    setKind(button.dataset.kind);
  });
  form.elements.attachment.addEventListener('change', () => {
    const file = form.elements.attachment.files[0];
    if (file && !form.elements.title.value.trim()) {
      form.elements.title.value = file.name.replace(/\.[^.]+$/, '').slice(0, 150);
    }
  });
  $('#back-to-save', form).addEventListener('click', () => {
    draft = null;
    $('#save-draft', form).hidden = false;
    $('#save-review', form).hidden = true;
    $('#save-review', form).replaceChildren();
    $('#back-to-save', form).hidden = true;
    $('#save-button-label', form).textContent = buttonLabel;
    $('.form-error', form).textContent = '';
    $('#dialog-title').textContent = 'Save an item';
    form.elements.title.focus();
  });
  submitForm(form, async fields => {
    if (!draft) {
      const payload = { kind, title: fields.get('title'), note: fields.get('note'), url: fields.get('url') || '',
        shared: Boolean(shared) };
      const file = fields.get('attachment');
      if (file?.size > 8 * 1024 * 1024) throw new Error('Choose a file under 8 MB.');
      const review = await api('collections/suggest', 'POST', {
        title: payload.title, note: payload.note, filename: file?.name || '', preferred_id: collection?.id || '',
      });
      draft = { payload, file };
      if (review.collections.length) {
        renderSaveReview(form, payload.title, review);
        return;
      }
    }
    const { payload, file } = draft;
    const collectionId = fields.get('collection_id') || '';
    try {
      if (file && !payload.file) {
        payload.filename = file.name;
        payload.file = await readAttachment(file);
      }
      await api('items', 'POST', { ...payload, collection_id: collectionId });
    } catch (error) {
      if ($('#save-review', form).hidden) draft = null;
      throw error;
    }
    dialog.close();
    searchInput.value = '';
    setFilter('all');
    await Promise.all([refreshSuggestions(), refreshCollections()]);
    await selectCollection(collectionId);
    const target = selectedCollection();
    notify(target ? 'Item saved to ' + target.name + '.' : 'Item saved to your library.');
  });
}

function renderSaveReview(form, title, review) {
  const panel = $('#save-review', form);
  const recommendation = review.suggestion;
  panel.innerHTML = '<div class="source-box"><small>Saving</small><strong>' + escapeHtml(title) + '</strong></div>' +
    '<label class="form-field">Collection<select name="collection_id"><option value="">No collection</option>' +
    review.collections.map(entry => '<option value="' + entry.id + '">' + escapeHtml(entry.name) + '</option>').join('') +
    '</select></label><p class="collection-review-help">' + (recommendation ?
      '<strong>Suggested: ' + escapeHtml(recommendation.name) + '</strong> ' + escapeHtml(recommendation.reason) :
      'Choose a collection or save this item to the library on its own.') + '</p>';
  form.elements.collection_id.value = recommendation?.id || '';
  $('#save-draft', form).hidden = true;
  panel.hidden = false;
  $('#back-to-save', form).hidden = false;
  $('#save-button-label', form).textContent = 'Confirm save';
  $('#dialog-title').textContent = 'Review save';
  form.elements.collection_id.focus();
}

function readAttachment(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(',')[1]);
    reader.onerror = () => reject(new Error('The attachment could not be read.'));
    reader.readAsDataURL(file);
  });
}

function submitForm(form, action) {
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const submit = $('[type="submit"]', form);
    if (submit.disabled) return;
    const errorOutput = $('.form-error', form);
    const fields = new FormData(form);
    const controls = Array.from(form.elements).filter(control => !control.disabled);
    errorOutput.textContent = '';
    controls.forEach(control => { control.disabled = true; });
    submit.setAttribute('aria-busy', 'true');
    try {
      await action(fields);
    } catch (error) {
      errorOutput.textContent = error.message;
    } finally {
      submit.removeAttribute('aria-busy');
      controls.forEach(control => { control.disabled = false; });
    }
  });
}

function showItem(item, citedPage, citedWebText = false) {
  const fileUrl = '/api/items/' + item.id + '/file';
  const asset = item.mime.startsWith('image/') ? '<img class="detail-image" src="' + fileUrl + '" alt="Saved screenshot">' : '';
  const match = item.ocr_match || item.semantic_match;
  const page = citedPage || match?.page;
  const pdfPage = item.kind === 'pdf' && Number.isSafeInteger(page) && page > 0 ? page : null;
  const original = item.url || (item.filename ? fileUrl + (pdfPage ? '#page=' + pdfPage : '') : '');
  const source = original ? '<a class="source-link" href="' + escapeHtml(original) +
    '" target="_blank" rel="noopener noreferrer">' + (pdfPage ? 'Open PDF · Page ' + pdfPage :
      escapeHtml(item.filename || item.url)) + '</a>' : '';
  openDialog(types[item.kind].label.toUpperCase() + (item.sample ? ' · SAMPLE' : ''), item.title,
    asset + (item.note ? '<p class="dialog-copy">' + escapeHtml(item.note) + '</p>' : '') + source +
    (item.page_text_saved ?
      '<details class="recognized-text" id="saved-page-text"><summary>Saved page text</summary><p class="ocr-text"></p></details>' : '') +
    (item.ocr_status ? '<section id="recognized-text" class="recognized-text" aria-label="Recognized text"></section>' : '') +
    '<section id="item-suggestions" class="item-suggestions" aria-label="Deadline suggestions" data-source-item="' + item.id + '" hidden></section>' +
    '<div class="item-collection-tools"><button type="button" class="button secondary" id="edit-item">' +
    icon('edit') + ' Edit item</button><button type="button" class="button secondary" id="item-collections">' +
    icon('folder') + ' Collections</button>' +
    '<button type="button" class="button secondary" id="favorite-item"></button>' +
    '<button type="button" class="button secondary" id="edit-tags">Edit tags</button>' +
    '<button type="button" class="button secondary" id="edit-task">' + (item.task ? 'Open task' : 'Create task') + '</button></div>' +
    (item.tags?.length ? '<div class="item-tags">' + item.tags.map(tag => '<span>' + escapeHtml(tag) + '</span>').join('') + '</div>' : '') +
    '<div class="dialog-actions"><button type="button" class="text-button danger" id="delete-item">Delete item</button>' +
    '<button type="button" class="button secondary" id="ask-item">' + icon('spark') + ' Ask about item</button>' +
    '<button type="button" class="button primary" id="draft-reminder">' + icon('bell') + ' Draft reminder</button></div>');
  dialog.dataset.kind = item.kind;
  const favoriteButton = $('#favorite-item');
  $('#edit-tags').addEventListener('click', () => showTags(item, () => showItem(item, citedPage, citedWebText)));
  $('#edit-task').addEventListener('click', () => showTask(item, () => showItem(item, citedPage, citedWebText)));
  const labelFavorite = () => {
    favoriteButton.innerHTML = icon('favorite') + (item.favorite ? ' Remove favorite' : ' Add to favorites');
  };
  labelFavorite();
  favoriteButton.addEventListener('click', async () => {
    favoriteButton.disabled = true;
    favoriteButton.setAttribute('aria-busy', 'true');
    try {
      const result = await api('items/' + item.id + '/favorite', 'POST', { favorite: !item.favorite });
      item.favorite = result.favorite;
      labelFavorite();
      await refreshItems({ background: true });
      notify(item.favorite ? 'Added to favorites.' : 'Removed from favorites.');
    } catch (error) {
      notify(error.message, 'error');
    } finally {
      favoriteButton.disabled = false;
      favoriteButton.removeAttribute('aria-busy');
    }
  });
  $('#draft-reminder').addEventListener('click', () => showApproval(item));
  $('#delete-item').addEventListener('click', () => showDelete(item));
  $('#edit-item').addEventListener('click', () => showEditItem(item));
  $('#item-collections').addEventListener('click', () => showItemCollections(item));
  renderItemSuggestions();
  if (item.page_text_saved) {
    const details = $('#saved-page-text');
    details.addEventListener('toggle', () => {
      if (details.open) loadPageText(item.id, details);
    });
    if (citedWebText || item.page_match || item.semantic_match?.source === 'web') details.open = true;
  }
  $('#ask-item').addEventListener('click', () => {
    dialogTrigger = null;
    dialog.close();
    setChatScope(item);
    selectView('chat');
    $('#chat-question').focus();
  });
  if (item.ocr_status) {
    const detail = { id: item.id, kind: item.kind, matchPage: page, ocrStatus: item.ocr_status };
    state.detail = detail;
    loadRecognizedText(detail);
  }
}

function showEditItem(item) {
  const attachment = item.kind === 'pdf' || item.kind === 'screenshot';
  const accept = item.kind === 'pdf' ? 'application/pdf,.pdf' : 'image/png,image/jpeg,image/webp';
  openDialog('LIBRARY', 'Edit saved item',
    '<form><label class="form-field">Title<input name="title" required maxlength="500" data-initial value="' +
    escapeHtml(item.title) + '"></label>' +
    (item.kind === 'link' ? '<label class="form-field">URL<input name="url" type="url" maxlength="2048"' +
      (item.sample ? '' : ' required') + ' value="' + escapeHtml(item.url) + '">' +
      (item.page_text_saved ? '<small>Changing the URL clears the page text captured from the old address.</small>' : '') + '</label>' : '') +
    '<label class="form-field">' + (item.kind === 'note' ? 'Note' : 'Personal note') +
    '<textarea name="note" maxlength="20000" rows="4"' + (item.kind === 'note' ? ' required' : '') + '>' +
    escapeHtml(item.note) + '</textarea></label>' +
    (attachment ? '<label class="form-field">Replace attachment (optional)<input name="attachment" type="file" accept="' +
      accept + '"><small>Up to 8 MB. A replacement file will be indexed again.</small></label>' : '') +
    '<p class="form-error" role="alert"></p><div class="dialog-actions">' +
    '<button type="button" id="cancel-edit-item" class="button secondary">Cancel</button>' +
    '<button type="submit" class="button primary">' + icon('check') + ' Save changes</button></div></form>');
  $('#cancel-edit-item').addEventListener('click', () => showItem(item));
  submitForm($('form', content), async fields => {
    const payload = { title: fields.get('title'), note: fields.get('note'), url: fields.get('url') || '' };
    const replacement = fields.get('attachment');
    if (replacement?.name) {
      if (replacement.size > 8 * 1024 * 1024) throw new Error('Choose a file under 8 MB.');
      payload.filename = replacement.name;
      payload.file = await readAttachment(replacement);
    }
    const updated = await api('items/' + item.id + '/edit', 'POST', payload);
    showItem(updated);
    await Promise.all([refreshItems(), refreshSuggestions(), refreshReminders()]);
    notify('Item updated.');
  });
}

async function loadPageText(itemId, details) {
  if (details.dataset.loading || details.dataset.loaded) return;
  details.dataset.loading = '1';
  const output = $('.ocr-text', details);
  output.textContent = 'Loading saved page text…';
  try {
    const snapshot = await api('items/' + itemId + '/page-text');
    output.textContent = snapshot.text;
    if (snapshot.truncated) {
      const limit = document.createElement('p');
      limit.className = 'page-capture-limit';
      limit.textContent = 'This snapshot contains the first part of the page.';
      output.before(limit);
    }
    details.dataset.loaded = '1';
  } catch (error) {
    output.textContent = error.message;
  } finally {
    delete details.dataset.loading;
  }
}

async function loadRecognizedText(detail) {
  const output = $('#recognized-text');
  if (!output || !dialog.open) return;
  if (!output.childElementCount) output.innerHTML = '<p>Loading recognized text…</p>';
  try {
    const result = await api('items/' + detail.id + '/ocr');
    if (state.detail !== detail || !output.isConnected) return;
    if (detail.rendered && detail.ocrStatus === result.status) return;
    detail.ocrStatus = result.status;
    detail.rendered = true;
    if (result.status === 'pending') {
      output.innerHTML = '<p role="status">' + statusPill('pending') + '</p>';
    } else if (result.status === 'failed') {
      output.innerHTML = statusPill('failed') + '<p>' + escapeHtml(result.error) + '</p>' +
        '<button type="button" class="text-button" id="retry-ocr">Retry text recognition</button>';
      $('#retry-ocr').addEventListener('click', async event => {
        const retry = event.currentTarget;
        retry.disabled = true;
        try {
          await api('items/' + detail.id + '/ocr', 'POST');
          if (state.detail !== detail) return;
          detail.ocrStatus = 'pending';
          detail.rendered = false;
          await loadRecognizedText(detail);
          refreshItems({ background: true });
        } catch (error) {
          notify(error.message, 'error');
          if (retry.isConnected) retry.disabled = false;
        }
      });
    } else {
      const readable = result.pages.filter(page => page.text.trim());
      const limit = result.total_pages > result.pages.length ?
        '<p>Indexed the first ' + result.pages.length + ' of ' + result.total_pages + ' pages.</p>' : '';
      output.innerHTML = statusPill('ready') + limit + (readable.length ? readable.map(page =>
        '<details' + (page.number === detail.matchPage ? ' open' : '') + '><summary>' +
        (detail.kind === 'pdf' ? 'Recognized text · Page ' + page.number : 'Recognized text') +
        '</summary><p class="ocr-text">' + escapeHtml(page.text) + '</p></details>'
      ).join('') : '<p>No readable text was found in the indexed attachment.</p>');
    }
  } catch (error) {
    if (state.detail === detail) output.innerHTML = '<p>' + escapeHtml(error.message) + '</p>';
  }
}

function showDelete(item) {
  openDialog('LIBRARY', 'Delete this item?',
    '<p class="dialog-copy">“' + escapeHtml(item.title) + '” and its linked task and reminders will be removed.</p>' +
    '<form><p class="form-error" role="alert"></p><div class="dialog-actions">' +
    '<button type="button" class="button secondary" id="back-to-item">Cancel</button>' +
    '<button type="submit" class="button primary">Delete item</button></div></form>');
  $('#back-to-item').addEventListener('click', () => showItem(item));
  submitForm($('form', content), async () => {
    await api('items/' + item.id, 'DELETE');
    dialog.close();
    await Promise.all([refreshItems(), refreshReminders(), refreshSuggestions(), refreshCollections()]);
    notify('Item deleted.');
  });
}

function localDateTime(date) {
  const part = value => String(value).padStart(2, '0');
  return [date.getFullYear(), part(date.getMonth() + 1), part(date.getDate())].join('-') + 'T' +
    part(date.getHours()) + ':' + part(date.getMinutes());
}

function suggestedDateTime(suggestion) {
  const deviceZone = new Intl.DateTimeFormat().resolvedOptions().timeZone;
  const now = new Date();
  const messages = [];
  let date = '';
  if (suggestion.month && suggestion.day) {
    let year = suggestion.year || now.getFullYear();
    let calendarDate = new Date(year, suggestion.month - 1, suggestion.day);
    if (!suggestion.year) {
      const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
      while (calendarDate < today || calendarDate.getMonth() + 1 !== suggestion.month) {
        calendarDate = new Date(++year, suggestion.month - 1, suggestion.day);
      }
      messages.push('The source omits the year. Check the suggested year.');
    }
    date = localDateTime(calendarDate).slice(0, 10);
  } else {
    messages.push('The source date needs interpretation. Choose the calendar date.');
  }
  let time = suggestion.time || '09:00';
  if (!suggestion.time) messages.push('The source omits the time. 9:00 AM is suggested for the reminder.');
  const zone = suggestion.zone.toUpperCase();
  const offset = ['Z', 'UTC', 'GMT'].includes(zone) ? 'Z' : /^[+-]\d{2}:\d{2}$/.test(zone) ? zone : '';
  if (zone) {
    if (date && offset) {
      const instant = new Date(date + 'T' + time + offset);
      if (Number.isFinite(instant.getTime())) {
        [date, time] = localDateTime(instant).split('T');
        messages.push('The source time was converted from ' + zone + ' to your device time zone.');
      }
    } else if (zone === 'IST' && ['Asia/Kolkata', 'Asia/Calcutta'].includes(deviceZone)) {
      messages.push('The source says IST. Check that it means India Standard Time.');
    } else {
      time = '';
      messages.push('The source specifies ' + zone + '. Enter the corresponding time in your device time zone.');
    }
  }
  return { date, time, message: messages.join(' ') };
}

function showApproval(item, suggestion = null, backToItem = true) {
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  tomorrow.setHours(9, 0, 0, 0);
  const proposed = suggestion ? suggestedDateTime(suggestion) : null;
  const sourceLabel = suggestion ? suggestionSource(suggestion) : item.title;
  const sourceBody = suggestion ? '<blockquote class="source-quote">' + escapeHtml(suggestion.quote) + '</blockquote>' :
    (item.note ? '<small>' + escapeHtml(item.note.slice(0, 220)) + '</small>' : '');
  const pdfLink = suggestion?.page && item.kind === 'pdf' && item.filename ?
    '<a class="source-link" href="/api/items/' + item.id + '/file#page=' + suggestion.page +
    '" target="_blank" rel="noopener noreferrer">Open PDF · Page ' + suggestion.page + '</a>' : '';
  const zone = escapeHtml(new Intl.DateTimeFormat().resolvedOptions().timeZone);
  const dateFields = proposed ?
    '<div class="reminder-date-fields"><label class="form-field">Date<input name="date" type="date" required value="' +
    proposed.date + '"></label><label class="form-field">Time<input name="time" type="time" required value="' +
    proposed.time + '"></label></div><p class="reminder-time-help">' + zone +
    (proposed.message ? ' · ' + escapeHtml(proposed.message) : '') + '</p>' :
    '<label class="form-field">Date and time<input name="due" type="datetime-local" required value="' +
    localDateTime(tomorrow) + '"><small>' + zone + ' · Appears in your SaveSense reminders</small></label>';
  openDialog(suggestion ? 'SUGGESTED REMINDER' : 'REMINDER DRAFT', 'Review reminder',
    '<div class="source-box"><small>' + (suggestion ? 'Deadline detected in' : 'Source item') + '</small><strong>' +
    escapeHtml(sourceLabel) + '</strong>' + sourceBody + pdfLink + '</div>' +
    '<form><label class="form-field">Reminder title<input name="title" required maxlength="150" value="' +
    escapeHtml((suggestion ? 'Deadline: ' + item.title : item.title).slice(0, 150)) + '" data-initial></label>' +
    dateFields + '<p class="form-error" role="alert"></p>' +
    '<div class="dialog-actions"><button type="button" class="button secondary" id="back-to-item">' +
    (backToItem ? 'Back' : 'Cancel') + '</button>' +
    '<button type="submit" class="button primary">' + icon('check') + ' Approve reminder</button></div></form>');
  $('#back-to-item').addEventListener('click', () => backToItem ? showItem(item, suggestion?.page) : dialog.close());
  submitForm($('form', content), async fields => {
    const chosen = proposed ? fields.get('date') + 'T' + fields.get('time') : fields.get('due');
    const due = new Date(chosen);
    if (!Number.isFinite(due.getTime()) || due.getTime() <= Date.now()) throw new Error('Choose a time in the future.');
    if (localDateTime(due) !== chosen) throw new Error('This local time does not exist. Choose a different time.');
    await api('reminders', 'POST', {
      item_id: item.id, title: fields.get('title'), due: due.toISOString(), suggestion_id: suggestion?.id || '',
    });
    dialog.close();
    await Promise.all([refreshReminders(), refreshSuggestions()]);
    refreshItems({ background: true });
    notify('Reminder approved.');
  });
}

function setFilter(kind) {
  state.kind = kind;
  for (const button of document.querySelectorAll('[data-filter]')) {
    const active = button.dataset.filter === kind;
    button.classList.toggle('active', active);
    button.setAttribute('aria-pressed', String(active));
  }
}

function showCollectionForm({ collection = null, item = null } = {}) {
  openDialog('COLLECTIONS', collection ? 'Manage collection' : 'New collection',
    (item ? '<p class="dialog-copy">Add this item to the new collection: ' + escapeHtml(item.title) + '</p>' : '') +
    '<form><label class="form-field">Collection name<input name="name" maxlength="80" required data-initial value="' +
    escapeHtml(collection?.name || '') + '" placeholder="e.g. Design references"></label>' +
    '<p class="form-error" role="alert"></p><div class="dialog-actions">' +
    (collection ? '<button type="button" class="text-button danger" id="remove-collection">Delete collection</button>' : '') +
    '<button type="button" class="button secondary" id="cancel-collection">Cancel</button>' +
    '<button type="submit" class="button primary">' + (collection ? 'Save name' : 'Create collection') + '</button></div></form>');
  $('#cancel-collection').addEventListener('click', () => item ? showItemCollections(item) : dialog.close());
  $('#remove-collection')?.addEventListener('click', () => confirmRemoveCollection(collection));
  submitForm($('form', content), async fields => {
    const name = fields.get('name').trim();
    if (!name) throw new Error('Enter a collection name.');
    const result = collection ?
      await api('collections/' + collection.id + '/rename', 'POST', { name }) :
      await api('collections', 'POST', { name, item_id: item?.id || '' });
    await refreshCollections();
    if (item) {
      showItem(item);
      await refreshItems();
      notify('Created ' + result.name + ' and added the item.');
    } else {
      dialog.close();
      if (!collection) {
        setFilter('all');
        await selectCollection(result.id, { clearSearch: true });
      }
      notify(collection ? 'Collection renamed.' : 'Collection created.');
    }
  });
}

function confirmRemoveCollection(collection) {
  openDialog('COLLECTIONS', 'Delete this collection?',
    '<p class="dialog-copy">Delete “' + escapeHtml(collection.name) + '”? Its saved items will stay in your library.</p>' +
    '<form><p class="form-error" role="alert"></p><div class="dialog-actions">' +
    '<button type="button" class="button secondary" id="back-to-collection">Cancel</button>' +
    '<button type="submit" class="button primary">Delete collection</button></div></form>');
  $('#back-to-collection').addEventListener('click', () => showCollectionForm({ collection }));
  submitForm($('form', content), async () => {
    await api('collections/' + collection.id, 'DELETE');
    dialog.close();
    await refreshCollections();
    notify('Collection deleted.');
  });
}

async function showItemCollections(item) {
  openDialog('COLLECTIONS', 'Choose collections', '<p class="dialog-copy" id="loading-membership">Loading collections…</p>');
  const loading = $('#loading-membership');
  try {
    const [membership] = await Promise.all([
      api('items/' + item.id + '/collections'),
      refreshCollections({ quiet: true }),
    ]);
    if (!dialog.open || !loading.isConnected) return;
    const selected = new Set(membership.collection_ids);
    const choices = state.collections.map(collection =>
      '<label class="collection-choice"><input type="checkbox" name="collection" value="' + collection.id +
      '"' + (selected.has(collection.id) ? ' checked' : '') + '><span>' + escapeHtml(collection.name) + '</span></label>'
    ).join('');
    openDialog('COLLECTIONS', 'Choose collections',
      '<p class="dialog-copy">' + escapeHtml(item.title) + '</p><form>' +
      (choices ? '<fieldset class="collection-choices"><legend class="sr-only">Collections for this item</legend>' + choices + '</fieldset>' :
        '<p class="dialog-copy">Create a collection to group this item with related saves.</p>') +
      '<p class="form-error" role="alert"></p><div class="dialog-actions">' +
      '<button type="button" class="text-button collection-new-inline" id="new-for-item">New collection</button>' +
      '<button type="button" class="button secondary" id="cancel-membership">Back</button>' +
      (choices ? '<button type="submit" class="button primary">Save collections</button>' : '') + '</div></form>');
    $('#new-for-item').addEventListener('click', () => showCollectionForm({ item }));
    $('#cancel-membership').addEventListener('click', () => showItem(item));
    if (choices) submitForm($('form', content), async fields => {
      await api('items/' + item.id + '/collections', 'POST', { collection_ids: fields.getAll('collection') });
      showItem(item);
      await Promise.all([refreshCollections(), refreshItems()]);
      notify('Collections updated.');
    });
  } catch (error) {
    if (loading.isConnected) loading.textContent = error.message;
  }
}

function setChatScope(item) {
  state.chatMode = 'single';
  state.chatScope = item;
  state.chatCollectionId = '';
  renderChat();
}

function discardRestorePreview(ticket = restoreTicket) {
  if (!ticket) return;
  if (restoreTicket === ticket) restoreTicket = '';
  api('backup/discard', 'POST', { ticket }).catch(() => {});
}

function backupCount(count, label) {
  return count + ' ' + label + (count === 1 ? '' : 's');
}

function showBackupManager() {
  openDialog('LIBRARY', 'Backup and restore',
    '<h3 class="backup-heading">Back up your library</h3>' +
    '<p class="dialog-copy">Download your saved items, attachments, collections, and reminders in one ZIP file.</p>' +
    '<a class="button secondary" href="/api/backup">' + icon('download') + ' Download backup</a>' +
    '<section class="backup-restore"><h3 class="backup-heading">Restore from a backup</h3>' +
    '<p class="dialog-copy">Preview a SaveSense backup before replacing this library.</p>' +
    '<form id="backup-preview-form">' +
    '<label class="form-field">Choose a backup ZIP<input type="file" name="backup" accept=".zip,application/zip" required></label>' +
    '<p class="form-error" role="alert"></p><button type="submit" class="button secondary">Preview backup</button></form>' +
    '<form id="backup-restore-form" hidden><div id="backup-summary" class="source-box"></div>' +
    '<p class="dialog-copy">Restoring replaces this library. SaveSense will first back up your current library.</p>' +
    '<label class="collection-choice"><input type="checkbox" name="replace" required> I want to replace this library</label>' +
    '<p class="form-error" role="alert"></p><div class="dialog-actions">' +
    '<button type="submit" class="button primary">Restore library</button></div></form></section>');
  const previewForm = $('#backup-preview-form');
  const restoreForm = $('#backup-restore-form');
  function resetPreview() {
    discardRestorePreview();
    restoreForm.hidden = true;
    restoreForm.reset();
    $('.form-error', restoreForm).textContent = '';
  }
  previewForm.elements.backup.addEventListener('change', resetPreview);
  submitForm(previewForm, async fields => {
    resetPreview();
    const backup = fields.get('backup');
    if (!backup?.size) throw new Error('Choose a SaveSense backup ZIP.');
    if (backup.size > 1024 ** 3) throw new Error('Choose a backup ZIP no larger than 1 GB.');
    const response = await fetch('/api/backup/preview', {
      method: 'POST', headers: { 'Content-Type': 'application/zip' }, body: backup,
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Could not preview this backup.');
    if (!previewForm.isConnected || !dialog.open) {
      discardRestorePreview(result.ticket);
      return;
    }
    restoreTicket = result.ticket;
    $('#backup-summary').innerHTML = '<strong>Backup from ' + escapeHtml(timeLabel.format(new Date(result.created))) +
      '</strong><small>' + [backupCount(result.items, 'saved item'), backupCount(result.attachments, 'attachment'),
        backupCount(result.collections, 'collection'), backupCount(result.reminders, 'reminder')].join(' · ') + '</small>';
    restoreForm.hidden = false;
    restoreForm.elements.replace.focus();
  });
  submitForm(restoreForm, async fields => {
    if (!restoreTicket || !fields.get('replace')) throw new Error('Preview the backup and confirm replacement.');
    const ticket = restoreTicket;
    const button = $('[type="submit"]', restoreForm);
    restoreInProgress = true;
    button.textContent = 'Restoring…';
    try {
      const result = await api('backup/restore', 'POST', { ticket, replace: true });
      restoreTicket = '';
      state.chatThreads.clear();
      state.compare = { left: '', right: '' };
      setChatScope(null);
      setFilter('all');
      await Promise.all([refreshCollections(), refreshReminders(), refreshSuggestions()]);
      await selectCollection('', { clearSearch: true });
      openDialog('LIBRARY', 'Library restored',
        '<p class="dialog-copy">Restored ' + backupCount(result.items, 'saved item') + ', ' +
        backupCount(result.collections, 'collection') + ', and ' + backupCount(result.reminders, 'reminder') + '.</p>' +
        '<a class="button secondary" href="/api/backup/previous/' + escapeHtml(result.previous_backup) + '">' +
        icon('download') + ' Download the library from before restore</a>' +
        '<div class="dialog-actions"><button type="button" class="button primary" data-close>Done</button></div>');
    } catch (error) {
      discardRestorePreview();
      restoreForm.hidden = true;
      $('.form-error', previewForm).textContent = error.message + ' Preview the backup again to retry.';
    } finally {
      restoreInProgress = false;
      button.textContent = 'Restore library';
    }
  });
}

function setChatCollection(id) {
  state.chatMode = 'single';
  state.chatScope = null;
  state.chatCollectionId = id;
  renderChat();
}

function setChatMode(mode) {
  state.chatMode = mode;
  if (mode === 'compare' && !state.compare.left && !state.compare.right) {
    state.compare.left = state.chatCollectionId || (state.collections.length === 2 ? state.collections[0].id : '');
    if (state.collections.length === 2) {
      state.compare.right = state.collections.find(collection => collection.id !== state.compare.left)?.id || '';
    }
  }
  renderChat();
}

function comparisonReady() {
  const { left, right } = state.compare;
  return Boolean(left && right && left !== right);
}

function renderChatScope() {
  const comparing = state.chatMode === 'compare';
  const item = state.chatScope;
  $('#ask-mode-single').setAttribute('aria-pressed', String(!comparing));
  $('#ask-mode-compare').setAttribute('aria-pressed', String(comparing));
  $('#chat-scope').hidden = comparing || !item;
  $('#chat-scope-title').textContent = item?.title ?? '';
  $('#chat-collection-control').hidden = comparing || Boolean(item);
  chatCollection.value = state.chatCollectionId;
  $('#compare-controls').hidden = !comparing;
  for (const [side, select] of Object.entries(compareSelectors)) {
    const other = state.compare[side === 'left' ? 'right' : 'left'];
    for (const option of select.options) option.disabled = Boolean(option.value && option.value === other);
    select.value = state.compare[side];
  }
  const compareHelp = $('#compare-help');
  compareHelp.hidden = comparisonReady();
  compareHelp.textContent = state.collections.length >= 2 ? 'Choose two different collections.' :
    'Create at least two collections in the library to compare them.';
}

function activeChatThread() {
  const key = state.chatMode === 'compare' ? 'compare:' + state.compare.left + ':' + state.compare.right :
    state.chatScope ? 'item:' + state.chatScope.id :
    state.chatCollectionId ? 'collection:' + state.chatCollectionId : 'library';
  if (!state.chatThreads.has(key)) state.chatThreads.set(key, { messages: [], pending: false });
  return state.chatThreads.get(key);
}

function showChromeSetup() {
  openDialog('CHROME', 'Save from Chrome',
    '<p class="dialog-copy">Click the Save to SaveSense extension on a web page to save it immediately.</p>' +
    '<p class="dialog-copy">Use Alt + Shift + S on Windows or Option + Shift + S on Mac. You can change the shortcut in Chrome’s extension settings.</p>' +
    '<p class="dialog-copy">Keep SaveSense running on this PC. Open any saved page in your library to add a note or move it to a collection.</p>');
}

function renderChatSources(sources) {
  if (!sources.length) return '';
  return '<div class="chat-sources" aria-label="Sources">' + sources.map((source, index) => {
    const page = source.kind === 'pdf' && source.page ? ' · Page ' + source.page :
      source.origin === 'web' ? ' · Page text' : '';
    return '<button type="button" class="chat-citation" data-citation="' + escapeHtml(source.item_id) +
      '" data-page="' + (source.page || '') + '" data-web-text="' + (source.origin === 'web' ? 'yes' : 'no') +
      '"><span class="citation-number">' + (index + 1) +
      '</span><span class="citation-body"><strong>' + escapeHtml(source.title) + page + '</strong>' +
      '<span>' + escapeHtml(source.text) + '</span></span>' + icon('diagonal') + '</button>';
  }).join('') + '</div>';
}

function renderComparison(message) {
  return '<section class="compare-answers" aria-label="Collection answers">' + [message.left, message.right].map(side => {
    const name = escapeHtml(side.collection.name);
    return '<article class="compare-answer" aria-label="' + name + '"><h3>' + name + '</h3><p>' +
      escapeHtml(side.answer) + '</p>' + renderChatSources(side.sources) + '</article>';
  }).join('') + '</section>';
}

function renderChat() {
  renderChatScope();
  const thread = activeChatThread();
  const comparing = state.chatMode === 'compare';
  $('#chat-empty').hidden = Boolean(thread.messages.length);
  if (!$('#chat-empty .empty-art')) $('#chat-empty').insertAdjacentHTML('afterbegin', emptyArt);
  $('#chat-progress').hidden = !thread.pending;
  $('#chat-send').setAttribute('aria-busy', String(thread.pending));
  $('#chat-send').disabled = thread.pending || (comparing && !comparisonReady());
  $('#chat-send-label').textContent = comparing ? 'Compare' : 'Ask';
  $('#chat-empty-title').textContent = comparing ? 'One question, two collections' : 'What are you looking for?';
  $('#chat-empty-description').textContent = comparing ?
    'Choose two collections to see what each one says.' : 'Ask about a detail you remember, a saved note, or a specific PDF page.';
  const messages = $('#chat-messages');
  messages.innerHTML = thread.messages.map(message => {
    if (message.question) return '<p class="chat-user">' + escapeHtml(message.question) + '</p>';
    if (message.left && message.right) return renderComparison(message);
    return '<article class="chat-reply"><div class="chat-answer"><span class="chat-avatar">' + icon('spark') + '</span>' +
      '<div><p class="chat-author">SaveSense</p><p>' + escapeHtml(message.answer) + '</p></div></div>' +
      renderChatSources(message.sources) + '</article>';
  }).join('');
  const latest = thread.messages.at(-1);
  if (latest && latest !== lastChatMessage && !latest.question) {
    messages.lastElementChild.classList.add('chat-enter');
    setStagger(messages.lastElementChild.querySelectorAll('.chat-citation'));
  }
  lastChatMessage = latest;
  messages.scrollTop = messages.scrollHeight;
}

$('#clear-chat-scope').addEventListener('click', () => {
  setChatScope(null);
  $('#chat-question').focus();
});

chatCollection.addEventListener('change', () => setChatCollection(chatCollection.value));
$('#ask-mode-single').addEventListener('click', () => setChatMode('single'));
$('#ask-mode-compare').addEventListener('click', () => setChatMode('compare'));
for (const [side, select] of Object.entries(compareSelectors)) {
  select.addEventListener('change', () => {
    state.compare[side] = select.value;
    renderChat();
  });
}

function previousSource(messages, side) {
  for (let index = messages.length - 1; index >= 0; index--) {
    const response = side ? messages[index][side] : messages[index];
    if (response?.sources?.length) return response.sources[0].item_id;
  }
  return '';
}

$('#chat-form').addEventListener('submit', async event => {
  event.preventDefault();
  const input = $('#chat-question');
  const question = input.value.trim();
  const thread = activeChatThread();
  const comparing = state.chatMode === 'compare';
  if (!question || thread.pending || (comparing && !comparisonReady())) return;
  const payload = comparing ? {
    question, left_collection_id: state.compare.left, right_collection_id: state.compare.right,
    previous_left_item: previousSource(thread.messages, 'left'), previous_right_item: previousSource(thread.messages, 'right'),
  } : {
    question, item_id: state.chatScope?.id || '', collection_id: state.chatCollectionId,
    previous_item: previousSource(thread.messages),
  };
  thread.messages.push({ question });
  input.value = '';
  thread.pending = true;
  renderChat();
  try {
    const reply = await api(comparing ? 'chat/compare' : 'chat', 'POST', payload);
    thread.messages.push(reply);
  } catch (error) {
    thread.messages.push({ answer: error.message, sources: [] });
    if (activeChatThread() === thread && !input.value) input.value = question;
  } finally {
    thread.pending = false;
    if (activeChatThread() === thread) renderChat();
  }
});

const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

function rememberPreference(key, value) {
  try {
    if (value !== undefined) localStorage.setItem(key, value);
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function setLayout(layout) {
  $('#items').classList.toggle('list-view', layout === 'list');
  for (const button of document.querySelectorAll('[data-layout]')) {
    button.setAttribute('aria-pressed', String(button.dataset.layout === layout));
  }
}
setLayout(rememberPreference('savesense.layout') === 'list' ? 'list' : 'grid');

const systemDark = window.matchMedia('(prefers-color-scheme: dark)');
const themeToggle = $('#theme-toggle');
let theme = rememberPreference('savesense.theme');

function applyTheme() {
  const dark = theme === 'dark' || (theme !== 'light' && systemDark.matches);
  const root = document.documentElement;
  root.dataset.theme = dark ? 'dark' : 'light';
  themeToggle.setAttribute('aria-pressed', String(dark));
  $('meta[name="theme-color"]').content = getComputedStyle(root).getPropertyValue('--theme-bar').trim();
}

themeToggle.addEventListener('click', () => {
  theme = themeToggle.getAttribute('aria-pressed') === 'true' ? 'light' : 'dark';
  rememberPreference('savesense.theme', theme);
  applyTheme();
});
systemDark.addEventListener('change', applyTheme);
applyTheme();

function setStagger(elements) {
  Array.from(elements).forEach((element, index) => element.style.setProperty('--i', Math.min(index, 10)));
}

function revealItems() {
  const cards = $('#items').querySelectorAll('.item-card');
  setStagger(cards);
  for (const card of cards) card.classList.add('card-enter');
}

if ('ResizeObserver' in window) new ResizeObserver(positionNavIndicator).observe($('.sidebar nav'));
else window.addEventListener('resize', positionNavIndicator);
positionNavIndicator();
document.querySelectorAll('[data-icon]').forEach(element => { element.innerHTML = icon(element.dataset.icon); });
document.addEventListener('click', async event => {
  const button = event.target.closest('button');
  if (!button) return;
  if (button.hasAttribute('data-close') && !restoreInProgress) dialog.close();
  if (button.hasAttribute('data-save')) showSave();
  if (button.hasAttribute('data-collection-shortcut')) {
    selectView('library');
    collectionScope.focus();
  }
  if (button.hasAttribute('data-reset-library')) {
    searchInput.value = '';
    libraryFilters.reset();
    setFilter('all');
    selectView('library');
    refreshItems();
    searchInput.focus();
  }
  if (button.hasAttribute('data-reload-library')) refreshItems();
  if (button.dataset.layout) {
    setLayout(button.dataset.layout);
    rememberPreference('savesense.layout', button.dataset.layout);
    revealItems();
  }
  if (button.dataset.view) {
    if (button.dataset.view === 'chat' && state.view === 'library' && state.collectionId) {
      setChatCollection(state.collectionId);
    }
    navigateView(button.dataset.view);
  }
  if (button.dataset.filter) {
    setFilter(button.dataset.filter);
    await playExit($('#items'), 'results-out');
    renderItems();
  }
  if (button.dataset.item) {
    const item = state.items.find(saved => saved.id === button.dataset.item);
    if (item) showItem(item);
  }
  if (button.dataset.citation) {
    try {
      const item = await api('items/' + encodeURIComponent(button.dataset.citation));
      showItem(item, Number(button.dataset.page) || null, button.dataset.webText === 'yes');
    } catch (error) {
      notify(error.message, 'error');
    }
  }
  if (button.dataset.suggestion || button.dataset.dismissSuggestion) {
    const id = button.dataset.suggestion || button.dataset.dismissSuggestion;
    const suggestion = state.suggestions.find(entry => entry.id === id);
    if (!suggestion) return;
    const fromItem = Boolean(button.closest('#item-suggestions'));
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    try {
      if (button.dataset.dismissSuggestion) {
        await api('items/' + suggestion.item_id + '/suggestions/' + id + '/dismiss', 'POST');
        await playExit(button.closest('.suggestion-card'), 'action-leaving');
        await refreshSuggestions();
        notify('Suggestion dismissed.');
      } else {
        const item = await api('items/' + suggestion.item_id);
        showApproval(item, suggestion, fromItem);
      }
    } catch (error) {
      notify(error.message, 'error');
    } finally {
      button.removeAttribute('aria-busy');
      button.disabled = false;
    }
  }
  if (button.dataset.complete) {
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    try {
      await api('reminders/' + button.dataset.complete + '/complete', 'POST');
      await playExit(button.closest('.reminder-row'), 'action-leaving');
      await refreshReminders();
      refreshItems({ background: true });
      notify('Reminder marked complete.');
      $('.nav-button[data-view="reminders"]').focus();
    } catch (error) {
      button.disabled = false;
      button.removeAttribute('aria-busy');
      notify(error.message, 'error');
    }
  }
  if (button.dataset.reminderAction) {
    const reminder = state.reminders.find(entry => entry.id === button.dataset.reminderId);
    if (!reminder) return;
    const action = button.dataset.reminderAction;
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    try {
      await api('reminders/' + reminder.id + '/' + action, 'POST', { due: reminder.due });
      await playExit(button.closest('.reminder-row'), 'action-leaving');
      await refreshReminders();
      refreshItems({ background: true });
      notify(action === 'snooze' ? 'Reminder snoozed by one hour.' : 'Reminder reopened.');
      $('.nav-button[data-view="reminders"]').focus();
    } catch (error) {
      notify(error.message, 'error');
    } finally {
      button.removeAttribute('aria-busy');
      button.disabled = false;
    }
  }
});

dialog.addEventListener('close', () => {
  state.detail = null;
  discardRestorePreview();
  if (dialogTrigger?.isConnected) dialogTrigger.focus();
});
dialog.addEventListener('cancel', event => {
  if (restoreInProgress) event.preventDefault();
});

searchInput.addEventListener('input', () => {
  selectView('library');
  clearTimeout(searchTimer);
  clearTimeout(indexTimer);
  state.searchId++;
  $('#items').setAttribute('aria-busy', 'true');
  searchTimer = setTimeout(refreshItems, 250);
});
$('#search-form').addEventListener('submit', event => {
  event.preventDefault();
  selectView('library');
  clearTimeout(searchTimer);
  refreshItems();
});
document.addEventListener('keydown', event => {
  if (event.key !== '/' || event.ctrlKey || event.metaKey || dialog.open ||
      event.target.closest('input, textarea, select, [contenteditable]')) return;
  event.preventDefault();
  searchInput.focus();
});

$('#chrome-setup').addEventListener('click', showChromeSetup);
$('#backup-library').addEventListener('click', showBackupManager);
$('#new-collection').addEventListener('click', () => showCollectionForm());
$('#ask-collection').addEventListener('click', () => {
  if (!selectedCollection()) return;
  setChatCollection(state.collectionId);
  selectView('chat');
  $('#chat-question').focus();
});
$('#manage-collection').addEventListener('click', () => {
  const collection = selectedCollection();
  if (collection) showCollectionForm({ collection });
});
collectionScope.addEventListener('change', () => selectCollection(collectionScope.value));
window.addEventListener('focus', () => {
  if (state.view === 'library') refreshItems({ background: true });
  refreshCollections({ quiet: true });
});
const libraryFilters = $('#library-filters');

function readLibraryFilters() {
  const filters = Object.fromEntries(new FormData(libraryFilters));
  const count = Object.values(filters).filter(Boolean).length;
  const badge = $('#active-filter-count');
  badge.hidden = !count;
  badge.textContent = count;
  return filters;
}

function matchesLibraryFilters(item, filters) {
  if (filters.tag && !item.tags?.some(tag => tag.toLocaleLowerCase() === filters.tag)) return false;
  if (filters.source && item.source !== filters.source) return false;
  if (filters.from || filters.through) {
    const day = localDateTime(new Date(item.created)).slice(0, 10);
    if ((filters.from && day < filters.from) || (filters.through && day > filters.through)) return false;
  }
  const open = item.open_reminder || (item.task && !item.task.done);
  const done = item.completed_reminder || item.task?.done;
  return !filters.action || (filters.action === 'open' ? open : filters.action === 'done' ? done : !open && !done);
}

function updateTagFilter(tags) {
  const select = libraryFilters.elements.tag;
  const selected = select.value;
  const choices = new Map(tags.map(tag => [tag.toLocaleLowerCase(), tag]));
  if (selected && !choices.has(selected)) choices.set(selected, select.selectedOptions[0].textContent);
  select.replaceChildren(new Option('Any tag', ''), ...Array.from(choices, ([key, label]) => new Option(label, key)));
  select.value = selected;
}

libraryFilters.addEventListener('change', renderItems);
libraryFilters.addEventListener('reset', () => queueMicrotask(renderItems));
libraryFilters.addEventListener('submit', event => event.preventDefault());

function showTags(item, back) {
  openDialog('TAGS', item.title, '<form><label class="form-field">Tags, one per line' +
    '<textarea name="tags" rows="5" maxlength="820" data-initial></textarea></label>' +
    '<p class="form-error" role="alert"></p><div class="dialog-actions">' +
    '<button class="button secondary" type="button" id="workflow-back">Back</button>' +
    '<button class="button primary" type="submit">Save tags</button></div></form>');
  const form = $('form', content);
  form.elements.tags.value = (item.tags || []).join('\n');
  $('#workflow-back').addEventListener('click', back);
  submitForm(form, async fields => {
    const tags = fields.get('tags').split('\n').map(tag => tag.trim()).filter(Boolean);
    const result = await api('items/' + item.id + '/tags', 'POST', { tags });
    item.tags = result.tags;
    back();
    await refreshItems({ background: true });
    notify('Tags saved.');
  });
}

function showTask(item, back) {
  const task = item.task || { title: item.title.slice(0, 150), done: false, steps: [] };
  openDialog('TASK', task.title, '<form><p class="dialog-copy">Source item <button type="button" class="text-button" data-citation="' +
    item.id + '">' + escapeHtml(item.title) + '</button></p>' +
    '<label class="form-field">Task title<input name="title" data-initial required maxlength="150"></label>' +
    '<fieldset class="checklist"><legend>Checklist</legend><div id="task-steps"></div>' +
    '<button type="button" class="button secondary" id="add-step">Add step</button></fieldset>' +
    '<label class="collection-choice"><input type="checkbox" name="done">Task completed</label>' +
    '<p class="form-error" role="alert"></p><div class="dialog-actions">' +
    '<button class="button secondary" type="button" id="workflow-back">Back</button>' +
    '<button class="button primary" type="submit">Save task</button></div></form>');
  const form = $('form', content);
  const steps = $('#task-steps');
  const addButton = $('#add-step');
  form.elements.title.value = task.title;
  form.elements.done.checked = task.done;
  function addStep(step = { text: '', done: false }) {
    const row = document.createElement('div');
    row.className = 'checklist-row';
    row.innerHTML = '<input type="checkbox" aria-label="Step completed"><input type="text" maxlength="240" required aria-label="Step text">' +
      '<button type="button" class="button secondary" aria-label="Remove step">Remove</button>';
    const [done, text, remove] = row.children;
    done.checked = step.done;
    text.value = step.text;
    remove.addEventListener('click', () => {
      row.remove();
      addButton.disabled = false;
      addButton.focus();
    });
    steps.append(row);
    addButton.disabled = steps.children.length >= 30;
    return text;
  }
  task.steps.forEach(step => addStep(step));
  addButton.addEventListener('click', () => addStep().focus());
  $('#workflow-back').addEventListener('click', back);
  submitForm(form, async fields => {
    const updated = { title: fields.get('title'), done: fields.has('done'), steps: Array.from(steps.children, row => ({
      text: row.children[1].value, done: row.children[0].checked,
    })) };
    const saved = await api('items/' + item.id + '/task', 'POST', { task: updated });
    item.task = saved.task;
    back();
    await refreshItems({ background: true });
    notify('Task saved.');
  });
}

async function showTasks() {
  try {
    const tasks = await api('tasks');
    const rows = tasks.map(({ id, title, task }) => '<article class="workflow-row"><div><strong>' +
      escapeHtml(task.title) + '</strong><p>' + escapeHtml(title) + '</p><small>' +
      (task.done ? 'Completed' : 'Open') + ' · ' + task.steps.filter(step => step.done).length +
      ' of ' + task.steps.length + ' steps done</small></div><button class="button secondary" type="button" data-task-item="' +
      id + '">Open task</button></article>').join('');
    openDialog('FOLLOW THROUGH', 'Tasks', rows || empty('No tasks yet', 'Open a saved item and choose Create task.', '<button class="button secondary" data-close data-view="library">Open library</button>'));
    for (const button of content.querySelectorAll('[data-task-item]')) {
      button.addEventListener('click', async () => {
        try {
          const item = await api('items/' + button.dataset.taskItem);
          showTask(item, showTasks);
        } catch (error) {
          notify(error.message, 'error');
        }
      });
    }
  } catch (error) {
    notify(error.message, 'error');
  }
}

async function showImportInbox() {
  openDialog('CAPTURE', 'Import inbox', '<p role="status">Checking saved imports…</p>');
  const heading = $('#dialog-title');
  const itemLink = item => '<button type="button" class="text-button" data-citation="' + item.id + '">' +
    escapeHtml(item.title) + '</button>';
  try {
    const { inbox, duplicates } = await api('import-review');
    if (!dialog.open || $('#dialog-title') !== heading) return;
    const issues = inbox.map(item => '<article class="workflow-row"><div>' + itemLink(item) +
      '<p>' + escapeHtml(item.issue) + '</p></div></article>').join('');
    const groups = duplicates.map(group => '<section class="workflow-row"><div><strong>' +
      escapeHtml(group.reason) + '</strong><ul>' + group.items.map(item => '<li>' + itemLink(item) + '</li>').join('') +
      '</ul></div></section>').join('');
    openDialog('CAPTURE', 'Import inbox',
      '<h3>Processing</h3>' + (issues || '<p class="dialog-copy">No imports need review.</p>') +
      '<h3>Possible duplicates</h3>' + (groups || '<p class="dialog-copy">No matching links or files found.</p>') +
      '<div class="dialog-actions"><button class="button secondary" type="button" id="refresh-inbox">Refresh</button></div>');
    $('#refresh-inbox').addEventListener('click', showImportInbox);
  } catch (error) {
    if (dialog.open && $('#dialog-title') === heading) {
      openDialog('CAPTURE', 'Import inbox', '<p role="alert">' + escapeHtml(error.message) + '</p>');
    }
  }
}

document.querySelectorAll('[data-open-tasks], #open-tasks').forEach(button => {
  button.addEventListener('click', async () => {
    if (button.getAttribute('aria-busy') === 'true') return;
    button.setAttribute('aria-busy', 'true');
    try { await showTasks(); } finally { button.removeAttribute('aria-busy'); }
  });
});
$('#import-inbox').addEventListener('click', showImportInbox);

const initialView = launchParams.get('view');
function accountSettings(deleting = false) {
  const title = deleting ? 'Delete account' : 'Change password';
  const fields = deleting
    ? '<p class="dialog-copy">This permanently deletes your local library, including files, tasks, reminders and backups stored in it. Downloads you saved elsewhere remain.</p>' +
      '<label class="form-field">Type DELETE to confirm<input name="confirmation" autocomplete="off" pattern="DELETE" required></label>'
    : '<label class="form-field">New password (12–128 characters)<input type="password" name="new_password" autocomplete="new-password" minlength="12" maxlength="128" required></label>' +
      '<label class="form-field">Repeat new password<input type="password" name="confirmation" autocomplete="new-password" required></label>';
  openDialog($('#workspace-account').textContent, title,
    '<form><p class="dialog-copy">This signs you out of all sessions.</p>' +
    '<label class="form-field">Current password<input type="password" name="current_password" autocomplete="current-password" data-initial required></label>' +
    fields + '<p class="form-error" role="alert"></p><div class="dialog-actions">' +
    '<button type="button" class="text-button" id="switch-account-action">' + (deleting ? 'Back' : 'Delete account…') + '</button>' +
    '<button type="submit" class="button ' + (deleting ? 'danger' : 'primary') + '">' + title + '</button></div></form>');
  $('#switch-account-action').addEventListener('click', () => accountSettings(!deleting));
  submitForm($('form', content), async values => {
    await api(deleting ? 'account/delete' : 'account/password', 'POST', Object.fromEntries(values));
    window.location.replace('/sign-in');
  });
}

$('#account-settings').addEventListener('click', () => accountSettings());
api('account/session').then(session => {
  if (!session.username) return;
  $('#workspace-account').textContent = session.username;
  $('#account-settings').hidden = false;
  $('#sign-out').hidden = false;
}).catch(() => {});
$('#sign-out').addEventListener('click', async event => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    await api('account/logout', 'POST');
    window.location.replace('/sign-in');
  } catch (error) {
    notify(error.message, 'error');
    button.disabled = false;
  }
});
selectView(initialView === 'reminders' ? 'reminders' : 'library');
if (initialView === 'chrome') showChromeSetup();
async function openSharedDraft() {
  const id = launchParams.get('share_draft');
  const error = launchParams.get('share_error');
  if (!id && !error) return;
  history.replaceState(null, '', '?view=library');
  if (error) {
    notify(error === 'attachment' ? 'Share one attachment up to 8 MB.' : 'The shared item could not be read.');
    return;
  }
  if (!/^\d{13}-[a-f0-9-]{36}$/.test(id)) return;
  try {
    const cache = await caches.open('savesense-share-drafts');
    const key = '/share-drafts/' + id;
    const draft = await cache.match(key);
    if (!draft) throw new Error('The shared draft expired. Share it again.');
    await cache.delete(key);
    if (Date.now() - Number(id.slice(0, 13)) > 10 * 60 * 1000) {
      throw new Error('The shared draft expired. Share it again.');
    }
    const form = await draft.formData();
    const file = form.get('attachment');
    const title = (form.get('share_title') || '').trim();
    const text = (form.get('share_text') || '').trim();
    const candidate = (form.get('share_url') || text.match(/https?:\/\/\S+/i)?.[0] || '').trim();
    const url = /^https?:\/\/\S+$/i.test(candidate) ? candidate.slice(0, 2048) : '';
    if (file || title || text || url) showSave({ file, title, url, text: text === url ? '' : text || (url ? '' : title) });
  } catch (error) {
    notify(error.message, 'error');
  }
}
openSharedDraft();
refreshItems();
refreshCollections({ quiet: true });
refreshReminders();
refreshSuggestions();
setInterval(() => refreshReminders({ background: true }), 10000);
}
