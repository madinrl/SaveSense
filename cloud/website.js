import { config } from './config.js';
import { SaveSenseCloud, CloudError } from './supabase-client.js';
import { icon } from './icons.js';
import { createWorkspace } from './workspace.js';

const $ = selector => document.querySelector(selector);
const isHome = new URLSearchParams(location.search).get('view') !== 'library';
$('#public-landing').hidden = !isHome;
if (isHome) {
  document.title = 'SaveSense — Your personal library';
  for (const card of document.querySelectorAll('.save-stream .scrap')) {
    const flight = card.cloneNode(true);
    flight.classList.add('flight');
    card.before(flight);
  }
}
const storageKey = 'savesense-account:' + config.supabaseUrl;
const cloud = new SaveSenseCloud(config, {
  read: () => JSON.parse(localStorage.getItem(storageKey) || 'null'),
  write: session => session ? localStorage.setItem(storageKey, JSON.stringify(session)) : localStorage.removeItem(storageKey),
}, () => session?.user.id);
const credentials = $('#credentials');
const form = $('#item-form');
const dialog = $('#editor');
const search = $('#search');
const labels = { link: 'Link', note: 'Note', screenshot: 'Screenshot', pdf: 'PDF' };
const itemIcons = { link: 'link', note: 'note', screenshot: 'image', pdf: 'file' };
const dateLabel = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' });
const allowedImages = ['image/png', 'image/jpeg', 'image/webp'];
const pageSize = 48;
let session;
let editing;
let registering = false;
let offset = 0;
let query = '';
let kindFilter = '';
let listing = 0;
let statusTimer;
const workspace = createWorkspace({ cloud, account: () => session, refresh, openItem, message, handle });

function message(text) {
  clearTimeout(statusTimer);
  const status = $('#status');
  status.textContent = text;
  status.hidden = !text;
  if (text) statusTimer = setTimeout(() => { status.hidden = true; }, 9500);
}

function renderAccount(account) {
  session = account;
  listing++;
  if (dialog.open) dialog.close();
  workspace.reset();
  form.reset();
  search.reset();
  editing = null;
  $('#snapshot p').textContent = '';
  $('#source').removeAttribute('href');
  $('#action-feedback').textContent = '';
  message('');
  $('#auth').hidden = Boolean(session);
  $('#library').hidden = !session;
  document.body.classList.toggle('sign-in-page', !session);
  $('#saves').replaceChildren();
  $('#identity').textContent = session?.user.email || '';
  if (session) {
    query = '';
    setFilter('');
    refresh();
  }
}

function linkDomain(item) {
  if (item.kind !== 'link' || !item.url) return '';
  try {
    return new URL(item.url).hostname.replace(/^www\./i, '');
  } catch {
    return '';
  }
}

function card(item, index) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'item-card card-enter';
  button.style.setProperty('--i', Math.min(index, 10));
  const top = document.createElement('span');
  top.className = 'card-top';
  const tile = document.createElement('span');
  tile.className = 'item-icon ' + item.kind;
  const domain = linkDomain(item);
  tile.setAttribute('aria-hidden', 'true');
  if (domain) tile.textContent = domain[0].toUpperCase();
  else tile.innerHTML = icon(itemIcons[item.kind]);
  const source = document.createElement('span');
  source.className = 'card-source';
  source.textContent = domain || labels[item.kind];
  top.append(tile, source);
  if (item.favorite) {
    const star = document.createElement('span');
    star.className = 'favorite-star';
    star.innerHTML = icon('star') + '<span class="sr-only">Favorite</span>';
    top.append(star);
  }
  const title = document.createElement('strong');
  title.textContent = item.title;
  const description = document.createElement('span');
  description.className = 'item-desc';
  description.textContent = item.note || item.attachment_name || (!domain ? item.url : '');
  const meta = document.createElement('span');
  meta.className = 'item-meta';
  if (domain) meta.innerHTML = icon('link') + '<span class="sr-only">Link</span>';
  const date = document.createElement('time');
  date.dateTime = item.created_at;
  date.textContent = dateLabel.format(new Date(item.created_at));
  meta.append(date);
  meta.insertAdjacentHTML('beforeend', icon('diagonal'));
  button.append(top, title);
  if (!description.textContent && domain) {
    description.className = 'list-domain';
    description.setAttribute('aria-hidden', 'true');
    description.textContent = domain;
  }
  if (description.textContent) button.append(description);
  if (item.tags?.length) {
    const tags = document.createElement('span');
    tags.className = 'item-tags';
    for (const tag of item.tags.slice(0, 4)) {
      const chip = document.createElement('span');
      chip.textContent = tag;
      tags.append(chip);
    }
    button.append(tags);
  }
  button.append(meta);
  button.addEventListener('click', () => openItem(item.id));
  return button;
}

