// 沿用旧项目的 FormData 投稿、FileReader 预览与审核卡片交互。
const Studio=(()=>{
  const status={draft:'草稿',pending:'待审核',rejected:'已驳回',approved:'已发布',offline:'已下架',archived:'历史版本'};
  const names={mine:'我的投稿',review:'投稿审核',published:'线路管理',settings:'地区开放'};
  let store,tab='mine',filter='',keyword='',editor,dirty=false;
  const esc=v=>escapeHtml(v);
  const root=()=>document.getElementById('studio');
  const btn=(key,label,cls='')=>`<button type="button" data-do="${key}" class="${cls}">${label}</button>`;
  const choices=(list,current)=>list.map(v=>`<option ${v===current?'selected':''}>${v}</option>`).join('');
  const site=id=>store.sites.find(s=>s.id===id);
  const stamp=r=>r.submission?' · 稿件 #'+r.submission:'';
  const controls=(x)=>root().querySelector(x);
  const all=(x)=>[...root().querySelectorAll(x)];
  const canLeave=()=>!dirty||confirm('尚未保存当前编辑，确定离开吗？');
  function bind(){
    $('studioLink').onclick=()=>enter('mine');
    $('createTrip').onclick=()=>enter('new');
    $('adminLink').onclick=()=>enter('review');
    root().onclick=async e=>{
      const button=e.target.closest('button[data-do]');
      if(!button||button.disabled)return;
      button.disabled=true;
      try{await choose(button.dataset.do)}finally{button.disabled=false}
    };
    window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}});
    if(new URLSearchParams(location.search).has('studio'))enter('mine');
  }
  async function enter(key){
    if(!APP_STATE.user){
      APP_STATE.pendingAction=()=>enter(key);
      Auth.open('请登录后投稿，或查看你的线路审核进度。');return;
    }
    if(!canLeave())return;
    const res=await tripRequest('studio');
    if(res.code!==200)return showToast(res.msg);
    store=res.data;
    dirty=false;filter='';keyword='';
    tab=key==='new'?'mine':key;
    if(!store.admin&&tab!=='mine')tab='mine';
    document.querySelector('main').hidden=true;
    root().hidden=false;
    const url=new URL(location.href);url.searchParams.set('studio','1');history.replaceState(null,'',url);
    if(key==='new')compose();else dashboard();
    window.scrollTo(0,0);
  }
  function shell(title,sub,inner){
    root().innerHTML=`<div class="workHead"><div><small>${store.city}　/　${store.admin?'线路管理中心':'旅行创作中心'}</small>
      <h1>${title}</h1><p>${sub}</p></div><div>${btn('back','← 返回线路')}${!editor&&tab==='mine'?btn('new','＋ 新建线路','primary'):''}</div></div>
      <div class="workNav">${Object.entries(names).filter(([k])=>k==='mine'||store.admin).map(([k,n])=>btn('tab:'+k,n,tab===k?'selected':'')).join('')}<a href="/trips/preview?library=mine">我的跨市行程</a>${store.admin?'<a href="/trips/preview?library=pending">跨市审核</a>':''}</div>
      ${inner}`;
  }
  function dashboard(){
    editor=null;
    const pending=store.submissions?.filter(r=>r.status==='pending').length||0;
    const info={mine:'提交后可在这里查看进度。修改已发布的线路时，审核通过前仍展示原版。',review:'当前有 '+pending+' 份投稿等待审核。请核对线路、时间、预算与照片。',published:'管理精选线路与社区投稿。下架后，线路和投稿照片将停止公开展示。',settings:'此开关只影响'+store.city+'。关闭后保留已发布内容和历史记录。'};
    if(tab==='settings'){
      shell(names[tab],info[tab],`<div class="workCard row"><div><h2>${store.city}</h2><p>${store.enabled?'已开放 · 点击城市进入区县线路':'已关闭 · 点击城市显示普通景点'}</p></div>${btn('toggle',store.enabled?'暂停开放':'开启线路','primary')}</div>`);
      return;
    }
    const allowed=tab==='mine'?['draft','pending','rejected','approved','offline','archived']:tab==='review'?['pending','rejected','approved','archived']:['approved','offline'];
    if(tab==='review'&&!filter)filter='pending';
    shell(names[tab],info[tab],`<div class="studioFilters"><input id="query" placeholder="搜索线路或作者" value="${esc(keyword)}">
      <select id="state"><option value="all">全部状态</option>${allowed.map(k=>'<option value="'+k+'" '+(k===filter?'selected':'')+'>'+status[k]+'</option>').join('')}</select>
      <small id="resultsCount"></small></div><div id="works"></div>`);
    $('query').oninput=e=>{keyword=e.target.value;list()};
    $('state').onchange=e=>{filter=e.target.value;list()};
    list();
  }
  function rows(){
    if(tab==='mine')return store.mine;
    if(tab==='review')return store.submissions;
    return [...store.submissions.filter(r=>['approved','offline'].includes(r.status)),...store.official];
  }
  function list(){
    const items=rows().filter(r=>(!filter||filter==='all'||filter===r.status)&&(r.title+(r.author||'官方精选')).includes(keyword.trim()));
    $('resultsCount').textContent=items.length+' 条';
    $('works').innerHTML=items.map(r=>{
      const first=r.days?site(r.days[0][1][0][0]):null;
      const image=r.photos?.length?'<img class="workPic" alt="封面" data-photo="'+r.photos[0]+'">':first?.image?'<img class="workPic" referrerpolicy="no-referrer" src="'+esc(first.image)+'" alt="">':'';
      return `<article class="workCard row">${image}<div class="workBody"><small>${esc(r.author||'官方精选')}${stamp(r)}　${r.created||r.districts?.join(' · ')||''}</small>
      <h3>${esc(r.title)} <span class="badge ${r.status}">${status[r.status]}</span></h3>
      ${r.remark?'<p>处理意见　'+esc(r.remark)+'</p>':''}</div>
      ${btn('show:'+(r.submission||'o'+r.id),tab==='review'&&r.status==='pending'?'查看并审核':'查看详情','bordered')}</article>`;
    }).join('')||'<div class="empty">暂无符合条件的线路</div>';
    previews();
  }
  function previews(){
    const observer=new IntersectionObserver(entries=>entries.forEach(async entry=>{
      if(!entry.isIntersecting)return;
      const el=entry.target;observer.unobserve(el);
      const res=await Auth.request('trips/photos/'+el.dataset.photo+'/preview');
      if(res.code===200)el.src='data:image/jpeg;base64,'+res.data;
    }));
    all('img[data-photo]').forEach(el=>observer.observe(el));
  }
  function details(r){
    editor=r;
    const mine=tab==='mine', pending=r.status==='pending';
    const latest=mine&&store.mine.find(v=>v.id===r.id).submission===r.submission;
    const manage=tab==='published';
    if(!r.submission){
      return official(r);
    }
    const actions=mine?(latest&&!pending?btn('edit','编辑线路','primary'):''):
      manage?(r.status==='approved'?btn('offline','下架线路','danger'):btn('restore','恢复上架','primary')):
      pending?btn('reject','驳回','danger')+btn('approve','通过并发布','primary'):'';
    shell(esc(r.title),esc(r.author)+stamp(r)+'　·　'+status[r.status],`<article class="workCard">
      <div class="reviewGrid"><div><h3>行程安排</h3>${r.days.map(([t,stops],i)=>'<h4>第 '+(i+1)+' 天　'+t+' 出发</h4>'+stops.map(([id,n,gap],j)=>'<div class="reviewStop"><b>'+(j+1)+'　'+esc(site(id).name)+'</b><small>'+site(id).district+' · '+(gap?'转场 '+gap+' 分钟 · ':'')+'停留 '+n+' 分钟</small></div>').join('')).join('')}</div>
      <div><h3>出行信息</h3><p>${r.duration} · ${r.mode} · ${r.pace} · ${r.people.join('、')}</p>
      <h4>人均预算 ¥${r.costs.reduce((a,b)=>a+b)}</h4>${r.costs.map((n,i)=>['门票','交通','餐饮','住宿'][i]+' ¥'+n).join('　')}
      <p class="tripIntro">${esc(r.intro)||'未填写补充说明'}</p></div></div>
      <div class="reviewPhotos">${r.photos.map(id=>'<img data-photo="'+id+'" alt="投稿照片">').join('')}</div>
      ${r.remark?'<p>处理意见　'+esc(r.remark)+'</p>':''}
      ${!mine&&actions?remark():''}
      <div class="workActions">${btn('list','返回列表')}${actions}</div></article>`);
    previews();window.scrollTo(0,0);
  }
  const remark=()=>'<label>处理意见（驳回或下架必填）<textarea id="remark" maxlength="300" placeholder="写明需要修改的具体内容"></textarea></label>';
  function official(r){
    const live=r.status==='approved';
    shell(esc(r.title),'官方精选 · '+r.districts.join('、')+' · '+status[r.status],
      '<article class="workCard">'+(live?remark():'')+'<div class="workActions">'+btn('list','返回列表')+
      btn(live?'offline':'restore',live?'下架线路':'恢复上架',live?'danger':'primary')+'</div></article>');
  }
  let images=[];
  function compose(r){
    editor=r||{};
    images=(editor.photos||[]).map(id=>({id}));
    const select=(k,label)=>'<label>'+label+'<select name="'+k+'">'+choices(store.choices[k],editor[k])+'</select></label>';
    const costs=['门票与体验','当地交通','餐饮','住宿'];
    shell(r?'编辑线路':'新建线路','先选景点，再安排每一站的时间。'+store.city+'线路审核通过后将参与个性化推荐。',
      `<form id="workForm"><div class="editorGrid"><div>
      <section class="workCard"><h3>01　线路信息</h3>
      <label>线路名称<input name="title" maxlength="40" minlength="2" required placeholder="例如，${cityName}周末半日漫游" value="${esc(editor.title)}"></label>
      <div class="fieldRow">${select('duration','游玩时间')}${select('mode','交通方式')}${select('pace','游玩强度')}</div>
      <fieldset><legend>适合人群（可多选）</legend>${store.choices.people.map(v=>'<label><input type="checkbox" name="people" value="'+v+'" '+((editor.people||['朋友']).includes(v)?'checked':'')+'>'+v+'</label>').join('')}</fieldset>
      <label>线路介绍<textarea name="intro" maxlength="600" rows="4" placeholder="分享沿途看点、用餐建议与注意事项">${esc(editor.intro)}</textarea></label></section>
      <section class="workCard"><h3>02　行程安排</h3>
      <p>从${store.city}站点库中选择至少两个不同景点，可用箭头调整顺序。时间单位为分钟。</p>
      <p>本市新景点审核通过后会列在「已审核新景点」中。 ${btn('refreshSites','刷新景点','bordered')} <small id="siteStatus" role="status"></small></p>
      <div id="days"></div></section></div><div>
      <section class="workCard"><h3>03　实景照片</h3><p>首张为封面。最多 4 张，每张不超过 5 MB。支持 JPG、PNG 和 WebP。未上传时使用站点图片。</p>
      <div id="uploads"></div><label class="drop">＋ 选择照片或拖到这里<input type="file" accept="image/jpeg,image/png,image/webp" multiple id="pick"></label>
      <small>请上传本人拍摄或获授权的照片，避免包含个人隐私。</small></section>
      <section class="workCard"><h3>04　人均预算</h3><div class="costGrid">${costs.map((k,i)=>'<label>'+k+'（元）<input type="number" name="cost" required min="0" max="99999" value="'+(editor.costs?.[i]||0)+'"></label>').join('')}</div>
      <div class="row"><b>预计合计</b><b id="totalCost"></b></div></section>
      <div class="workActions">${btn('list','取消')}${btn('draft','保存草稿','bordered')}<button class="primary" type="submit">提交审核</button></div><p id="workError" role="alert"></p></div></div></form>`);
    const f=$('workForm');
    const init=editor.days||[['09:00',[[0,60,0],[0,60,20]]]];
    for(let d=0;d<2;d++){
      const [t,stops]=init[d]||['09:00',[[0,60,0]]];
      $('days').insertAdjacentHTML('beforeend','<div class="day"><label>第 '+(d+1)+' 天出发时间<input type="time" required value="'+t+'"></label><div class="stops"></div>'+btn('add:'+d,'＋ 添加景点','bordered')+'</div>');
      for(const stop of stops)addStop(d,stop);
    }
    sync();
    f.oninput=()=>{dirty=true;sync()};
    f.onsubmit=e=>{e.preventDefault();save('pending')};
    $('pick').onchange=e=>{pick(e.target.files);e.target.value=''};
    const drop=controls('.drop');
    drop.ondragover=e=>e.preventDefault();
    drop.ondrop=e=>{e.preventDefault();pick(e.dataTransfer.files)};
    drawPics();window.scrollTo(0,0);
  }
  function fillSites(select,id){
    const groups=new Map();
    select.replaceChildren(new Option('选择景点',''));
    for(const s of store.sites){
      const key=s.community?'已审核新景点':s.district;
      if(!groups.has(key)){
        const group=document.createElement('optgroup');
        group.label=key;
        groups.set(key,group);
        select.append(group);
      }
      groups.get(key).append(new Option(s.name,s.id));
    }
    select.value=id?String(id):'';
  }
  async function refreshSites(){
    const form=$('workForm');
    const res=await tripRequest('studio');
    if(!form || form!==$('workForm'))return;
    if(res.code!==200){$('siteStatus').textContent=res.msg;return}
    store.sites=res.data.sites;
    for(const select of all('.waypoint select'))fillSites(select,select.value);
    $('siteStatus').textContent='已刷新，共 '+store.sites.filter(s=>s.community).length+' 个已审核新景点';
  }
  function addStop(d,[id,stay,gap]=[0,60,20]){
    const list=all('.stops')[d];
    if(list.children.length>=10)return showToast('每天最多 10 站');
    const node=document.createElement('div');
    node.className='waypoint';
    node.innerHTML=`<label>景点<select required></select></label>
    <label>停留<input type="number" required min="5" max="600" value="${stay}"></label>
    <label>转场<input type="number" required min="0" max="360" value="${gap}"></label>
    <div><button type="button" title="上移">↑</button><button type="button" title="下移">↓</button><button type="button" title="移除">×</button></div>`;
    fillSites(node.querySelector('select'),id);
    list.append(node);
    node.onclick=e=>{
      if(e.target.tagName!=='BUTTON')return;
      const title=e.target.title;
      if(title==='上移'&&node.previousElementSibling)list.insertBefore(node,node.previousElementSibling);
      if(title==='下移'&&node.nextElementSibling)list.insertBefore(node.nextElementSibling,node);
      if(title==='移除'&&list.children.length>1)node.remove();
      dirty=true;sync();
    };
  }
  function sync(){
    const two=$('workForm').elements.duration.value==='两日';
    const second=all('.day')[1];second.hidden=!two;
    second.querySelectorAll('input,select').forEach(el=>el.disabled=!two);
    all('.waypoint').forEach(el=>{
      const gap=el.querySelectorAll('input')[1];
      gap.disabled=el.closest('.day').hidden||!el.previousElementSibling;
      if(!el.previousElementSibling)gap.value=0;
    });
    const costs=all('[name=cost]');
    costs[3].disabled=costs[3].parentElement.hidden=!two;
    $('totalCost').textContent='¥ '+costs.reduce((sum,el)=>sum+(el.disabled?0:Number(el.value)),0);
  }
  function pick(files){
    for(const file of files){
      if(images.length>=4){showToast('最多选择 4 张图片');break}
      if(file.size>5*1024*1024||!['image/jpeg','image/png','image/webp'].includes(file.type)){
        showToast('请选择 5 MB 以内的 JPG、PNG 或 WebP 图片');continue
      }
      const pic={file}, reader=new FileReader();
      images.push(pic);dirty=true;
      reader.onload=()=>{pic.url=reader.result;if($('uploads')&&images.includes(pic))drawPics()};
      reader.readAsDataURL(file);
    }
    drawPics();
  }
  function drawPics(){
    $('uploads').innerHTML=images.map((p,i)=>`<div><img alt="照片预览" ${p.id?'data-photo="'+p.id+'"':p.url?'src="'+p.url+'"':''}>
      <span>${i===0?'封面':btn('cover:'+i,'设为封面')}</span>${btn('remove:'+i,'移除')}</div>`).join('');
    previews();
  }
  let saving=false;
  async function save(status){
    const f=$('workForm');
    if(saving||!f.reportValidity())return;
    const vals=new FormData(f);
    const route=Object.fromEntries(['title','intro','duration','mode','pace'].map(k=>[k,vals.get(k)]));
    route.people=vals.getAll('people');route.costs=vals.getAll('cost').map(Number);
    route.days=all('.day').filter(el=>!el.hidden).map(day=>[
      day.querySelector('input').value,[...day.querySelectorAll('.waypoint')].map(el=>
      [...el.querySelectorAll('select,input')].map(field=>Number(field.value)))]);
    const body=new FormData();
    body.append('route',JSON.stringify(route));body.append('status',status);
    if(editor.submission)body.append('source',editor.submission);
    body.append('keep',JSON.stringify(images.filter(p=>p.id).map(p=>p.id)));
    for(const pic of images)if(pic.file)body.append('photos',pic.file);
    body.append('order',JSON.stringify(images.map(p=>p.id||0)));
    saving=true;
    f.inert=true;
    $('workError').textContent='正在保存…';
    const res=await tripRequest('submissions','POST',body);
    saving=false;f.inert=false;
    if(res.code!==200){$('workError').textContent=res.msg;showToast(res.msg);return}
    dirty=false;
    showToast(status==='draft'?'草稿已保存':'已提交，等待管理员审核');
    await enter('mine');
  }
  async function choose(key){
    if(saving)return;
    const [action,arg]=key.split(':');
    if(action==='back'){
      if(!canLeave())return;
      dirty=false;root().hidden=true;root().replaceChildren();
      document.querySelector('main').hidden=false;history.replaceState(null,'',cityLink.href);
      await refreshUserWeightsAndUI();return;
    }
    if(action==='tab')return enter(arg);
    if(action==='new')return enter('new');
    if(action==='list'){if(canLeave()){dirty=false;dashboard();window.scrollTo(0,0)}return}
    if(action==='show')return details(rows().find(r=>String(r.submission||'o'+r.id)===arg));
    if(action==='edit')return compose(editor);
    if(action==='refreshSites')return refreshSites();
    if(action==='add'){dirty=true;addStop(+arg);sync();return}
    if(action==='draft')return save('draft');
    if(action==='remove'||action==='cover'){
      const [pic]=images.splice(+arg,1);if(action==='cover')images.unshift(pic);
      dirty=true;drawPics();return;
    }
    let res;
    if(action==='toggle'){
      if(!confirm((store.enabled?'暂停':'开放')+store.city+'线路公开展示？'))return;
      res=await tripRequest('city','PUT',{enabled:!store.enabled});
    }else{
      const remark=$('remark')?.value.trim()||'';
      if(['reject','offline'].includes(action)&&!remark)return showToast('请填写处理意见');
      if(!confirm('确认执行该操作？'))return;
      res=await tripRequest(editor.id+'/review','POST',{decision:action,submission:editor.submission,remark});
    }
    if(res.code!==200)return showToast(res.msg);
    showToast('处理成功');await enter(tab);
  }
  return {bind};
})();
