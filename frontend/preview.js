const byId = id => document.getElementById(id);
const APP_STATE = {user:null,regSelectedTags:[],pendingAction:null};
const showToast = message => byId('info').textContent=message;
const distance = (a,b) => d3.geoDistance(a,b)*6371;
const centers = new Map();
let journey=[], geo, generation=0;
const selectedCities = () => [...byId('cities').querySelectorAll('[aria-pressed=true]')].map(b=>b.value);

// 每组已访问城市、每个终点只保留最短路径。最多九城，可直接求最短的开放路径。
function orderCities(cities,start){
  const n=cities.length, full=(1<<n)-1;
  const best=Array.from({length:full+1},()=>Array(n));
  const km=cities.map(a=>cities.map(b=>distance(centers.get(a),centers.get(b))));
  cities.forEach((city,i)=>{
    if(!start || city===start)best[1<<i][i]={length:0,path:[city]};
  });
  for(let mask=1;mask<full;mask++){
    best[mask].forEach((prev,i)=>{
      for(let j=0;j<n;j++){
        if(mask & (1<<j))continue;
        const next=best[mask | (1<<j)];
        const length=prev.length+km[i][j];
        if(!next[j] || length<next[j].length){
          next[j]={length,path:[...prev.path,cities[j]]};
        }
      }
    });
  }
  return best[full].filter(Boolean).sort((a,b)=>a.length-b.length)[0].path;
}

const NIGHT=160;
let preferences;
function transfer(city,next,mode){
  if(!next || city===next)return {fare:0,label:'同城续游'};
  const km=distance(centers.get(city),centers.get(next));
  const car={name:'自驾',time:km*1.35/65+0.5,cost:km*1.35*0.85+10};
  const rail={name:'高铁',time:km/140+1.5,cost:km*0.55+25};
  const leg=mode==='car'?car:rail;
  const fare=Math.ceil(leg.cost/5)*5;
  return {fare,label:leg.name+' · 约 '+Math.ceil(leg.time*2)/2+' 小时 · ¥'+fare};
}

async function loadCity(city){
  const result=await Auth.request('trips?'+new URLSearchParams({city}));
  if(result.code!==200)throw new Error(result.msg);
  return result.data;
}

function cityPool({city,items,sites},mode){
  const routes=items.filter(r=>{
    if(!['半日','一日'].includes(r.duration) || r.districts.includes('金门县'))return false;
    return !(mode==='rail' && r.mode==='自驾' || mode==='car' && r.mode==='公交地铁');
  }).map(r=>{
    const [h,m]=r.days[0][0].split(':').map(Number);
    const km=Math.max(0,...r.stops.filter(id=>sites[id].point).map(id=>distance(centers.get(city),sites[id].point)));
    const canLeave=r.duration==='半日' && h*60+m+r.minutes<=15*60;
    const rank=r.score+(r.duration==='一日'?10:0)-km*(mode==='car'?0.08:0.4);
    return {...r,rank,canLeave};
  }).sort((a,b)=>b.rank-a.rank);
  // 接口已按用户兴趣排序，去重后沿用这个顺序供手动挑选。
  const picks=[...new Set([...items.flatMap(r=>r.stops),...Object.values(sites).filter(s=>s.community).map(s=>s.id)])].filter(id=>sites[id]?.district!=='金门县');
  return {city,sites,routes,picks};
}

// 先留出换城日，再从兴趣优先、低价优先两组候选中补足同城游玩日。
function packagesFor(pool,leaving,maxDays){
  const choices=new Map();
  const {routes}=pool;
  for(const last of routes){
    if(leaving && !last.canLeave)continue;
    for(const list of [routes,[...routes].sort((a,b)=>a.cost-b.cost)]){
      const used=new Set(last.stops);
      const group=[last];
      let cost=last.cost,score=last.rank;
      function save(){
        const key=group.length+'-'+cost;
        if(!choices.has(key) || choices.get(key).score<score){
          choices.set(key,{cost,score,routes:[...group]});
        }
      }
      save();
      for(const r of list){
        if(group.length>=maxDays)break;
        if(r.stops.some(id=>used.has(id)))continue;
        r.stops.forEach(id=>used.add(id));
        group.unshift(r);
        cost+=r.cost;
        score+=r.rank-6*(group.length-1);
        save();
      }
    }
  }
  const groups=new Map();
  for(const choice of choices.values()){
    const n=choice.routes.length;
    if(!groups.has(n))groups.set(n,[]);
    groups.get(n).push(choice);
  }
  return [...groups.values()].flatMap(prune);
}

// 同一天数下，若已有更便宜且评分更高的组合，无需继续保留当前组合。
function prune(states){
  let best=-Infinity;
  return states.sort((a,b)=>a.cost-b.cost || b.score-a.score).filter(s=>{
    if(s.score<=best)return false;
    best=s.score;
    return true;
  });
}

