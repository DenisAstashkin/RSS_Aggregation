// Только переходы между существующими экранами.
document.addEventListener('DOMContentLoaded', () => {
  const page = location.pathname.split('/').pop();
  const go = (url) => { location.href = url; };
  const bind = (selector, url) => document.querySelectorAll(selector).forEach(el => {
    el.addEventListener('click', e => { e.preventDefault(); go(url); });
  });
  bind('.btn-edit', 'editor.html');
  bind('.posts-dashboard', 'moderator.html');
  if (page === 'blacklist.html') bind('a[href="#"]:not(.title-cell a)', 'moderator.html');
  const form = document.querySelector('.auth-form');
  if (form) {
    const demo = e => {
      e.preventDefault();
      // Демонстрация переходов, не проверка учётных данных.
      const filled = [...form.querySelectorAll('input[required]')].every(el => el.value.trim());
      go(filled ? 'moderator.html' : 'login-error.html');
    };
    form.addEventListener('submit', demo);
    form.querySelector('.auth-primary')?.addEventListener('click', demo);
  }
});
