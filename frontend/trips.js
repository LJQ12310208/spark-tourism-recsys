function escapeHtml(value){
  return String(value??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;");
}
const $ = id => document.getElementById(id);
const requestedCity = new URLSearchParams(location.search).get('city') || '福州市';
const cityLink = [...$('tripCities').children].find(a=>a.dataset.city===requestedCity);
const cityName = cityLink?.textContent;
function tripRequest(path, method, body){
  const params = new URLSearchParams({city:requestedCity});
  return Auth.request('trips/'+path+'?'+params,method,body);
}
const APP_STATE = {user:null, regSelectedTags:[], pendingAction:null};
const form = $('filters'), fields = form.elements;
let geo, data, visible=[], view='all', seq=0, current, selected=0, toastTimer;
function showToast(text){
  $('notice').textContent=text;
  $('notice').hidden=false;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>$('notice').hidden=true,3000);
}
function renderSelectableTagGrid(id, tags, count){
  $(count).textContent='已选 '+tags.length+' / 3';
  $(id).replaceChildren();
  for(const tag of data.tags){
    const b=document.createElement('button');
    b.type='button'; b.className='tag-pill'+(tags.includes(tag)?' selected':''); b.textContent=tag;
    b.onclick=()=>{
      if(tags.includes(tag)) tags.splice(tags.indexOf(tag),1);
      else if(tags.length<3) tags.push(tag);
      else return $('registerError').textContent='最多选择三个标签';
      $('registerError').textContent='';
      renderSelectableTagGrid(id,tags,count);
    };
    $(id).append(b);
  }
}
function login(fn){
  APP_STATE.pendingAction=fn;
  Auth.open('登录后收藏线路、记录浏览，并获得你的专属排序。');
}
function options(name,items){
  for(const value of items) fields[name].add(new Option(value,value));
}
function picture(site){
  if(!site.image)return '实景照片暂不可用';
  return '<img loading="lazy" referrerpolicy="no-referrer" src="'+escapeHtml(site.image)+'" alt="'+escapeHtml(site.name)+'" data-id="'+site.id+'">';
}
document.addEventListener('error',e=>{
  const img=e.target;
  if(!img.dataset?.id)return;
  const s=data.sites[img.dataset.id];
  if(s?.backup && !img.dataset.retried){
    img.dataset.retried='1'; img.src=s.backup;
  }else img.replaceWith(document.createTextNode('　实景照片暂不可用'));
},true);

