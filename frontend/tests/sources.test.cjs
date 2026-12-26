// Из frontend: npm install --no-save playwright-core && node --test
const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { chromium } = require('playwright-core');

let browser;
before(async () => {
    browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || 'msedge' });
});
after(() => browser?.close());

// Открываем настоящую страницу, заменяя только ответы API без записи в базу.
async function openSources(t, data, status = 200, onCreate) {
    const page = await browser.newPage();
    t.after(() => page.close());
    await page.addInitScript(() => sessionStorage.setItem('rss_token', 'test'));
    await page.route('**/*', route => {
        const request = route.request();
        const url = new URL(request.url());
        if (url.origin !== 'http://127.0.0.1') return route.abort();
        if (url.pathname === '/api/v1/users/me') return route.fulfill({ json: { role: 'admin' } });
        if (url.pathname === '/api/v1/sources/preview') return route.fulfill({json:{total:2,headlines:['Проверенная новость','Вторая запись']}});
        if (url.pathname === '/api/v1/sources') {
            if (request.headers().authorization !== 'Bearer test') {
                return route.fulfill({ status: 401 });
            }
            if (request.method() === 'POST' && onCreate) return onCreate(route);
            if (request.method() !== 'GET') return route.fulfill({ status: 405 });
            const skip = Number(url.searchParams.get('skip'));
            const limit = Number(url.searchParams.get('limit') || 50);
            return route.fulfill({ status, json: Array.isArray(data) ? data.slice(skip, skip + limit) : data });
        }
        if (url.pathname.startsWith('/api/')) return route.fulfill({ status: 404 });
        return route.fulfill({ path: path.join(__dirname, '..', url.pathname) });
    });
    await page.goto('http://127.0.0.1/sources.html', { waitUntil: 'networkidle', timeout: 8000 });
    return page;
}

test('Пустой ответ убирает демонстрационные строки', async t => {
    const page = await openSources(t, []);
    assert.equal(await page.locator('#source-rows tr').count(), 0);
    assert.equal(await page.innerText('#source-count'), '0');
    assert.match(await page.innerText('#empty-sources'), /нет добавленных/i);
});

test('Загружаются все страницы, поиск работает и без названия или даты', async t => {
    const data = Array.from({ length: 101 }, (_, id) => ({
        id: id + 1, title: 'Лента ' + id, url: 'https://example.org/' + id,
        status: 'active', last_parsed_at: '2026-12-01T10:00:00Z', created_at: '2026-11-30T10:00:00Z'
    }));
    Object.assign(data[100], { title: null, status: 'disabled', last_parsed_at: null });
    const page = await openSources(t, data);
    assert.equal(await page.locator('#source-rows tr').count(), 6);
    assert.equal(await page.innerText('#source-count'), '101');
    await page.getByRole('button',{name:'2',exact:true}).click();
    assert.equal(await page.locator('.sources-name').first().innerText(),'Лента 6');
    await page.getByRole('button',{name:'1',exact:true}).click();
    assert.equal(await page.locator('.sources-name').first().innerText(), 'Лента 0');
    assert.match(await page.locator('.sources-clock').first().innerText(), /14:00/);
    await page.fill('#source-search', 'org/100');
    assert.equal(await page.innerText('.sources-name'), 'https://example.org/100');
    assert.equal(await page.innerText('.sources-status'), 'Отключён');
    assert.equal(await page.innerText('.sources-time'), '—');
});

test('При ошибке сервера видна ошибка загрузки вместо пустого списка', async t => {
    const page = await openSources(t, { detail: 'Unavailable' }, 503);
    assert.match(await page.innerText('#source-message'), /не удалось/i);
    assert.equal(await page.isVisible('#empty-sources'), false);
});

const feed = {
    id: 47, title: 'Наука', url: 'https://example.org/science', status: 'active',
    last_parsed_at: null, created_at: '2026-12-14T18:00:00Z'
};