function recommend(pools,prefs){
  const {days,mode,limit}=prefs;
  const legs=pools.map((p,i)=>transfer(p.city,pools[i+1]?.city,mode));
  const fixed=(days-1)*NIGHT+legs.reduce((n,l)=>n+l.fare,0);
  let states=new Map([[0,[{cost:fixed,score:0,groups:[]}]]]);
  pools.forEach((pool,i)=>{
    const options=packagesFor(pool,i<pools.length-1,days-pools.length+1);
    if(!options.length)throw new Error(pool.city+'暂无符合该出行方式和时间的线路，请切换出行方式或调整首站。');
    const next=new Map();
    for(const [count,plans] of states){
      for(const option of options){
        const length=count+option.routes.length;
        if(length>days-(pools.length-i-1))continue;
        if(!next.has(length))next.set(length,[]);
        for(const plan of plans){
          next.get(length).push({cost:plan.cost+option.cost,score:plan.score+option.score,
            groups:[...plan.groups,option.routes]});
        }
      }
    }
    states=new Map([...next].map(([n,plans])=>[n,prune(plans)]));
  });
  const plans=states.get(days);
  if(!plans)throw new Error('当前候选线路可安排至多 '+Math.max(...states.keys())+' 天，请缩短行程、增加城市或切换出行方式。');
  const best=plans.filter(p=>!limit || p.cost<=limit).at(-1);
  if(!best)throw new Error('预算不足，当前候选方案最低约 ¥'+plans[0].cost+' / 人，差 ¥'+(plans[0].cost-limit)+'。可提高预算或减少天数。');
  return {itinerary:buildDays(pools,best.groups,mode),score:best.score,cost:best.cost,mode};
}

function buildDays(pools,groups,mode){
  return groups.flatMap((group,i)=>group.map((route,j)=>{
    const {city,sites,routes}=pools[i];
    const last=j===group.length-1;
    const leaving=last && i<pools.length-1;
    return {city,sites,route,picks:pools[i].picks,leaving,options:routes.filter(r=>!leaving || r.canLeave),
      leg:transfer(city,last?pools[i+1]?.city:city,mode)};
  }));
}

function startMinutes(time){
  const [h,m]=time.split(':').map(Number);
  return h*60+m;
}
function clock(minutes){
  return [Math.floor(minutes/60),minutes%60].map(n=>String(n).padStart(2,'0')).join(':');
}

// 自选行程仅保存输入项，名称和可选站点在恢复时从当下的线路库读取。
function customRoute(pool,mode,custom){
  const {start,visits,cost}=custom;
  if(!/^([01][0-9]|2[0-3]):[0-5][0-9]$/.test(start) || !Array.isArray(visits) || visits.length>10
      || (cost!==null && (!Number.isSafeInteger(cost) || cost<0 || cost>999999)))return null;
  const stops=[];
  let minutes=0;
  for(const visit of visits){
    if(!Array.isArray(visit))return null;
    const [id,stay,gap]=visit;
    if(!pool.picks.includes(id) || stops.includes(id) || !Number.isInteger(stay) || stay<5 || stay>600 ||
       !Number.isInteger(gap) || gap<0 || gap>360 || (!stops.length && gap!==0))return null;
    stops.push(id);
    minutes+=stay+gap;
  }
  const end=startMinutes(start)+minutes;
  if(end>1440)return null;
  return {custom,stops,minutes,cost:cost??0,days:[[start,visits]],canLeave:end<=900,
    duration:minutes<=360?'半日':'一日',mode:mode==='car'?'自驾':'公交步行',
    title:stops.length?'自选 · '+stops.map(id=>pool.sites[id].name).join(' → '):'待选景点'};
}

function blankPlan(catalogs,prefs,counts){
  if(counts.length!==catalogs.length || counts.some(n=>!Number.isInteger(n)||n<1)
      || counts.reduce((a,b)=>a+b,0)!==prefs.days)throw new Error('请检查各城市的游玩天数。');
  const fare=mode=>catalogs.reduce((sum,c,i)=>sum+transfer(c.city,catalogs[i+1]?.city,mode).fare,0);
  const mode=prefs.mode==='auto'?(fare('rail')<=fare('car')?'rail':'car'):prefs.mode;
  const fixed=fare(mode)+(prefs.days-1)*NIGHT;
  if(prefs.limit && fixed>prefs.limit)throw new Error('城际交通和住宿已需 ¥'+fixed+'，请调整预算或天数。');
  const pools=catalogs.map(c=>cityPool(c,mode));
  const groups=pools.map((pool,i)=>Array.from({length:counts[i]},()=>
    customRoute(pool,mode,{start:'09:00',visits:[],cost:null})));
  return {mode,itinerary:buildDays(pools,groups,mode)};
}

function dayRecord(d){
  return d.route.custom?{city:d.city,custom:d.route.custom}:{city:d.city,id:d.route.id};
}

