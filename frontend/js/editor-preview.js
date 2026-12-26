// Render the editor in the same modal as a published article. Never save a preview.
document.querySelector('[data-editor-preview]').addEventListener('click', event => {
    const title = document.querySelector('.editor-title').value.trim() || 'Без заголовка';
    const body = document.querySelector('.editor-text');
    openReaderModal({
        kind: 'post', title, source_title: 'Предпросмотр', published_at: new Date().toISOString(),
        content_html: body.innerHTML
    }, { draft: true, trigger: event.currentTarget, personal: document.querySelector('.editor-kind').textContent === 'Личный пост', cover: coverDataUrl });
});
