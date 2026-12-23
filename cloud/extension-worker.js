import { capturePageText } from './page-capture.js';
import { config } from './config.js';

const libraryUrl = config.websiteUrl + '?view=library';
const timers = new Map();
let saving = false;

async function feedback(tabId, badge, title, color) {
  clearTimeout(timers.get(tabId));
  timers.set(tabId, setTimeout(() => {
    timers.delete(tabId);
    chrome.action.setBadgeText({ tabId, text: '' }).catch(() => {});
  }, 5000));
  await Promise.all([
    chrome.action.setBadgeText({ tabId, text: badge }),
    chrome.action.setTitle({ tabId, title }),
    chrome.action.setBadgeBackgroundColor({ tabId, color }),
  ]).catch(() => {});
}

async function closeFrame() {
  const contexts = await chrome.runtime.getContexts({ contextTypes: ['OFFSCREEN_DOCUMENT'] });
  if (contexts.length) await chrome.offscreen.closeDocument();
}

async function openFrame() {
  await closeFrame();
  let listener, timer;
  const connected = new Promise((resolve, reject) => {
    listener = port => {
      if (port.name === 'capture' && port.sender.id === chrome.runtime.id &&
          port.sender.url === config.websiteUrl + 'extension-frame/') resolve(port);
    };
    chrome.runtime.onConnect.addListener(listener);
    timer = setTimeout(() => reject(new Error('Open SaveSense and check website access.')), 12000);
  });
  try {
    const [port] = await Promise.all([connected, chrome.offscreen.createDocument({
      url: 'offscreen.html', reasons: ['LOCAL_STORAGE', 'IFRAME_SCRIPTING'],
      justification: 'Use the signed-in SaveSense website for this user-requested save.',
    })]);
    return port;
  } finally {
    clearTimeout(timer);
    chrome.runtime.onConnect.removeListener(listener);
  }
}

function ask(port, message) {
  return new Promise((resolve, reject) => {
    const fail = () => finish(null);
    const timer = setTimeout(fail, 65000);
    function finish(result) {
      clearTimeout(timer);
      port.onDisconnect.removeListener(fail);
      port.onMessage.removeListener(finish);
      if (result) resolve(result);
      else reject(new Error('Save interrupted. Check your library before retrying.'));
    }
    port.onDisconnect.addListener(fail);
    port.onMessage.addListener(finish);
    port.postMessage(message);
  });
}

async function capture(tab) {
  if (!Number.isInteger(tab.id)) return;
  if (saving) return feedback(tab.id, '…', 'Another page is saving. Try again shortly.', '#5131a3');
  if (tab.incognito || !/^https?:\/\//i.test(tab.url || '') || tab.url.length > 2048) {
    return feedback(tab.id, '!', 'Open a regular web page to save it.', '#a43856');
  }
  const url = new URL(tab.url);
  if (url.username || url.password || url.origin === new URL(config.websiteUrl).origin) {
    return feedback(tab.id, '!', 'Choose a page outside SaveSense without embedded credentials.', '#a43856');
  }
  saving = true;
  try {
    await feedback(tab.id, '…', 'Saving to SaveSense…', '#5131a3');
    const port = await openFrame();
    let result = await ask(port, { type: 'ready' });
    let snapshot;
    if (result === 'ready') {
      snapshot = await capturePageText(tab);
      result = await ask(port, { type: 'save', item: {
        id: crypto.randomUUID(), title: (tab.title || tab.url).slice(0, 500), url: tab.url,
        page_text: snapshot.text, page_text_truncated: snapshot.truncated,
      } });
    }
    if (result === 'signin') {
      await chrome.tabs.create({ url: libraryUrl + '&from=extension' });
      throw new Error('Sign in on SaveSense, then click Save again.');
    }
    if (result === 'changed') throw new Error('Account changed. Check your library and try again.');
    if (result !== 'saved') throw new Error('Save failed. Check your library and connection.');
    await feedback(tab.id, '✓', snapshot.text ? 'Saved to SaveSense' : 'Link saved to SaveSense', '#23784e');
  } catch (error) {
    await feedback(tab.id, '!', error.message, '#a43856');
  } finally {
    await closeFrame().catch(() => {});
    saving = false;
  }
}

chrome.action.onClicked.addListener(capture);
chrome.runtime.onInstalled.addListener(async () => {
  // Remove the pre-1.6 extension login during upgrades.
  await chrome.storage.local.remove('savesense-cloud-session');
  await chrome.contextMenus.removeAll();
  chrome.contextMenus.create({ id: 'open-library', title: 'Open SaveSense library', contexts: ['action'] });
});
chrome.contextMenus.onClicked.addListener(info => {
  if (info.menuItemId === 'open-library') chrome.tabs.create({ url: libraryUrl });
});
