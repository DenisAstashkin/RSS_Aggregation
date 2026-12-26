/* One real pagination helper reused by the management lists. */
function renderPager(nav, total, page, onSelect) {
    nav.replaceChildren();
    function button(label,target,disabled=false,current=false) {
        const b=document.createElement('button'); b.type='button'; b.textContent=label;
        b.disabled=disabled; if(current) b.setAttribute('aria-current','page');
        b.addEventListener('click',()=>onSelect(target));nav.append(b);
    }
    if(total<=1)return;
    button('‹',page-1,page===1);
    const numbers=[...new Set([1,total,page-1,page,page+1].filter(n=>n>=1&&n<=total))].sort((a,b)=>a-b);
    let previous=0;
    for(const n of numbers){
        if(previous && n>previous+1){const gap=document.createElement('span');gap.textContent='…';nav.append(gap);}
        button(n,n,false,n===page); previous=n;
    }
    button('›',page+1,page===total);
}
