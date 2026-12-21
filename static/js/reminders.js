import { $, dialog, content, state, timeLabel } from './state.js';
import { api } from './api.js';
import { icon, escapeHtml, notify, empty } from './ui.js';
import { refreshItems } from './render.js';
import { openDialog, submitForm, showItem } from './dialogs.js';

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

export async function refreshReminders({ background = false } = {}) {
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

export function renderItemSuggestions() {
  const region = $('#item-suggestions');
  if (!region) return;
  const matches = state.suggestions.filter(suggestion => suggestion.item_id === region.dataset.sourceItem);
  region.hidden = !matches.length;
  region.innerHTML = matches.map(suggestion => suggestionCard(suggestion)).join('');
}

export async function refreshSuggestions() {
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
export function localDateTime(date) {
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

export function showApproval(item, suggestion = null, backToItem = true) {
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
