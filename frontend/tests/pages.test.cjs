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
        if (key === 'GET /api/v1/news/sources') return { json: [{ id: 5, title: 'Наука', url: 'https://example.org' }] };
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

test('Карточка и категории читают действительную запись в модальном окне', async t => {
    const items = [
        { ...article, kind:'rss', category:'external', source_title:'Личная лента' },
        { ...article, id:22, kind:'rss', category:'university', title:'Новость кафедры', source_id:7, source_title:'Кафедра' },
        { ...article, id:21, kind:'post', category:'university', title:'Пост модератора', source_id:null, source_title:'Новости университета' }
    ];
    const page = await setup(t, key => {
        if (key === 'GET /api/v1/news/sources') return { json: [{id:5,title:'Личная лента'},{id:7,title:'Кафедра'}] };
        if (key === 'GET /api/v1/news') return { json:{items, total:3} };
        if (key === 'GET /api/v1/news/posts/21') return { json:{...items[2],content_html:'<p>Настоящее содержание</p>'} };
        if (key === 'GET /api/v1/news/21') return { json:items[0] };
    }, {email:'reader@example.org',role:'user'});
    await page.goto(base + 'index.html');
    await page.getByRole('link',{name:'Пост модератора'}).waitFor();
    assert.deepEqual(await page.locator('.type-option .count').allTextContents(), ['3','2','1']);
    await page.locator('.type-option').nth(1).click();
    assert.equal(await page.locator('.news-card').count(), 2);
    const trigger = page.getByRole('link',{name:'Пост модератора'});
    await trigger.click();
    const modal = page.getByRole('dialog');
    await modal.getByText('Настоящее содержание').waitFor();
    assert.equal(await page.evaluate(() => document.querySelector('dialog').matches(':modal')),true);
    assert.equal(await modal.locator('.reader-primary-link').count(),0);
    await page.keyboard.press('Escape');
    await modal.waitFor({state:'detached'});
    assert.equal(await trigger.evaluate(el=>el===document.activeElement),true);
    await page.locator('.type-option').nth(2).click();
    await page.getByRole('link',{name:article.title}).click();
    await modal.getByRole('heading',{name:article.title}).waitFor();
    assert.equal(await modal.locator('.reader-primary-link').getAttribute('href'),article.link);
    await modal.getByRole('button',{name:'Закрыть',exact:true}).click();
    assert.equal(await modal.count(),0);
});

test('Предпросмотр несохранённой правки открывается поверх редактора и не сохраняет её', async t => {
    let saves = 0;
    const page = await setup(t, key => {
        if (key === 'GET /api/v1/posts/7') return {json:{ id:7,title:'Исходный', content_html:'<p>Старый текст</p>' }};
        if (key.startsWith('PATCH')) { saves++; return {json:{id:7}}; }
    });
    await page.goto(base+'editor.html?id=7');
    await page.getByText('Старый текст').waitFor();
    await page.fill('.editor-title','Не сохранён');
    await page.fill('.editor-text','Моя правка');
    await page.getByRole('button',{name:'Предпросмотр',exact:true}).click();
    const modal = page.getByRole('dialog');
    await modal.getByRole('heading',{name:'Не сохранён'}).waitFor();
    await modal.getByText('Моя правка',{exact:true}).waitFor();
    assert.equal(await modal.getByRole('button',{name:'Скопировать ссылку'}).count(),0);
    const bounds = await modal.boundingBox();
    const viewport = page.viewportSize();
    assert.ok(bounds.x > 0 && bounds.x+bounds.width <= viewport.width && bounds.y >= 0);
    await modal.getByRole('button',{name:'Закрыть окно'}).click();
    assert.equal(await page.inputValue('.editor-title'),'Не сохранён');
    assert.equal(saves,0);
});

