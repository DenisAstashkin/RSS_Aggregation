// Общая лента для index.html и moderator.html.
(async () => {
    const grid = document.querySelector('.news-grid');
    const template = document.querySelector('#news-item');
    const info = document.querySelector('#feed-info');
    const hiddenLink = document.querySelector('.hidden-news-link');
    const search = document.querySelector('.search');
    const filters = document.querySelector('.filter-form');
    const sourceList = document.querySelector('.source-list');
    const sort = document.querySelector('.sort select');
    const periods = [...document.querySelectorAll('input[name="period"]')];
    let news, hiddenTotal;
    let hiding = false;

    if (!Auth.token) {
        info.textContent = 'Войдите, чтобы увидеть новости из ваших RSS-источников.';
        return;
    }

    async function hide(item, button) {
        if (hiding || !confirm('Скрыть новость из вашей ленты?')) return;
        hiding = button.disabled = true;
        try {
            await requestApi('/news/' + item.id + '/hide', 'POST');
            news = news.filter(article => article.id !== item.id);
            hiddenTotal++;
            render();
        } catch (error) {
            info.textContent = error.message;
        } finally {
            hiding = button.disabled = false;
        }
    }

    const names = new Map();
    function render() {
        const query = search.elements.q.value.trim().toLowerCase();
        const excluded = new Set([...sourceList.querySelectorAll(':not(:checked)[type=checkbox]')].map(el => Number(el.value)));
        const period = periods.findIndex(el => el.checked);
        const start = new Date();
        start.setHours(0, 0, 0, 0);
        if (period === 2) start.setDate(start.getDate() - 6);
        if (period === 3) start.setMonth(start.getMonth() - 1);
        const shown = news.filter(item => !excluded.has(item.source_id) &&
            (period <= 0 || new Date(item.published_at) >= start) &&
            (item.title + ' ' + item.summary).toLowerCase().includes(query));
        if (sort.selectedIndex === 1) shown.reverse();
        if (hiddenLink) hiddenLink.textContent = 'Скрытые новости (' + hiddenTotal + ')';
        grid.replaceChildren();
        info.textContent = !news.length ? 'Новостей пока нет.' : shown.length ? '' : 'Ничего не найдено.';
        for (const item of shown) {
            const card = template.content.firstElementChild.cloneNode(true);
            setNewsLink(card.querySelector('a'), item);
            card.querySelector('.source-badge').textContent = names.get(item.source_id) || 'RSS';
            card.querySelector('time').textContent = new Date(item.published_at).toLocaleDateString('ru-RU');
            card.querySelector('.news-description').textContent = item.summary;
            const button = card.querySelector('.btn-hide');
            button?.addEventListener('click', () => hide(item, button));
            grid.append(card);
        }
    }

    try {
        const [items, feeds, hidden] = await Promise.all([
            loadNews('/news'), loadList('/sources'), hiddenLink && requestApi('/news/hidden?limit=1')
        ]);
        news = items;
        hiddenTotal = hidden?.total;
        for (const feed of feeds) {
            const name = feed.title || feed.url;
            names.set(feed.id, name);
            const label = document.createElement('label');
            label.className = 'source-option';
            const check = document.createElement('input');
            check.type = 'checkbox';
            check.defaultChecked = true;
            check.value = feed.id;
            label.append(check, name);
            sourceList.append(label);
        }
        search.addEventListener('submit', event => event.preventDefault());
        search.addEventListener('input', render);
        filters.addEventListener('change', render);
        for (const form of [search, filters]) form.addEventListener('reset', () => setTimeout(render, 0));
        sort.addEventListener('change', render);
        periods.forEach(el => el.addEventListener('change', render));
        render();
    } catch (error) {
        info.textContent = error.message;
    }
})();