// 按原有城市、天数和线路编号恢复，避免浏览景点改变兴趣排序后覆盖手选线路。
function restorePlan(catalogs,prefs,saved){
  const mode=saved?.transport;
  if(!['rail','car'].includes(mode) || (prefs.mode!=='auto' && prefs.mode!==mode)
      || !Array.isArray(saved.routes) || saved.routes.length!==prefs.days)return null;
  const pools=catalogs.map(c=>cityPool(c,mode));
  const groups=[];
  let i=0;
  for(const pool of pools){
    const group=[], used=new Set();
    while(i<saved.routes.length && saved.routes[i]?.city===pool.city){
      const record=saved.routes[i];
      const route=record.custom?customRoute(pool,mode,record.custom):pool.routes.find(r=>r.id===record.id);
      if(!route || route.stops.some(id=>used.has(id)))return null;
      route.stops.forEach(id=>used.add(id));
      group.push(route);
      i++;
    }
    if(!group.length || (groups.length<pools.length-1 && !group.at(-1).canLeave))return null;
    groups.push(group);
  }
  if(i!==prefs.days)return null;
  const itinerary=buildDays(pools,groups,mode);
  const cost=itinerary.reduce((sum,d)=>sum+d.route.cost+d.leg.fare,(i-1)*NIGHT);
  return prefs.limit && cost>prefs.limit?null:{itinerary,mode,cost};
}

function choosePlan(catalogs,prefs){
  const results=[],errors=[];
  const modes=prefs.mode==='auto'?['rail','car']:[prefs.mode];
  for(const mode of modes){
    try{
      results.push(recommend(catalogs.map(c=>cityPool(c,mode)),{...prefs,mode}));
    }catch(e){
      errors.push((mode==='rail'?'高铁':'自驾')+' · '+e.message);
    }
  }
  if(!results.length)throw new Error(errors.join('　'));
  return results.sort((a,b)=>b.score-a.score || a.cost-b.cost)[0];
}

function totalCost(){
  return journey.reduce((sum,d)=>sum+d.route.cost+d.leg.fare,0)+(journey.length-1)*NIGHT;
}

function alternatives(day){
  const used=new Set(journey.filter(d=>d!==day && d.city===day.city).flatMap(d=>d.route.stops));
  const base=totalCost()-day.route.cost;
  return day.options.filter(r=>(!preferences.limit || base+r.cost<=preferences.limit) &&
    !r.stops.some(id=>used.has(id)));
}

function criteria(){
  const cities=selectedCities();
  const days=Number(byId('duration').value)||cities.length;
  const limit=byId('limit').valueAsNumber;
  const mode=byId('mode').value;
  let error='';
  if(cities.length<2)error='请选择至少两座城市';
  else if(days<cities.length)error='已选 '+cities.length+' 座城市，请至少安排 '+cities.length+' 天，或减少城市。';
  else if(!byId('limit').validity.valid || byId('limit').value && !Number.isSafeInteger(limit))error='请输入正整数预算，或留空表示不限。';
  return {cities,days,limit:limit||0,mode,error};
}

let manualOrder=null, itineraryOrder=[];
function drawOrder(cities){
  const start=byId('start');
  if(manualOrder){
    const kept=manualOrder.filter(c=>cities.includes(c));
    manualOrder=cities.length<2?null:[...kept,...cities.filter(c=>!kept.includes(c))];
    if(manualOrder)start.value=manualOrder[0];
  }
  itineraryOrder=manualOrder || (cities.length>1?orderCities(cities,start.value):cities);
  byId('sequence').hidden=cities.length<2;
  byId('resetOrder').disabled=!manualOrder && !start.value;
  const stops=byId('stops');
  stops.replaceChildren();
  itineraryOrder.forEach((city,i)=>{
    const chip=document.createElement('div');
    chip.draggable=true;
    chip.innerHTML='<button>←</button><span></span><button>→</button>';
    chip.querySelector('span').textContent=(i+1)+' '+city.slice(0,-1);
    chip.querySelectorAll('button').forEach((b,j)=>{
      const to=i+(j?1:-1);
      b.disabled=to<0 || to>=cities.length;
      b.setAttribute('aria-label',(j?'后移':'前移')+city);
      b.onclick=()=>moveCity(i,to);
    });
    chip.ondragstart=e=>e.dataTransfer.setData('application/x-city',city);
    chip.ondragover=e=>{e.preventDefault();chip.classList.add('target')};
    chip.ondragleave=()=>chip.classList.remove('target');
    chip.ondrop=e=>{
      e.preventDefault();
      chip.classList.remove('target');
      const from=itineraryOrder.indexOf(e.dataTransfer.getData('application/x-city'));
      if(from>=0 && from!==i)moveCity(from,i);
    };
    stops.append(chip);
  });
}

function moveCity(from,to){
  manualOrder=itineraryOrder.slice();
  manualOrder.splice(to,0,manualOrder.splice(from,1)[0]);
  refreshOrder();
}

let planned=false;
function refreshOrder(){
  const rerun=planned;
  const edited=hasEdits();
  const prior=edited?readDraft():null;
  updateChoices(!edited);
  if(rerun){
    const routes=edited?itineraryOrder.flatMap(city=>journey.filter(d=>d.city===city).map(dayRecord)):null;
    generate(routes?{transport:preferences.mode,routes}:null,false,null,prior);
  }
}

