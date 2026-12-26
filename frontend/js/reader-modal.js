const readerMarkup = `<article class="reader-modal">
      <header class="reader-modal-header">
        <div class="reader-meta">
          <span class="reader-source"><span class="reader-source-dot"></span><span data-source-name></span></span>
          <time></time>
        </div>
        <div class="reader-header-actions">
          <button class="reader-button reader-copy-button" type="button" data-copy-link>
            <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"></rect><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"></path></svg>
            <span>Скопировать ссылку</span>
          </button>
          <button class="reader-button reader-close-icon" type="button" data-close-modal aria-label="Закрыть окно">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"></path></svg>
          </button>
        </div>
      </header>

      <div class="reader-scroll-area">
        <div class="reader-article-content">
          <h1 id="reader-title"></h1>

          <div class="reader-cover reader-cover-rss" role="img" aria-label="Заглушка изображения из RSS-ленты">
            <span>Изображение из RSS-ленты (664 × 280 px)</span>
          </div>

          <div class="reader-article-text"></div>

          <aside class="reader-source-notice">
            <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"></circle><path d="M12 11v5M12 8h.01"></path></svg>
            <p>Материал получен автоматически из внешней RSS-ленты. Полный текст, таблицы и документы доступны на сайте первоисточника.</p>
          </aside>
        </div>
      </div>

      <footer class="reader-modal-footer">
        <button class="reader-button reader-footer-close" type="button" data-close-modal>Закрыть</button>
        <a class="reader-button reader-primary-link"  target="_blank" rel="noopener noreferrer">
          Читать полностью на сайте источника
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 17 17 7M8 7h9v9"></path></svg>
        </a>
      </footer>
      <div class="reader-toast" role="status" aria-live="polite" data-toast></div>
    </article>`;

const universityMarkup = `<article class="post-preview-modal">
      <header class="post-preview-header">
        <div class="post-preview-meta">
          <span class="post-university-badge"><span></span><span data-post-source>Новости университета</span></span>
          <time></time>
        </div>
        <div class="post-preview-header-actions">
          <button class="post-preview-button post-copy-button" type="button" data-copy-link>
            <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"></rect><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"></path></svg>
            Скопировать ссылку
          </button>
          <button class="post-preview-button post-close-icon" type="button" data-close-modal aria-label="Закрыть окно">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"></path></svg>
          </button>
        </div>
      </header>

      <div class="post-preview-scroll">
        <div class="post-preview-content">
          <h1 id="post-preview-title"></h1>

          <div class="post-author">
            <span class="post-author-avatar" aria-hidden="true">ПУ</span>
            <div>
              <strong>Пресс-служба университета</strong>
              <span>Официальная публикация</span>
            </div>
          </div>

          <div class="post-preview-cover" role="img" aria-label="Заглушка обложки публикации">
            <span>Обложка публикации (664 × 280 px)</span>
          </div>

          <div class="post-article-body"></div>
        </div>
      </div>

      <footer class="post-preview-footer">
        <span class="post-official-note">Официальный материал портала</span>
        <div class="post-preview-footer-actions">
          <button class="post-preview-button post-copy-footer" type="button" data-copy-link>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7.07 0l3-3A5 5 0 0 0 13 2.93l-1.72 1.72"></path><path d="M14 11a5 5 0 0 0-7.07 0l-3 3A5 5 0 0 0 11 21.07l1.72-1.72"></path></svg>
            Скопировать ссылку
          </button>
          <button class="post-preview-button post-footer-close" type="button" data-close-modal>Закрыть</button>
        </div>
      </footer>
      <div class="post-preview-toast" role="status" aria-live="polite" data-toast></div>
    </article>`;
function openReaderModal(item, { draft = false, personal = false, cover = null, trigger = document.activeElement, onClose } = {}) {
    if (document.querySelector('dialog.reader-shell[open]')) return;
    const post = item.kind === 'post';
    const dialog = document.createElement('dialog');
    dialog.className = 'reader-shell' + (post ? ' university-shell' : '');
    dialog.setAttribute('aria-labelledby', post ? 'post-preview-title' : 'reader-title');
    dialog.innerHTML = post ? universityMarkup : readerMarkup;
    const find = selector => dialog.querySelector(selector);
    find(post ? '#post-preview-title' : '#reader-title').textContent = item.title;
    find(post ? '[data-post-source]' : '[data-source-name]').textContent = post ?
        (personal ? 'Личный пост' : draft ? 'Предпросмотр публикации' : 'Новости университета') :
        item.source_title || 'RSS';
    const time = find('time');
    time.dateTime = item.published_at;
    time.textContent = new Date(item.published_at).toLocaleString('ru-RU', {day:'numeric', month:'short', hour:'2-digit', minute:'2-digit'});
    const body = find(post ? '.post-article-body' : '.reader-article-text');
    if (post) {
        const template = document.createElement('template');
        template.innerHTML = item.content_html || '';
        copyContent(template.content, body);
        if (!body.textContent.trim() && !body.querySelector('img')) body.textContent = 'Текст пока не добавлен.';
        if (personal) {
            find('.post-author-avatar').textContent = 'ЛП';
            find('.post-author strong').textContent = 'Личный пост';
        }
        find('.post-author div > span').textContent = draft ? 'Предпросмотр · Не опубликовано' : 'Официальная публикация · Время чтения: ' +
            Math.max(1,Math.ceil(body.textContent.trim().split(/\s+/).length/200)) + ' мин';
        if (draft) find('.post-official-note').textContent = 'Предпросмотр: изменения ещё не сохранены';
    } else body.textContent = item.summary || 'Описание отсутствует.';
    const placeholder = find(post ? '.post-preview-cover' : '.reader-cover');
    const actualCover = cover || item.cover_data_url;
    if (post && validCoverData(actualCover)) {
        const image = document.createElement('img'); image.src = actualCover; image.alt = 'Обложка публикации';
        placeholder.replaceChildren(image);
    } else if (!post) placeholder.querySelector('span').textContent = 'Изображение из RSS-ленты (664 × 280 px)';
    const external = find('.reader-primary-link');
    if (external) {
        if (/^https?:\/\//i.test(item.link || '')) external.href = item.link;
        else external.remove();
    }
    dialog.querySelectorAll('[data-copy-link]').forEach(copy => {
        if (draft) { copy.remove(); return; }
        copy.addEventListener('click', async () => {
            const url = new URL('reader.html', location.href);
            url.searchParams.set('kind', item.kind); url.searchParams.set('id', item.id);
            const toast = find('[data-toast]');
            try {
                await navigator.clipboard.writeText(url.href);
                toast.textContent = 'Ссылка скопирована';
            } catch { toast.textContent = 'Не удалось скопировать ссылку'; }
            toast.classList.add('is-visible');
            setTimeout(() => toast.classList.remove('is-visible'), 2000);
        });
    });
    const originalOverflow = document.body.style.overflow;
    dialog.querySelectorAll('[data-close-modal]').forEach(b => b.addEventListener('click', () => dialog.close()));
    dialog.addEventListener('click', e => {
        if (e.target !== dialog) return;
        const r = dialog.getBoundingClientRect();
        if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) dialog.close();
    });
    dialog.addEventListener('close', () => {
        dialog.remove(); document.body.style.overflow = originalOverflow;
        if (trigger?.isConnected) trigger.focus({preventScroll:true});
        onClose?.();
    }, {once:true});
    document.body.append(dialog); dialog.showModal();
    document.body.style.overflow = 'hidden';
    find('[data-close-modal]').focus({preventScroll:true});
}
