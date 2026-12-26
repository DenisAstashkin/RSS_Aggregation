(async () => {
    const profile = await window.postsProfile;
    if(!profile)return;
    const isAdmin = profile.role === 'admin';
    if(isAdmin) document.querySelector('#posts-subtitle').textContent =
        'Официальные анонсы, новости факультетов и пресс-релизы вуза';
    else document.querySelector('#posts-title').textContent = 'Личные посты';
    const info = document.querySelector('#posts-info'), search = document.querySelector('.posts-search input');
    const rows = document.querySelector('.posts-table tbody'), template = document.querySelector('#post-row');
    const filters = document.querySelector('.posts-filters'), nav=document.querySelector('.posts-pagination');
    const total=document.querySelector('.posts-total');
    let posts = [], deleting = false, page=1;
    const size=6;
    const dateFormat = new Intl.DateTimeFormat('ru-RU',{day:'numeric',month:'short',year:'numeric',timeZone:'Europe/Samara'});
    const timeFormat = new Intl.DateTimeFormat('ru-RU',{hour:'2-digit',minute:'2-digit',timeZone:'Europe/Samara'});
    async function removePost(post, button) {
        if (deleting || !confirm('Удалить пост «' + post.title + '»?')) return;
        deleting = button.disabled = true;
        try {
            await requestApi('/posts/' + post.id, 'DELETE');
            posts = posts.filter(item => item.id !== post.id); render();
        } catch (error) { info.textContent = error.message; }
        finally { deleting = button.disabled = false; }
    }
    function render() {
        const query = search.value.trim().toLocaleLowerCase('ru');
        const base = posts.filter(post => post.title.toLocaleLowerCase('ru').includes(query));
        const published=base.filter(p=>p.published_at).length;
        document.querySelector('[data-count-all]').textContent='Все ('+base.length+')';
        document.querySelector('[data-count-published]').textContent='Опубликовано ('+published+')';
        document.querySelector('[data-count-draft]').textContent='Черновики ('+(base.length-published)+')';
        const kind=filters.querySelector('input:checked').value;
        const matches=base.filter(p=>!isAdmin||kind==='all'||(kind==='published')===Boolean(p.published_at));
        const pages=Math.max(1,Math.ceil(matches.length/size)); page=Math.min(page,pages);
        const start=(page-1)*size;
        rows.replaceChildren();
        info.textContent = !posts.length ? 'Постов пока нет.' : matches.length ? '' : 'Ничего не найдено.';
        for (const post of matches.slice(start,start+size)) {
            const row = template.content.firstElementChild.cloneNode(true);
            const image=row.querySelector('.posts-cover');
            if(validCoverData(post.cover_data_url)){
                const img=document.createElement('img');img.src=post.cover_data_url;img.alt='Обложка публикации';
                image.replaceChildren(img);
            }
            row.querySelector('.posts-row-title').textContent = post.title;
            const body = document.createElement('template');body.innerHTML = post.content_html;
            const clean=document.createElement('div');copyContent(body.content,clean);
            const walker=document.createTreeWalker(clean,NodeFilter.SHOW_TEXT);const words=[];
            while(walker.nextNode())words.push(walker.currentNode.textContent);
            row.querySelector('.posts-row-description').textContent=words.join(' ').replace(/\s+/g,' ').trim().slice(0,120);
            const date = post.updated_at || post.created_at;
            const dateNode=row.querySelector('time');
            if(date){
                const stamp=new Date(date);dateNode.dateTime=date;dateNode.textContent=dateFormat.format(stamp).replace(/\./g,'').replace(/\sг$/u,'');
                const time=document.createElement('small');time.textContent=timeFormat.format(stamp);dateNode.append(time);
            }else dateNode.textContent='—';
            const badge=row.querySelector('.posts-status');
            badge.classList.add(post.published_at?'posts-status-published':'posts-status-draft');
            if(post.moderation_hidden)badge.classList.add('posts-status-hidden');
            badge.textContent=!isAdmin?'Личный пост':post.published_at?(post.moderation_hidden?'Скрыто':'Опубликовано'):'Черновик';
            const edit = row.querySelector('a'); edit.href = 'editor.html?id=' + post.id;
            edit.setAttribute('aria-label', 'Редактировать пост «' + post.title + '»');
            const remove = row.querySelector('.posts-delete');
            remove.setAttribute('aria-label', 'Удалить пост «' + post.title + '»');
            remove.addEventListener('click', () => removePost(post, remove)); rows.append(row);
        }
        total.textContent='Показано '+(matches.length?start+1:0)+'–'+Math.min(start+size,matches.length)+' из '+matches.length+' публикаций';
        renderPager(nav,pages,page,n=>{page=n;render();});
    }
    try {
        posts = await loadList('/posts');
        search.addEventListener('input',()=>{page=1;render();});
        filters.addEventListener('change',()=>{page=1;render();});
        render();
    } catch (error) { info.textContent = error.message; }
})();