test('Список собственных публикаций: статус, числа, пагинация',async t=>{
    const posts=Array.from({length:8},(_,id)=>({id:id+1,title:'Пост '+id,content_html:'<p>Текст</p>',published_at:id<7?'2026-12-25T14:00:00Z':null,created_at:'2026-12-25T14:00:00Z'}));
    const page=await setup(t,key=>key==='GET /api/v1/posts'?{json:posts}:undefined);
    await page.goto(base+'posts.html');await page.getByText('Все (8)',{exact:true}).waitFor();
    assert.equal(await page.locator('tbody tr').count(),6);
    await page.getByRole('button',{name:'2',exact:true}).click();assert.equal(await page.locator('tbody tr').count(),2);
    await page.getByText('Черновики (1)',{exact:true}).click();
    assert.equal(await page.locator('tbody tr').count(),1);
    assert.equal(await page.locator('.posts-status').innerText(),'Черновик');
    await page.getByText('Опубликовано (7)',{exact:true}).click();assert.equal(await page.locator('tbody tr').count(),6);
});

test('Чёрный список: необратимое удаление требует отдельного явного подтверждения',async t=>{
    let hidden=true,deletes=0;
    const page=await setup(t,key=>{
        if(key==='GET /api/v1/news/sources')return {json:[{id:5,title:'Наука',url:'https://example.org'}]};
        if(key==='GET /api/v1/news/hidden'){const items=hidden?[{...article,hidden_at:'2026-12-25T12:00:00Z'}]:[];return {json:{items,total:items.length}}}
        if(key==='DELETE /api/v1/news/21/permanent'){deletes++;hidden=false;return {status:204};}
    });
    await page.goto(base+'blacklist.html');await page.getByText(article.title).waitFor();
    await page.locator('.row-checkbox').check();await page.locator('#delete-permanent').click();
    assert(await page.isDisabled('#permanent-confirm'));await page.locator('#permanent-cancel').click();assert.equal(deletes,0);
    await page.locator('#delete-permanent').click();await page.locator('#permanent-confirm-check').check();await page.locator('#permanent-confirm').click();
    await page.getByText(article.title).waitFor({state:'detached'});assert.equal(deletes,1);
});

test('Длинные локализованные даты и статусы не выходят за ячейки на desktop/mobile',async t=>{
    const posts=[1,3,4,6,8,9].map((month,id)=>({
        id:id+1,title:'Проверка даты '+month+' с длинным заголовком публикации',content_html:'<p>Описание</p>',
        created_at:new Date(Date.UTC(2026,month,28,10)).toISOString(),
        published_at:id%2?'2026-12-26T12:00:00Z':null
    }));
    const page=await setup(t,key=>key==='GET /api/v1/posts'?{json:posts}:undefined);
    await page.goto(base+'posts.html');await page.locator('tbody tr').first().waitFor();
    for(const width of [1440,1280,1171,1024,880,800,390,320]){
        await page.setViewportSize({width,height:1024});
        const metrics=await page.evaluate(()=>{
            const rows=[...document.querySelectorAll('tbody tr')].map(tr=>{
                const t=tr.querySelector('time'), badge=tr.querySelector('.posts-status');
                const range=document.createRange(); range.selectNode(t.firstChild);
                const date=range.getBoundingClientRect(), status=badge.getBoundingClientRect();
                const dateCell=t.closest('td').getBoundingClientRect(), statusCell=badge.closest('td').getBoundingClientRect();
                return {gap:status.left-date.right,dateMargin:dateCell.right-date.right,statusMargin:statusCell.right-status.right};
            });
            return {width:innerWidth,scroll:document.documentElement.scrollWidth,gap:Math.min(...rows.map(r=>r.gap)),
                dateMargin:Math.min(...rows.map(r=>r.dateMargin)),statusMargin:Math.min(...rows.map(r=>r.statusMargin))};
        });
        assert.equal(metrics.scroll,metrics.width,JSON.stringify(metrics));
        assert.ok(metrics.gap>=8&&metrics.dateMargin>=4&&metrics.statusMargin>=4,JSON.stringify(metrics));
        console.log('POSTS_GEOMETRY',JSON.stringify(metrics));
    }
});

