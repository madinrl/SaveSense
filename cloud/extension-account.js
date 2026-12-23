import { cloud } from './extension-session.js';
import { config } from './config.js';

const form = document.querySelector('#account');
const errorBox = document.querySelector('#error');
const signOut = document.querySelector('#sign-out');
document.querySelector('#website').href = config.websiteUrl + '?view=library';
document.querySelector('#privacy').href = config.websiteUrl + 'privacy.html';

function render(session) {
  form.hidden = Boolean(session);
  signOut.hidden = !session;
  document.querySelector('#heading').textContent = session ? 'Ready to save' : 'Sign in';
  document.querySelector('#account-status').textContent = session
    ? 'Signed in as ' + session.user.email + '. Click SaveSense on any page to save it.'
    : 'Use the same account as your SaveSense website.';
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  const submit = form.querySelector('button');
  submit.disabled = true;
  errorBox.textContent = '';
  try {
    render(await cloud.signIn(form.elements.email.value, form.elements.password.value));
    form.reset();
  } catch (error) {
    errorBox.textContent = error.message;
  } finally {
    submit.disabled = false;
  }
});

signOut.addEventListener('click', async () => {
  try {
    await cloud.signOut();
  } catch (error) {
    errorBox.textContent = error.message;
  } finally {
    render(null);
  }
});

cloud.session().then(render).catch(error => { errorBox.textContent = error.message; });
