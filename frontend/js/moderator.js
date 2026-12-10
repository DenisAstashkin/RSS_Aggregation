document.addEventListener('DOMContentLoaded', () => {
    const cards = document.querySelectorAll('.news-card');
    const counter = document.querySelector('.hidden-news-link');
    const initialCount = Number(counter?.textContent.match(/\d+/)?.[0] || 0);
    let hiddenNews = [];
    try {
        const saved = JSON.parse(localStorage.getItem('hiddenNews') || '[]');
        if (Array.isArray(saved)) hiddenNews = saved.filter(n => n && typeof n.title === 'string');
    } catch (error) { console.warn('Не удалось прочитать скрытые новости', error); }
    function updateCounter() {
        if (counter) counter.innerHTML = `Скрытые новости<br>(${initialCount + hiddenNews.length})`;
    }
    cards.forEach(card => {
        const title = card.querySelector('.news-title')?.textContent.trim();
        if (!title) return;
        const description = card.querySelector('.news-description')?.textContent.trim() || '';
        if (hiddenNews.some(news => news.title === title)) card.style.display = 'none';
        card.querySelectorAll('.btn-hide, .btn-hide-icon').forEach(button => {
            button.addEventListener('click', event => {
                event.preventDefault();
                event.stopPropagation();
                if (hiddenNews.some(news => news.title === title)) return;
                if (!confirm('Скрыть эту новость?')) return;
                const next = [...hiddenNews, {title, description, hiddenAt: new Date().toISOString()}];
                try { localStorage.setItem('hiddenNews', JSON.stringify(next)); }
                catch (error) { alert('Не удалось сохранить скрытую новость.'); return; }
                hiddenNews = next;
                card.style.display = 'none';
                updateCounter();
            });
        });
    });
    updateCounter();
});
