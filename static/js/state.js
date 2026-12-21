export const launchParams = new URLSearchParams(location.search);
export const types = {
  link: { label: 'Link', icon: 'link' },
  note: { label: 'Note', icon: 'note' },
  screenshot: { label: 'Screenshot', icon: 'image' },
  pdf: { label: 'PDF', icon: 'file' },
};
export const $ = (selector, root = document) => root.querySelector(selector);
export const dialog = $('#dialog');
export const content = $('#dialog-content');
export const searchInput = $('#search-input');
export const collectionScope = $('#collection-scope');
export const chatCollection = $('#chat-collection');
export const compareSelectors = { left: $('#compare-left'), right: $('#compare-right') };
export const state = {
  view: 'library', kind: 'all', items: [], reminders: [], searchId: 0, indexing: false,
  detail: null, chatScope: null, chatCollectionId: '', chatThreads: new Map(),
  chatMode: 'single', compare: { left: '', right: '' },
  suggestions: [], suggestionRequest: 0, ocrIndexing: false,
  reminderRequest: 0, dueKey: '', shownDue: new Set(),
  collections: [], collectionId: '', collectionsRequest: 0,
};
export const dateLabel = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' });
export const timeLabel = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });
export const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
export const ui = { searchTimer: null, indexTimer: null, dialogTrigger: null, restoreInProgress: false };