function updateChoices(save=true){
  planned=false;

  generation++;
  const cities=selectedCities(), n=cities.length;
  const start=byId('start'),prev=start.value;
  start.replaceChildren(new Option('自动安排',''),...cities.map(c=>new Option(c.slice(0,-1),c)));
  if(cities.includes(prev))start.value=prev;
  start.disabled=!n;
  drawOrder(cities);
  byId('count').textContent='想去的城市 · 已选 '+n+' 城';
  const {days,error}=criteria();
  byId('manual').disabled=byId('plan').disabled=!!error;
  byId('info').classList.toggle('error',n>=2 && !!error);
  byId('content').hidden=true;
  byId('summary').textContent=n<2?'选择目的地':days+' 天 '+(days-1)+' 夜';
  if(save)remember();
  showToast(error || '每城至少一天，预算包含市内游玩、城际交通和住宿。');
}

async function generate(saved,scroll=true,counts=null,prior=null){
  const keepPrevious=!byId('content').hidden || !!prior;
  const prefs=criteria();
  const {error}=prefs;
  if(error)return;
  byId('content').hidden=true;
  byId('info').classList.remove('error');
  const id=++generation;
  byId('manual').disabled=byId('plan').disabled=true;
  showToast('正在匹配已上架线路…');
  try{
    planned=true;
    const order=itineraryOrder;
    const catalogs=await Promise.all(order.map(loadCity));
    if(id!==generation)return;
    const restored=restorePlan(catalogs,prefs,saved);
    if(!restored && saved?.routes?.some(r=>r.custom)){
      throw new Error('自选行程无法按当前顺序恢复。请检查换城日是否在 15:00 前结束，或线路是否已下架。');
    }
    const plan=restored || (counts?blankPlan(catalogs,prefs,counts):choosePlan(catalogs,prefs));
    preferences={...prefs,mode:plan.mode,requestedMode:prefs.mode,durationInput:byId('duration').value};
    journey=plan.itinerary;
    byId('order').textContent=order.map(city=>city.slice(0,-1)).join(' →\u00a0');
    byId('days').replaceChildren();
    byId('map').replaceChildren();
    highlight=drawMap(geo);
    journey.forEach(createDay);
    budget();
    selectDay(counts?journey[0]:journey[saved?.index] || null);
    byId('content').hidden=false;
    const transport=plan.mode==='rail'?'高铁 + 公交步行':'自驾';
    const notice=restored?'已恢复上次行程 · ':saved?'原线路已不可用，已重新推荐 · ':'';
    if(counts || journey.some(d=>d.route.custom)){
      showToast(notice+transport+' · 可逐天自选景点，也可以采用推荐线路。');
    }else showToast(notice+transport+' · '+(APP_STATE.user?'已结合你的兴趣推荐':'已按默认兴趣推荐')+'，换线也会遵守预算上限。');
    if(counts)editDay(journey[0]);
    else if(scroll && !saved && matchMedia('(max-width:900px)').matches)byId('content').scrollIntoView();
  }catch(e){
    if(id===generation){
      if(keepPrevious && journey.length){
        if(prior){
          manualOrder=prior.manualOrder;
          byId('start').value=prior.start;
          drawOrder(selectedCities());
        }
        budget();
        byId('content').hidden=false;
      }
      byId('info').classList.add('error');
      showToast(e.message);
    }
  }finally{
    if(id===generation)byId('manual').disabled=byId('plan').disabled=false;
  }
}