async function refreshUserWeightsAndUI(){
  const n=++seq;
  const params=new URLSearchParams({city:requestedCity});
  for(const [k,v] of new FormData(form)) if(v && !['district','scope'].includes(k))params.set(k,v);
  const res=await Auth.request('trips?'+params);
  if(n!==seq)return;
  if(res.code!==200){
    $('cards').textContent=res.msg; showToast(res.msg); return;
  }
  data=res.data;
  $('btnLogout').hidden=!APP_STATE.user;
  $('adminLink').hidden=!data.can_manage;
  $('spotLink').textContent=APP_STATE.user?.spot_admin?'景点审核':'＋ 新增景点';
  $('account').textContent=APP_STATE.user?.username||'登录 / 注册';
  $('identity').textContent=APP_STATE.user?'已按你的兴趣排序':'游客 · 默认兴趣';
  render();
}
function district(name){
  fields.district.value=name;
  if(!name)fields.scope.value='';
  render();
}
function render(){
  const area=fields.district.value;
  fields.scope.hidden=!area;
  const pool=data.items.filter(r=>view==='all'||r[view]);
  if(view==='last_view')pool.sort((a,b)=>b.last_view-a.last_view);
  visible=pool.filter(r=>!area||(r.districts.includes(area)&&(!fields.scope.value||r.districts.length===1)));
  $('heading').textContent=(area||cityName)+'精选线路';
  $('count').textContent=visible.length+' / '+data.total+' 条';
  document.querySelectorAll('#tabs button').forEach(b=>b.classList.toggle('chosen',b.dataset.view===view));
  drawMap(pool,area);
  $('cards').innerHTML=visible.map(r=>{
    const stops=r.stops.map(id=>data.sites[id]);
    const cover=r.photos?.length?{image:"/api/trips/photos/"+r.photos[0],name:"投稿封面",id:0}:stops.find(s=>s.image&&!s.credit)||stops.find(s=>s.image)||stops[0];
    return `<article tabindex="0" role="button" data-id="${r.id}" aria-label="查看${escapeHtml(r.title)}">
    <div class="cover">${picture(cover)}<span>匹配 ${r.score} 分</span><button aria-label="收藏${escapeHtml(r.title)}" aria-pressed="${!!r.favorite}">${r.favorite?'♥':'♡'}</button><b>${r.districts.join(' · ')}</b></div>
    <div class="copy"><strong>${escapeHtml(r.title)}</strong>${r.submission?'<span class="chip">社区投稿</span>':''}<p>${stops.map(s=>escapeHtml(s.name)).join(' → ')}</p>
    ${[r.mode,r.pace,...r.people].map(t=>'<span class="chip">'+t+'</span>').join('')}
    <div class="row"><span>${r.duration} · ${stops.length} 站</span><span class="cost">约 ¥${r.cost} / 人</span></div></div></article>`;
  }).join('')||'<div class="empty">'+(!data.total?cityName+'线路暂未开放':'当前没有符合条件的线路，可重置筛选或切换列表。')+'</div>';
  for(const el of $('cards').children){
    if(!el.dataset.id)continue;
    const id=Number(el.dataset.id);
    el.onclick=e=>e.target.closest('button')?act(id,'toggle'):openTrip(id);
    el.onkeydown=e=>{if(e.target===el&&e.key==='Enter')openTrip(id)};
  }
}
function drawMap(pool,area){
  const svg=d3.select('#districtMap').html('').append('svg').attr('viewBox','0 0 480 370');
  const projection=d3.geoIdentity().reflectY(true).fitExtent([[20,16],[460,350]],geo);
  const path=d3.geoPath(projection);
  const inArea=name=>pool.filter(r=>!name||r.districts.includes(name));
  function tip(name){
    const rows=name===area?visible:inArea(name);
    $('mapTip').innerHTML='<b>'+(name||requestedCity)+' · '+rows.length+' 条</b>'+rows.slice(0,3).map(r=>
      '<button data-id="'+r.id+'">'+escapeHtml(r.title)+'　'+r.score+' 分</button>').join('');
    for(const b of $('mapTip').querySelectorAll('button'))b.onclick=()=>openTrip(+b.dataset.id);
  }
  tip(area);
  const offsets={'鼓楼区':[-21,-14],'台江区':[-23,5],'仓山区':[-20,22],'晋安区':[9,-36],'马尾区':[24,-12],'长乐区':[26,5],'闽侯县':[-32,-38]};
  if(requestedCity==='泉州市')Object.assign(offsets,{
    '南安市':[-12,-12],'鲤城区':[-40,8],'丰泽区':[33,8],'洛江区':[-8,-40],
    '惠安县':[23,-1],'泉港区':[8,-10],'晋江市':[-19,20],'石狮市':[23,17]
  });
  if(requestedCity==='三明市')Object.assign(offsets,{'宁化县':[-15,-6],'清流县':[9,10]});
  if(requestedCity==='厦门市')Object.assign(offsets,{'海沧区':[-15,0],'湖里区':[15,0]});
  if(requestedCity==='莆田市')Object.assign(offsets,{'城厢区':[-29,-8],'荔城区':[7,16],'涵江区':[10,-14]});
  if(requestedCity==='漳州市')Object.assign(offsets,{'芗城区':[-17,-14],'龙文区':[12,3],'龙海区':[27,13],'长泰区':[19,-10]});
  if(requestedCity==='宁德市')Object.assign(offsets,{'福安市':[6,4],'柘荣县':[-6,-7]});
  for(const f of geo.features){
    const name=f.properties.name, n=inArea(name).length;
    svg.append('path').attr('d',path(f)).attr('tabindex',0).attr('role','button').attr('aria-label',name+' '+n+'条')
      .attr('fill',name===area?'#e8a351':n?d3.interpolateRgb('#b3dcca','#28806f')(Math.min(1,n/7)):'#d7dfdb')
      .on('mouseenter focus',()=>tip(name)).on('click',()=>district(name))
      .on('keydown',e=>{if(e.key==='Enter')district(name)});
  }
  for(const f of geo.features){
    const name=f.properties.name,[x,y]=projection(f.properties.center),[dx,dy]=offsets[name]||[0,0];
    if(dx||dy)svg.append('line').attr('x1',x).attr('x2',x+dx).attr('y1',y).attr('y2',y+dy).attr('stroke','#436d60').attr('pointer-events','none');
    svg.append('text').attr('x',x+dx).attr('y',y+dy+4).text(name)
      .style('pointer-events','all').style('cursor','pointer')
      .on('mouseenter',()=>tip(name)).on('click',()=>district(name));
  }
}
function plan(id){return data.items.find(r=>r.id===id)}
let writes=Promise.resolve();
async function act(id,action,stars){
  if(!APP_STATE.user)return login(()=>act(id,action,stars));
  writes=writes.then(()=>saveAction(id,action,stars)).catch(()=>showToast('保存失败，请重试'));
  return writes;
}
async function saveAction(id,action,stars){
  if(!plan(id))return;
  if(action==='toggle')action=plan(id).favorite?'unfav':'fav';
  const res=await tripRequest(id+'/behavior','POST',{action,stars});
  if(res.code!==200){
    if($('detail').open)$('meta').textContent=res.msg;
    else showToast(res.msg);
    return;
  }
  await refreshUserWeightsAndUI();
  if($('detail').open&&current===id&&plan(id)) feedback(plan(id));
}
function openTrip(id){
  current=id; selected=0;
  const r=plan(id);
  $('name').textContent=r.title;
  $('meta').textContent=cityName+(r.submission?'社区投稿':'精选')+'　/　'+r.duration+'　·　'+r.mode+'　·　约 ¥'+r.cost+' / 人';
  $('detail').showModal(); $('detail').scrollTop=0;
  feedback(r); switchPanel(0); highlight(0);
  if(APP_STATE.user)act(id,'view');
}
function feedback(r){
  $('actions').innerHTML='<button>'+ (r.favorite?'♥ 已收藏':'♡ 收藏')+'</button>'+
    [1,2,3,4,5].map(n=>'<button class="star '+(n<=r.stars?'lit':'')+'" aria-label="评'+n+'星">★</button>').join('')+
    '<small>'+(r.average?'均分 '+r.average+' · '+r.count+' 人':'暂无评价')+'</small>';
  [...$('actions').querySelectorAll('button')].forEach((b,i)=>b.onclick=()=>act(r.id,i?'rate':'toggle',i||undefined));

}
function highlight(i,scroll=false){
  selected=i;
  const r=plan(current), stops=r.stops.map(id=>data.sites[id]), site=stops[i];
  $('hero').innerHTML=picture(site)+'<b>'+(i+1)+'　'+escapeHtml(site.name)+'</b>'+
    (site.credit?'<a href="'+site.credit+'" target="_blank" rel="noopener">作者与许可 ↗</a>':'');
  document.querySelectorAll('.stop').forEach((b,j)=>b.classList.toggle('active',i===j));
  if(scroll)document.querySelector('.stop.active')?.scrollIntoView({block:'nearest'});
  const svg=d3.select('#road').html('').append('svg').attr('viewBox','0 0 420 290');
  if(stops.some(s=>!s.point)){
    // 未录入坐标时只展示访问顺序，不在地图上虚构位置。
    svg.append('text').attr('x',210).attr('y',32).attr('text-anchor','middle')
      .text('部分站点暂无坐标 · 以下仅示意顺序');
    stops.forEach((stop,j)=>{
      const col=j%5, row=Math.floor(j/5);
      const marker=svg.append('g').attr('transform','translate('+(52+col*79)+','+(78+row*56)+')')
        .attr('role','button').attr('tabindex',0).attr('aria-label',stop.name)
        .on('click',()=>choose(j)).on('keydown',e=>{if(e.key==='Enter')choose(j)});
      marker.append('circle').attr('r',16).attr('fill',j===i?'#d56a2f':'#185346');
      marker.append('text').attr('class','num').attr('y',4).text(j+1);
      marker.append('title').text(stop.name);
    });
    return;
  }
  const proj=d3.geoIdentity().reflectY(true).fitExtent([[68,42],[352,246]],{type:'MultiPoint',coordinates:stops.map(s=>s.point)});
  const path=d3.geoPath(proj);
  svg.selectAll('path').data(geo.features).join('path').attr('d',path).attr('fill',f=>r.districts.includes(f.properties.name)?'#c9e4d6':'#e2ece5').attr('stroke','#fff').attr('stroke-width',2);
  const points=stops.map(s=>proj(s.point));
  const split=r.days[0][1].length;
  points.slice(1).forEach((pt,j)=>{
    svg.append('path').attr('d',d3.line()([points[j],pt])).attr('fill','none').attr('stroke',j+1>=split?'#bd591f':'#186757')
    .attr('stroke-width',3).attr('stroke-dasharray',j+1===split?'4 5':'none');
  });
  // 密集站点的编号错开，保留连线的真实端点。
  const badges=[];
  points.forEach(([x,y],j)=>{
    let bx=x,by=y;
    for(let k=0;k<24 && badges.some(([a,b])=>Math.hypot(a-bx,b-by)<35);k++){
      bx=x+Math.cos(k*2.4)*(38+k);
      by=y+Math.sin(k*2.4)*(38+k);
      if(by<33||by>250)by=y;
    }
    badges.push([bx,by]);
    if(x!==bx||y!==by)svg.append('line').attr('x1',x).attr('y1',y).attr('x2',bx).attr('y2',by).attr('stroke','#597469');
  });
  const order=points.map((_,j)=>j).filter(j=>j!==i).concat(i);
  for(const j of order){
    const [x,y]=badges[j];
    const marker=svg.append('g').attr('role','button').attr('tabindex',0).attr('aria-label',stops[j].name)
      .attr('transform','translate('+x+','+y+')').on('click',()=>choose(j)).on('keydown',e=>{if(e.key==='Enter')choose(j)});
    marker.append('circle').attr('r',j===i?16:13).attr('fill',j===i?'#d56a2f':'#185346').attr('stroke','white').attr('stroke-width',2);
    marker.append('text').attr('class','num').attr('y',4).text(j+1);
    if(j===i||points.length<=3)marker.append('text').attr('y',j===i?-23:31).text(stops[j].name);
  }
  function choose(j){selected=j;switchPanel(0);highlight(j,true)}
}
function clock(n){return [Math.floor(n/60),n%60].map(x=>String(x).padStart(2,'0')).join(':')}
function timeline(r){
  let i=0,out='<p>'+r.people.join(' / ')+' · '+r.pace+' · 共 '+Math.floor(r.minutes/60)+' 小时 '+r.minutes%60+' 分钟，含站间预留</p>';
  if(r.submission){
    out+='<p><b>社区投稿 · '+escapeHtml(r.author)+'</b></p><p class="tripIntro">'+escapeHtml(r.intro)+'</p>';
    if(r.photos.length)out+='<div class="tripPhotos">'+r.photos.map(id=>'<a target="_blank" rel="noopener" href="/api/trips/photos/'+id+'"><img alt="投稿照片" src="/api/trips/photos/'+id+'"></a>').join('')+'</div>';
  }
  r.days.forEach(([start,stops],d)=>{
    let [h,m]=start.split(':').map(Number),time=h*60+m;
    if(r.days.length>1)out+='<p><b>第 '+(d+1)+' 天</b></p>';
    for(const [id,stay,gap] of stops){
      time+=gap;
      const s=data.sites[id];
      if(gap)out+='<div class="gap"><small>'+r.mode+' · 转场 / 休息预留 '+gap+' 分钟</small></div>';
      out+='<button data-i="'+i+'" class="stop '+(i===selected?'active':'')+'"><strong>'+clock(time)+'</strong><div><b>'+(++i)+'　'+escapeHtml(s.name)+'</b><small>'+s.district+' · 停留 '+stay+' 分钟 · '+escapeHtml(s.location)+'</small>'+escapeHtml(s.note)+'</div></button>';
      time+=stay;
    }
    out+='<p>'+clock(time)+'　预计结束</p>';
  });
  return out+'<small>时间为策划估算。出发前请确认营业、预约和交通安排。</small>';
}
function switchPanel(n){

  const r=plan(current);
  [...$('sections').children].forEach((b,i)=>b.classList.toggle('chosen',n===i));
  const line=(k,v)=>'<div class="row"><span>'+k+'</span><b>'+v+'</b></div>';
  let out;
  if(n===0)out=timeline(r);
  if(n===1)out='<p>人均参考预算 · 人民币</p>'+r.costs.map((v,i)=>line(['门票与体验','当地交通','餐饮','住宿'][i],'¥ '+v)).join('')+
    line('预计合计','¥ '+r.cost)+'<p>按所列行程估算，不含出发地往返目的地的交通。预算为零表示未另留费用，实际价格请以现场为准。</p>';
  $('panel').innerHTML=out; $('panel').scrollTop=0;
  document.querySelectorAll('.stop').forEach(b=>b.onclick=()=>highlight(+b.dataset.i));
}
async function init(){
  if(!cityLink){
    $('cards').textContent='该城市尚未开通，请从顶部选择城市。';
    $('createTrip').hidden=true;
    return;
  }
  cityLink.setAttribute('aria-current','page');
  document.title='智游中国 · '+cityName+'线路推荐';
  $('cityLabel').textContent='福建省　/　'+requestedCity;
  $('cityName').textContent=cityName;
  $('returnMap').href+='&city='+encodeURIComponent(requestedCity);
  fields.district.options[0].textContent='全'+cityName;
  $('mapNote').textContent=cityName==='福州'?'平潭沿用景点库分区':'站点含估算坐标，路线仅示意游览顺序';
  const [status,map]=await Promise.all([Auth.request('health'),fetch('./'+cityLink.dataset.map+'.json').then(r=>r.json())]);
  geo=map;
  await Auth.restore();
  options('district',geo.features.map(f=>f.properties.name));
  options('duration',['半日','一日','两日','夜游']);
  options('mode',['步行','公交地铁','自驾']);
  options('people',['亲子','家庭','独自','情侣','朋友']);
  options('pace',['轻松','适中','紧凑']);
  await refreshUserWeightsAndUI();
  if(!data)return;
  options('tag',data.tags);
  Auth.bind(status.data?.mode==='mock');
  Studio.bind();
  const tripId=Number(new URLSearchParams(location.search).get('trip'));
  if(tripId){
    if(plan(tripId))openTrip(tripId);
    else showToast('该线路已下架，请选择其他线路');
  }
  $('account').onclick=()=>APP_STATE.user?location.assign('/') : Auth.open();
  $('city').onclick=()=>district('');
  $('close').onclick=()=>$('detail').close();
  $('detail').onclose=()=>current=null;
  [...$('sections').children].forEach((b,i)=>b.onclick=()=>switchPanel(i));
  form.onchange=e=>['district','scope'].includes(e.target.name)?district(fields.district.value):refreshUserWeightsAndUI();
  form.onreset=()=>setTimeout(()=>{view='all';refreshUserWeightsAndUI()},0);
  for(const b of $('tabs').children)b.onclick=()=>{
    const change=()=>{view=b.dataset.view;render()};
    if(!APP_STATE.user&&['favorite','last_view'].includes(b.dataset.view))login(change);else change();
  };
}
init().catch(e=>{console.error(e);$('cards').textContent='线路加载失败，请刷新后重试。'});
