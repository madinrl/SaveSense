import { $, dialog, state, timeLabel, ui } from './state.js';
import { api } from './api.js';
import { icon, escapeHtml } from './ui.js';
import { refreshCollections, selectCollection, setFilter } from './render.js';
import { setChatScope } from './chat.js';
import { refreshReminders, refreshSuggestions } from './reminders.js';
import { openDialog, submitForm } from './dialogs.js';

let restoreTicket = '';
export function discardRestorePreview(ticket = restoreTicket) {
  if (!ticket) return;
  if (restoreTicket === ticket) restoreTicket = '';
  api('backup/discard', 'POST', { ticket }).catch(() => {});
}

function backupCount(count, label) {
  return count + ' ' + label + (count === 1 ? '' : 's');
}

export function showBackupManager() {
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
    ui.restoreInProgress = true;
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
      ui.restoreInProgress = false;
      button.textContent = 'Restore library';
    }
  });
}
