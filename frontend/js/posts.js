(async () => {
    const info = document.querySelector('#posts-info');
    const search = document.querySelector('.posts-search input');
    const rows = document.querySelector('.posts-table tbody');
    const template = document.querySelector('#post-row');
    let posts = [];
    let deleting = false;

    async function removePost(post, button) {
        if (deleting || !confirm('Удалить пост «' + post.title + '»?')) return;
        deleting = button.disabled = true;
        try {
            await requestApi('/posts/' + post.id, 'DELETE');
            posts = posts.filter(item => item.id !== post.id);
            render();
        } catch (error) {
            info.textContent = error.message;
        } finally {
            deleting = button.disabled = false;
        }
    }

    function render() {
        const query = search.value.trim().toLowerCase();
        const matches = posts.filter(post => post.title.toLowerCase().includes(query));
        rows.replaceChildren();
        info.textContent = !posts.length ? 'Постов пока нет.' :
            matches.length ? 'Показано ' + matches.length + ' из ' + posts.length : 'Ничего не найдено.';
        for (const post of matches) {
            const row = template.content.firstElementChild.cloneNode(true);
            row.querySelector('.posts-row-title').textContent = post.title;
            // Изолированный шаблон позволяет получить текст без исполнения HTML.
            const body = document.createElement('template');
            body.innerHTML = post.content_html;
            row.querySelector('.posts-row-description').textContent = body.content.textContent.slice(0, 100);
            const date = post.updated_at || post.created_at;
            row.querySelector('time').textContent = date ? new Date(date).toLocaleString('ru-RU') : '—';
            const edit = row.querySelector('a');
            edit.href = 'editor.html?id=' + post.id;
            edit.setAttribute('aria-label', 'Редактировать пост «' + post.title + '»');
            const remove = row.querySelector('.posts-delete');
            remove.setAttribute('aria-label', 'Удалить пост «' + post.title + '»');
            remove.addEventListener('click', () => removePost(post, remove));
            rows.append(row);
        }
    }

    try {
        posts = await loadList('/posts');
        search.addEventListener('input', render);
        render();
    } catch (error) {
        info.textContent = error.message;
    }
})();
