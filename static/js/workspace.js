import { launchParams, $, dialog, searchInput, collectionScope, state, ui } from './state.js';
import { api } from './api.js';
import { icon, notify, playExit, revealItems } from './ui.js';
import { selectedCollection, selectView, navigateView, positionNavIndicator, renderItems, refreshItems, refreshCollections, selectCollection, setFilter, libraryFilters } from './render.js';
import { setChatCollection } from './chat.js';
import { refreshReminders, refreshSuggestions, showApproval } from './reminders.js';
import { showSave, showItem, showCollectionForm, showChromeSetup, openSharedDraft } from './dialogs.js';
import { rememberPreference, setLayout } from './settings.js';
import { showBackupManager } from './backup.js';
import { showImport } from './imports.js';

if ('ResizeObserver' in window) new ResizeObserver(positionNavIndicator).observe($('.sidebar nav'));
else window.addEventListener('resize', positionNavIndicator);
positionNavIndicator();
document.querySelectorAll('[data-icon]').forEach(element => { element.innerHTML = icon(element.dataset.icon); });
document.addEventListener('click', async event => {
  const button = event.target.closest('button');
  if (!button) return;
  if (button.hasAttribute('data-close') && !ui.restoreInProgress) dialog.close();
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
searchInput.addEventListener('input', () => {
  selectView('library');
  clearTimeout(ui.searchTimer);
  clearTimeout(ui.indexTimer);
  state.searchId++;
  $('#items').setAttribute('aria-busy', 'true');
  ui.searchTimer = setTimeout(refreshItems, 250);
});
$('#search-form').addEventListener('submit', event => {
  event.preventDefault();
  selectView('library');
  clearTimeout(ui.searchTimer);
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
$('#import-links').addEventListener('click', showImport);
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
const initialView = launchParams.get('view');
selectView(initialView === 'reminders' ? 'reminders' : 'library');
if (initialView === 'chrome') showChromeSetup();
openSharedDraft();
refreshItems();
refreshCollections({ quiet: true });
refreshReminders();
refreshSuggestions();
setInterval(() => refreshReminders({ background: true }), 10000);
