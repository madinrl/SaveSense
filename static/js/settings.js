import { $, content } from './state.js';
import { api } from './api.js';
import { notify } from './ui.js';
import { openDialog, submitForm } from './dialogs.js';

export function rememberPreference(key, value) {
  try {
    if (value !== undefined) localStorage.setItem(key, value);
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function setLayout(layout) {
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
