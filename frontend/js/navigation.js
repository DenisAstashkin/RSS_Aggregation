// Только переходы между существующими экранами.
document.addEventListener('DOMContentLoaded', () => {
  const page = location.pathname.split('/').pop();
  const go = (url) => { location.href = url; };
  const bind = (selector, url) => document.querySelectorAll(selector).forEach(el => {
    el.addEventListener('click', e => { e.preventDefault(); go(url); });
  });
  bind('.logout-btn, .posts-icon-button[aria-label="Выйти"]', 'index.html');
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
  const examples = [
    ['Университет открыл набор в магистратуру по искусственному интеллекту на 2027 год', 'university-post-preview.html'],
    ['Минобрнауки утвердило порядок распределения контрольных цифр приёма на 2027 год', 'reader.html']
  ];
  document.querySelectorAll('.news-card').forEach(card => {
    const title = card.querySelector('.news-title');
    const example = examples.find(([text]) => title?.textContent.trim() === text);
    if (!example) return;
    const open = () => go(example[1] + (page === 'moderator.html' ? '?from=moderator' : ''));
    title.tabIndex = 0;
    title.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } });
    card.addEventListener('click', e => { if (!e.target.closest('button, a, input, label')) open(); });
  });
});
