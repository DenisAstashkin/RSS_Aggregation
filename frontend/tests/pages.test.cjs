// Запуск из frontend с playwright-core и установленным Edge — node --test
const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { chromium } = require('playwright-core');
let browser;
before(async () => { browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || 'msedge' }); });
after(() => browser?.close());

const base = 'http://127.0.0.1/';
async function setup(t, respond, profile = { role: 'admin', email: 'test@example.org' }) {
    const page = await browser.newPage();
    page.setDefaultTimeout(2500);
    t.after(() => page.close());
    await page.addInitScript(() => {
        if (!sessionStorage.getItem('initialized')) {
            sessionStorage.setItem('initialized', '1');
            sessionStorage.setItem('rss_token', 'test');
        }
    });
    await page.route('**/*', route => {
        const req = route.request();
        const url = new URL(req.url());
        if (url.origin !== new URL(base).origin) return route.abort();
        if (!url.pathname.startsWith('/api/')) return route.fulfill({ path: path.join(__dirname, '..', url.pathname) });
        if (req.headers().authorization !== 'Bearer test') return route.fulfill({ status: 401 });
        if (url.pathname === '/api/v1/users/me') return profile
            ? route.fulfill({ json: profile }) : route.fulfill({ status: 503 });
        const result = respond(req.method() + ' ' + url.pathname, req, url);
        return route.fulfill(result || { status: 404 });
    });
    return page;
}

for (const name of ['sources', 'error-503-auth', 'posts', 'blacklist', 'moderator']) {
    test('Выход очищает оба хранилища — ' + name, async t => {
        const page = await setup(t, () => ({ json: [] }), name === 'error-503-auth' ? null : undefined);
        await page.goto(base + name + '.html');
        await page.evaluate(() => localStorage.setItem('rss_token', 'test'));
        await page.getByRole('link', { name: /^Выйти/ }).or(page.getByRole('button', { name: /^Выйти/ })).click();
        await page.waitForURL('**/login.html');
        assert.equal(await page.evaluate(() => localStorage.getItem('rss_token') || sessionStorage.getItem('rss_token')), null);
        await page.goto(base + 'posts.html');
        await page.waitForURL('**/login.html');
    });
}

test('Профиль соответствует текущей учётной записи', async t => {
    for (const admin of [false, true]) {
        const email = admin ? 'admin@example.org' : 'ivan.petrov@example.org';
        const page = await setup(t, () => ({ json: [] }), { email, role: admin ? 'admin' : 'user' });
        for (const name of ['sources', 'posts', 'error-503-auth', ...(admin ? ['moderator', 'blacklist'] : [])]) {
            await page.goto(base + name + '.html');
            await page.getByText(email, { exact: true }).waitFor();
            assert.equal(await page.innerText('[data-user-role]'), admin ? 'Модератор' : 'Читатель');
            assert.equal(await page.innerText('[data-user-avatar]'), admin ? 'AD' : 'IP');
            for (const link of await page.locator('[data-admin-only]').all()) {
                assert.equal(await link.isVisible(), admin);
            }
        }
    }
});

test('На телефоне фильтры помещаются и доступны', async t => {
    const page = await setup(t, () => ({ json: [] }), { email: 'user@example.org', role: 'user' });
    await page.goto(base + 'index.html');
    await page.waitForSelector('.auth-user-email');
    for (const width of [390, 320, 360, 430, 520]) {
        await page.setViewportSize({ width, height: 844 });
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
        await page.locator('.periods label').last().click();
        assert.ok(await page.isChecked('.periods label:last-child input'));
    }
    await page.click('.auth-user .login-button');
    await page.waitForSelector('.login-button:not([data-logout])');
    assert.equal(await page.evaluate(() => sessionStorage.getItem('rss_token')), null);
});

test('Подсказка в редакторе исчезает после заполнения обоих полей', async t => {
    const page = await setup(t, () => {});
    await page.goto(base + 'editor.html');
    await page.click('.editor-button-primary');
    await page.fill('.editor-title', 'Заголовок');
    assert.match(await page.innerText('#editor-info'), /Введите/);
    await page.fill('.editor-text', 'Текст');
    assert.equal(await page.innerText('#editor-info'), '');
});

