// Запросы к личным данным. Токен берём из существующего auth.js.
async function requestApi(path, method = 'GET', data) {
    const publicRead = method === 'GET' && /^\/news(?:[/?]|$)/.test(path);
    if (!Auth.token && !publicRead) throw new Error('Войдите в аккаунт.');
    const headers = Auth.token ? { Authorization: 'Bearer ' + Auth.token } : {};
    if (data) headers['Content-Type'] = 'application/json';
    let response;
    try {
        response = await fetch('/api/v1' + path, {
            method, headers, body: JSON.stringify(data), signal: AbortSignal.timeout(15000)
        });
    } catch (error) {
        console.error('Нет ответа API', method, path, error);
        throw new Error('Не удалось получить ответ. Проверьте соединение и обновите список.');
    }
    if (response.status === 401 && headers.Authorization && Auth.token) Auth.logout();
    if (!response.ok) {
        console.warn(method, path, response.status);
        const errors = {
            401: 'Войдите заново.',
            403: 'Недостаточно прав.',
            404: 'Запись не найдена. Обновите список.',
            422: 'Проверьте введённые данные.'
        };
        throw new Error(errors[response.status] || 'Не удалось выполнить запрос. Попробуйте позже.');
    }
    console.info(method, path, response.status);
    if (response.status === 204) return;
    try {
        return await response.json();
    } catch {
        throw new Error('Не удалось прочитать ответ сервера. Обновите список.');
    }
}

// API постов и источников возвращает до 100 записей за запрос.
async function loadList(path) {
    const items = [];
    while (true) {
        const batch = await requestApi(path + '?limit=100&skip=' + items.length);
        if (!Array.isArray(batch)) throw new Error('Не удалось прочитать список.');
        items.push(...batch);
        if (batch.length < 100) return items;
    }
}
