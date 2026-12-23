
(function(){
  var KEY='genrank_plan_v1', BKEY='genrank_budget_v1';
  var PREFIX=(document.body&&document.body.getAttribute('data-prefix'))||'';
  var mem=[], storageOk=true;
  function read(){
    try{ var raw=localStorage.getItem(KEY); return raw?JSON.parse(raw):[]; }
    catch(e){ storageOk=false; return mem; }
  }
  function write(list){
    mem=list;
    try{ localStorage.setItem(KEY, JSON.stringify(list)); }catch(e){ storageOk=false; }
  }
  function esc(s){ return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];}); }
  function toast(msg){
    var t=document.getElementById('toast');
    if(!t){ t=document.createElement('div'); t.id='toast'; t.setAttribute('role','status'); document.body.appendChild(t); }
    t.textContent=msg; t.className='show';
    clearTimeout(t._tm); t._tm=setTimeout(function(){ t.className=''; }, 2400);
  }
  function copyText(text, cb){
    function fallback(){
      try{
        var ta=document.createElement('textarea'); ta.value=text; ta.style.position='fixed'; ta.style.opacity='0';
        document.body.appendChild(ta); ta.select(); var ok=document.execCommand('copy'); document.body.removeChild(ta); cb(ok);
      }catch(e){ cb(false); }
    }
    if(navigator.clipboard && navigator.clipboard.writeText){
      navigator.clipboard.writeText(text).then(function(){cb(true);}, fallback);
    } else { fallback(); }
  }
  function findIdx(list, id){ for(var i=0;i<list.length;i++){ if(list[i].id===id) return i; } return -1; }
  function syncButtons(){
    var l=read(); var btns=document.querySelectorAll('[data-plan-add]');
    for(var i=0;i<btns.length;i++){
      var b=btns[i]; var on=findIdx(l, b.getAttribute('data-id'))>=0;
      b.setAttribute('aria-pressed', on?'true':'false');
      if(on) b.classList.add('on'); else b.classList.remove('on');
      b.textContent = on ? '✓ 담김 (빼기)' : '＋ 살 것 담기';
    }
    var c=document.getElementById('plan-count'); if(c){ c.textContent = l.length ? (' (' + l.length + ')') : ''; }
  }
  function won(n){ try{ return Number(n).toLocaleString('ko-KR')+'원'; }catch(e){ return n+'원'; } }
  function getBudget(){ try{ var b=localStorage.getItem(BKEY); return b?Number(b):0; }catch(e){ return 0; } }
  function total(){
    var box=document.getElementById('plan-total'); if(!box) return;
    var list=read(); var sum=0, priced=0, i;
    for(i=0;i<list.length;i++){ if(list[i].price){ sum+=Number(list[i].price)||0; priced++; } }
    var budget=getBudget();
    var html='<div class="row"><span>담은 것</span><b>'+list.length+'개</b></div>'+
      '<div class="row"><span>가격을 적은 것</span><b>'+priced+'개</b></div>'+
      '<div class="row"><span>합계</span><b>'+won(sum)+'</b></div>';
    if(budget>0){
      var left=budget-sum;
      html+='<div class="row"><span>예산</span><b>'+won(budget)+'</b></div>'+
        '<div class="row '+(left<0?'over':'')+'"><span>'+(left<0?'예산 초과':'남는 예산')+'</span><b>'+won(Math.abs(left))+'</b></div>';
    } else {
      html+='<div class="row"><span>예산</span><span class="small">위에 넣으면 남는 예산을 계산합니다</span></div>';
    }
    box.innerHTML=html;
  }
  function renderPlan(){
    var box=document.getElementById('plan-list'); if(!box) return;
    var banner=document.getElementById('plan-banner');
    if(banner) banner.innerHTML = storageOk ? '' : '<div class="banner">브라우저가 저장(localStorage)을 막고 있어 이 화면을 닫으면 목록이 사라집니다. 시크릿 모드가 아니면 정상 저장됩니다.</div>';
    var list=read();
    if(!list.length){
      box.innerHTML='<div class="note">아직 담은 것이 없습니다. <a href="index.html">첫 화면</a>이나 <a href="vs/products-baby-diapering.html">기저귀 대조 화면</a>에서 “＋ 살 것 담기”를 눌러 보세요.</div>';
      total(); return;
    }
    var html='';
    for(var i=0;i<list.length;i++){
      var it=list[i];
      html += '<div class="plan-item">'
        + '<div><div class="p-cat">'+esc(it.cat)+'</div><div class="p-brand">'+esc(it.brand)+'</div>'
        + '<div class="p-q">'+esc(it.q)+'</div>'
        + '<div class="act-btns">'
        + '<a class="abtn sm" href="'+esc(it.danawa)+'" target="_blank" rel="noopener">다나와 최저가 ↗</a>'
        + '<a class="abtn sm" href="'+esc(it.naver)+'" target="_blank" rel="noopener">네이버 쇼핑 ↗</a>'
        + '<a class="abtn sm" href="'+esc(it.coupang)+'" target="_blank" rel="noopener">쿠팡 ↗</a>'
        + '<a class="abtn sm" href="'+esc(it.url)+'">질문 화면</a>'
        + '</div></div>'
        + '<div class="plan-side"><input class="p-price" type="number" min="0" step="1000" inputmode="numeric" placeholder="가격(원)" value="'+esc(it.price||'')+'" data-price="'+esc(it.id)+'" aria-label="'+esc(it.brand)+' 가격">'
        + '<button class="abtn sm" type="button" data-plan-remove="'+esc(it.id)+'">빼기</button></div>'
        + '</div>';
    }
    box.innerHTML=html; total();
  }
  function planText(){
    var list=read(); var out='[가성비라고 물으면 — 내 살 것 목록]';
    var sum=0;
    for(var i=0;i<list.length;i++){
      var it=list[i]; if(it.price) sum+=Number(it.price)||0;
      out += '\n'+(i+1)+'. '+it.cat+' · '+it.brand+' — “'+it.q+'”'+(it.price?(' · '+won(it.price)):'');
    }
    if(sum) out += '\n합계: '+won(sum);
    var budget=getBudget(); if(budget>0) out += ' / 예산 '+won(budget)+(sum<=budget?(' (남음 '+won(budget-sum)+')'):(' (초과 '+won(sum-budget)+')'));
    out += '\n출처: GenRank.com · '+location.origin+location.pathname.replace(/plan\.html?$/, '');
    return out;
  }
  document.addEventListener('click', function(ev){
    var t=ev.target;
    while(t && t!==document && !(t.getAttribute && (t.getAttribute('data-plan-add')!==null || t.getAttribute('data-plan-remove')!==null || t.getAttribute('data-copy-text')!==null || t.id==='plan-copy' || t.id==='plan-clear' || t.getAttribute('data-retry-status')!==null))) t=t.parentNode;
    if(!t || t===document) return;
    if(t.getAttribute('data-plan-add')!==null){
      ev.preventDefault();
      var id=t.getAttribute('data-id'); var list=read(); var idx=findIdx(list,id);
      if(idx>=0){ list.splice(idx,1); write(list); syncButtons(); renderPlan(); toast('목록에서 뺐어요'); }
      else {
        list.push({id:id, brand:t.getAttribute('data-brand'), cat:t.getAttribute('data-cat'), q:t.getAttribute('data-q'),
          url:t.getAttribute('data-url'), danawa:t.getAttribute('data-danawa'), naver:t.getAttribute('data-naver'), coupang:t.getAttribute('data-coupang'), price:''});
        write(list); syncButtons(); renderPlan(); toast('살 것 목록에 담았어요 — 상단 “내 목록”에서 확인');
      }
      return;
    }
    if(t.getAttribute('data-plan-remove')!==null){
      var rid=t.getAttribute('data-plan-remove'); var l2=read(); var k=findIdx(l2,rid); if(k>=0){ l2.splice(k,1); write(l2); syncButtons(); renderPlan(); toast('목록에서 뺐어요'); }
      return;
    }
    if(t.getAttribute('data-copy-text')!==null){
      copyText(t.getAttribute('data-copy-text'), function(ok){ toast(ok?'복사했어요 — 카카오톡·메모장에 붙여넣기':'복사가 막혔어요. 길게 눌러 직접 복사해 주세요.'); });
      return;
    }
    if(t.id==='plan-copy'){ copyText(planText(), function(ok){ toast(ok?'목록 전체를 복사했어요 — 카카오톡·메모장에 붙여넣기':'복사가 막혔어요. 직접 선택해 복사해 주세요.'); }); return; }
    if(t.id==='plan-clear'){ if(window.confirm('담은 것을 모두 비울까요?')){ write([]); syncButtons(); renderPlan(); toast('목록을 비웠어요'); } return; }
    if(t.getAttribute('data-retry-status')!==null){ loadStatus(); return; }
  });
  document.addEventListener('input', function(ev){
    var t=ev.target;
    if(t && t.getAttribute && t.getAttribute('data-price')!==null){
      var id=t.getAttribute('data-price'); var l=read(); var k=findIdx(l,id);
      if(k>=0){ l[k].price=t.value; write(l); total(); }
      return;
    }
    if(t && t.id==='budget'){ try{ localStorage.setItem(BKEY, t.value||''); }catch(e){} total(); }
  });
  function loadStatus(){
    var el=document.getElementById('data-status'); if(!el) return;
    el.innerHTML='<span class="skel" style="display:inline-block;width:180px;height:10px;margin:0"></span>';
    var ctl = (window.AbortController ? new AbortController() : null);
    var tm = setTimeout(function(){ if(ctl) ctl.abort(); }, 6000);
    fetch(PREFIX+'status.json', {cache:'no-store', signal: ctl?ctl.signal:undefined}).then(function(r){ if(!r.ok) throw new Error('HTTP '+r.status); return r.json(); }).then(function(s){
      clearTimeout(tm);
      var lr=s.last_refresh||{};
      var note;
      if(lr.status==='ok'){ note='자동 갱신 성공'+(lr.finished_at?(' ('+lr.finished_at+')'):'')+' · '+s.week_start+' 주 측정 · 출처: GenRank.com'; }
      else if(lr.status){ note='자동 갱신 실패('+(lr.note||'오류')+') — 캐시된 데이터로 표시 중 · '+s.week_start+' 주 측정 · 출처: GenRank.com'; }
      else { note=s.week_start+' 주 측정 · 출처: GenRank.com'; }
      el.textContent='데이터 상태: '+note;
    }).catch(function(){
      clearTimeout(tm);
      el.innerHTML='데이터 상태를 불러오지 못했습니다 — 캐시된 화면으로 표시 중.<button type="button" data-retry-status="1">다시 시도</button>';
    });
  }
  function init(){
    var b=document.getElementById('budget'); if(b){ b.value = getBudget()||''; }
    syncButtons(); renderPlan(); loadStatus();
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
