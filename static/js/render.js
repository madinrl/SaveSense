import { types, $, searchInput, collectionScope, chatCollection, compareSelectors, state, dateLabel, reducedMotion, ui } from './state.js';
import { api } from './api.js';
import { icon, escapeHtml, notify, empty, statusPill, playExit, showSkeletons, revealItems } from './ui.js';
import { renderChat } from './chat.js';
import { refreshSuggestions, localDateTime } from './reminders.js';
import { loadRecognizedText } from './dialogs.js';

export function selectedCollection() {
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

export function selectView(view) {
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
export function navigateView(view) {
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

export function positionNavIndicator() {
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

export function renderItems() {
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

export async function refreshItems({ background = false } = {}) {
  clearTimeout(ui.indexTimer);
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
      ui.indexTimer = setTimeout(() => refreshItems({ background: true }), 2000);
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

export async function refreshCollections({ quiet = false } = {}) {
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

export async function selectCollection(id, { clearSearch = false } = {}) {
  state.collectionId = id;
  if (clearSearch) searchInput.value = '';
  clearTimeout(ui.searchTimer);
  state.items = [];
  state.indexing = false;
  selectView('library');
  renderItems();
  $('#items').innerHTML = '<div class="empty">Loading saved items…</div>';
  await refreshItems();
}
export function setFilter(kind) {
  state.kind = kind;
  for (const button of document.querySelectorAll('[data-filter]')) {
    const active = button.dataset.filter === kind;
    button.classList.toggle('active', active);
    button.setAttribute('aria-pressed', String(active));
  }
}
export const libraryFilters = $('#library-filters');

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
