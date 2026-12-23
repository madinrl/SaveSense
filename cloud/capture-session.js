// Bundled as an isolated content script only on the site's empty frame.
// No window messages, page scripts or extension storage carry auth credentials.
(() => {
  if (location.href !== config.websiteUrl + 'extension-frame/' ||
      location.ancestorOrigins.length !== 1 ||
      location.ancestorOrigins[0] !== chrome.runtime.getURL('').slice(0, -1)) return;

  const port = chrome.runtime.connect({ name: 'capture' });
  const storage = SaveSenseCloud.websiteStorage(config);
  const cloud = new SaveSenseCloud(config, storage);
  let owner;
  let changed = false;
  window.addEventListener('storage', event => {
    if (event.key === null || (event.key === storage.key && storage.read()?.user?.id !== owner)) changed = true;
  });

  async function handle(message) {
    if (message.type === 'ready') {
      owner = storage.read()?.user?.id;
      if (!owner || !(await cloud.session())) return 'signin';
      if (changed || storage.read()?.user?.id !== owner) return 'changed';
      return 'ready';
    }
    if (message.type !== 'save' || !owner) return 'error';
    // The site uses this same origin lock for login, logout and token rotation.
    return navigator.locks.request(cloud.lock, async () => {
      const current = storage.read();
      if (!current) return 'signin';
      if (changed || current.user.id !== owner) return 'changed';
      const { id, title, url, page_text, page_text_truncated } = message.item;
      try {
        const response = await cloud.request('/rest/v1/saves', {
          method: 'POST', token: current.accessToken, headers: { Prefer: 'return=representation' },
          json: { id, title, url, page_text, page_text_truncated, owner_id: owner, kind: 'link' },
        });
        return (await response.json())[0]?.id === id ? 'saved' : 'error';
      } catch (error) {
        if (error.status === 401) storage.write(null);
        throw error;
      }
    });
  }

  port.onMessage.addListener(async message => {
    let result;
    try {
      result = await handle(message);
    } catch (error) {
      result = error.status === 401 ? 'signin' : 'error';
    }
    port.postMessage(result);
  });
})();
