// Повторная загрузка страницы по нажатию на основную кнопку.
document.addEventListener('DOMContentLoaded', () => {
    const reloadButton = document.querySelector('[data-reload-page]');

    if (reloadButton) {
        reloadButton.addEventListener('click', () => {
            window.location.reload();
        });
    }
});