test('Отмена сохраняет источник и не отправляет DELETE', async t => {
    const page = await openSources(t, [feed]);
    const deletes = [];
    page.on('request', request => {
        if (request.method() === 'DELETE') deletes.push(request.url());
    });
    await page.click('[data-action="delete"]');
    assert.match(await page.innerText('#delete-message'), /новост/i);
    await page.click('#delete-dialog [data-close]');
    assert.equal(await page.innerText('.sources-name'), feed.title);
    assert.deepEqual(deletes, []);
});

test('Один DELETE по id выбранной строки, список меняется только после 204', async t => {
    const other = { ...feed, id: 19, title: 'Спорт', url: 'https://example.org/sport' };
    const page = await openSources(t, [other, feed]);
    const requests = [];
    const { promise, resolve } = Promise.withResolvers();
    await page.route('**/api/v1/sources/*', async route => {
        requests.push(route.request());
        await promise;
        await route.fulfill({ status: 204 });
    });
    await page.getByRole('button', { name: 'Удалить источник «Наука»' }).click();
    await page.locator('#confirm-delete').evaluate(button => {
        button.click();
        button.click();
    });
    try {
        assert.equal(await page.innerText('#source-count'), '2');
        assert.equal(await page.isDisabled('#confirm-delete'), true);
    } finally {
        resolve();
    }
    await page.waitForSelector('#delete-dialog', { state: 'hidden', timeout: 2500 });
    assert.equal(requests.length, 1);
    assert.equal(requests[0].method(), 'DELETE');
    assert.equal(new URL(requests[0].url()).pathname, '/api/v1/sources/47');
    assert.equal(requests[0].headers().authorization, 'Bearer test');
    assert.equal(requests[0].postData(), null);
    assert.equal(await page.innerText('.sources-name'), 'Спорт');
    assert.equal(await page.innerText('#source-count'), '1');
});

for (const status of [404, 500, 'offline']) {
    test(`Ошибка DELETE ${status} сохраняет строку и позволяет закрыть окно`, async t => {
        const page = await openSources(t, [feed]);
        await page.route('**/api/v1/sources/47', route =>
            status === 'offline' ? route.abort() : route.fulfill({ status }));
        await page.click('[data-action="delete"]');
        await page.click('#confirm-delete');
        await page.locator('#confirm-delete:enabled').waitFor({ state: 'attached', timeout: 2500 });
        assert.equal(await page.isVisible('#delete-dialog'), true);
        assert.match(await page.innerText('#delete-error'), /не найден|не удалось/i);
        await page.click('#delete-dialog [data-close]');
        assert.equal(await page.innerText('.sources-name'), 'Наука');
    });
}

async function fillSource(page) {
    await page.click('#add-source');
    await page.fill('#source-name', '  Новости  ');
    await page.fill('#source-url', 'https://example.org/rss');
    await page.click('#check-source');
    await page.locator('#save-source:enabled').waitFor();
    assert.match(await page.innerText('#source-preview'),/Проверенная новость/);
}

test('Сохранение отправляет один POST и показывает запись из ответа сервера', async t => {
    const requests = [];
    const page = await openSources(t, [], 200, route => {
        requests.push(route.request());
        return route.fulfill({ status: 201, json: {
            id: 7, title: 'Новости', url: 'https://example.org/rss', status: 'active',
            last_parsed_at: null, created_at: '2026-12-14T18:00:00Z'
        } });
    });
    await fillSource(page);
    await page.locator('#source-form').evaluate(form => {
        form.requestSubmit();
        form.requestSubmit();
    });
    await page.waitForSelector('#source-dialog', { state: 'hidden', timeout: 2500 });
    assert.equal(requests.length, 1);
    assert.match(requests[0].headers()['content-type'], /application\/json/);
    assert.deepEqual(requests[0].postDataJSON(), { title: 'Новости', url: 'https://example.org/rss' });
    assert.equal(await page.innerText('.sources-name'), 'Новости');
    assert.equal(await page.innerText('.sources-time'), '—');
    assert.equal(await page.innerText('#source-count'), '1');
});

