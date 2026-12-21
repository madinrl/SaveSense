import { $, chatCollection, compareSelectors, state } from './state.js';
import { api } from './api.js';
import { icon, escapeHtml, emptyArt, empty, setStagger } from './ui.js';

let lastChatMessage;
export function setChatScope(item) {
  state.chatMode = 'single';
  state.chatScope = item;
  state.chatCollectionId = '';
  renderChat();
}
export function setChatCollection(id) {
  state.chatMode = 'single';
  state.chatScope = null;
  state.chatCollectionId = id;
  renderChat();
}

function setChatMode(mode) {
  state.chatMode = mode;
  if (mode === 'compare' && !state.compare.left && !state.compare.right) {
    state.compare.left = state.chatCollectionId || (state.collections.length === 2 ? state.collections[0].id : '');
    if (state.collections.length === 2) {
      state.compare.right = state.collections.find(collection => collection.id !== state.compare.left)?.id || '';
    }
  }
  renderChat();
}

function comparisonReady() {
  const { left, right } = state.compare;
  return Boolean(left && right && left !== right);
}

function renderChatScope() {
  const comparing = state.chatMode === 'compare';
  const item = state.chatScope;
  $('#ask-mode-single').setAttribute('aria-pressed', String(!comparing));
  $('#ask-mode-compare').setAttribute('aria-pressed', String(comparing));
  $('#chat-scope').hidden = comparing || !item;
  $('#chat-scope-title').textContent = item?.title ?? '';
  $('#chat-collection-control').hidden = comparing || Boolean(item);
  chatCollection.value = state.chatCollectionId;
  $('#compare-controls').hidden = !comparing;
  for (const [side, select] of Object.entries(compareSelectors)) {
    const other = state.compare[side === 'left' ? 'right' : 'left'];
    for (const option of select.options) option.disabled = Boolean(option.value && option.value === other);
    select.value = state.compare[side];
  }
  const compareHelp = $('#compare-help');
  compareHelp.hidden = comparisonReady();
  compareHelp.textContent = state.collections.length >= 2 ? 'Choose two different collections.' :
    'Create at least two collections in the library to compare them.';
}

function activeChatThread() {
  const key = state.chatMode === 'compare' ? 'compare:' + state.compare.left + ':' + state.compare.right :
    state.chatScope ? 'item:' + state.chatScope.id :
    state.chatCollectionId ? 'collection:' + state.chatCollectionId : 'library';
  if (!state.chatThreads.has(key)) state.chatThreads.set(key, { messages: [], pending: false });
  return state.chatThreads.get(key);
}
function renderChatSources(sources) {
  if (!sources.length) return '';
  return '<div class="chat-sources" aria-label="Sources">' + sources.map((source, index) => {
    const page = source.kind === 'pdf' && source.page ? ' · Page ' + source.page :
      source.origin === 'web' ? ' · Page text' : '';
    return '<button type="button" class="chat-citation" data-citation="' + escapeHtml(source.item_id) +
      '" data-page="' + (source.page || '') + '" data-web-text="' + (source.origin === 'web' ? 'yes' : 'no') +
      '"><span class="citation-number">' + (index + 1) +
      '</span><span class="citation-body"><strong>' + escapeHtml(source.title) + page + '</strong>' +
      '<span>' + escapeHtml(source.text) + '</span></span>' + icon('diagonal') + '</button>';
  }).join('') + '</div>';
}

function renderComparison(message) {
  return '<section class="compare-answers" aria-label="Collection answers">' + [message.left, message.right].map(side => {
    const name = escapeHtml(side.collection.name);
    return '<article class="compare-answer" aria-label="' + name + '"><h3>' + name + '</h3><p>' +
      escapeHtml(side.answer) + '</p>' + renderChatSources(side.sources) + '</article>';
  }).join('') + '</section>';
}

export function renderChat() {
  renderChatScope();
  const thread = activeChatThread();
  const comparing = state.chatMode === 'compare';
  $('#chat-empty').hidden = Boolean(thread.messages.length);
  if (!$('#chat-empty .empty-art')) $('#chat-empty').insertAdjacentHTML('afterbegin', emptyArt);
  $('#chat-progress').hidden = !thread.pending;
  $('#chat-send').setAttribute('aria-busy', String(thread.pending));
  $('#chat-send').disabled = thread.pending || (comparing && !comparisonReady());
  $('#chat-send-label').textContent = comparing ? 'Compare' : 'Ask';
  $('#chat-empty-title').textContent = comparing ? 'One question, two collections' : 'What are you looking for?';
  $('#chat-empty-description').textContent = comparing ?
    'Choose two collections to see what each one says.' : 'Ask about a detail you remember, a saved note, or a specific PDF page.';
  const messages = $('#chat-messages');
  messages.innerHTML = thread.messages.map(message => {
    if (message.question) return '<p class="chat-user">' + escapeHtml(message.question) + '</p>';
    if (message.left && message.right) return renderComparison(message);
    return '<article class="chat-reply"><div class="chat-answer"><span class="chat-avatar">' + icon('spark') + '</span>' +
      '<div><p class="chat-author">SaveSense</p><p>' + escapeHtml(message.answer) + '</p></div></div>' +
      renderChatSources(message.sources) + '</article>';
  }).join('');
  const latest = thread.messages.at(-1);
  if (latest && latest !== lastChatMessage && !latest.question) {
    messages.lastElementChild.classList.add('chat-enter');
    setStagger(messages.lastElementChild.querySelectorAll('.chat-citation'));
  }
  lastChatMessage = latest;
  messages.scrollTop = messages.scrollHeight;
}

$('#clear-chat-scope').addEventListener('click', () => {
  setChatScope(null);
  $('#chat-question').focus();
});

chatCollection.addEventListener('change', () => setChatCollection(chatCollection.value));
$('#ask-mode-single').addEventListener('click', () => setChatMode('single'));
$('#ask-mode-compare').addEventListener('click', () => setChatMode('compare'));
for (const [side, select] of Object.entries(compareSelectors)) {
  select.addEventListener('change', () => {
    state.compare[side] = select.value;
    renderChat();
  });
}

function previousSource(messages, side) {
  for (let index = messages.length - 1; index >= 0; index--) {
    const response = side ? messages[index][side] : messages[index];
    if (response?.sources?.length) return response.sources[0].item_id;
  }
  return '';
}

$('#chat-form').addEventListener('submit', async event => {
  event.preventDefault();
  const input = $('#chat-question');
  const question = input.value.trim();
  const thread = activeChatThread();
  const comparing = state.chatMode === 'compare';
  if (!question || thread.pending || (comparing && !comparisonReady())) return;
  const payload = comparing ? {
    question, left_collection_id: state.compare.left, right_collection_id: state.compare.right,
    previous_left_item: previousSource(thread.messages, 'left'), previous_right_item: previousSource(thread.messages, 'right'),
  } : {
    question, item_id: state.chatScope?.id || '', collection_id: state.chatCollectionId,
    previous_item: previousSource(thread.messages),
  };
  thread.messages.push({ question });
  input.value = '';
  thread.pending = true;
  renderChat();
  try {
    const reply = await api(comparing ? 'chat/compare' : 'chat', 'POST', payload);
    thread.messages.push(reply);
  } catch (error) {
    thread.messages.push({ answer: error.message, sources: [] });
    if (activeChatThread() === thread && !input.value) input.value = question;
  } finally {
    thread.pending = false;
    if (activeChatThread() === thread) renderChat();
  }
});