async function openItem(id) {
  const owner = session;
  try {
    const key = new URLSearchParams({ id: 'eq.' + id, select: '*,save_collections(collection_id),tasks(*)' });
    const response = await cloud.authenticated('/rest/v1/saves?' + key, {});
    const [record] = await response.json();
    if (owner !== session || dialog.open) return;
    if (!record || session?.user.id !== record.owner_id) throw new Error('This item is no longer available.');
    if (!Array.isArray(record.tasks)) record.tasks = record.tasks ? [record.tasks] : [];
    edit(record);
  } catch (error) {
    if (owner === session) handle(error);
  }
}

async function refresh(append = false) {
  const request = ++listing;
  if (!session) return;
  if (workspace.isAction()) return workspace.listActions(append);
  if (!append) offset = 0;
  const params = new URLSearchParams({
    select: 'id,kind,title,note,url,attachment_name,created_at,tags,favorite', order: 'created_at.desc,id.desc',
    limit: String(pageSize), offset: String(offset),
  });
  // Only interpolate words into PostgREST's logic syntax. Phrases, exclusions
  // and punctuation retain the existing plain websearch filter.
  if (/^[a-zA-Z0-9 ]+$/.test(query)) {
    params.set('or', '(search_document.wfts(simple).' + query + ',search_english.wfts(english).' + query + ')');
  } else if (query) {
    params.set('search_document', 'wfts(simple).' + query);
  }
  if (kindFilter) params.set('kind', 'eq.' + kindFilter);
  workspace.filter(params);
  $('.library-sky').classList.toggle('is-searching', Boolean(query));
  $('#library-heading').textContent = query ? 'Search results' : workspace.heading();
  $('#more').hidden = true;
  try {
    const response = await cloud.authenticated('/rest/v1/saves?' + params, {});
    const rows = await response.json();
    if (request !== listing || !session) return;
    const grid = $('#saves');
    if (!append) grid.replaceChildren();
    if (!rows.length && !append) {
      const empty = document.createElement('p');
      empty.className = 'empty';
      empty.textContent = query || kindFilter || $('#collection').value || $('#tag').value ? 'No matching saves.' :
        workspace.heading() === 'Favorites' ? 'Select Favorite on a saved item to see it here.' :
        'Save a page with Chrome or add your first item here.';
      grid.append(empty);
    }
    grid.append(...rows.map(card));
    offset += rows.length;
    $('#item-count').textContent = offset + (offset === 1 ? ' item' : ' items') +
      (rows.length === pageSize ? ' shown' : '');
    $('#more').hidden = rows.length < pageSize;
  } catch (error) {
    if (request === listing) handle(error);
  }
}

function handle(error) {
  if (error.status === 401) renderAccount(null);
  message(error.message);
}

function setKind() {
  const kind = editing?.kind || form.elements.kind.value;
  const attachment = kind === 'pdf' || kind === 'screenshot';
  $('#type-field').hidden = Boolean(editing);
  $('#url-field').hidden = kind !== 'link' || Boolean(editing);
  form.elements.url.required = kind === 'link' && !editing;
  $('#file-field').hidden = !attachment || Boolean(editing);
  form.elements.file.required = attachment && !editing;
  form.elements.file.accept = kind === 'pdf' ? 'application/pdf,.pdf' : allowedImages.join(',');
  form.elements.note.required = kind === 'note';
}

