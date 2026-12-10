/* Интерактивность окна просмотра публикации университета */
document.addEventListener('DOMContentLoaded', () => {
  const overlay = document.querySelector('[data-post-overlay]');
  const closeButtons = document.querySelectorAll('[data-post-close]');
  const copyButtons = document.querySelectorAll('[data-post-copy]');
  const toast = document.querySelector('[data-post-toast]');

  function closeModal() {
    const from = new URLSearchParams(location.search).get('from');
    location.href = from === 'moderator' ? 'moderator.html' : 'index.html';
  }

  closeButtons.forEach((button) => button.addEventListener('click', closeModal));

  if (overlay) {
    overlay.addEventListener('click', (event) => {
      if (event.target === overlay) closeModal();
    });
  }

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeModal();
  });

  copyButtons.forEach((button) => {
    button.addEventListener('click', async () => {
      const link = 'https://university.ru/news/ai-magistracy-2027';
      try {
        await navigator.clipboard.writeText(link);
        toast.textContent = 'Ссылка скопирована';
      } catch {
        toast.textContent = 'Не удалось скопировать ссылку';
      }
      toast.classList.add('is-visible');
      window.setTimeout(() => toast.classList.remove('is-visible'), 2200);
    });
  });
});
