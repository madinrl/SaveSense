import assert from 'node:assert/strict';
import test from 'node:test';
import { SaveSenseCloud } from '../cloud/supabase-client.js';
import { emailCallback } from '../cloud/access.js';

test('email callbacks remove tokens and do not retain refresh credentials', () => {
  globalThis.location = { pathname: '/', hash: '#type=recovery&access_token=fixture&refresh_token=unused' };
  let url;
  globalThis.history = { replaceState: (_, __, value) => { url = value; } };
  assert.deepEqual(emailCallback(), { type: 'recovery', token: 'fixture' });
  assert.equal(url, '/?view=library');
  location.hash = '#features';
  assert.equal(emailCallback(), null);
});

test('recovery and verification use the configured site and never sign in from a link', async () => {
  const config = { websiteUrl: 'https://site.example/', supabaseUrl: 'https://fixture.supabase.co' };
  let session = { user: { id: 'other' } };
  const cloud = new SaveSenseCloud(config, { read: () => session, write: value => { session = value; } });
  const calls = [];
  let verified = false;
  cloud.request = async (path, options) => {
    calls.push([new URL(path, config.supabaseUrl), options]);
    return { json: async () => ({ id: 'one', email: 'one@example.org', email_confirmed_at: verified }) };
  };
  await cloud.sendEmail('one@example.org', true);
  await cloud.sendEmail('one@example.org', false);
  assert.equal(calls[0][0].pathname, '/auth/v1/recover');
  assert.equal(calls[1][0].pathname, '/auth/v1/resend');
  assert.equal(calls[1][1].json.type, 'signup');
  for (const [url] of calls) assert.equal(url.searchParams.get('redirect_to'), config.websiteUrl);
  await assert.rejects(cloud.verifiedUser('fixture'), /not verified/);
  verified = true;
  assert.equal((await cloud.verifiedUser('fixture')).id, 'one');
  Object.defineProperty(navigator, 'locks', { configurable: true, value: { request: (_, run) => run() } });
  await cloud.resetPassword('fixture', 'fictional');
  assert.equal(calls.at(-1)[1].method, 'PUT');
  assert.equal(calls.at(-1)[1].token, 'fixture');
  assert.equal(session.user.id, 'other');
  session = { user: { id: 'one' } };
  await cloud.resetPassword('fixture', 'fictional');
  assert.equal(session, null);
});
