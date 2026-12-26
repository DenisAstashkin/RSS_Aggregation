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


// Only raster data images accepted by the post API form persistent covers.
function validCoverData(value) {
    return typeof value === 'string' && value.length <= 350000 &&
        /^data:image\/(jpeg|png|webp|gif);base64,[A-Za-z0-9+/]+={0,2}$/.test(value);
}
