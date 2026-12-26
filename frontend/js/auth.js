// Авторизация: токен и запросы к /api/v1/auth. Другие страницы могут брать Auth.token.
const TOKEN_KEY = 'rss_token';

const Auth = {
  get token() {
    return localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY);
  },
  save(token, remember) {
    this.clear();
    (remember ? localStorage : sessionStorage).setItem(TOKEN_KEY, token);
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(TOKEN_KEY);
  },
  logout() {
    this.clear();
    const page = location.pathname.split('/').pop();
    location.href = (page === 'index.html' || page === '') ? 'index.html' : 'login.html';
  },
};

function authErrorText(status, body) {
  const d = body && body.detail;
  if (typeof d === 'string') return d;
  if (d && typeof d === 'object' && !Array.isArray(d) && d.message) return d.message;
  if (Array.isArray(d)) return 'Проверьте введённые данные';
  return 'Ошибка сервера (' + status + ')';
}

async function authRequest(path, body) {
  let res;
  try {
    res = await fetch('/api/v1/auth' + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch (e) {
    const err = new Error('Сервер недоступен, попробуйте позже');
    err.status = 0;
    throw err;
  }
  let data = null;
  try { data = await res.json(); } catch (e) { /* тела нет */ }
  if (!res.ok) {
    const err = new Error(authErrorText(res.status, data));
    err.status = res.status;
    throw err;
  }
  return data;
}

async function fetchMe() {
  try {
    const res = await fetch('/api/v1/users/me', {
      headers: { Authorization: 'Bearer ' + Auth.token },
    });
    if (res.status === 401) { Auth.clear(); return null; }
    if (!res.ok) return null;
    return await res.json();
  } catch (e) {
    return null; // сервер недоступен, токен не трогаем
  }
}

// Выход доступен даже без ответа /users/me на странице ошибки 503.
document.addEventListener('click', (e) => {
  if (e.target.closest('[data-logout]')) {
    e.preventDefault();
    Auth.logout();
  }
});

function renderProfile(me) {
  const email = me.email || '';
  const login = email.split('@')[0];
  const parts = login.split(/[._+-]+/).filter(Boolean);
  const initials = parts.length > 1 ? parts[0][0] + parts[1][0] : login.slice(0, 2);
  const name = document.querySelector('[data-user-email]');
  const role = document.querySelector('[data-user-role]');
  const avatar = document.querySelector('[data-user-avatar]');
  if (name) name.textContent = name.title = email;
  if (role) role.textContent = me.role === 'admin' ? 'Модератор' : 'Читатель';
  if (avatar) avatar.textContent = initials.toUpperCase();
  if (me.role === 'admin') {
    document.querySelectorAll('[data-admin-only]').forEach(el => el.removeAttribute('hidden'));
  }
}

// protectedPage: нужен вход; adminOnly: нужен вход и роль admin
async function initAuthUi({ protectedPage = false, adminOnly = false } = {}) {
  const me = Auth.token ? await fetchMe() : null;
  if (!me) {
    if (protectedPage || adminOnly) location.href = 'login.html';
    return;
  }
  const isAdmin = me.role === 'admin';
  const page = location.pathname.split('/').pop();

  // обычному пользователю админские страницы недоступны
  if (adminOnly && !isAdmin) { location.href = 'index.html'; return; }
  // админ с главной уходит на свою страницу
  if (isAdmin && (page === 'index.html' || page === '')) {
    location.href = 'moderator.html';
    return;
  }

  renderProfile(me);
  const btn = document.querySelector('.login-button');
  if (btn) {
    const box = document.createElement('div');
    box.className = 'auth-user';
    const who = document.createElement('span');
    who.className = 'auth-user-email';
    who.textContent = me.email;
    btn.before(box);
    box.append(who, btn);
    btn.textContent = 'Выйти';
    btn.href = '#';
    btn.dataset.logout = '';
  }
  return me;
}
