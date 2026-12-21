import { $, dialog, content } from './state.js';
import { api } from './api.js';
import { escapeHtml, notify, empty } from './ui.js';
import { refreshItems } from './render.js';
import { openDialog, submitForm } from './dialogs.js';

export function showTags(item, back) {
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

export function showTask(item, back) {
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