function edit(item = null) {
  editing = item;
  form.reset();
  workspace.prepare(item);
  $('#action-feedback').textContent = '';
  $('#editor-error').textContent = '';
  $('#editor-title').textContent = item ? 'Saved item' : 'Save item';
  $('#item-submit').textContent = item ? 'Save changes' : 'Save item';
  $('#saved-content').hidden = !item;
  const source = $('#source');
  const showSource = /^https?:\/\//i.test(item?.url || '');
  source.hidden = !showSource;
  if (showSource) source.href = item.url;
  else source.removeAttribute('href');
  $('#download').hidden = !item?.attachment_path;
  const snapshot = $('#snapshot');
  snapshot.hidden = !item?.page_text;
  snapshot.open = false;
  snapshot.querySelector('p').textContent = item?.page_text || '';
  form.elements.title.value = item?.title || '';
  form.elements.note.value = item?.note || '';
  setKind();
  dialog.showModal();
}

async function saveItem() {
  const title = form.elements.title.value.trim();
  const note = form.elements.note.value.trim();
  const favorite = form.elements.favorite.checked;
  const organization = workspace.organization();
  if (!title) throw new Error('Enter a title.');
  if (editing) {
    return workspace.save({ id: editing.id, title, note, favorite }, false, organization);
  }
  const kind = form.elements.kind.value;
  const id = crypto.randomUUID();
  const item = { id, kind, title, note, favorite, owner_id: session.user.id };
  if (kind === 'link') {
    const url = new URL(form.elements.url.value);
    if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password) throw new Error('Enter a web URL.');
    item.url = url.href;
  }
  if (kind === 'pdf' || kind === 'screenshot') {
    const file = form.elements.file.files[0];
    const accepted = kind === 'pdf' ? ['application/pdf'] : allowedImages;
    if (!file?.size || file.size > 8388608 || !accepted.includes(file.type)) {
      throw new Error('Choose a supported file up to 8 MB.');
    }
    item.attachment_path = item.owner_id + '/' + id;
    item.attachment_name = file.name.slice(0, 255);
    await cloud.upload(item.attachment_path, file);
    if (session?.user.id !== item.owner_id) throw new Error('Your account changed. Refresh and try again.');
  }
  try {
    await workspace.save(item, true, organization);
  } catch (error) {
    if (item.attachment_path && error instanceof CloudError && error.status >= 400 && error.status < 500) {
      await cloud.removeFile(item.attachment_path).catch(() => {});
    }
    throw error;
  }
}

credentials.addEventListener('submit', async event => {
  event.preventDefault();
  const { email, password } = Object.fromEntries(new FormData(credentials));
  $('#auth-submit').disabled = $('#auth-switch').disabled = true;
  $('#auth-message').textContent = '';
  try {
    const account = registering ? await cloud.signUp(email, password) : await cloud.signIn(email, password);
    credentials.reset();
    if (account) renderAccount(account);
    else $('#auth-message').textContent = 'Check your email to confirm your account, then sign in.';
  } catch (error) {
    $('#auth-message').textContent = error.message;
  } finally {
    $('#auth-submit').disabled = $('#auth-switch').disabled = false;
  }
});

$('#auth-switch').addEventListener('click', () => {
  registering = !registering;
  $('#auth-message').textContent = '';
  $('#auth-title').textContent = $('#auth-submit').textContent = registering ? 'Create an account' : 'Sign in';
  $('#auth-switch').textContent = registering ? 'Back to sign in' : 'Create an account';
  credentials.elements.password.autocomplete = registering ? 'new-password' : 'current-password';
});

$('#sign-out').addEventListener('click', async () => {
  renderAccount(null);
  try {
    await cloud.signOut();
  } catch (error) {
    message(error.message);
  }
});