async function init(){

  const [map,result]=await Promise.all([fetch('/fujian.json').then(r=>r.json()),Auth.request('trips/cities'),Auth.restore()]);
  if(result.code!==200)throw new Error(result.msg);
  geo=map;
  const open=new Set(result.data.map(d=>d.city));
  const saved=readDraft();
  const defaults=saved?.cities || [];
  for(const {properties:p} of geo.features){
    centers.set(p.name,p.center);
    const b=document.createElement('button');
    b.value=p.name;
    b.textContent=p.name.slice(0,-1);
    b.disabled=!open.has(p.name);
    if(b.disabled)b.title='该市暂未开放';
    b.setAttribute('aria-pressed',!b.disabled && defaults.includes(p.name));
    b.onclick=()=>{
      if(!allowReplace())return;
      b.setAttribute('aria-pressed',b.getAttribute('aria-pressed')!=='true');
      updateChoices();
    };
    byId('cities').append(b);
  }
  for(const action of ['all','clear']){
    byId(action).onclick=()=>{
      if(!allowReplace())return;
      if(action==='clear'){
        byId('duration').value=byId('limit').value='';
        byId('mode').value='auto';
      }
      for(const b of byId('cities').children)b.setAttribute('aria-pressed',!b.disabled && action==='all');
      updateChoices();
    };
  }
  for(let n=2;n<=30;n++)byId('duration').add(new Option(n+' 天',n));
  for(const key of ['duration','limit','mode']){
    if(saved?.inputs)byId(key).value=saved.inputs[key];
    byId(key).oninput=()=>{
      if(hasEdits() && key==='limit'){
        const input=byId(key), prefs=criteria();
        if(!prefs.error && (!prefs.limit || prefs.limit>=totalCost())){
          preferences.limit=prefs.limit;
          budget();
          remember(journey.find(d=>d.card.classList.contains('open')) || null);
          showToast('已更新预算，保留原行程。');
        }else{
          showToast(prefs.error || '预算低于已安排的费用 ¥'+totalCost()+'，暂时沿用原预算。');
        }
        return;
      }
      if(!allowReplace()){
        byId(key).value=key==='duration'?(preferences.durationInput || ''):preferences.requestedMode;
        return;
      }
      updateChoices();
    };
  }
  byId('limit').onblur=()=>{
    if(hasEdits())byId('limit').value=preferences.limit || '';
  };
  byId('start').onchange=()=>{
    const start=byId('start').value;
    if(manualOrder)manualOrder=start?[start,...manualOrder.filter(c=>c!==start)]:null;
    refreshOrder();
  };
  byId('resetOrder').onclick=()=>{
    manualOrder=null;
    byId('start').value='';
    refreshOrder();
  };
  document.addEventListener('click',e=>{
    if(!byId('content').hidden && !e.target.closest('#days article,#map g,a,dialog') && !byId('editor').open && byId('days').querySelector('.open'))selectDay(null);
  });
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape' && !document.querySelector('dialog[open]') && !byId('content').hidden)selectDay(null);
  });
  byId('plan').onclick=()=>{if(allowReplace())generate()};
  byId('manual').onclick=()=>{if(allowReplace())allocateDays()};
  for(const button of document.querySelectorAll('[data-close]')){
    button.onclick=()=>button.closest('dialog').close();
  }
  await bindCross();
  manualOrder=saved?.manualOrder || null;
  updateChoices(false);
  if(saved){
    const cities=selectedCities();
    if(cities.includes(saved.start)){
      byId('start').value=saved.start;
      drawOrder(cities);
    }
    if(cities.length!==saved.cities.length){
      remember();
      showToast('部分城市已暂停开放，请重新确认行程。');
    }else if(saved.routes)await generate(saved);
  }
  // 浏览器缓存可能保留了清空前的旧页面，返回时重新读取当前账号的最新草稿。
  window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
}

function drawMap(geo){
  const svg=d3.select('#map');
  const project=d3.geoIdentity().reflectY(true).fitExtent([[12,12],[508,412]],geo);
  const shapes=svg.selectAll('path').data(geo.features).join('path')
    .attr('d',d3.geoPath(project)).attr('stroke','#fff').attr('stroke-width',2);
  const other=geo.features.filter(f=>!journey.some(d=>d.city===f.properties.name));
  for(const f of other){
    const [x,y]=project(f.properties.centroid);
    svg.append('text').attr('x',x-(f.properties.name==='莆田市'?21:0)).attr('y',y)
      .text(f.properties.name.slice(0,-1));
  }
  const stops=journey.filter((d,i)=>!i || journey[i-1].city!==d.city);
  const points=stops.map(d=>project(geo.features.find(f=>f.properties.name===d.city).properties.center));
  svg.append('path').attr('d',d3.line()(points)).attr('stroke','#155343')
    .attr('stroke-width',3).attr('stroke-dasharray','6 5').attr('fill','none');
  const markers=svg.selectAll('g').data(stops).join('g')
    .attr('transform',(_,i)=>'translate('+points[i]+')').attr('role','button').attr('tabindex',0)
    .attr('aria-label',(d,i)=>'第'+(journey.indexOf(d)+1)+'天 '+d.city)
    .on('click',(_,d)=>selectDay(d,true))
    .on('keydown',(e,d)=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();selectDay(d,true)}});
  markers.append('circle').attr('r',16);
  markers.append('text').attr('class','number').text((_,i)=>i+1);
  markers.append('text').attr('class','city').attr('x',d=>['漳州市','泉州市','三明市','莆田市','龙岩市'].includes(d.city)?-46:46)
    .attr('y',d=>d.city==='泉州市'?-5:d.city==='厦门市'?15:0)
    .text(d=>d.city.slice(0,-1));
  return selected=>{
    shapes.attr('fill',f=>f.properties.name===selected?.city?'#edb77b':
      journey.some(d=>d.city===f.properties.name)?'#8fc6ac':'#cbe1d2');
    markers.attr('aria-pressed',d=>d.city===selected?.city);
  };
}

let highlight;
function draftKey(){
  return 'zhiyou.crossCity.v1.'+(APP_STATE.user?.user_id ?? 'guest');
}
function readDraft(){
  try{
    const draft=JSON.parse(sessionStorage.getItem(draftKey()));
    if(!Array.isArray(draft?.cities) || !draft.inputs)return null;
    if(draft.manualOrder && !Array.isArray(draft.manualOrder))return null;
    return draft;
  }catch{return null}
}
function remember(day){
  const draft={manualOrder,cities:selectedCities(),start:byId('start').value,
    inputs:{duration:byId('duration').value,mode:byId('mode').value,limit:byId('limit').value}};
  if(day!==undefined){
    draft.index=journey.indexOf(day);
    draft.transport=preferences.mode;
    draft.routes=journey.map(dayRecord);
  }
  try{
    if(!draft.cities.length && !draft.inputs.duration && !draft.inputs.limit && draft.inputs.mode==='auto'){
      sessionStorage.removeItem(draftKey());
    }else sessionStorage.setItem(draftKey(),JSON.stringify(draft));
  }catch{ /* 浏览器禁用存储时仍允许规划。 */ }
}
function selectDay(day,fromMap=false){
  if(day?.card.classList.contains('open'))day=null;
  remember(day);
  highlight(day);
  for(const d of journey){
    d.card.classList.toggle('open',d===day);
    d.head.setAttribute('aria-expanded',String(d===day));
    d.detail.hidden=d!==day;
  }
  if(fromMap && day)day.card.scrollIntoView({block:'nearest'});
}

