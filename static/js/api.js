export async function api(path, method = 'GET', payload) {
  const options = { method };
  if (method === 'POST') {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify(payload ?? {});
  }
  const response = await fetch('/api/' + path, options);
  const result = await response.json();
  if (response.status === 401 && !path.startsWith('account/')) window.location.replace('/sign-in');
  if (!response.ok) throw new Error(result.error || 'SaveSense could not complete the request.');
  return result;
}
