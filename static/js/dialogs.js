import { launchParams, types, $, dialog, content, searchInput, state, reducedMotion, ui } from './state.js';
import { api } from './api.js';
import { icon, escapeHtml, notify, statusPill } from './ui.js';
import { selectedCollection, selectView, refreshItems, refreshCollections, selectCollection, setFilter } from './render.js';
import { setChatScope } from './chat.js';
import { refreshReminders, renderItemSuggestions, refreshSuggestions, showApproval } from './reminders.js';
import { discardRestorePreview } from './backup.js';
import { showTags, showTask } from './tasks.js';

export function openDialog(label, title, body) {
  delete dialog.dataset.kind;
  state.detail = null;
  const alreadyOpen = dialog.open;
  if (!alreadyOpen) ui.dialogTrigger = document.activeElement;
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

export function showSave(shared = null) {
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

export function submitForm(form, action) {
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

export function showItem(item, citedPage, citedWebText = false) {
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
    ui.dialogTrigger = null;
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

export async function loadRecognizedText(detail) {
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
export function showCollectionForm({ collection = null, item = null } = {}) {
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
export function showChromeSetup() {
  openDialog('CHROME', 'Save from Chrome',
    '<p class="dialog-copy">Click the Save to SaveSense extension on a web page to save it immediately.</p>' +
    '<p class="dialog-copy">Use Alt + Shift + S on Windows or Option + Shift + S on Mac. You can change the shortcut in Chrome’s extension settings.</p>' +
    '<p class="dialog-copy">Keep SaveSense running on this PC. Open any saved page in your library to add a note or move it to a collection.</p>');
}
dialog.addEventListener('close', () => {
  state.detail = null;
  discardRestorePreview();
  if (ui.dialogTrigger?.isConnected) ui.dialogTrigger.focus();
});
dialog.addEventListener('cancel', event => {
  if (ui.restoreInProgress) event.preventDefault();
});
export async function openSharedDraft() {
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