function budget(){
  const filled=journey.filter(d=>d.route.stops.length).length;
  byId('progress').textContent=filled===journey.length?'已安排全部 '+filled+' 天':'已安排 '+filled+' / '+journey.length+' 天';
  journey.forEach((day,i)=>{
    const next=journey[i+1];
    const change=day.detail.querySelector('button');
    change.disabled=alternatives(day).length<(day.route.custom?1:2);
    change.textContent=change.disabled?'暂无可换线路':day.route.custom?'采用推荐线路':'换条线路';
    if(!next)return;
    const label=day.city===next.city?'继续游玩'+day.city.slice(0,-1):
      day.city.slice(0,-1)+' → '+next.city.slice(0,-1);
    day.transfer.innerHTML='<b>'+label+'</b>'+(day.leg.fare?day.leg.label:'')+
      '<span>住宿 ¥'+NIGHT+'</span>';
  });
  const sum=fn=>journey.reduce((n,d)=>n+fn(d),0);
  const local=sum(d=>d.route.cost),transit=sum(d=>d.leg.fare),hotel=(journey.length-1)*NIGHT;
  const missing=journey.filter(d=>d.route.custom?.cost===null).length;
  byId('balance').textContent=preferences.limit?'人均预算 ¥'+preferences.limit+' · 预计结余 ¥'+(preferences.limit-totalCost()):'';
  if(missing)byId('balance').textContent=(preferences.limit?'剩余可安排 ¥'+(preferences.limit-totalCost())+' · ':'')+missing+' 天市内费用待填';
  byId('local').textContent='¥'+local+(missing?' + 待填':'');
  byId('transit').textContent='¥'+transit;
  byId('hotel').textContent='¥'+hotel;
  byId('summary').innerHTML=journey.length+' 天 '+(journey.length-1)+' 夜 · '+sum(d=>d.route.stops.length)+' 站　'+(missing?'人均已计入':'人均约')+' <b>¥'+(local+transit+hotel)+'</b>';
}

function renderDay(day){
  const r=day.route;
  day.head.querySelector('b').textContent=day.city.slice(0,-1)+' · '+r.title;
  day.head.querySelector('small').textContent=r.duration+' · '+r.mode+' · '+r.stops.length+' 站 · 约 ¥'+r.cost+
    (journey.indexOf(day)<journey.length-1?' · 晚住'+journey[journey.indexOf(day)+1].city.slice(0,-1):' · 自由返程');
  if(r.custom){
    const cost=r.custom.cost===null?'费用待填':'¥'+r.cost;
    day.head.querySelector('small').textContent=(r.stops.length?r.days[0][0]+' – '+clock(startMinutes(r.days[0][0])+r.minutes)+' · '+r.stops.length+' 站 · '+cost:'展开后自选景点或采用推荐线路')+(day.leaving?' · 15:00 前结束':'');
  }
  day.detail.querySelector('.pending').hidden=!!r.stops.length;
  day.detail.querySelector('.editDay').textContent=r.custom && r.stops.length?'添加 / 编辑景点':'自选景点';
  const list=day.detail.querySelector('ol');
  list.replaceChildren();
  const [start,stops]=r.days[0];
  const [h,m]=start.split(':').map(Number);
  let minute=h*60+m;
  for(const [id,stay,gap] of stops){
    minute+=gap;
    const row=document.createElement('li');
    row.innerHTML='<time></time><span></span><small></small>';
    row.querySelector('time').textContent=[Math.floor(minute/60),minute%60].map(n=>String(n).padStart(2,'0')).join(':');
    row.querySelector('span').textContent=day.sites[id].name;
    row.querySelector('small').textContent=stay+' 分钟';
    list.append(row);
    minute+=stay;
  }
  const link=day.detail.querySelector('a');
  link.textContent=r.custom?'查看本市线路 →':'查看站点地图 →';
  link.href='/trips?'+new URLSearchParams(r.custom?{city:day.city}:{city:day.city,trip:r.id});
}

