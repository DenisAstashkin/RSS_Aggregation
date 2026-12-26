(async () => {
    const query = new URLSearchParams(location.search);
    const id = query.get('id'), kind = query.get('kind') || (location.pathname.endsWith('university-post-preview.html') ? 'post' : 'rss');
    const target = query.get('from') === 'moderator' ? 'moderator.html' : 'index.html';
    const status = document.querySelector('.reader-entry-status');
    try {
        if (!/^[1-9][0-9]*$/.test(id) || !['rss','post'].includes(kind)) throw new Error('Выберите новость в ленте.');
        const item = await requestApi(newsPath({ kind, id }));
        openReaderModal(item, { onClose: () => location.replace(target) });
    } catch (err) {
        status.textContent = err.message + ' ';
        const back = document.createElement('a'); back.href = target; back.textContent = 'К ленте новостей';
        status.append(back);
    }
})();
