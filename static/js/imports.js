import { api } from './api.js';
import { openDialog, submitForm } from './dialogs.js';
import { libraryFilters, refreshCollections, refreshItems, selectCollection, setFilter } from './render.js';
import { refreshSuggestions } from './reminders.js';
import { $, content, dialog } from './state.js';
import { escapeHtml, notify } from './ui.js';

const formats = { bookmarks: 'Browser bookmarks HTML', pocket: 'Pocket CSV', raindrop: 'Raindrop CSV' };
const labels = { new: 'New', duplicate: 'Duplicate', invalid: 'Invalid' };

export function showImport() {
  openDialog('LIBRARY', 'Import links', `
    <form id="import-form">
      <p class="dialog-copy">Preview your export before saving. Existing links stay unchanged.</p>
      <label class="form-field">Export format
        <select name="format" data-initial>
          ${Object.entries(formats).map(([key, name]) => `<option value="${key}">${name}</option>`).join('')}
        </select>
      </label>
      <label class="form-field">Export file
        <input type="file" name="export" accept=".html,.htm,.csv" required>
      </label>
      <p class="dialog-copy">UTF-8 · Up to 4 MiB and 10,000 links. Unzip CSV files first. SaveSense reads the file locally without visiting the links.</p>
      <p class="form-error" role="alert"></p>
      <div class="dialog-actions">
        <button type="button" class="button secondary" data-close>Cancel</button>
        <button type="submit" class="button primary">Preview import</button>
      </div>
    </form>`);
  const form = $('#import-form');
  submitForm(form, async fields => {
    const file = fields.get('export');
    if (!file.size || file.size > 4 * 1024 * 1024) throw new Error('Choose a nonempty file up to 4 MiB.');
    let text;
    try {
      text = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
    } catch {
      throw new Error('Could not read this file. Choose a UTF-8 HTML or CSV export.');
    }
    const payload = { format: fields.get('format'), text };
    const result = await api('import/preview', 'POST', payload);
    if (dialog.open && form.isConnected) preview(payload, result);
  });
}

function preview(payload, { counts, entries, preview }) {
  openDialog(formats[payload.format], 'Review import', `
    <form id="import-review">
      <p class="dialog-copy">Nothing saved yet. Only new links will be added. Matching folder names share a collection.</p>
      <div class="import-counts">
        ${Object.entries(labels).map(([key, label]) => `
          <button type="button" data-status="${key}" aria-pressed="false" ${counts[key] ? '' : 'disabled'}>
            <strong>${counts[key]}</strong>${label}
          </button>`).join('')}
      </div>
      <div class="import-results" tabindex="0" aria-label="Export rows"></div>
      <div class="import-paging">
        <button type="button" class="text-button" id="previous-rows">Previous</button>
        <span role="status"></span>
        <button type="button" class="text-button" id="next-rows">Next</button>
      </div>
      <p class="form-error" role="alert"></p>
      <div class="dialog-actions">
        <button type="button" class="button secondary" id="change-export">Choose another file</button>
        <button type="submit" class="button primary" ${counts.new ? '' : 'disabled'}>
          ${counts.new ? 'Import ' + counts.new + (counts.new === 1 ? ' link' : ' links') : 'Nothing to import'}
        </button>
      </div>
    </form>`);
  const form = $('#import-review');
  const list = $('.import-results', form);
  let filter = '';
  let offset = 0;
  const size = 25;
  function render() {
    const rows = filter ? entries.filter(row => row.status === filter) : entries;
    const end = Math.min(rows.length, offset + size);
    list.innerHTML = rows.slice(offset, end).map(row => {
      const meta = [row.folder, ...(row.tags || [])].filter(Boolean).join(' · ');
      return `<article data-status="${row.status}">
        <small>${row.number} · ${labels[row.status]}</small>
        <strong>${escapeHtml(row.title || 'Untitled row')}</strong>
        ${row.url ? '<p>' + escapeHtml(row.url) + '</p>' : ''}
        ${meta ? '<p>' + escapeHtml(meta) + '</p>' : ''}
        ${row.note ? '<details><summary>Note</summary>' + escapeHtml(row.note) + '</details>' : ''}
        ${row.reason ? '<p>' + escapeHtml(row.reason) + '</p>' : ''}
      </article>`;
    }).join('');
    list.scrollTop = 0;
    $('.import-paging span', form).textContent = (offset + 1) + '–' + end + ' of ' + rows.length;
    $('#previous-rows').disabled = !offset;
    $('#next-rows').disabled = end === rows.length;
    for (const button of form.querySelectorAll('button[data-status]')) {
      button.setAttribute('aria-pressed', String(filter === button.dataset.status));
    }
  }
  for (const button of form.querySelectorAll('button[data-status]')) {
    button.addEventListener('click', () => {
      filter = filter === button.dataset.status ? '' : button.dataset.status;
      offset = 0;
      render();
    });
  }
  $('#previous-rows').onclick = () => { offset -= size; render(); };
  $('#next-rows').onclick = () => { offset += size; render(); };
  $('#change-export').onclick = showImport;
  render();
  submitForm(form, async () => {
    const result = await api('import/confirm', 'POST', { ...payload, preview, confirm: true });
    const count = (n, noun) => n + ' ' + noun + (n === 1 ? '' : 's');
    const summary = `Added ${count(result.imported, 'link')} and created ${count(result.collections_created, 'collection')}. Skipped ${count(counts.duplicate, 'duplicate')} and ${count(counts.invalid, 'invalid row')}.`;
    if (dialog.open && form.isConnected) {
      openDialog('LIBRARY', 'Import complete', `<p class="dialog-copy" role="status">${escapeHtml(summary)}</p>
        <div class="dialog-actions"><button type="button" class="button secondary" data-close>Done</button>
        <button type="button" class="button primary" id="view-imports">View imported links</button></div>`);
      $('#view-imports').onclick = () => {
        dialog.close();
        libraryFilters.reset();
        libraryFilters.elements.source.value = 'import';
        setFilter('all');
        selectCollection('', { clearSearch: true });
      };
    } else notify(summary);
    await Promise.all([refreshCollections(), refreshItems({ background: true }), refreshSuggestions()]);
  });
}
