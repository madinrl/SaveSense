export class CloudError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export class SaveSenseCloud {
  static websiteStorage(config) {
    const key = 'savesense-account:' + config.supabaseUrl;
    return {
      key,
      read: () => JSON.parse(localStorage.getItem(key) || 'null'),
      write: session => session ? localStorage.setItem(key, JSON.stringify(session)) : localStorage.removeItem(key),
    };
  }

  constructor(config, storage, activeOwner = null) {
    this.config = config;
    this.storage = storage;
    this.activeOwner = activeOwner;
    this.lock = 'savesense-session:' + config.supabaseUrl;
  }

  async request(path, { token, json, headers, ...options } = {}) {
    headers = new Headers(headers);
    headers.set('apikey', this.config.publishableKey);
    if (token) headers.set('Authorization', 'Bearer ' + token);
    if (json !== undefined) {
      headers.set('Content-Type', 'application/json');
      options.body = JSON.stringify(json);
    }
    const response = await fetch(this.config.supabaseUrl + path, {
      ...options, headers, cache: 'no-store', credentials: 'omit', redirect: 'error',
      signal: AbortSignal.timeout(30000),
    });
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new CloudError(error.msg || error.message || error.error_description ||
        'SaveSense could not complete the request.', response.status);
    }
    return response;
  }

  async remember(auth) {
    const session = {
      accessToken: auth.access_token,
      refreshToken: auth.refresh_token,
      expires: Date.now() + auth.expires_in * 1000,
      user: { id: auth.user.id, email: auth.user.email },
    };
    await this.storage.write(session);
    return session;
  }

  async signIn(email, password) {
    return navigator.locks.request(this.lock, async () => {
      const response = await this.request('/auth/v1/token?grant_type=password', {
        method: 'POST', json: { email, password },
      });
      return this.remember(await response.json());
    });
  }

  async signUp(email, password) {
    return navigator.locks.request(this.lock, async () => {
      const redirect = new URLSearchParams({ redirect_to: this.config.websiteUrl });
      const response = await this.request('/auth/v1/signup?' + redirect, {
        method: 'POST', json: { email, password },
      });
      const auth = await response.json();
      return auth.access_token ? this.remember(auth) : null;
    });
  }

  async sendEmail(email, recovery) {
    const query = new URLSearchParams({ redirect_to: this.config.websiteUrl });
    const endpoint = recovery ? 'recover' : 'resend';
    await this.request('/auth/v1/' + endpoint + '?' + query, {
      method: 'POST', json: recovery ? { email } : { email, type: 'signup' },
    });
  }

  async verifiedUser(token) {
    const user = await (await this.request('/auth/v1/user', { token })).json();
    if (!user.email_confirmed_at || !user.email) throw new CloudError('Email not verified.', 400);
    return user;
  }

  async resetPassword(token, password) {
    const user = await (await this.request('/auth/v1/user', {
      method: 'PUT', token, json: { password },
    })).json();
    await navigator.locks.request(this.lock, async () => {
      if ((await this.storage.read())?.user.id === user.id) await this.storage.write(null);
    });
  }

  async signOut() {
    return navigator.locks.request(this.lock, async () => {
      const session = await this.storage.read();
      try {
        if (session) await this.request('/auth/v1/logout?scope=local', {
          method: 'POST', token: session.accessToken,
        });
      } finally {
        await this.storage.write(null);
      }
    });
  }

  async session() {
    return navigator.locks.request(this.lock, async () => {
      const session = await this.storage.read();
      if (!session || session.expires > Date.now() + 60000) return session;
      try {
        const response = await this.request('/auth/v1/token?grant_type=refresh_token', {
          method: 'POST', json: { refresh_token: session.refreshToken },
        });
        return this.remember(await response.json());
      } catch (error) {
        if (error.status === 400 || error.status === 401 || error.status === 403) {
          await this.storage.write(null);
          return null;
        }
        throw error;
      }
    });
  }

  async authenticated(path, options) {
    const owner = this.activeOwner?.();
    const session = await this.session();
    if (!session) throw new CloudError('Sign in to SaveSense first.', 401);
    if (this.activeOwner && (session.user.id !== owner || this.activeOwner() !== owner)) {
      throw new CloudError('Your account changed. Refresh the library and try again.', 409);
    }
    return this.request(path, { ...options, token: session.accessToken });
  }

  async save(item) {
    const response = await this.authenticated('/rest/v1/saves', {
      method: 'POST', headers: { Prefer: 'return=representation' }, json: item,
    });
    return (await response.json())[0];
  }

  filePath(path, download = false) {
    return '/storage/v1/object/' + (download ? 'authenticated/' : '') +
      'savesense-files/' + path.split('/').map(encodeURIComponent).join('/');
  }

  upload(path, file) {
    return this.authenticated(this.filePath(path), {
      method: 'POST', headers: { 'Content-Type': file.type }, body: file,
    });
  }

  removeFile(path) {
    return this.authenticated('/storage/v1/object/savesense-files', {
      method: 'DELETE', json: { prefixes: [path] },
    });
  }

  async download(path) {
    return (await this.authenticated(this.filePath(path, true))).blob();
  }
}
