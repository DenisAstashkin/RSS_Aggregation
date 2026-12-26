(async () => {
    const rows=document.querySelector('.admin-table tbody'), template=document.querySelector('#hidden-item');
    const search=document.querySelector('.search-inline input'), topSearch=document.querySelector('.search input');
    const [feed, period]=document.querySelectorAll('.filter-select');
    const all=document.querySelector('#select-all'), restoreSelected=document.querySelector('.bulk-buttons .btn-primary');
    const forever=document.querySelector('#delete-permanent'), info=document.querySelector('.total-hidden');
    const dialog=document.querySelector('#permanent-dialog'), confirmCheck=document.querySelector('#permanent-confirm-check');
    const confirmButton=document.querySelector('#permanent-confirm');
    const names=new Map(), selected=new Set();
    const keyOf=item=>newsPath(item);
    let items=[], working=false, page=1;
    const size=6;
    const dateFormat=new Intl.DateTimeFormat('ru-RU',{day:'2-digit',month:'short',year:'numeric',timeZone:'Europe/Samara'});
    const timeFormat=new Intl.DateTimeFormat('ru-RU',{hour:'2-digit',minute:'2-digit',timeZone:'Europe/Samara'});
    function updateSelection(){
        const boxes=[...rows.querySelectorAll('input')];
        all.checked=boxes.length>0 && boxes.every(b=>selected.has(b.value));
        all.indeterminate=boxes.some(b=>selected.has(b.value))&&!all.checked;
        document.querySelector('#selected-count').textContent=selected.size;
        forever.disabled=restoreSelected.disabled=!selected.size||working;
    }
    async function act(ids, permanent=false){
        if(working||!ids.length)return;
        working=true; const table=document.querySelector('.admin-table');table.inert=true;
        restoreSelected.disabled=forever.disabled=true;
        info.textContent=permanent?'Удаляем выбранные материалы…':'Возвращаем в ленту…';
        const done=new Set();let failure='';
        for(const id of ids){
            if(!items.some(x=>keyOf(x)===id))continue;
            try{
                await requestApi(id+(permanent?'/permanent':'/hide'),'DELETE');
                done.add(id);
                // The server can restore/delete more than one physical duplicate.
                items=await loadNews('/news/hidden');
            }catch(error){failure=error.message;break;}
        }
        try{items=await loadNews('/news/hidden');}
        catch(error){items=items.filter(x=>!done.has(keyOf(x)));failure=failure||error.message;}
        table.inert=working=false; selected.clear();render();
        if(failure) info.textContent='Не все операции подтверждены: '+failure;
        else if(permanent)info.textContent='Выбранные материалы удалены.';
    }
    function render(){
        rows.replaceChildren();
        const query=search.value.trim().toLowerCase();
        const weekAgo=Date.now()-7*86400000;
        const matches=items.filter(item=>{
            if(feed.value!=='' && (feed.value==='post'?item.kind!=='post':Number(feed.value)!==item.source_id))return false;
            if(period.selectedIndex && Date.parse(item.hidden_at||item.published_at)<weekAgo)return false;
            return item.title.toLowerCase().includes(query);
        });
        const pages=Math.max(1,Math.ceil(matches.length/size));page=Math.min(page,pages);
        const start=(page-1)*size;
        for(const item of matches.slice(start,start+size)){
            const row=template.content.firstElementChild.cloneNode(true);
            const title=row.querySelector('a');setNewsLink(title,item);
            if(!title.hasAttribute('href'))title.removeAttribute('target');
            const date=new Date(item.hidden_at||item.published_at);
            row.querySelector('.date-main').textContent=dateFormat.format(date);
            row.querySelector('.date-time').textContent=timeFormat.format(date);
            const sourceName=item.source_title||names.get(item.source_id)||'RSS';
            row.querySelector('.source-name').textContent=sourceName;
            row.querySelector('.source-icon').textContent=sourceName.split(/\s+/).map(s=>s[0]).join('').slice(0,2).toUpperCase();
            const check=row.querySelector('input');check.value=keyOf(item);check.checked=selected.has(check.value);
            check.setAttribute('aria-label',item.title);
            check.addEventListener('change',()=>{if(check.checked)selected.add(check.value);else selected.delete(check.value);updateSelection();});
            row.querySelector('button').addEventListener('click',()=>act([keyOf(item)]));
            rows.append(row);
        }
        document.querySelector('.badge-count').textContent=items.length;
        info.textContent=!items.length?'Скрытых новостей нет.':'Всего скрыто: '+items.length+' новостей';
        document.querySelector('#blacklist-total').textContent='Показано '+(matches.length?start+1:0)+'–'+Math.min(start+size,matches.length)+' из '+matches.length;
        renderPager(document.querySelector('#blacklist-pager'),pages,page,n=>{page=n;render();}); updateSelection();
    }
    function selectPage(checked){
        for(const box of rows.querySelectorAll('input')){box.checked=checked;if(checked) selected.add(box.value);else selected.delete(box.value);}
        updateSelection();
    }
    function filterChange(){selected.clear();page=1;render();}
    restoreSelected.disabled=forever.disabled=true;
    try{
        const [hidden,sources]=await Promise.all([loadNews('/news/hidden'),loadList('/news/sources')]);items=hidden;
        if(items.some(x=>x.kind==='post'))feed.add(new Option('Новости университета','post'));
        for(const source of sources){names.set(source.id,source.title||source.url);feed.add(new Option(names.get(source.id),source.id));}
        all.addEventListener('change',()=>selectPage(all.checked));
        document.querySelector('#clear-selection').addEventListener('click',()=>{selected.clear();render();});
        restoreSelected.addEventListener('click',()=>act([...selected]));
        forever.addEventListener('click',()=>{
            if(!selected.size||working)return;
            confirmCheck.checked=false;confirmButton.disabled=true;
            document.querySelector('#permanent-description').textContent='Выбрано записей: '+selected.size+'. Копии одной RSS-новости также будут удалены.';
            dialog.showModal();
        });
        confirmCheck.addEventListener('change',()=>confirmButton.disabled=!confirmCheck.checked);
        document.querySelector('#permanent-cancel').addEventListener('click',()=>dialog.close());
        confirmButton.addEventListener('click',()=>{if(!confirmCheck.checked)return;dialog.close();act([...selected],true);});
        search.addEventListener('input',filterChange);
        topSearch.addEventListener('input',()=>{search.value=topSearch.value;filterChange();});
        topSearch.closest('form').addEventListener('submit',e=>e.preventDefault());
        topSearch.closest('form').addEventListener('reset',()=>{search.value='';filterChange();});
        feed.addEventListener('change',filterChange);period.addEventListener('change',filterChange);
        render();
    }catch(error){info.textContent=error.message;}
})();
