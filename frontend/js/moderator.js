// Shared by the public feed and the moderator view. The API, not the DOM, decides visibility.
(async () => {
    const grid = document.querySelector('.news-grid'), template = document.querySelector('#news-item');
    const info = document.querySelector('#feed-info'), hiddenLink = document.querySelector('.hidden-news-link');
    const filters = document.querySelector('.filter-form'), sourceList = document.querySelector('.source-list');
    const search = document.querySelector('.search'), sort = document.querySelector('.sort select');
    const periods = [...document.querySelectorAll('input[name="period"]')];
    const types = [...filters.querySelectorAll('[name="type"]')];
    const names = new Map(), counts = new Map();
    let news = [], hiddenTotal = 0, busy = false;
    if (!Auth.token) document.querySelector('.manage-sources')?.remove();

    const urlFor = item => 'reader.html?' + new URLSearchParams({kind:item.kind || 'rss', id:item.id});
    async function preview(item, trigger) {
        if (busy) return;
        busy = true;
        try {
            // Recheck visibility for stale tabs and bookmarks.
            const latest = await requestApi(newsPath(item));
            openReaderModal(latest, {trigger});
        } catch (error) { info.textContent = error.message; }
        finally { busy = false; }
    }
    async function hide(item) {
        if (busy || !confirm('Скрыть эту новость для всех читателей?')) return;
        busy = true;
        try {
            await requestApi(newsPath(item) + '/hide', 'POST');
            // Duplicate subscriptions may have different row IDs; reload server decisions.
            await refresh();
        } catch (error) { info.textContent = error.message; }
        finally { busy = false; }
    }

    function render() {
        const query = search.elements.q.value.trim().toLocaleLowerCase('ru');
        const excluded = new Set([...sourceList.querySelectorAll('input:not(:checked)')].map(el => Number(el.value)));
        const type = types.find(el => el.checked)?.value || 'all';
        const period = periods.findIndex(el => el.checked);
        const start = new Date(); start.setHours(0,0,0,0);
        if (period === 2) start.setDate(start.getDate() - 6);
        if (period === 3) start.setMonth(start.getMonth() - 1);
        const base = news.filter(item => (period <= 0 || new Date(item.published_at) >= start) &&
            (item.title + ' ' + item.summary).toLocaleLowerCase('ru').includes(query));
        const bySource = new Map();
        const sourceMatches = base.filter(item => {
            if (type !== 'all' && item.category !== type) return false;
            bySource.set(item.source_id, (bySource.get(item.source_id) || 0) + 1);
            return true;
        });
        for (const [id, counter] of counts) counter.textContent = bySource.get(id) || 0;
        const allowed = base.filter(item => !excluded.has(item.source_id));
        types.forEach(el => {
            el.parentNode.querySelector('.count').textContent = el.value === 'all' ? allowed.length :
                allowed.filter(item => item.category === el.value).length;
        });
        const shown = sourceMatches.filter(item => !excluded.has(item.source_id));
        if (sort.selectedIndex === 1) shown.reverse();
        if (hiddenLink) hiddenLink.textContent = 'Скрытые новости (' + hiddenTotal + ')';
        grid.replaceChildren();
        info.textContent = !news.length ? 'Новостей пока нет.' : shown.length ? '' : 'Ничего не найдено.';
        for (const item of shown) {
            const card = template.content.firstElementChild.cloneNode(true);
            const title = card.querySelector('.preview-link'), badge = card.querySelector('.source-badge');
            title.textContent = item.title; title.href = urlFor(item);
            const open = () => preview(item, title);
            title.addEventListener('click', e => {
                if (!e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) { e.preventDefault(); open(); }
            });
            card.addEventListener('click', e => {
                if (!e.target.closest('button,a') && !window.getSelection().toString()) open();
            });
            badge.textContent = item.source_title || names.get(item.source_id) || 'RSS';
            badge.classList.toggle('university', item.category === 'university');
            const time = card.querySelector('time'); time.dateTime = item.published_at;
            time.textContent = new Date(item.published_at).toLocaleString('ru-RU',{ day:'numeric', month:'short', hour:'2-digit', minute:'2-digit' });
            card.querySelector('.news-description').textContent = item.summary;
            const longText = item.kind !== 'post' && item.summary.length > 260;
            card.classList.toggle('text-card', longText);
            card.querySelector('.news-cover').hidden = longText;
            card.querySelector('[data-rss-cover]').hidden = item.kind === 'post';
            const campus = card.querySelector('[data-campus-cover]');
            campus.hidden = item.kind !== 'post';
            if (item.kind === 'post' && validCoverData(item.cover_data_url)) campus.src = item.cover_data_url;
            const safeLink = /^https?:\/\//i.test(item.link || '');
            const external = card.querySelector('.external-button'), source = card.querySelector('.source-link');
            card.querySelector('.news-footer').hidden = !longText || !safeLink;
            external.hidden = !safeLink;
            if (safeLink) source.href = external.href = item.link;
            const hideBtn=card.querySelector('.btn-hide'), edit=card.querySelector('.btn-edit');
            if(edit && item.kind === 'post' && item.editable) {
                edit.hidden=false; edit.href='editor.html?id='+encodeURIComponent(item.id);
                edit.setAttribute('aria-label', 'Редактировать «'+item.title+'»');
            }
            if(hideBtn) {
                if(item.kind==='post') {
                    hideBtn.classList.add('btn-hide-icon'); hideBtn.querySelector('img').hidden=false;
                    hideBtn.querySelector('span').hidden=true;
                    hideBtn.setAttribute('aria-label','Скрыть'); hideBtn.title='Скрыть публикацию';
                }
                hideBtn.addEventListener('click', () => hide(item));
            }
            grid.append(card);
        }
    }

    let revision = 0;
    async function refresh() {
        const requested = ++revision;
        const [items, hidden] = await Promise.all([loadNews('/news'), hiddenLink && requestApi('/news/hidden?limit=1')]);
        if (requested !== revision) return;
        news = items;
        hiddenTotal = hidden?.total || 0;
        render();
    }
    try {
        const feeds = await loadList('/news/sources');
        for (const source of feeds) {
            const name = source.title || 'RSS';
            names.set(source.id, name);
            const label = document.createElement('label'); label.className = 'source-option';
            const box = document.createElement('input'); box.type = 'checkbox'; box.name = 'source';
            box.defaultChecked = true; box.value = source.id;
            const avatar = document.createElement('span'); avatar.className = 'source-avatar';
            avatar.setAttribute('aria-hidden', 'true'); avatar.textContent = name.slice(0,1).toUpperCase();
            const text = document.createElement('span'); text.className = 'source-label'; text.textContent = text.title = name;
            const counter = document.createElement('span'); counter.className = 'count';
            counts.set(source.id, counter); label.append(box, avatar, text, counter); sourceList.append(label);
        }
        search.addEventListener('submit', e => e.preventDefault());
        search.addEventListener('input', render);
        filters.addEventListener('change', render);
        search.addEventListener('reset', () => setTimeout(render));
        filters.addEventListener('reset', () => {
            search.reset(); periods[0].checked = true; sort.selectedIndex = 0; setTimeout(render);
        });
        sort.addEventListener('change', render); periods.forEach(el => el.addEventListener('change', render));
        await refresh();
        const sync = () => refresh().catch(error => { info.textContent = error.message; });
        window.addEventListener('pageshow', e => { if (e.persisted) sync(); });
        document.addEventListener('visibilitychange', () => { if (!document.hidden) sync(); });
    } catch (error) { info.textContent = error.message; }
})();