const savedEditorPost = { id: 73, title: 'Сохранённый заголовок', content_html: '<p>Сохранённый текст</p>' };
const coverPixel = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j3L0AAAAASUVORK5CYII=', 'base64');
async function waitForEditor(page, existing = true) {
    await page.goto(base + 'editor.html' + (existing ? '?id=73' : ''));
    if (existing) await page.getByText('Сохранённый текст', {exact:true}).waitFor();
    else await page.getByRole('button', {name:'Опубликовать',exact:true}).waitFor();
    await page.locator('.editor-title').click();
}
function editorApi(key) {
    if (key === 'GET /api/v1/posts/73') return {json:savedEditorPost};
    if (key === 'GET /api/v1/posts') return {json:[]};
}
function monitorUnload(page, accept = false) {
    const events = [];
    page.on('dialog', async d => {
        events.push(d.type());
        if (accept) await d.accept(); else await d.dismiss();
    });
    return events;
}

test('Редактор: назад предупреждает о несохранённом заголовке, отмена сохраняет его, возврат к исходному не предупреждает', async t => {
    const page = await setup(t, editorApi);
    const events = monitorUnload(page);
    await waitForEditor(page);
    await page.fill('.editor-title','Несохранённый заголовок');
    await page.getByRole('link',{name:'Назад к списку постов'}).click();
    assert.deepEqual(events,['beforeunload']);
    assert.equal(await page.inputValue('.editor-title'),'Несохранённый заголовок');
    assert.match(page.url(),/editor\.html\?id=73$/);
    await page.fill('.editor-title',savedEditorPost.title);
    await page.getByRole('link',{name:'Назад к списку постов'}).click();
    await page.waitForURL('**/posts.html');
    assert.deepEqual(events,['beforeunload']);
});

test('Редактор: несохранённый текст защищён при перезагрузке и предпросмотр не вызывает предупреждение', async t => {
    const page = await setup(t,editorApi);
    const events = monitorUnload(page);
    await waitForEditor(page);
    await page.fill('.editor-text','Несохранённый текст');
    await page.getByRole('button',{name:'Предпросмотр',exact:true}).click();
    await page.getByRole('dialog').getByText('Несохранённый текст',{exact:true}).waitFor();
    await page.keyboard.press('Escape');
    assert.deepEqual(events,[]);
    await page.evaluate(() => { location.reload(); });
    await page.waitForFunction(() => document.readyState === 'complete');
    assert.deepEqual(events,['beforeunload']);
    assert.equal(await page.innerText('.editor-text'),'Несохранённый текст');
});

test('Редактор: добавление или удаление обложки без правок текста защищено предупреждением', async t => {
    const page = await setup(t,editorApi);
    const events = monitorUnload(page);
    await waitForEditor(page);
    await page.locator('#cover-file').setInputFiles({name:'cover.png',mimeType:'image/png',buffer:coverPixel});
    await page.locator('.editor-cover.has-image').waitFor();
    await page.getByRole('link',{name:'Назад к списку постов'}).click();
    assert.deepEqual(events,['beforeunload']);
    assert.equal(await page.locator('.editor-cover.has-image').count(),1);
    await page.locator('[data-remove-cover]').click();
    await page.getByRole('link',{name:'Назад к списку постов'}).click();
    await page.waitForURL('**/posts.html');
    assert.deepEqual(events,['beforeunload']);

    const existing = await setup(t, key => key==='GET /api/v1/posts/73'
        ? {json:{...savedEditorPost,cover_data_url:'data:image/png;base64,'+coverPixel.toString('base64')}} : editorApi(key));
    const removeEvents=monitorUnload(existing);
    await waitForEditor(existing);
    await existing.locator('.editor-cover.has-image').waitFor();
    await existing.locator('[data-remove-cover]').click();
    await existing.getByRole('link',{name:'Назад к списку постов'}).click();
    assert.deepEqual(removeEvents,['beforeunload']);
    assert.equal(await existing.locator('.editor-cover.has-image').count(),0);
});

