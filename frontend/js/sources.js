// Демонстрационные данные действуют до перезагрузки страницы.
const sources = [
    { name: 'Минобрнауки РФ', url: 'https://minobrnauki.gov.ru/rss/', updated: '2026-12-01T14:32:00+04:00' },
    { name: 'РИА Новости', url: 'https://ria.ru/export/rss2/archive/index.xml', updated: '2026-12-01T12:18:00+04:00' },
    { name: 'Наука.рф', url: 'https://наука.рф/rss/', updated: '2026-11-30T16:45:00+04:00' },
    { name: 'Хабр', url: 'https://habr.com/ru/rss/all/all/', updated: '2026-11-30T11:20:00+04:00' },
    { name: 'Вестник факультета', url: 'https://example.org/faculty/news/rss.xml', updated: '2026-11-29T15:08:00+04:00', error: true }
];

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
const preview = document.querySelector('#source-preview');
const deleteDialog = document.querySelector('#delete-dialog');
const deleteMessage = document.querySelector('#delete-message');
let sourceToDelete;
let checkedUrl = '';

const dateFormat = new Intl.DateTimeFormat('ru-RU', {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
    timeZone: 'Europe/Samara'
});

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
        date.dateTime = source.updated;
        date.textContent = dateFormat.format(new Date(source.updated));

        const status = row.querySelector('.sources-status');
        status.textContent = source.error ? 'Ошибка' : 'Активен';
        status.classList.add(source.error ? 'sources-error' : 'sources-active');
        if (source.error) status.title = 'Пример ошибки: лента недоступна';

        const refresh = row.querySelector('[data-action="refresh"]');
        refresh.setAttribute('aria-label', 'Обновить источник «' + source.name + '»');
        refresh.addEventListener('click', () => {
            source.updated = new Date().toISOString();
            renderSources(source);
            message.textContent = 'Обновление «' + source.name + '» показано в деморежиме.';
        });

        const remove = row.querySelector('[data-action="delete"]');
        remove.setAttribute('aria-label', 'Удалить источник «' + source.name + '»');
        remove.addEventListener('click', () => {
            sourceToDelete = source;
            deleteMessage.textContent = 'Лента «' + source.name + '» будет удалена из списка.';
            deleteDialog.showModal();
        });

        rows.append(row);
        if (source === focusSource) refresh.focus();
    }

    count.textContent = sources.length;
    refreshAll.disabled = sources.length === 0;
    empty.hidden = visibleSources.length > 0;
    empty.textContent = sources.length ? 'По вашему запросу ничего не найдено.' : 'Нет добавленных источников.';
}

function resetCheck() {
    checkedUrl = '';
    preview.hidden = true;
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
    preview.hidden = false;
    save.disabled = false;
    checkMessage.textContent = 'Формат URL проверен. Ниже показаны демонстрационные заголовки.';
}

search.addEventListener('input', () => renderSources());
refreshAll.addEventListener('click', () => {
    const now = new Date().toISOString();
    for (const source of sources) source.updated = now;
    renderSources();
    message.textContent = 'Время обновления всех лент изменено в деморежиме.';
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

form.addEventListener('submit', event => {
    event.preventDefault();
    if (!checkedUrl) return;

    const name = sourceName.value.trim();
    if (!name) {
        sourceName.setCustomValidity('Введите название источника.');
        sourceName.reportValidity();
        return;
    }

    sources.unshift({ name, url: checkedUrl, updated: new Date().toISOString() });
    sourceDialog.close();
    search.value = '';
    renderSources();
    message.textContent = 'Источник «' + name + '» добавлен в демонстрационный список.';
});

document.querySelector('#confirm-delete').addEventListener('click', () => {
    sources.splice(sources.indexOf(sourceToDelete), 1);
    deleteDialog.close();
    renderSources();
    addButton.focus();
    message.textContent = 'Источник удалён из демонстрационного списка.';
});

renderSources();