for (const [status, expected] of [[409, /уже/i], [422, /RSS/i], [502, /недоступ/i]]) {
    test(`Ошибка POST ${status} сохраняет ввод и не добавляет строку`, async t => {
        const page = await openSources(t, [], 200, route => route.fulfill({ status, json: {} }));
        await fillSource(page);
        await page.click('#save-source');
        await page.locator('#save-source:enabled').waitFor({ state: 'attached', timeout: 2500 });
        assert.equal(await page.isVisible('#source-dialog'), true);
        assert.match(await page.innerText('#check-message'), expected);
        assert.equal(await page.inputValue('#source-url'), 'https://example.org/rss');
        assert.equal(await page.isEnabled('#save-source'), true);
        assert.equal(await page.innerText('#source-count'), '0');
    });
}

test('Редактирование отправляет PATCH с названием и статусом, ошибка сохраняет строку', async t => {
    const page = await openSources(t, [feed]);
    let body;
    await page.route('**/api/v1/sources/47', route => {
        const req = route.request();
        if (req.method() !== 'PATCH' || req.headers().authorization !== 'Bearer test') {
            return route.fulfill({ status: 401 });
        }
        body = req.postDataJSON();
        return route.fulfill({ json: { ...feed, ...body } });
    });
    await page.click('[data-action="edit"]', { timeout: 2500 });
    await page.fill('#edit-name', 'Новое название');
    await page.selectOption('#edit-status', 'disabled');
    await page.click('#edit-form [type=submit]');
    await page.waitForSelector('#edit-dialog', { state: 'hidden', timeout: 2500 });
    assert.deepEqual(body, { title: 'Новое название', status: 'disabled' });
    assert.equal(await page.innerText('.sources-name'), body.title);
    assert.equal(await page.innerText('.sources-status'), 'Отключён');
    await page.route('**/api/v1/sources/47', route => route.fulfill({ status: 500 }));
    await page.click('[data-action="edit"]');
    await page.selectOption('#edit-status', 'active');
    await page.click('#edit-form [type=submit]');
    await page.locator('#edit-error').getByText(/не удалось/i).waitFor({ timeout: 2500 });
    assert.equal(await page.innerText('.sources-status'), 'Отключён');
});

test('Нечитаемый RSS не включает сохранение; смена URL сбрасывает проверку',async t=>{
    const page=await openSources(t,[]);
    await page.route('**/api/v1/sources/preview',route=>route.fulfill({status:422}));
    await page.click('#add-source');await page.fill('#source-name','Лента');await page.fill('#source-url','https://example.org/invalid');
    await page.click('#check-source');await page.getByText(/Не удалось прочитать RSS/).waitFor();
    assert(await page.isDisabled('#save-source'));
    await page.unroute('**/api/v1/sources/preview');
    await page.fill('#source-url','https://example.org/rss');await page.click('#check-source');
    await page.locator('#save-source:enabled').waitFor();
    await page.fill('#source-url','https://example.org/changed');
    assert(await page.isDisabled('#save-source'));
});

test('Обновление одного/всех активных источников обращается к API воркера',async t=>{
    const other={...feed,id:50,title:'Вторая',url:'https://example.org/second',status:'disabled'};
    const page=await openSources(t,[feed,other]);const ids=[];
    await page.route('**/api/v1/sources/*/refresh',route=>{
        ids.push(new URL(route.request().url()).pathname);
        return route.fulfill({json:{id:47,result:'ok',new_items:2}});
    });
    await page.getByRole('button',{name:'Обновить сейчас «Наука»'}).click();
    await page.getByText(/Новых новостей: 2/).waitFor();
    await page.getByRole('button',{name:'Обновить все ленты'}).click();
    await page.getByText(/Новых новостей: 2/).waitFor();
    assert.deepEqual(ids,['/api/v1/sources/47/refresh','/api/v1/sources/47/refresh']);
});