function createDay(day,i){
  day.card=document.createElement('article');
  day.card.innerHTML='<button class="dayHead"><span>第 '+(i+1)+' 天</span><span><b></b><small></small></span></button>'+
    '<div><p class="pending">这一天还没有安排景点</p><ol></ol><div class="tools"><button>换条线路</button><button class="editDay">自选景点</button><a>查看站点地图 →</a></div></div>';
  day.head=day.card.querySelector('.dayHead');
  day.detail=day.head.nextElementSibling;
  day.head.onclick=()=>selectDay(day);
  day.detail.querySelector('.editDay').onclick=()=>editDay(day);
  const change=day.detail.querySelector('button');
  change.onclick=()=>{
    if(day.route.custom && day.route.stops.length && !confirm('用推荐线路替换当天的自选景点？'))return;
    const options=alternatives(day);
    if(!options.length)return;
    day.route=options[(options.indexOf(day.route)+1)%options.length];
    remember(day);
    renderDay(day);
    budget();
  };
  renderDay(day);
  byId('days').append(day.card);
  if(i<journey.length-1){
    day.transfer=document.createElement('div');
    day.transfer.className='transfer';
    byId('days').append(day.transfer);
  }
}

if(typeof module!=='undefined' && module.exports){
  module.exports={centers,choosePlan,orderCities,restorePlan,blankPlan,customRoute,dayRecord};
}else init().catch(e=>{
  console.error(e);
  byId('summary').textContent=e.message;
});

function hasEdits(){
  return planned && journey.some(d=>d.route.custom);
}

function allowReplace(){
  return !hasEdits() || confirm('这会重新创建行程，替换已安排的自选景点。继续吗？');
}

function allocateDays(){
  const {days,error}=criteria();
  if(error)return;
  const size=itineraryOrder.length;
  if(days===size)return generate(null,true,Array(size).fill(1));
  const dialog=byId('allocation'), form=byId('splitForm');
  const container=byId('cityDays');
  container.replaceChildren();
  const inputs=itineraryOrder.map((city,i)=>{
    const label=document.createElement('label');
    label.textContent=city;
    const input=document.createElement('input');
    input.type='number';
    input.min=1;
    input.max=days-size+1;
    input.required=true;
    input.value=Math.floor(days/size)+(i<days%size?1:0);
    label.append(input);
    container.append(label);
    return input;
  });
  function counts(){return inputs.map(input=>input.valueAsNumber || 0)}
  function update(){
    const remaining=days-counts().reduce((sum,n)=>sum+n,0);
    byId('remaining').textContent='共 '+days+' 天 · '+(remaining===0?'已分配完毕':
      remaining>0?'还剩 '+remaining+' 天':'超出 '+(-remaining)+' 天');
    form.querySelector('.primary').disabled=!!remaining || !form.checkValidity();
  }
  form.oninput=update;
  form.onsubmit=e=>{
    e.preventDefault();
    dialog.close();
    generate(null,true,counts());
  };
  update();
  dialog.showModal();
}

