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

const dateFormat = new Intl.DateTimeFormat('ru-RU', {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
    timeZone: 'Europe/Samara'
});

// GET и POST возвращают одинаковые поля источника.
function toSource({ id, title, url, last_parsed_at, status }) {
    return { id, name: title || url, url, updated: last_parsed_at, status };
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

    rows.replaceChildren();
    for (const source of visibleSources) {
        const row = rowTemplate.content.firstElementChild.cloneNode(true);
        row.querySelector('.sources-name').textContent = source.name;

        const link = row.querySelector('.sources-url');
        link.href = source.url;
        link.title = source.url;
        link.textContent = source.url;

        const date = row.querySelector('.sources-time');
        if (source.updated) {
            date.dateTime = source.updated;
            date.textContent = dateFormat.format(new Date(source.updated));
        } else {
            date.textContent = '—';
        }

        const status = row.querySelector('.sources-status');
        if (source.status === 'disabled') {
            status.textContent = 'Отключён';
        } else if (source.status === 'active') {
            status.textContent = 'Активен';
            status.classList.add('sources-active');
        } else {
            status.textContent = 'Ошибка';
            status.classList.add('sources-error');
        }

        const edit = row.querySelector('[data-action="edit"]');
        edit.setAttribute('aria-label', 'Изменить источник «' + source.name + '»');
        edit.addEventListener('click', () => {
            editing = source;
            editName.value = source.name;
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

    empty.hidden = visibleSources.length > 0;
    empty.textContent = sources.length ? 'По вашему запросу ничего не найдено.' : 'Нет добавленных источников.';
}

function resetCheck() {
    checkedUrl = '';
    save.disabled = true;
    checkMessage.textContent = '';
    sourceUrl.setCustomValidity('');
}

function checkUrl() {
    resetCheck();
    if (!sourceUrl.reportValidity()) return;

    const url = new URL(sourceUrl.value);
    if (sources.some(source => new URL(source.url).href === url.href)) {
        sourceUrl.setCustomValidity('Этот источник уже подключён.');
        sourceUrl.reportValidity();
        return;
    }

    checkedUrl = url.href;
    save.disabled = false;
    checkMessage.textContent = 'Формат ссылки верный. Сервер проверит ленту при сохранении.';
}

search.addEventListener('input', () => renderSources());
refreshAll.addEventListener('click', loadSources);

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
            body: JSON.stringify({ title: name, url: checkedUrl })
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

