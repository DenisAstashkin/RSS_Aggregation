let sources = [];

const rows = document.querySelector('#source-rows');
const rowTemplate = document.querySelector('#source-row');
const search = document.querySelector('#source-search');
const count = document.querySelector('#source-count');
const empty = document.querySelector('#empty-sources');
const message = document.querySelector('#source-message');
const refreshAll = document.querySelector('#refresh-all');
const addButton = document.querySelector('#add-source');

const sourceDialog = document.querySelector('#source-dialog');
const form = document.querySelector('#source-form');
const sourceName = document.querySelector('#source-name');
const sourceUrl = document.querySelector('#source-url');
const save = document.querySelector('#save-source');
const checkMessage = document.querySelector('#check-message');
const deleteDialog = document.querySelector('#delete-dialog');
const deleteMessage = document.querySelector('#delete-message');
const deleteError = document.querySelector('#delete-error');
const confirmDelete = document.querySelector('#confirm-delete');
const cancelDelete = deleteDialog.querySelector('[data-close]');
let sourceToDelete;
let checkedUrl = '';
let pageNumber=1, checkRevision=0, refreshing=false;
const pageSize=6;
const preview=document.querySelector('#source-preview');
const checkButton=document.querySelector('#check-source');
const sourceDescription=document.querySelector('#source-description');
const editDescription=document.querySelector('#edit-description');
const fmtTime=new Intl.DateTimeFormat('ru-RU',{hour:'2-digit',minute:'2-digit',timeZone:'Europe/Samara'});

const dateFormat = new Intl.DateTimeFormat('ru-RU', {
    day: '2-digit', month: 'short', year: 'numeric',
    timeZone: 'Europe/Samara'
});

// GET и POST возвращают одинаковые поля источника.
function toSource({ id, title, url, last_parsed_at, status, description="", last_poll_failed=false }) {
    return { id, name: title || url, url, updated: last_parsed_at, status, description, failed:last_poll_failed };
}

async function loadSources() {
    if (!Auth.token) return; // Перенаправление на вход выполняет initAuthUi.
    search.disabled = addButton.disabled = refreshAll.disabled = true;
    rows.setAttribute('aria-busy', 'true');
    rows.inert = true;
    message.textContent = 'Загружаем источники…';

    try {
        // API отдаёт максимум 100 записей за запрос. Показываем только полный список.
        const limit = 100;
        const items = [];
        while (true) {
            const response = await fetch(`/api/v1/sources?skip=${items.length}&limit=${limit}`, {
                method: 'GET',
                headers: { Authorization: 'Bearer ' + Auth.token }
            });
            if (response.status === 401) {
                Auth.logout();
                return;
            }
            if (!response.ok) throw new Error('HTTP ' + response.status);

            const page = await response.json();
            if (!Array.isArray(page)) throw new Error('Ожидался список источников');
            items.push(...page);
            if (page.length < limit) break;
        }

        // Сохраняем имена полей, с которыми уже работают таблица и поиск.
        sources = items.map(toSource);
        renderSources();
        search.disabled = addButton.disabled = false;
        message.textContent = '';
        console.info('Загружено RSS-источников:', sources.length);
    } catch (error) {
        console.error('Ошибка загрузки RSS-источников', error);
        message.textContent = 'Не удалось загрузить источники. Обновите страницу.';
    } finally {
        rows.removeAttribute('aria-busy');
        rows.inert = refreshAll.disabled = false;
    }
}