function editDay(day){
  const dialog=byId('editor'), form=byId('editForm');
  const index=journey.indexOf(day);
  const [start,original]=day.route.days[0];
  const visits=original.map(stop=>[...stop]);
  const query=byId('query'), district=byId('district'), spend=byId('spend');
  const departure=byId('departure'), feedback=byId('feedback');
  const otherDays=new Map();
  journey.forEach((d,i)=>{
    if(d!==day && d.city===day.city)d.route.stops.forEach(id=>otherDays.set(id,i+1));
  });
  const areas=[...new Set(day.picks.map(id=>day.sites[id].district))];
  byId('editTitle').textContent='第 '+(index+1)+' 天 · '+day.city+'自选景点';
  byId('timeHint').textContent='可连续添加多个景点，每天最多 10 站。'+(day.leaving?'换城日请在 15:00 前结束。':'');
  byId('rankHint').textContent=APP_STATE.user?'按你的兴趣推荐':'按推荐线路排序';
  query.value='';
  district.replaceChildren(new Option('全部区县',''),...areas.map(a=>new Option(a,a)));
  departure.value=start;
  spend.value=day.route.custom?.cost??'';
  spend.placeholder=day.route.custom?'待填，含餐饮和交通':'原线路约 ¥'+day.route.cost+'，请重估';
  const base=totalCost()-day.route.cost;
  function calculate(){
    const cost=spend.value===''?null:spend.valueAsNumber;
    const route=customRoute(day,preferences.mode,{start:departure.value,visits,cost});
    const error=!visits.length?'请至少添加一个景点。':
      !route?'请检查时间和费用，行程不能跨过午夜。':
      day.leaving && !route.canLeave?'请缩短行程或提前出发，换城日需在 15:00 前结束。':
      preferences.limit && base+route.cost>preferences.limit?'总预算超出 ¥'+(base+route.cost-preferences.limit)+'，请调整费用。':'';
    feedback.classList.toggle('error',!!error);
    feedback.textContent=error || visits.length+' 站 · '+clock(startMinutes(departure.value)+route.minutes)+' 结束 · '+
      (preferences.limit?'全程剩余 ¥'+(preferences.limit-base-route.cost):'全程已计入 ¥'+(base+route.cost))+
      (cost===null?'（未含当天市内费用）':'');
    byId('applyDay').disabled=!!error;
    return error?null:route;
  }

  const next=byId('addNext');
  function canAdd(id){
    return !otherDays.has(id) && !visits.some(v=>v[0]===id);
  }
  function appendVisit(id){
    if(visits.length>=10 || !canAdd(id))return;
    visits.push([id,60,visits.length?20:0]);
    // 精确搜索和只含一处景点的区县不应阻断下一次选择。
    query.value='';
    if(district.value && !day.picks.some(k=>day.sites[k].district===district.value && canAdd(k))){
      district.value='';
    }
    drawVisits();
    byId('visits').scrollTop=byId('visits').scrollHeight;
  }
  next.onclick=()=>{
    query.value=district.value='';
    drawOptions();
    byId('options').scrollTop=0;
    query.focus({preventScroll:true});
    dialog.querySelector('.workbench').scrollTop=0;
  };
  // 输入法确认或搜索回车都不应触发整个表单提交。
  query.onkeydown=e=>{
    if(e.key!=='Enter' || e.isComposing)return;
    e.preventDefault();
    const term=query.value.trim().toLowerCase();
    if(!term)return;
    const matches=day.picks.filter(id=>canAdd(id) && (!district.value || district.value===day.sites[id].district)
      && day.sites[id].name.toLowerCase().includes(term));
    const exact=matches.find(id=>day.sites[id].name.toLowerCase()===term);
    if(exact!==undefined || matches.length===1)appendVisit(exact??matches[0]);
    else byId('options').querySelector('button:enabled')?.focus();
  };

  function drawOptions(){
    const list=byId('options');
    list.replaceChildren();
    const search=query.value.trim().toLowerCase();
    for(const id of day.picks){
      const s=day.sites[id];
      if(district.value && district.value!==s.district)continue;
      if(search && !s.name.toLowerCase().includes(search))continue;
      const selected=visits.findIndex(v=>v[0]===id);
      const b=document.createElement('button');
      b.type='button';
      b.innerHTML='<span><b></b><small></small></span><em></em>';
      b.querySelector('b').textContent=s.name;
      b.querySelector('small').textContent=s.district+(s.note?' · '+s.note:'');
      b.querySelector('em').textContent=otherDays.has(id)?'第 '+otherDays.get(id)+' 天已选':
        selected>=0?'已选 '+(selected+1):visits.length>=10?'已满':'＋ 添加';
      b.disabled=otherDays.has(id) || selected>=0 || visits.length>=10;
      b.onclick=()=>appendVisit(id);
      list.append(b);
    }
    if(!list.children.length)list.textContent='没有匹配的景点，试试其他名称或区县。';
  }

  function drawVisits(){
    byId('visitCount').textContent='已选 '+visits.length+' / 10 站';
    next.hidden=!visits.length;
    next.disabled=visits.length>=10 || !day.picks.some(canAdd);
    next.textContent=visits.length>=10?'当天已满 10 站':next.disabled?'本市景点已全部安排':'＋ 继续添加第 '+(visits.length+1)+' 站';
    const list=byId('visits');
    list.replaceChildren();
    if(!visits.length)list.textContent='先从景点列表添加第一站，再安排游玩时间。';
    visits.forEach((stop,i)=>{
      const row=document.createElement('div');
      row.className='visit';
      row.innerHTML='<div class="visitHead"><b></b><button type="button" aria-label="上移">↑</button>'+
        '<button type="button" aria-label="下移">↓</button><button type="button">移除</button></div>'+
        '<div class="timing"></div>';
      row.querySelector('b').textContent=(i+1)+' · '+day.sites[stop[0]].name;
      const [up,down,remove]=row.querySelectorAll('button');
      up.disabled=!i;
      down.disabled=i===visits.length-1;
      function swap(j){
        // 转场时长跟随站间位置，停留时长跟随景点。
        const target=visits[j];
        [stop[2],target[2]]=[target[2],stop[2]];
        [visits[i],visits[j]]=[target,stop];
        drawVisits();
      }
      up.onclick=()=>swap(i-1);
      down.onclick=()=>swap(i+1);
      remove.onclick=()=>{
        visits.splice(i,1);
        if(visits.length)visits[0][2]=0;
        drawVisits();
      };
      for(const key of (i?[2,1]:[1])){
        const label=document.createElement('label');
        const input=document.createElement('input');
        input.type='number';
        input.min=key===1?5:0;
        input.max=key===1?600:360;
        input.required=true;
        input.value=stop[key]??'';
        input.oninput=()=>{stop[key]=input.valueAsNumber};
        label.append(key===1?'停留 ':'转场 ',input,' 分钟');
        row.querySelector('.timing').append(label);
      }
      list.append(row);
    });
    drawOptions();
    calculate();
  }
  byId('emptyDay').onclick=()=>{
    visits.length=0;
    spend.value='';
    drawVisits();
  };
  query.oninput=district.onchange=drawOptions;
  form.onkeydown=e=>{
    if(e.key==='Enter' && e.target.tagName==='INPUT' && !e.isComposing)e.preventDefault();
  };
  form.oninput=calculate;
  form.onsubmit=e=>{
    e.preventDefault();
    const route=calculate();
    if(!route)return;
    day.route=route;
    renderDay(day);
    budget();
    remember(day);
    dialog.close();
    day.card.scrollIntoView({block:'nearest'});
  };
  drawVisits();
  dialog.showModal();
}