document.querySelectorAll('[data-save]').forEach(button => button.addEventListener('click', () => {
  try { edit(); } catch (error) { handle(error); }
}));
$('#task-open').onclick = () => workspace.start('tasks', editing.tasks[0], editing);
$('#reminder-open').onclick = () => workspace.start('reminders', null, editing);
$('#close').addEventListener('click', () => dialog.close());
form.elements.kind.addEventListener('change', setKind);
form.addEventListener('submit', async event => {
  event.preventDefault();
  const owner = session;
  if ($('#item-submit').disabled) return;
  $('#item-submit').disabled = $('#close').disabled = true;
  $('#editor-error').textContent = '';
  try {
    await saveItem();
    if (session !== owner) return;
    dialog.close();
    await workspace.loadFilters();
    if (session !== owner) return;
    refresh();
    message('Saved.');
  } catch (error) {
    if (session !== owner) return;
    if (error.status === 401) handle(error);
    else $('#editor-error').textContent = error.message;
  } finally {
    $('#item-submit').disabled = $('#close').disabled = false;
  }
});
dialog.addEventListener('cancel', event => {
  if ($('#item-submit').disabled) event.preventDefault();
});

$('#download').addEventListener('click', async () => {
  const item = editing;
  try {
    const blob = await cloud.download(item.attachment_path);
    if (session?.user.id !== item.owner_id || editing !== item || !dialog.open) return;
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = item.attachment_name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  } catch (error) {
    handle(error);
  }
});

search.addEventListener('submit', event => {
  event.preventDefault();
  query = search.elements.query.value.trim();
  refresh();
});
search.elements.query.addEventListener('search', () => {
  if (!search.elements.query.value && query) search.requestSubmit();
});
document.addEventListener('keydown', event => {
  if (!session || document.querySelector('dialog[open]') || event.key !== '/' || event.ctrlKey || event.metaKey ||
      event.target.closest('input, textarea, select, [contenteditable]')) return;
  event.preventDefault();
  if (workspace.isAction()) {
    workspace.browse();
    refresh();
  }
  search.elements.query.focus();
});
const filterButtons = document.querySelectorAll('button[data-kind]');
function setFilter(kind) {
  kindFilter = kind;
  for (const button of filterButtons) {
    const active = button.dataset.kind === kind;
    button.classList.toggle('active', active);
    button.setAttribute('aria-pressed', String(active));
  }
}
for (const button of filterButtons) button.addEventListener('click', () => {
  setFilter(button.dataset.kind);
  refresh();
});
const layoutButtons = document.querySelectorAll('[data-layout]');
function setLayout(layout) {
  $('#saves').classList.toggle('list-view', layout === 'list');
  for (const button of layoutButtons) button.setAttribute('aria-pressed', String(button.dataset.layout === layout));
}
for (const button of layoutButtons) button.addEventListener('click', () => {
  setLayout(button.dataset.layout);
  localStorage.setItem('savesense-cloud-layout', button.dataset.layout);
});
setLayout(localStorage.getItem('savesense-cloud-layout') === 'list' ? 'list' : 'grid');
for (const element of document.querySelectorAll('[data-icon]')) element.innerHTML = icon(element.dataset.icon);
$('#more').addEventListener('click', () => refresh(true));
window.addEventListener('focus', async () => {
  if (!session || document.querySelector('dialog[open]')) return;
  await workspace.loadFilters();
  if (session && !document.querySelector('dialog[open]')) refresh();
});
window.addEventListener('storage', event => {
  if (!isHome && event.key === storageKey) {
    cloud.session().then(account => {
      if (account?.user.id !== session?.user.id) renderAccount(account);
    }).catch(handle);
  }
});

if (!isHome) {
  if (location.hash) history.replaceState(null, '', location.pathname + location.search);
  renderAccount(null);
  cloud.session().then(renderAccount).catch(handle);
}
