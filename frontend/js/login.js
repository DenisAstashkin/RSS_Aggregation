// Переключение видимости пароля
const password = document.getElementById('password');
const eyeButton = document.querySelector('.auth-eye');
const eyeIcon = eyeButton.querySelector('img');

eyeButton.addEventListener('click', () => {
    const showPassword = password.type === 'password';

    password.type = showPassword ? 'text' : 'password';

    eyeIcon.src = showPassword
        ? 'assets/icons/auth-eye-off.svg'
        : 'assets/icons/auth-eye.svg';

    eyeButton.setAttribute('aria-label', showPassword
        ? 'Скрыть пароль'
        : 'Показать пароль');
});

const form = document.getElementById('login-form');
const errorBox = document.getElementById('form-error');

function showError(text) {
  errorBox.textContent = text;
  errorBox.hidden = false;
}

if (Auth.token) location.href = 'index.html';

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  errorBox.hidden = true;
  const button = form.querySelector('.auth-primary');
  button.disabled = true;
  try {
    const data = await authRequest('/login', {
      login: document.getElementById('login').value.trim(),
      password: password.value,
    });
    Auth.save(data.access_token, document.getElementById('remember').checked);
    const me = await fetchMe();
    location.href = me && me.role === 'admin' ? 'moderator.html' : 'index.html';
  } catch (err) {
    showError(err.status === 401 || err.status === 400
      ? 'Неверный email или пароль'
      : err.message);
    button.disabled = false;
  }
});