function renderSources(focusSource) {
    const query = search.value.trim().toLowerCase();
    const visibleSources = sources.filter(({ name, url }) =>
        name.toLowerCase().includes(query) || url.toLowerCase().includes(query)
    );

    const pages=Math.max(1,Math.ceil(visibleSources.length/pageSize));
    pageNumber=Math.min(pageNumber,pages);
    const start=(pageNumber-1)*pageSize;
    rows.replaceChildren();
    for (const source of visibleSources.slice(start,start+pageSize)) {
        const row = rowTemplate.content.firstElementChild.cloneNode(true);
        row.querySelector('.sources-name').textContent = source.name;
        row.querySelector('.sources-description').textContent=source.description;

        const link = row.querySelector('.sources-url');
        link.href = source.url;
        link.title = source.url;
        link.textContent = source.url;

        const date = row.querySelector('.sources-time');
        if (source.updated) {
            date.dateTime = source.updated;
            date.textContent = dateFormat.format(new Date(source.updated));
            row.querySelector(".sources-clock").textContent=fmtTime.format(new Date(source.updated));
        } else {
            date.textContent = '—';
        }

        const status = row.querySelector('.sources-status');
        if (source.status === 'disabled') {
            status.textContent = 'Отключён';
        } else if (source.status === 'active' && !source.failed) {
            status.textContent = 'Активен';
            status.classList.add('sources-active');
        } else {
            status.textContent = 'Ошибка';
            status.classList.add('sources-error');
        }

        const refresh=row.querySelector('[data-action="refresh"]');
        refresh.disabled=source.status==='disabled';
        refresh.setAttribute('aria-label','Обновить сейчас «'+source.name+'»');
        refresh.addEventListener('click',()=>refreshFeeds([source]));
        const edit = row.querySelector('[data-action="edit"]');
        edit.setAttribute('aria-label', 'Изменить источник «' + source.name + '»');
        edit.addEventListener('click', () => {
            editing = source;
            editName.value = source.name;
            editDescription.value=source.description;
            editStatus.value = source.status;
            editError.textContent = '';
            editDialog.showModal();
        });

        const remove = row.querySelector('[data-action="delete"]');
        remove.setAttribute('aria-label', 'Удалить источник «' + source.name + '»');
        remove.addEventListener('click', () => {
            sourceToDelete = source;
            deleteError.textContent = '';
            deleteMessage.textContent = 'Источник «' + source.name + '» и его новости будут удалены. Отменить это действие нельзя.';
            deleteDialog.showModal();
        });

        rows.append(row);
        if (source === focusSource) edit.focus();
    }

    count.textContent = sources.length;
    document.querySelector('#sources-total').textContent='Показано '+(visibleSources.length?start+1:0)+'–'+Math.min(start+pageSize,visibleSources.length)+' из '+visibleSources.length+' источников';
    renderPager(document.querySelector('#sources-pager'),pages,pageNumber,n=>{pageNumber=n;renderSources();});

    empty.hidden = visibleSources.length > 0;
    empty.textContent = sources.length ? 'По вашему запросу ничего не найдено.' : 'Нет добавленных источников.';
}

function resetCheck() {
    checkedUrl = ''; checkRevision++; checkButton.disabled=false; preview.hidden=true;
    preview.querySelector('ul').replaceChildren();
    save.disabled = true;
    checkMessage.textContent = '';
    sourceUrl.setCustomValidity('');
}

