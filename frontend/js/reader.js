/* Небольшие интерактивные действия окна RSS-просмотра */
document.addEventListener('DOMContentLoaded', () => {
  const overlay = document.querySelector('[data-modal-overlay]');
  const closeButtons = document.querySelectorAll('[data-close-modal]');
  const copyButton = document.querySelector('[data-copy-link]');
  const toast = document.querySelector('[data-toast]');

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

  if (copyButton) {
    copyButton.addEventListener('click', async () => {
      const link = 'https://minobrnauki.gov.ru/press-center/news/';
      try {
        await navigator.clipboard.writeText(link);
        toast.textContent = 'Ссылка скопирована';
      } catch {
        toast.textContent = 'Не удалось скопировать ссылку';
      }
      toast.classList.add('is-visible');
      window.setTimeout(() => toast.classList.remove('is-visible'), 2200);
    });
  }
});
