const editor = document.querySelector('.editor-text');
const toolbar = document.querySelector('.editor-toolbar');
const cover = document.querySelector('.editor-cover');
const coverInput = document.querySelector('#cover-file');
const articleInput = document.querySelector('#article-image');
let savedRange = null;
let coverUrl = null;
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
coverInput.addEventListener('change', () => {
    const file = coverInput.files[0]; if (!file) return;
    if (!validImage(file)) { alert('Выберите растровое изображение'); coverInput.value=''; return; }
    if (coverUrl) URL.revokeObjectURL(coverUrl);
    coverUrl = URL.createObjectURL(file);
    cover.style.backgroundImage = `url("${coverUrl}")`;
    cover.classList.add('has-image');
    cover.querySelector('.editor-cover-label').textContent = 'Заменить обложку';
    coverInput.value = '';
});
articleInput.addEventListener('change', () => {
    const file = articleInput.files[0]; if (!file) return;
    if (!validImage(file)) { alert('Выберите растровое изображение'); articleInput.value=''; return; }
    const reader = new FileReader();
    reader.onload = () => run('insertImage',reader.result);
    reader.readAsDataURL(file); articleInput.value='';
});

// При открытии из списка id указывает на существующий пост.
(async () => {
    const id = new URLSearchParams(location.search).get('id');
    const title = document.querySelector('.editor-title');
    const info = document.querySelector('#editor-info');
    const save = document.querySelector('.editor-button-primary');
    const content = document.querySelector('.editor-content');
    if (id !== null) {
        save.disabled = content.inert = true;
        info.textContent = 'Загружаем пост…';
        try {
            if (!/^[1-9][0-9]*$/.test(id)) throw new Error('Неверный номер поста.');
            const post = await requestApi('/posts/' + id);
            title.value = post.title;
            const template = document.createElement('template');
            template.innerHTML = post.content_html;
            // Пропускаем только форматирование, разрешённое в предпросмотре.
            copyContent(template.content, editor);
            info.textContent = '';
            save.disabled = content.inert = false;
        } catch (error) {
            content.inert = false;
            info.textContent = error.message;
            return;
        }
    }

    const requiredMessage = 'Введите заголовок и текст поста.';
    function clearRequiredMessage() {
        if (info.textContent === requiredMessage && title.value.trim() && editor.textContent.trim()) {
            info.textContent = '';
        }
    }
    title.addEventListener('input', clearRequiredMessage);
    editor.addEventListener('input', clearRequiredMessage);

    save.addEventListener('click', async () => {
        if (save.disabled) return;
        const clean = document.createElement('div');
        copyContent(editor, clean);
        if (!title.value.trim() || !clean.textContent.trim()) {
            info.textContent = requiredMessage;
            return;
        }
        const data = { title: title.value.trim(), content_html: clean.innerHTML };
        if (data.content_html.length > 20000) {
            info.textContent = 'Лимит — 20 000 символов с разметкой. Сократите текст или уберите изображение.';
            return;
        }
        save.disabled = content.inert = true;
        info.textContent = 'Сохраняем…';
        try {
            await requestApi(id ? '/posts/' + id : '/posts', id ? 'PATCH' : 'POST', data);
            location.href = 'posts.html';
        } catch (error) {
            content.inert = save.disabled = false;
            info.textContent = error.message;
        }
    });
})();
