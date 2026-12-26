const editor = document.querySelector('.editor-text');
const toolbar = document.querySelector('.editor-toolbar');
const cover = document.querySelector('.editor-cover');
const coverInput = document.querySelector('#cover-file');
const articleInput = document.querySelector('#article-image');
let savedRange = null;
let coverDataUrl = null;
let coverChanged = false;
let preparingCover = 0;
let preparingArticle = 0;
const title = document.querySelector('.editor-title');
let savedState = null;
let unloadWarning = false;

// Compare the current editor with the loaded/saved document, including formatting
// and images. An empty contenteditable may contain a browser-generated <br>.
function editorState() {
    const html = editor.textContent.trim() || editor.querySelector('img') ? editor.innerHTML : '';
    return { title: title.value, html, cover: coverDataUrl };
}
function hasUnsavedChanges() {
    if (savedState === null) return false;
    if (preparingCover > 0 || preparingArticle > 0) return true;
    const current = editorState();
    return current.title !== savedState.title || current.html !== savedState.html ||
        current.cover !== savedState.cover;
}
function warnBeforeUnload(event) {
    if (!hasUnsavedChanges()) return;
    event.preventDefault();
    event.returnValue = '';
}
function updateUnloadWarning() {
    const dirty = hasUnsavedChanges();
    if (dirty === unloadWarning) return;
    unloadWarning = dirty;
    if (dirty) window.addEventListener('beforeunload', warnBeforeUnload);
    else window.removeEventListener('beforeunload', warnBeforeUnload);
}
function rememberSavedState() {
    savedState = editorState();
    updateUnloadWarning();
}
title.addEventListener('input', updateUnloadWarning);
editor.addEventListener('input', updateUnloadWarning);
// Formatting commands and file insertions may also change DOM without input.
new MutationObserver(updateUnloadWarning).observe(editor, {
    childList: true, characterData: true, attributes: true, subtree: true
});
const commands = [ ['bold'], ['italic'], ['formatBlock','h2'], ['formatBlock','h3'], ['insertUnorderedList'], ['insertOrderedList'], ['formatBlock','blockquote'], ['createLink'], ['insertImage'], ['removeFormat'] ];
const buttons = [...toolbar.querySelectorAll('button')];
function rememberSelection() {
    const s = window.getSelection();
    if (s.rangeCount && editor.contains(s.getRangeAt(0).commonAncestorContainer)) savedRange = s.getRangeAt(0).cloneRange();
}
function restoreSelection() {
    editor.focus();
    const s = window.getSelection();
    if (!savedRange || !editor.contains(savedRange.commonAncestorContainer)) {
        savedRange = document.createRange(); savedRange.selectNodeContents(editor); savedRange.collapse(false);
    }
    s.removeAllRanges(); s.addRange(savedRange);
}
function updateButtons() {
    buttons.forEach((b,i) => {
        const [cmd,arg] = commands[i];
        if (['bold','italic','insertUnorderedList','insertOrderedList','formatBlock'].includes(cmd)) {
            const active = cmd === 'formatBlock' ? String(document.queryCommandValue(cmd)).toLowerCase() === arg : document.queryCommandState(cmd);
            b.setAttribute('aria-pressed', String(active));
        }
    });
}
document.addEventListener('selectionchange', () => { rememberSelection(); if (editor.contains(window.getSelection().anchorNode)) updateButtons(); });
function run(cmd,arg=null) {
    restoreSelection(); document.execCommand(cmd,false,arg); rememberSelection(); updateButtons();
}
buttons.forEach((button,i) => {
    button.addEventListener('mousedown', e => e.preventDefault());
    button.addEventListener('click', () => {
        const [cmd,arg] = commands[i];
        if (cmd === 'insertImage') { articleInput.click(); return; }
        if (cmd === 'createLink') {
            const value = prompt('Введите ссылку (https://...)'); if (!value) return;
            let url; try { url = new URL(value); } catch { alert('Некорректная ссылка'); return; }
            if (!['http:','https:'].includes(url.protocol)) return;
            restoreSelection();
            if (window.getSelection().isCollapsed) document.execCommand('insertText',false,url.href);
            else document.execCommand('createLink',false,url.href);
            rememberSelection(); return;
        }
        if (cmd === 'removeFormat') { run(cmd); run('formatBlock','p'); return; }
        run(cmd,arg);
    });
});
function validImage(file) { return file && /^image\/(png|jpeg|gif|webp|avif|bmp)$/.test(file.type); }
function displayCover() {
    const active = validCoverData(coverDataUrl);
    cover.style.backgroundImage = active ? `url("${coverDataUrl}")` : '';
    cover.classList.toggle('has-image', active);
    cover.querySelector('.editor-cover-label').textContent = active ? 'Заменить обложку' : 'Добавить обложку';
    document.querySelector('[data-remove-cover]').hidden = !active;
}
document.querySelector('[data-remove-cover]').addEventListener('click', () => {
    coverDataUrl = null; coverChanged = true; displayCover(); updateUnloadWarning();
});
coverInput.addEventListener('change', async () => {
    const file = coverInput.files[0]; if (!file) return;
    if (!validImage(file) || file.size > 20 * 1024 * 1024) {
        alert('Выберите растровое изображение до 20 МБ'); coverInput.value=''; return;
    }
    preparingCover++; updateUnloadWarning();
    const url = URL.createObjectURL(file);
    try {
        const image = new Image(); image.src = url; await image.decode();
        const canvas = document.createElement('canvas');
        const factor = Math.min(1, 960/image.width, 540/image.height);
        canvas.width = Math.max(1,Math.round(image.width*factor));
        canvas.height = Math.max(1,Math.round(image.height*factor));
        const ctx = canvas.getContext('2d'); ctx.fillStyle='#fff'; ctx.fillRect(0,0,canvas.width,canvas.height);
        ctx.drawImage(image,0,0,canvas.width,canvas.height);
        let data;
        for (let quality=.82; quality>=.25; quality-=.1) {
            data=canvas.toDataURL('image/jpeg',quality);
            if(validCoverData(data)) break;
        }
        if(!validCoverData(data)) throw new Error('Слишком большое изображение');
        coverDataUrl=data; coverChanged=true; displayCover();
    } catch (err) { alert('Не удалось подготовить обложку. Выберите другое изображение.'); }
    finally { URL.revokeObjectURL(url); preparingCover--; coverInput.value=''; updateUnloadWarning(); }
});
articleInput.addEventListener('change', () => {
    const file = articleInput.files[0]; if (!file) return;
    if (!validImage(file)) { alert('Выберите растровое изображение'); articleInput.value=''; return; }
    const reader = new FileReader();
    preparingArticle++; updateUnloadWarning();
    reader.onload = () => run('insertImage',reader.result);
    reader.onloadend = () => { preparingArticle--; updateUnloadWarning(); };
    try { reader.readAsDataURL(file); }
    catch (error) { preparingArticle--; updateUnloadWarning(); alert('Не удалось загрузить изображение.'); }
    articleInput.value='';
});