test('Редактор: форматирование без изменения текста требует подтверждения, согласие позволяет уйти', async t => {
    const page = await setup(t,editorApi);
    const events = monitorUnload(page,true);
    await waitForEditor(page);
    await page.locator('.editor-text').click();
    await page.keyboard.press('Control+a');
    await page.getByRole('button',{name:'Жирный',exact:true}).click();
    assert.match(await page.locator('.editor-text').evaluate(el=>el.innerHTML),/<b>|<strong>|font-weight/);
    await page.getByRole('link',{name:'Назад к списку постов'}).click();
    await page.waitForURL('**/posts.html');
    assert.deepEqual(events,['beforeunload']);
});

test('Редактор: сохранение и публикация снимают предупреждение только после успешного ответа', async t => {
    for (const action of ['Сохранить черновик','Опубликовать','Сохранить']) {
        let saves=0;
        const page = await setup(t, (key,req) => {
            if (key === 'GET /api/v1/posts') return {json:[]};
            if (key === 'POST /api/v1/posts') {
                saves++;
                assert.equal(req.postDataJSON().title,'Новый заголовок');
                return saves===1 ? {status:500} : {status:201,json:{id:73}};
            }
            return editorApi(key);
        },{role:action==='Сохранить'?'user':'admin',email:'test@example.org'});
        const events = monitorUnload(page);
        await page.goto(base+'editor.html');
        await page.getByRole('button',{name:action,exact:true}).waitFor();
        await page.locator('.editor-title').click();
        await page.fill('.editor-title','Новый заголовок');
        await page.getByRole('button',{name:action,exact:true}).click();
        assert.match(await page.innerText('#editor-info'),/Введите/);
        await page.getByRole('link',{name:'Назад к списку постов'}).click();
        assert.deepEqual(events,['beforeunload']);
        await page.fill('.editor-text','Новый текст');
        await page.getByRole('button',{name:action,exact:true}).click();
        await page.getByText(/не удалось/i).waitFor();
        await page.getByRole('link',{name:'Назад к списку постов'}).click();
        assert.deepEqual(events,['beforeunload','beforeunload']);
        assert.equal(await page.innerText('.editor-text'),'Новый текст');
        await page.getByRole('button',{name:action,exact:true}).click();
        await page.waitForURL('**/posts.html');
        assert.deepEqual(events,['beforeunload','beforeunload']);
        assert.equal(saves,2);
    }
});

test('Редактор: чистый загруженный и новый документ не показывают предупреждение', async t => {
    for(const existing of [true,false]) {
        const page=await setup(t,editorApi);
        const events=monitorUnload(page);
        await waitForEditor(page,existing);
        await page.getByRole('link',{name:'Назад к списку постов'}).click();
        await page.waitForURL('**/posts.html');
        assert.deepEqual(events,[]);
    }
});

test('Редактор: отмена закрытия вкладки с правками не уничтожает документ', async t => {
    const page=await setup(t,editorApi);
    const events=monitorUnload(page);
    await waitForEditor(page);
    await page.fill('.editor-title','Останусь в редакторе');
    // Playwright page.close can force-close Chromium without a native prompt.
    // CDP Page.close takes the normal tab close path and runs beforeunload.
    const cdp=await page.context().newCDPSession(page);
    await Promise.all([page.waitForEvent('dialog'),cdp.send('Page.close')]);
    assert.deepEqual(events,['beforeunload']);
    assert.equal(page.isClosed(),false);
    assert.equal(await page.inputValue('.editor-title'),'Останусь в редакторе');
});

test('Редактор: системная кнопка назад сохраняет документ при отмене предупреждения', async t => {
    const page=await setup(t,editorApi);
    const events=monitorUnload(page);
    await page.goto(base+'posts.html');
    await waitForEditor(page);
    await page.fill('.editor-title','Правка перед системным Назад');
    await Promise.all([page.waitForEvent('dialog'),page.evaluate(()=>history.back())]);
    assert.deepEqual(events,['beforeunload']);
    assert.equal(await page.inputValue('.editor-title'),'Правка перед системным Назад');
});
