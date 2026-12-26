// Для поиска по нескольким источникам собираем все страницы, включая скрытые только на странице списка.
async function loadNews(path) {
    const results = [];
    do {
        const page = await requestApi(path + '?limit=100&offset=' + results.length);
        if (!Array.isArray(page.items)) throw new Error('Не удалось прочитать новости.');
        results.push(...page.items);
        if (!page.items.length || results.length >= page.total) return results;
    } while (true);
}

function setNewsLink(link, article) {
    link.textContent = article.title;
    if (/^https?:\/\//i.test(article.link)) link.href = article.link;
}

function newsPath(item) {
    return '/news/' + (item.kind === 'post' ? 'posts/' : '') + encodeURIComponent(item.id);
}