test('Создание, загрузка, редактирование и удаление своего поста', async t => {
    let post;
    const page = await setup(t, (key, req) => {
        if (key === 'POST /api/v1/posts') {
            post = { ...req.postDataJSON(), id: 37, created_at: null, updated_at: null };
            return { status: 201, json: post };
        }
        if (key === 'GET /api/v1/posts') return { json: post ? [post] : [] };
        if (key === 'GET /api/v1/posts/37') return { json: post };
        if (key === 'PATCH /api/v1/posts/37') return { json: Object.assign(post, req.postDataJSON()) };
        if (key === 'DELETE /api/v1/posts/37') { post = null; return { status: 204 }; }
    });
    await page.goto(base + 'editor.html');
    await page.fill('.editor-title', 'Первый пост');
    await page.fill('.editor-text', 'Мой текст');
    await page.click('.editor-button-primary');
    await page.waitForURL('**/posts.html');
    await page.getByText('Первый пост', { exact: true }).waitFor();
    assert.match(post.content_html, /Мой текст/);
    await page.click('.posts-row-actions a');
    await page.waitForURL('**/editor.html?id=37');
    await page.getByText('Мой текст').waitFor();
    assert.equal(await page.inputValue('.editor-title'), 'Первый пост');
    await page.fill('.editor-title', 'Новый заголовок');
    await page.click('.editor-button-primary');
    await page.waitForURL('**/posts.html');
    await page.getByText('Новый заголовок', { exact: true }).waitFor();
    page.once('dialog', d => d.accept());
    await page.click('.posts-delete');
    await page.waitForSelector('tbody tr', { state: 'detached' });
    assert.equal(post, null);
});

test('Ошибка создания оставляет текст в редакторе', async t => {
    const page = await setup(t, () => ({ status: 500 }));
    await page.goto(base + 'editor.html');
    await page.fill('.editor-title', 'Заголовок');
    await page.fill('.editor-text', 'Сохранить текст');
    await page.click('.editor-button-primary');
    await page.getByText(/не удалось/i).waitFor();
    assert.equal(await page.innerText('.editor-text'), 'Сохранить текст');
    await page.fill('.editor-title', 'Уточнённый заголовок');
    assert.match(await page.innerText('#editor-info'), /не удалось/i);
    assert.equal(await page.isEnabled('.editor-button-primary'), true);
});

const article = {
    id: 21, source_id: 5, title: 'Научный семинар', summary: 'Начало в 12 часов',
    link: 'https://example.org/article', external_id: 'a', published_at: '2026-10-10T12:00:00Z',
    created_at: '2026-10-10T12:10:00Z'
};

test('Новость скрывается и восстанавливается по id через чёрный список', async t => {
    let hidden = false;
    const page = await setup(t, key => {
        if (key === 'GET /api/v1/sources') return { json: [{ id: 5, title: 'Наука', url: 'https://example.org' }] };
        if (key === 'POST /api/v1/news/21/hide') { hidden = true; return { status: 204 }; }
        if (key === 'DELETE /api/v1/news/21/hide') { hidden = false; return { status: 204 }; }
        if (key === 'GET /api/v1/news' || key === 'GET /api/v1/news/hidden') {
            const items = hidden === key.endsWith('hidden') ? [article] : [];
            return { json: { items, total: items.length, limit: 100, offset: 0 } };
        }
    });
    page.on('dialog', d => d.accept());
    await page.goto(base + 'moderator.html');
    await page.getByText(article.title).waitFor();
    await page.click('.btn-hide');
    await page.getByText(article.title).waitFor({ state: 'detached' });
    assert.equal(hidden, true);
    await page.goto(base + 'blacklist.html');
    await page.getByText(article.title).waitFor();
    await page.click('tbody button');
    await page.getByText(article.title).waitFor({ state: 'detached' });
    assert.equal(hidden, false);
    await page.goto(base + 'moderator.html');
    await page.getByText(article.title).waitFor();
});

test('Ошибка загрузки ленты не показывает демонстрационные новости', async t => {
    const page = await setup(t, () => ({ status: 500 }));
    await page.goto(base + 'moderator.html');
    await page.getByText(/не удалось/i).waitFor();
    assert.equal(await page.locator('.news-card').count(), 0);
});