async function checkUrl() {
    resetCheck();
    if (!sourceUrl.reportValidity()) return;
    let url;
    try{url=new URL(sourceUrl.value);}catch{return;}
    if(sources.some(source=>{try{return new URL(source.url).href===url.href;}catch{return false;}})){
        sourceUrl.setCustomValidity('Этот источник уже подключён.'); sourceUrl.reportValidity(); return;
    }
    const revision=checkRevision;
    checkButton.disabled=true; checkMessage.textContent='Проверяем RSS/Atom на сервере…';
    try {
        const result=await requestApi('/sources/preview','POST',{url:url.href});
        if(revision!==checkRevision||!sourceDialog.open)return;
        if(!Array.isArray(result.headlines))throw new Error('Некорректный ответ сервера');
        const list=preview.querySelector('ul');
        for(const headline of result.headlines){const li=document.createElement('li');li.textContent=headline;list.append(li);}
        if(!result.headlines.length){const li=document.createElement('li');li.textContent='Лента корректна, пока нет новостей.';list.append(li);}
        preview.hidden=false;
        checkedUrl=url.href; save.disabled=false;
        checkMessage.textContent='Лента доступна. Найдено записей: '+result.total+'.';
    }catch(error){
        if(revision===checkRevision && sourceDialog.open)checkMessage.textContent='Не удалось прочитать RSS/Atom-ленту. Проверьте адрес.';
    }finally{if(revision===checkRevision)checkButton.disabled=false;}
}
async function refreshFeeds(selected){
    if(refreshing)return;
    const active=selected.filter(s=>s.status!=='disabled');
    if(!active.length){message.textContent='Нет активных лент для обновления.';return;}
    refreshing=true;rows.inert=true;refreshAll.disabled=addButton.disabled=search.disabled=true;
    let done=0,added=0,failed=0,busy=0;
    try{
        // Up to three independent network requests at a time; every result is real worker output.
        for(let i=0;i<active.length;i+=3){
            message.textContent='Обновляем ленты: '+done+' из '+active.length+'…';
            const results=await Promise.all(active.slice(i,i+3).map(async s=>{
                try{return await requestApi('/sources/'+s.id+'/refresh','POST');}
                catch{return {result:'error',new_items:0};}
            }));
            for(const r of results){done++;added+=r.new_items||0;if(r.result==='error')failed++;if(r.result==='busy')busy++;}
        }
        await loadSources();
        message.textContent='Обновлено: '+(done-failed-busy)+' из '+active.length+'. Новых новостей: '+added+
            (failed?'. Ошибок: '+failed:'')+(busy?'. Уже обновляются: '+busy:'')+'.';
    } finally {refreshing=false;rows.inert=false;refreshAll.disabled=addButton.disabled=search.disabled=false;}
}
search.addEventListener('input',()=>{pageNumber=1;renderSources();});
refreshAll.addEventListener('click',()=>refreshFeeds(sources));
sourceDialog.addEventListener('close',()=>resetCheck());

const editDialog = document.querySelector('#edit-dialog');
const editForm = document.querySelector('#edit-form');
const editName = document.querySelector('#edit-name');
const editStatus = document.querySelector('#edit-status');
const editError = document.querySelector('#edit-error');
let editing;

editDialog.addEventListener('cancel', event => {
    if (editForm.inert) event.preventDefault();
});

editForm.addEventListener('submit', async event => {
    event.preventDefault();
    if (!editing || editForm.inert) return;
    const title = editName.value.trim();
    if (!title) {
        editError.textContent = 'Введите название.';
        return;
    }
    // Отправляем только изменённые поля, чтобы не перезаписать остальные.
    const changes = {};
    if (title !== editing.name) changes.title = title;
    if (editDescription.value.trim() !== editing.description) changes.description = editDescription.value.trim();
    if (editStatus.value !== editing.status) changes.status = editStatus.value;
    if (!Object.keys(changes).length) {
        editDialog.close();
        return;
    }
    editForm.inert = true;
    editError.textContent = 'Сохраняем…';
    try {
        const response = await fetch('/api/v1/sources/' + editing.id, {
            method: 'PATCH',
            headers: { Authorization: 'Bearer ' + Auth.token, 'Content-Type': 'application/json' },
            body: JSON.stringify(changes),
            signal: AbortSignal.timeout(15000)
        });
        if (response.status === 401) return Auth.logout();
        if (!response.ok) throw new Error('HTTP ' + response.status);
        Object.assign(editing, toSource(await response.json()));
        console.info('Изменён RSS-источник:', editing.id);
        editDialog.close();
        renderSources(editing);
        message.textContent = 'Источник обновлён.';
    } catch (error) {
        console.error('Ошибка изменения источника', error);
        editError.textContent = 'Не удалось подтвердить изменение. Обновите список.';
    } finally {
        editForm.inert = false;
    }
});

addButton.addEventListener('click', () => {
    form.reset();
    sourceName.setCustomValidity('');
    resetCheck();
    sourceDialog.showModal();
});

for (const button of document.querySelectorAll('[data-close]')) {
    button.addEventListener('click', () => button.closest('dialog').close());
}

sourceUrl.addEventListener('input', resetCheck);
sourceName.addEventListener('input', () => sourceName.setCustomValidity(''));
document.querySelector('#check-source').addEventListener('click', checkUrl);

