// Consume Supabase's email redirect before rendering the landing page.
// Never persist the fragment or install a session supplied by a link.
export function emailCallback() {
  const fields = new URLSearchParams(location.hash.slice(1));
  if (!['access_token', 'error', 'error_code', 'refresh_token'].some(key => fields.has(key))) return null;
  history.replaceState(null, '', location.pathname + '?view=library');
  return { type: fields.get('type'), token: fields.get('access_token') };
}

export function bindAccess(cloud, onLogin) {
  const $ = id => document.getElementById(id);
  const form = $('credentials');
  const { email, password, repeat } = form.elements;
  const actions = {
    login: ['Sign in', 'Access your private library of saved pages, notes and files.'],
    signup: ['Create an account', 'Use an email you can verify. Review the beta terms and privacy policy below.'],
    forgot: ['Send reset link', 'Enter your account email. Open the link in your inbox to choose a new password.'],
    resend: ['Resend verification', 'Enter the email you used to create your account.'],
    reset: ['Update password', 'Choose a new password.'],
  };
  let mode;
  let recoveryToken;
  function show(next, message = '') {
    mode = next;
    if (next !== 'reset') recoveryToken = null;
    const [label, copy] = actions[next];
    $('auth-title').textContent = $('auth-submit').textContent = label;
    $('auth-copy').textContent = copy;
    $('auth-message').textContent = message;
    $('auth-switch').textContent = next === 'login' ? 'Create an account' : 'Back to sign in';
    $('forgot').hidden = $('resend').hidden = next !== 'login';
    password.value = repeat.value = '';
    for (const [input, visible] of [[email, next !== 'reset'], [password, !['forgot', 'resend'].includes(next)], [repeat, next === 'reset']]) {
      input.closest('label').hidden = input.disabled = !visible;
      input.required = visible;
    }
    password.autocomplete = next === 'login' ? 'current-password' : 'new-password';
    password.minLength = next === 'login' ? 1 : 8;
  }
  function busy(value) {
    for (const button of $('auth').querySelectorAll('button')) button.disabled = value;
    form.setAttribute('aria-busy', String(value));
  }
  $('auth-switch').onclick = () => show(mode === 'login' ? 'signup' : 'login');
  $('forgot').onclick = () => show('forgot');
  $('resend').onclick = () => show('resend');
  form.onsubmit = async event => {
    event.preventDefault();
    if ($('auth-submit').disabled) return;
    busy(true);
    $('auth-message').textContent = '';
    try {
      const address = email.value.trim();
      if (mode === 'forgot' || mode === 'resend') {
        await cloud.sendEmail(address, mode === 'forgot');
        show('login', 'If this address is eligible, check your inbox and spam folder for the link.');
      } else if (mode === 'reset') {
        if (password.value !== repeat.value) {
          $('auth-message').textContent = 'The passwords do not match.';
          return;
        }
        await cloud.resetPassword(recoveryToken, password.value);
        show('login', 'Password updated. Sign in with your new password.');
      } else {
        const account = mode === 'signup' ? await cloud.signUp(address, password.value)
          : await cloud.signIn(address, password.value);
        form.reset();
        show('login', account ? '' : 'Check your email to confirm your account, then sign in.');
        if (account) onLogin(account);
      }
    } catch (error) {
      $('auth-message').textContent = error.status === 429 ? 'Too many requests. Wait before trying again.'
        : mode === 'reset' ? 'Could not update. Try a different password or request a fresh reset link.'
        : ['forgot', 'resend'].includes(mode) ? 'Could not request an email. Please try again later.'
        : error.message;
    } finally {
      busy(false);
    }
  };
  show('login');
  return async callback => {
    busy(true);
    const { token, type } = callback;
    callback.token = null;
    try {
      if (!token || !['signup', 'recovery'].includes(type)) throw new Error();
      const user = await cloud.verifiedUser(token);
      email.value = user.email;
      if (type === 'recovery') {
        recoveryToken = token;
        show('reset');
        $('auth-copy').textContent = 'Choose a new password for ' + user.email + '.';
        password.focus();
      } else show('login', 'Email verified. Sign in to open your library.');
    } catch {
      show('login', 'This email link is invalid or expired. Request a new link.');
    } finally {
      busy(false);
    }
  };
}