// При открытии из списка id указывает на существующий пост.
(async () => {
    const id = new URLSearchParams(location.search).get('id');
    const info = document.querySelector('#editor-info');
    const save = document.querySelector('.editor-button-primary');
    const content = document.querySelector('.editor-content');
    const draft = document.querySelector('[data-draft]');
    const preview = document.querySelector('[data-editor-preview]');
    const kind = document.querySelector('.editor-kind');
    // The saved snapshot must be taken after initial loading, not after the user
    // has already started typing while authorization or a post is loading.
    save.disabled = preview.disabled = draft.disabled = content.inert = true;
    const profile = await window.editorProfile;
    if (!profile) return;
    const isAdmin = profile.role === 'admin';
    let published = false;
    function updateLabels() {
        kind.textContent = isAdmin ? (published ? 'Опубликовано' : 'Университетский пост') : 'Личный пост';
        save.textContent = isAdmin ? (published ? 'Сохранить изменения' : 'Опубликовать') : 'Сохранить';
        draft.hidden = !isAdmin;
        draft.textContent = published ? 'Снять с публикации' : 'Сохранить черновик';
    }
    updateLabels();
    if (id !== null) {
        info.textContent = 'Загружаем пост…';
        try {
            if (!/^[1-9][0-9]*$/.test(id)) throw new Error('Неверный номер поста.');
            const post = await requestApi('/posts/' + id);
            published = Boolean(post.published_at);
            updateLabels();
            title.value = post.title;
            coverDataUrl = validCoverData(post.cover_data_url) ? post.cover_data_url : null; displayCover();
            const template = document.createElement('template');
            template.innerHTML = post.content_html;
            // Пропускаем только форматирование, разрешённое в предпросмотре.
            copyContent(template.content, editor);
            info.textContent = '';
        } catch (error) {
            info.textContent = error.message;
            return;
        }
    }
    rememberSavedState();
    save.disabled = preview.disabled = draft.disabled = content.inert = false;

    const requiredMessage = 'Введите заголовок и текст поста.';
    function clearRequiredMessage() {
        if (info.textContent === requiredMessage && title.value.trim() && editor.textContent.trim()) {
            info.textContent = '';
        }
    }
    title.addEventListener('input', clearRequiredMessage);
    editor.addEventListener('input', clearRequiredMessage);

    async function persist(publish) {
        if (save.disabled || preparingCover || preparingArticle) return;
        if (isAdmin && published && !publish && !confirm('Снять пост с публикации для всех читателей?')) return;
        const clean = document.createElement('div');
        copyContent(editor, clean);
        if (!title.value.trim() || !clean.textContent.trim()) {
            info.textContent = requiredMessage;
            return;
        }
        const data = { title: title.value.trim(), content_html: clean.innerHTML };
        if (isAdmin) data.publish = publish;
        if (coverChanged) data.cover_data_url = coverDataUrl;
        if (data.content_html.length > 20000) {
            info.textContent = 'Лимит — 20 000 символов с разметкой. Сократите текст или уберите изображение.';
            return;
        }
        save.disabled = draft.disabled = content.inert = true;
        info.textContent = 'Сохраняем…';
        try {
            await requestApi(id ? '/posts/' + id : '/posts', id ? 'PATCH' : 'POST', data);
            rememberSavedState();
            location.href = 'posts.html';
        } catch (error) {
            content.inert = draft.disabled = save.disabled = false;
            info.textContent = error.message;
        }
    }
    save.addEventListener('click', () => persist(isAdmin));
    draft.addEventListener('click', () => persist(false));
})();
