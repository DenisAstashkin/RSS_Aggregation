const form = document.getElementById('register-form');
const errorBox = document.getElementById('form-error');

function showError(text) {
  errorBox.textContent = text;
  errorBox.hidden = false;
}

if (Auth.token) location.href = 'index.html';

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  errorBox.hidden = true;

  const email = document.getElementById('email').value.trim();
  const pass = document.getElementById('password').value;
  const pass2 = document.getElementById('password2').value;

  if (!email) return showError('Введите email');
  if (pass.length < 8 || pass.length > 128) return showError('Пароль должен быть от 8 до 128 символов');
  if (pass !== pass2) return showError('Пароли не совпадают');

  const button = form.querySelector('.auth-primary');
  button.disabled = true;
  try {
    await authRequest('/register', { email, password: pass });
    const data = await authRequest('/login', { login: email, password: pass });
    Auth.save(data.access_token, true);
    location.href = 'index.html';
  } catch (err) {
    showError(err.status === 409 ? 'Пользователь с таким email уже существует' : err.message);
    button.disabled = false;
  }
});

document.querySelectorAll('.auth-eye').forEach((btn) => {
  const input = btn.parentElement.querySelector('input');
  const icon = btn.querySelector('img');
  btn.addEventListener('click', () => {
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    icon.src = show ? 'assets/icons/auth-eye-off.svg' : 'assets/icons/auth-eye.svg';
    btn.setAttribute('aria-label', show ? 'Скрыть пароль' : 'Показать пароль');
  });
});