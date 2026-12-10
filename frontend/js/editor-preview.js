// Предпросмотр неопубликованной записи без перехода со страницы редактора.
(() => {
  const button = [...document.querySelectorAll('.editor-actions button')]
    .find(b => b.textContent.trim() === 'Предпросмотр');
  const title = document.querySelector('.editor-title');
  const text = document.querySelector('.editor-text');
  const cover = document.querySelector('.editor-cover');
  if (!button || !title || !text || !cover) return;
  let busy = false;
  const style = document.createElement('link');
  style.rel = 'stylesheet'; style.href = 'css/post-preview.css';
  document.head.append(style);
  const extra = document.createElement('style');
  extra.textContent = '.post-article-body img{max-width:100%;height:auto}.post-article-body{overflow-wrap:anywhere}.post-article-body ol{padding-left:22px}.post-article-body a{color:var(--color-primary);text-decoration:underline}.post-preview-cover img{width:100%;height:100%;object-fit:cover}.post-preview-overlay{z-index:1000}';
  document.head.append(extra);
  // Копируем только безопасные элементы форматирования, без скриптов и обработчиков.
  function copyContent(source, target) {
    const allowed = new Set('P DIV BR B STRONG I EM U S STRIKE H1 H2 H3 H4 UL OL LI BLOCKQUOTE A IMG SPAN SUB SUP'.split(' '));
    for (const node of source.childNodes) {
      if (node.nodeType === Node.TEXT_NODE) { target.append(document.createTextNode(node.textContent)); continue; }
      if (node.nodeType !== Node.ELEMENT_NODE || ['SCRIPT','STYLE','IFRAME','OBJECT','EMBED'].includes(node.tagName)) continue;
      if (!allowed.has(node.tagName)) { copyContent(node,target); continue; }
      const el = document.createElement(node.tagName.toLowerCase());
      if (node.tagName === 'A') {
        try { const url = new URL(node.getAttribute('href'), location.href); if (['http:','https:'].includes(url.protocol)) { el.href=url.href; el.target='_blank'; el.rel='noopener noreferrer'; } } catch {}
      }
      if (node.tagName === 'IMG') {
        const src = node.getAttribute('src') || '';
        if (!/^(data:image\/(png|jpeg|gif|webp|avif|bmp);base64,|blob:)/i.test(src)) continue;
        el.src=src; el.alt=node.alt || 'Изображение публикации';
      }
      for (const prop of ['fontWeight','fontStyle','textDecoration','textAlign']) if (node.style[prop]) el.style[prop]=node.style[prop];
      copyContent(node,el); target.append(el);
    }
  }
  button.addEventListener('click', async () => {
    if (busy) return;
    busy = true;
    try {
      const response = await fetch('university-post-preview.html');
      if (!response.ok) throw new Error('Не удалось загрузить шаблон');
      const doc = new DOMParser().parseFromString(await response.text(),'text/html');
      const template = doc.querySelector('[data-post-overlay]');
      if (!template) throw new Error('Шаблон окна не найден');
      const overlay = document.importNode(template,true);
      overlay.querySelector('#post-preview-title').textContent = title.value.trim() || 'Без заголовка';
      const body = overlay.querySelector('.post-article-body'); body.replaceChildren(); copyContent(text,body);
      if (!body.textContent.trim() && !body.querySelector('img')) body.textContent='Текст публикации пока отсутствует.';
      const now = new Date(); const time = overlay.querySelector('time'); time.dateTime=now.toISOString(); time.textContent=now.toLocaleDateString('ru-RU',{day:'numeric',month:'short'})+' · '+now.toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit'});
      overlay.querySelector('.post-author div > span').textContent='Предпросмотр · Не опубликовано';
      overlay.querySelector('.post-official-note').textContent='Предпросмотр публикации';
      overlay.querySelectorAll('[data-post-copy]').forEach(b=>b.remove());
      const image = overlay.querySelector('.post-preview-cover');
      const match = cover.style.backgroundImage.match(/^url\(["']?(blob:[^"')]+)["']?\)$/);
      if (match) { const img=document.createElement('img'); img.src=match[1]; img.alt='Обложка публикации'; image.replaceChildren(img); }
      else image.querySelector('span').textContent='Обложка не добавлена';
      const previousOverflow=document.body.style.overflow;
      const background=[...document.body.children].filter(el=>!['SCRIPT','STYLE'].includes(el.tagName));
      const states=background.map(el=>el.inert); background.forEach(el=>el.inert=true);
      document.body.style.overflow='hidden'; document.body.append(overlay);
      function close(){ overlay.remove(); background.forEach((el,i)=>el.inert=states[i]); document.body.style.overflow=previousOverflow; document.removeEventListener('keydown',onKey); busy=false; button.focus({preventScroll:true}); }
      function onKey(e){ if(e.key==='Escape'){e.preventDefault();close();} }
      overlay.querySelectorAll('[data-post-close]').forEach(b=>b.addEventListener('click',close));
      overlay.addEventListener('click',e=>{if(e.target===overlay)close();});
      document.addEventListener('keydown',onKey); overlay.querySelector('[data-post-close]').focus();
    } catch(error) { busy=false; alert('Не удалось открыть предпросмотр. Запусти проект через Live Server.'); console.error(error); }
  });
})();
