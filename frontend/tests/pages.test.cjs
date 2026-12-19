// Запуск из frontend с playwright-core и установленным Edge — node --test
const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { chromium } = require('playwright-core');
let browser;
before(async () => { browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || 'msedge' }); });
after(() => browser?.close());

const base = 'http://127.0.0.1/';
async function setup(t, respond) {
    const page = await browser.newPage();
    page.setDefaultTimeout(2500);
    t.after(() => page.close());
    await page.addInitScript(() => sessionStorage.setItem('rss_token', 'test'));
    await page.route('**/*', route => {
        const req = route.request();
        const url = new URL(req.url());
        if (url.origin !== new URL(base).origin) return route.abort();
        if (!url.pathname.startsWith('/api/')) return route.fulfill({ path: path.join(__dirname, '..', url.pathname) });
        if (req.headers().authorization !== 'Bearer test') return route.fulfill({ status: 401 });
        if (url.pathname === '/api/v1/users/me') return route.fulfill({ json: { role: 'admin', email: 'test@example.org' } });
        const result = respond(req.method() + ' ' + url.pathname, req, url);
        return route.fulfill(result || { status: 404 });
    });
    return page;
}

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
    assert.equal(await page.isEnabled('.editor-button-primary'), true);
});
