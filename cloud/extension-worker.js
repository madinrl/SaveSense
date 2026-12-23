import { capturePageText } from './page-capture.js';
import { cloud } from './extension-session.js';
import { config } from './config.js';

const pending = new Set();
const timers = new Map();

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

chrome.action.onClicked.addListener(async tab => {
  if (!Number.isInteger(tab.id) || pending.has(tab.id)) return;
  pending.add(tab.id);
  try {
    const account = await cloud.session();
    if (!account) {
      await chrome.tabs.create({ url: chrome.runtime.getURL('account.html') });
      return;
    }
    if (!/^https?:\/\//i.test(tab.url || '') || tab.url.length > 2048) {
      throw new Error('Open a web page to save it.');
    }
    await feedback(tab.id, '…', 'Saving to SaveSense…', '#5131a3');
    const snapshot = await capturePageText(tab);
    const item = await cloud.save({
      id: crypto.randomUUID(), owner_id: account.user.id, kind: 'link', title: (tab.title || tab.url).slice(0, 500),
      url: tab.url, page_text: snapshot.text, page_text_truncated: snapshot.truncated,
    });
    if (!item?.id) throw new Error('SaveSense could not save this page.');
    await feedback(tab.id, '✓', snapshot.text ? 'Saved to SaveSense' : 'Link saved to SaveSense', '#23784e');
  } catch (error) {
    if (error.status === 401) await chrome.tabs.create({ url: chrome.runtime.getURL('account.html') });
    await feedback(tab.id, '!', error.message, '#a43856');
  } finally {
    pending.delete(tab.id);
  }
});

chrome.runtime.onInstalled.addListener(async () => {
  await chrome.contextMenus.removeAll();
  chrome.contextMenus.create({ id: 'open-library', title: 'Open SaveSense library', contexts: ['action'] });
  chrome.contextMenus.create({ id: 'account', title: 'SaveSense account', contexts: ['action'] });
});

chrome.contextMenus.onClicked.addListener(info => {
  const url = info.menuItemId === 'open-library' ? config.websiteUrl + '?view=library' : chrome.runtime.getURL('account.html');
  chrome.tabs.create({ url });
});
