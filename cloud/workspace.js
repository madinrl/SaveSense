const $ = selector => document.querySelector(selector);
const collection = $('#collection');
const tag = $('#tag');
const panel = $('#organizer');
const form = $('#organizer-form');
const fields = form.elements;
const taskList = $('#checklist');
const modes = { library: 'My library', favorites: 'Favorites', tasks: 'Tasks', reminders: 'Reminders' };
const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });
const pageSize = 48;

function node(name, text, className) {
  const el = document.createElement(name);
  if (text != null) el.textContent = text;
  if (className) el.className = className;
  return el;
}

function button(text, action, style = 'button secondary') {
  const el = node('button', text, style);
  el.type = 'button';
  el.addEventListener('click', action);
  return el;
}

function localMinute(date) {
  return new Date(+date - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function exportEvent(row) {
  const stamp = d => d.toISOString().replace(/[-:]/g, '').replace(/\.\d+/, '');
  const title = row.title.replace(/[\\,;]/g, '\\$&').replace(/[\r\n]+/g, '\\n');
  const lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//SaveSense//Cloud//EN', 'BEGIN:VEVENT',
    'UID:' + row.id + '@savesense', 'DTSTAMP:' + stamp(new Date()), 'DTSTART:' + stamp(new Date(row.due_at)),
    'SUMMARY:' + title, 'END:VEVENT', 'END:VCALENDAR', ''];
  const link = node('a');
  link.href = URL.createObjectURL(new Blob([lines.join('\r\n')], { type: 'text/calendar' }));
  link.download = 'savesense.ics';
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}

function addStep(text = '', checked = false) {
  if (taskList.children.length >= 30) return;
  const row = node('div', null, 'step-row');
  const box = node('input');
  box.type = 'checkbox';
  box.checked = checked;
  box.setAttribute('aria-label', 'Step completed');
  const input = node('input');
  input.type = 'text';
  input.required = true;
  input.maxLength = 240;
  input.placeholder = 'Checklist step';
  input.setAttribute('aria-label', 'Checklist step');
  input.value = text;
  const remove = button('×', () => {
    row.remove();
    $('#add-step').disabled = false;
  });
  remove.setAttribute('aria-label', 'Remove step');
  row.append(box, input, remove);
  taskList.append(row);
  $('#add-step').disabled = taskList.children.length >= 30;
  if (panel.open) input.focus();
}

function selectedOptions(select, rows, key, label, preferred = select.value) {
  select.replaceChildren(select.options[0], ...rows.map(row => new Option(row[label], row[key])));
  select.value = preferred;
  if (select.selectedIndex < 0) select.selectedIndex = 0;
}

export function createWorkspace({ cloud, account, refresh, openItem, message, handle }) {
  let mode = 'library';
  let done = false;
  let generation = 0;
  let metadata = 0;
  let listing = 0;
  let draft;
  let dueTimer;
  let loaded = false;
  const isAction = () => mode === 'tasks' || mode === 'reminders';

  async function request(path, params = {}, method = 'GET', json) {
    const response = await cloud.authenticated('/rest/v1/' + path + '?' + new URLSearchParams(params), {
      method, json, headers: method === 'GET' ? {} : { Prefer: 'return=representation' },
    });
    const rows = await response.json();
    if (method !== 'GET' && Array.isArray(rows) && !rows.length) throw new Error('This record is no longer available.');
    return rows;
  }

  async function all(path, params) {
    const result = [];
    const owner = generation;
    for (;;) {
      const rows = await request(path, { ...params, limit: 250, offset: result.length });
      if (owner !== generation) return [];
      result.push(...rows);
      if (rows.length < 250) return result;
    }
  }

  async function loadFilters(preferred) {
    const token = ++metadata;
    try {
      const [collections, tags] = await Promise.all([
        all('collections', { select: 'id,name', order: 'name,id' }),
        all('rpc/library_tags', { order: 'label' }),
      ]);
      if (token !== metadata) return;
      selectedOptions(collection, collections, 'id', 'name', preferred);
      selectedOptions(tag, tags.filter(t => t.label), 'label', 'label');
      $('#manage-collection').hidden = !collection.value;
      loaded = true;
    } catch (error) {
      if (token !== metadata) return;
      loaded = false;
      handle(error);
    }
  }

  function prepare(item) {
    const choices = $('#choices');
    const selected = item ? item.save_collections.map(row => row.collection_id) : [collection.value];
    const names = new Map([...collection.options].slice(1).map(option => [option.value, option.text]));
    if (!loaded || selected.some(id => id && !names.has(id))) {
      loadFilters();
      throw new Error('Refreshing collections. Please open the item again in a moment.');
    }
    choices.replaceChildren();
    for (const [id, name] of names) {
      const label = node('label', null, 'cloud-check');
      const box = node('input');
      box.type = 'checkbox';
      box.name = 'membership';
      box.value = id;
      box.checked = selected.includes(id);
      label.append(box, document.createTextNode(name));
      choices.append(label);
    }
    if (!names.size) choices.textContent = 'Use New collection in your library to create a group.';
    const editor = $('#item-form').elements;
    editor.tags.value = item?.tags.join(', ') || '';
    editor.favorite.checked = Boolean(item?.favorite);
    $('#task-open span:last-child').textContent = item?.tasks.length ? 'Edit task' : 'Create task';
  }

  function organization() {
    const seen = new Map();
    for (const part of $('#item-form').elements.tags.value.split(',')) {
      const label = part.trim();
      if (label) seen.set(label.toLowerCase(), label);
    }
    const labels = [...seen.values()];
    if (labels.length > 20 || labels.some(label => label.length > 40)) {
      throw new Error('Use up to 20 tags of 40 characters each.');
    }
    return { labels, groups: [...$('#choices').querySelectorAll(':checked')].map(el => el.value) };
  }

  function start(table, row = null, source = null) {
    const task = table === 'tasks';
    const reminder = table === 'reminders';
    const group = table === 'collections';
    draft = { table, row, source };
    form.reset();
    $('#organizer-error').textContent = '';
    $('#organizer-heading').textContent = group ? (row ? 'Manage collection' : 'New collection') :
      task ? (row ? 'Edit task' : 'Create task') : (row ? 'Edit reminder' : 'Review reminder');
    $('#name-label').textContent = group ? 'Collection name' : 'Title';
    fields.label.maxLength = group ? 80 : 150;
    fields.label.value = row?.name ?? row?.title ?? source?.title.slice(0, 150) ?? '';
    $('#action-source').hidden = group;
    $('#action-source').textContent = source ? [source.title, source.note || source.page_text || source.url ||
      source.attachment_name].filter(Boolean).join(' — ').slice(0, 450) : '';
    $('#task-fields').hidden = !task;
    taskList.replaceChildren();
    $('#add-step').disabled = false;
    if (task) {
      fields.completed.checked = Boolean(row?.done);
      for (const step of row?.steps || []) addStep(step?.text || '', !!step?.done);
    }
    fields.due.required = reminder;
    $('#due-field').hidden = !reminder;
    if (reminder) {
      fields.due.value = localMinute(new Date(row?.due_at || Date.now() + 3600000));
      $('#zone').textContent = Intl.DateTimeFormat().resolvedOptions().timeZone +
        (row?.done ? ' · Approving changes reopens this reminder.' : ' · Alerts appear while your library is open.');
    }
    $('#remove-action').hidden = !row;
    $('#remove-action').textContent = 'Delete';
    $('#confirm-action').textContent = reminder ? (row ? 'Approve changes' : 'Approve reminder') :
      row ? 'Save changes' : group ? 'Create collection' : 'Save task';
    panel.showModal();
    fields.label.focus();
  }

  async function persist({ table, row, source }, remove) {
    const title = fields.label.value.trim();
    if (!remove && !title) throw new Error('Enter a name or title.');
    const body = table === 'collections' ? { name: title } : { title };
    if (!remove && table === 'tasks') {
      body.done = fields.completed.checked;
      body.steps = [...taskList.children].map(step => ({
        done: step.children[0].checked, text: step.children[1].value.trim(),
      }));
      if (body.steps.some(step => !step.text)) throw new Error('Fill out or remove the empty step.');
    }
    if (!remove && table === 'reminders') {
      const date = new Date(fields.due.value);
      if (!(date > new Date()) || localMinute(date) !== fields.due.value) throw new Error('Choose a valid future time.');
      body.due_at = date.toISOString();
      if (row) body.done = false;
    }
    if (!row && source) body.save_id = source.id;
    const [record] = await request(table, row ? { id: 'eq.' + row.id } : {},
      remove ? 'DELETE' : row ? 'PATCH' : 'POST', remove ? undefined : body);
    return record;
  }

  async function submit(remove) {
    const current = draft;
    const { table, row, source } = current;
    const actions = [...form.querySelectorAll('button')];
    const previous = actions.map(btn => btn.disabled);
    actions.forEach(btn => { btn.disabled = true; });
    form.setAttribute('aria-busy', 'true');
    $('#organizer-error').textContent = '';
    try {
      const record = await persist(current, remove);
      if (draft !== current) return;
      panel.close();
      if (table === 'collections') {
        await loadFilters(remove ? '' : record.id);
      } else if (table === 'tasks' && $('#editor').open) {
        source.tasks = remove ? [] : [record];
        $('#task-open span:last-child').textContent = remove ? 'Create task' : 'Edit task';
      }
      if (draft !== current) return;
      if (!$('#editor').open) refresh();
      if (table === 'reminders') checkDue();
      const feedback = remove ? 'Deleted.' : table === 'reminders' ? 'Reminder approved.' :
        table === 'tasks' ? 'Task saved.' : row ? 'Collection renamed.' : 'Collection created.';
      if ($('#editor').open) $('#action-feedback').textContent = feedback;
      else message(feedback);
    } catch (error) {
      if (draft !== current) return;
      if (error.status === 401) handle(error);
      else $('#organizer-error').textContent = error.status === 409 ? 'This record already exists. Refresh and try again.' : error.message;
    } finally {
      actions.forEach((btn, i) => { btn.disabled = previous[i]; });
      form.removeAttribute('aria-busy');
    }
  }

  function actionCard(row, table) {
    const reminder = table === 'reminders';
    const card = node('article', null, 'action-card');
    card.dataset.type = table;
    const content = node('div');
    const steps = row.steps || [];
    const detail = reminder ? dateTime.format(new Date(row.due_at)) :
      steps.length ? steps.filter(step => step?.done).length + ' of ' + steps.length + ' steps' : 'Task';
    const overdue = reminder && !row.done && Date.parse(row.due_at) <= Date.now();
    const badge = node('span', (overdue ? 'Due · ' : '') + detail, 'action-status');
    if (reminder && !row.done) badge.dataset.due = Date.parse(row.due_at);
    content.append(badge, node('h2', row.title), button('From ' + row.saves.title,
      () => openItem(row.save_id), 'text-button action-link'));
    const tools = node('div', null, 'source-actions');
    async function change(patch) {
      const token = generation;
      const buttons = [...tools.querySelectorAll('button')];
      buttons.forEach(btn => { btn.disabled = true; });
      try {
        await request(table, { id: 'eq.' + row.id }, 'PATCH', patch);
        if (token !== generation) return;
        refresh();
        if (reminder) checkDue();
        message(patch.due_at ? 'Snoozed for one hour.' : patch.done ? 'Completed.' : 'Reopened.');
      } catch (error) {
        if (token === generation) handle(error);
      } finally {
        buttons.forEach(btn => { btn.disabled = false; });
      }
    }
    tools.append(button('Edit', () => start(table, row, row.saves)));
    if (reminder) {
      tools.append(button('Calendar', () => exportEvent(row)));
      if (!row.done) tools.append(button('Snooze 1 hour', () =>
        change({ due_at: new Date(Math.max(Date.now(), Date.parse(row.due_at)) + 3600000).toISOString() })));
    }
    tools.append(button(row.done ? 'Reopen' : 'Complete', () => change({ done: !row.done }), 'button primary'));
    card.append(content, tools);
    return card;
  }

  async function listActions(append = false) {
    const token = ++listing;
    const list = $('#actions-list');
    const offset = append ? list.querySelectorAll('article').length : 0;
    $('#actions-more').hidden = true;
    if (!append) list.replaceChildren();
    try {
      const rows = await request(mode, { select: '*,saves!inner(id,title,note)', done: 'eq.' + done,
        order: mode === 'tasks' ? 'created_at.desc,id' : 'due_at.asc,id', offset, limit: pageSize });
      if (token !== listing) return;
      list.append(...rows.map(row => actionCard(row, mode)));
      if (!rows.length && !offset) {
        const empty = node('div', null, 'empty');
        empty.append(node('strong', 'No ' + (done ? 'completed ' : 'open ') + mode),
          node('p', 'Open a saved item to ' + (mode === 'tasks' ? 'create a task.' : 'draft a reminder.')),
          button('Browse library', () => switchMode('library')));
        list.append(empty);
      }
      $('#item-count').textContent = (rows.length + offset) + (done ? ' completed' : ' open');
      $('#actions-more').hidden = rows.length < pageSize;
    } catch (error) {
      if (token === listing) handle(error);
    }
  }

  let alertVersion = 0;
  async function checkDue() {
    if (!account() || document.hidden) return;
    const token = ++alertVersion;
    try {
      const pending = await request('reminders', { select: 'id,title,due_at', done: 'eq.false',
        order: 'due_at,id', limit: 2 });
      if (token !== alertVersion) return;
      const rows = pending.filter(row => Date.parse(row.due_at) <= Date.now());
      const next = pending[rows.length];
      // Poll infrequently for other devices, waking sooner for a known deadline.
      const delay = next ? Math.max(1000, Date.parse(next.due_at) - Date.now()) : Infinity;
      clearTimeout(dueTimer);
      dueTimer = setTimeout(checkDue, Math.min(delay, 300000));
      const alert = $('#due-alert');
      alert.hidden = !rows.length;
      alert.textContent = rows.length > 1 ? 'Multiple reminders are due · Review' :
        rows.length ? 'Due now · ' + rows[0].title : '';
      if (rows.length && mode === 'reminders' && !done && !panel.open && !$('#editor').open) {
        for (const el of document.querySelectorAll('[data-due]')) {
          if (+el.dataset.due <= Date.now() && !el.textContent.startsWith('Due · ')) el.prepend('Due · ');
        }
      }
    } catch (error) {
      if (token !== alertVersion) return;
      if (error.status === 401) handle(error);
      else {
        clearTimeout(dueTimer);
        dueTimer = setTimeout(checkDue, 60000);
      }
    }
  }

  function updateTabs() {
    for (const btn of document.querySelectorAll('[data-done]')) {
      const active = btn.dataset.done === String(done);
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-pressed', active);
    }
  }

  function switchMode(next, render = true) {
    mode = next;
    listing++;
    done = false;
    updateTabs();
    for (const btn of document.querySelectorAll('[data-mode]')) {
      const active = btn.dataset.mode === mode;
      btn.classList.toggle('active', active);
      if (active) btn.setAttribute('aria-current', 'page');
      else btn.removeAttribute('aria-current');
    }
    $('#library-heading').textContent = modes[mode];
    $('#item-count').textContent = '';
    $('#search').hidden = isAction();
    $('.cloud-saves').hidden = isAction();
    $('#actions-view').hidden = !isAction();
    if (render) refresh();
  }

  function reset() {
    clearTimeout(dueTimer);
    generation++;
    metadata++;
    alertVersion++;
    loaded = false;
    draft = null;
    panel.close();
    form.reset();
    taskList.replaceChildren();
    $('#actions-list').replaceChildren();
    $('#action-source').textContent = '';
    $('#choices').replaceChildren();
    $('#due-alert').hidden = true;
    $('#due-alert').textContent = '';
    collection.options.length = tag.options.length = 1;
    $('#manage-collection').hidden = true;
    switchMode('library', false);
    if (account()) {
      loadFilters();
      checkDue();
    }
  }

  $('#due-alert').onclick = () => switchMode('reminders');
  document.addEventListener('visibilitychange', checkDue);
  $('#new-collection').onclick = () => start('collections');
  $('#manage-collection').onclick = () => start('collections',
    { id: collection.value, name: collection.selectedOptions[0].text });
  collection.onchange = () => {
    $('#manage-collection').hidden = !collection.value;
    refresh();
  };
  tag.onchange = () => refresh();
  $('#add-step').onclick = () => addStep();
  $('#dismiss-organizer').onclick = () => panel.close();
  panel.oncancel = event => { if (form.hasAttribute('aria-busy')) event.preventDefault(); };
  form.onsubmit = event => {
    event.preventDefault();
    if (!form.hasAttribute('aria-busy')) submit(false);
  };
  $('#remove-action').onclick = () => {
    const prompt = draft.table === 'collections' ? 'Delete this collection? Its saved items will stay in your library.' :
      'Delete this ' + (draft.table === 'tasks' ? 'task' : 'reminder') + '? The source will stay in your library.';
    if (confirm(prompt)) submit(true);
  };
  $('#actions-more').onclick = () => listActions(true);
  for (const btn of document.querySelectorAll('[data-mode]')) btn.onclick = () => switchMode(btn.dataset.mode);
  for (const btn of document.querySelectorAll('[data-done]')) btn.onclick = () => {
    done = btn.dataset.done === 'true';
    updateTabs();
    listActions();
  };

  return { reset, loadFilters, prepare, organization, start, checkDue, isAction, listActions,
    browse: () => switchMode('library', false),
    heading: () => modes[mode],
    filter(params) {
      if (mode === 'favorites') params.set('favorite', 'eq.true');
      if (tag.value) params.set('tags', 'cs.{' + JSON.stringify(tag.value) + '}');
      if (collection.value) {
        params.set('select', params.get('select') + ',save_collections!inner(collection_id)');
        params.set('save_collections.collection_id', 'eq.' + collection.value);
      }
    },
    async save(entry, creating, organization) {
      const id = await request('rpc/organize_save', {}, 'POST', { entry, creating, ...organization });
      if (id !== entry.id) throw new Error('SaveSense could not confirm this save.');
    },
  };
}
