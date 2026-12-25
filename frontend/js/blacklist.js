(async () => {
    const rows = document.querySelector('.admin-table tbody');
    const template = document.querySelector('#hidden-item');
    const search = document.querySelector('.search-inline input');
    const [feed, period] = document.querySelectorAll('.filter-select');
    const all = document.querySelector('#select-all');
    const restoreSelected = document.querySelector('.bulk-buttons .btn-primary');
    const info = document.querySelector('.total-hidden');
    const names = new Map();
    const selected = new Set();
    let items = [];
    let restoring = false;

    function updateSelection() {
        const boxes = rows.querySelectorAll('input');
        all.checked = boxes.length > 0 && selected.size === boxes.length;
        all.indeterminate = selected.size > 0 && !all.checked;
        document.querySelector('#selected-count').textContent = selected.size;
        restoreSelected.disabled = !selected.size || restoring;
    }

    async function restore(ids) {
        if (restoring) return;
        restoring = true;
        const table = document.querySelector('.admin-table');
        table.inert = true;
        restoreSelected.disabled = true;
        info.textContent = 'Возвращаем в ленту…';
        // API принимает один id. При частичной ошибке убираем только успешные записи.
        const done = new Set();
        try {
            for (const id of ids) {
                await requestApi('/news/' + id + '/hide', 'DELETE');
                done.add(id);
            }
        } catch (error) {
            info.textContent = error.message;
        } finally {
            items = items.filter(item => !done.has(item.id));
            table.inert = restoring = false;
            const error = done.size < ids.length ? info.textContent : '';
            render();
            if (error) info.textContent = error;
        }
    }

    function render() {
        rows.replaceChildren();
        selected.clear();
        const query = search.value.trim().toLowerCase();
        const weekAgo = Date.now() - 7 * 86400000;
        for (const item of items) {
            if (feed.selectedIndex && Number(feed.value) !== item.source_id) continue;
            if (period.selectedIndex && Date.parse(item.published_at) < weekAgo) continue;
            if (!item.title.toLowerCase().includes(query)) continue;
            const row = template.content.firstElementChild.cloneNode(true);
            setNewsLink(row.querySelector('a'), item);
            row.querySelector('.date-main').textContent = new Date(item.published_at).toLocaleDateString('ru-RU');
            row.querySelector('.source-name').textContent = names.get(item.source_id) || 'RSS';
            const check = row.querySelector('input');
            check.value = item.id;
            check.setAttribute('aria-label', item.title);
            check.addEventListener('change', () => {
                if (check.checked) selected.add(item.id);
                else selected.delete(item.id);
                updateSelection();
            });
            row.querySelector('button').addEventListener('click', () => restore([item.id]));
            rows.append(row);
        }
        document.querySelector('.badge-count').textContent = items.length;
        info.textContent = !items.length ? 'Скрытых новостей нет.' : 'Показано ' + rows.rows.length + ' из ' + items.length;
        updateSelection();
    }

    function selectAll(checked) {
        selected.clear();
        for (const box of rows.querySelectorAll('input')) {
            box.checked = checked;
            if (checked) selected.add(Number(box.value));
        }
        updateSelection();
    }

    restoreSelected.disabled = true;
    try {
        const [hidden, sources] = await Promise.all([loadNews('/news/hidden'), loadList('/sources')]);
        items = hidden;
        for (const source of sources) {
            names.set(source.id, source.title || source.url);
            feed.add(new Option(names.get(source.id), source.id));
        }
        all.addEventListener('change', () => selectAll(all.checked));
        document.querySelector('#clear-selection').addEventListener('click', () => selectAll(false));
        restoreSelected.addEventListener('click', () => restore([...selected]));
        search.addEventListener('input', render);
        feed.addEventListener('change', render);
        period.addEventListener('change', render);
        render();
    } catch (error) {
        info.textContent = error.message;
    }
})();