// Пока сервер проверяет ленту, не даём отправить форму повторно или изменить её.
function setSaving(saving) {
    for (const control of form.elements) control.disabled = saving;
    save.textContent = saving ? 'Сохранение…' : 'Сохранить';
}

sourceDialog.addEventListener('cancel', event => {
    if (sourceUrl.disabled) event.preventDefault();
});

form.addEventListener('submit', async event => {
    event.preventDefault();
    if (!checkedUrl || save.disabled) return;

    const name = sourceName.value.trim();
    if (!name) {
        sourceName.setCustomValidity('Введите название источника.');
        sourceName.reportValidity();
        return;
    }

    setSaving(true);
    checkMessage.textContent = 'Проверяем ленту и сохраняем источник…';
    try {
        const response = await fetch('/api/v1/sources', {
            method: 'POST',
            headers: {
                Authorization: 'Bearer ' + Auth.token,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ title: name, url: checkedUrl, ...(sourceDescription.value.trim()?{description:sourceDescription.value.trim()}: {}) }),
            signal: AbortSignal.timeout(15000)
        });
        if (response.status === 401) {
            Auth.logout();
            return;
        }
        if (!response.ok) {
            const errors = {
                409: 'Этот источник уже добавлен.',
                422: 'Проверьте ссылку. Сервер не смог прочитать RSS/Atom-ленту.',
                502: 'Сайт источника недоступен. Попробуйте позже.'
            };
            checkMessage.textContent = errors[response.status] || 'Не удалось сохранить источник. Попробуйте позже.';
            console.warn('Ошибка добавления RSS-источника:', response.status);
            return;
        }

        // Используем запись с выданным сервером id, без повторного GET.
        const source = toSource(await response.json());
        sources.unshift(source);
        search.value = '';
        pageNumber=1;
        renderSources();
        sourceDialog.close();
        message.textContent = 'Источник «' + source.name + '» добавлен.';
        console.info('Добавлен RSS-источник:', source.id);
    } catch (error) {
        console.error('Ошибка добавления RSS-источника', error);
        checkMessage.textContent = 'Не удалось подтвердить сохранение. Обновите страницу и проверьте список.';
    } finally {
        setSaving(false);
    }
});

// После отправки DELETE закрытие окна уже не отменит операцию на сервере.
deleteDialog.addEventListener('cancel', event => {
    if (confirmDelete.disabled) event.preventDefault();
});

confirmDelete.addEventListener('click', async () => {
    if (confirmDelete.disabled || !sourceToDelete) return;
    const { id, name } = sourceToDelete;
    confirmDelete.disabled = cancelDelete.disabled = true;
    confirmDelete.textContent = 'Удаление…';
    deleteError.textContent = '';

    try {
        const response = await fetch(`/api/v1/sources/${id}`, {
            method: 'DELETE',
            headers: { Authorization: 'Bearer ' + Auth.token },
            signal: AbortSignal.timeout(15000)
        });
        if (response.status === 401) {
            Auth.logout();
            return;
        }
        if (response.status !== 204) {
            deleteError.textContent = response.status === 404
                ? 'Источник не найден. Обновите страницу.'
                : 'Не удалось удалить источник. Попробуйте позже.';
            console.warn('Ошибка удаления RSS-источника:', response.status);
            return;
        }

        // Успешный ответ 204 не содержит JSON. Убираем только подтверждённый id.
        sources = sources.filter(source => source.id !== id);
        sourceToDelete = null;
        deleteDialog.close();
        renderSources();
        addButton.focus();
        message.textContent = 'Источник «' + name + '» удалён.';
        console.info('Удалён RSS-источник:', id);
    } catch (error) {
        console.error('Ошибка удаления RSS-источника', error);
        deleteError.textContent = 'Не удалось подтвердить удаление. Обновите страницу и проверьте список.';
    } finally {
        confirmDelete.disabled = cancelDelete.disabled = false;
        confirmDelete.textContent = 'Удалить';
    }
});

loadSources();

