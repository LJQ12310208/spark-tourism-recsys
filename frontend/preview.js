const byId = id => document.getElementById(id);
const APP_STATE = {user:null};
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
    const km=Math.max(...r.stops.map(id=>distance(centers.get(city),sites[id].point)));
    const canLeave=r.duration==='半日' && h*60+m+r.minutes<=15*60;
    const rank=r.score+(r.duration==='一日'?10:0)-km*(mode==='car'?0.08:0.4);
    return {...r,rank,canLeave};
  }).sort((a,b)=>b.rank-a.rank);
  return {city,sites,routes};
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
  const itinerary=best.groups.flatMap((group,i)=>group.map((route,j)=>{
    const {city,sites,routes}=pools[i];
    const last=j===group.length-1;
    const leaving=last && i<pools.length-1;
    return {city,sites,route,options:routes.filter(r=>!leaving || r.canLeave),
      leg:last?legs[i]:transfer(city,city,mode)};
  }));
  return {itinerary,score:best.score,cost:best.cost,mode};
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

function updateChoices(){
  generation++;
  const cities=selectedCities(), n=cities.length;
  const start=byId('start'),prev=start.value;
  start.replaceChildren(new Option('自动安排',''),...cities.map(c=>new Option(c.slice(0,-1),c)));
  if(cities.includes(prev))start.value=prev;
  byId('count').textContent='想去的城市 · 已选 '+n+' 城';
  const {days,error}=criteria();
  byId('plan').disabled=!!error;
  byId('info').classList.toggle('error',!!error);
  byId('content').hidden=true;
  byId('summary').textContent=n<2?'选择目的地':days+' 天 '+(days-1)+' 夜';
  showToast(error || '每城至少一天，预算包含市内游玩、城际交通和住宿。');
}

async function generate(saved){
  const prefs=criteria();
  const {cities,error}=prefs;
  if(error)return;
  byId('content').hidden=true;
  byId('info').classList.remove('error');
  const id=++generation;
  byId('plan').disabled=true;
  showToast('正在匹配已上架线路…');
  try{
    const order=orderCities(cities,byId('start').value);
    const catalogs=await Promise.all(order.map(loadCity));
    if(id!==generation)return;
    const plan=choosePlan(catalogs,prefs);
    preferences={...prefs,mode:plan.mode};
    journey=plan.itinerary;
    if(saved?.routes?.length===journey.length){
      const restored=journey.map((d,i)=>d.options.find(r=>r.id===saved.routes[i]));
      if(restored.every(Boolean)){
        const cost=totalCost()+restored.reduce((n,r,i)=>n+r.cost-journey[i].route.cost,0);
        if(!prefs.limit || cost<=prefs.limit)journey.forEach((d,i)=>d.route=restored[i]);
      }
    }
    byId('order').textContent=order.map(city=>city.slice(0,-1)).join(' →\u00a0');
    byId('days').replaceChildren();
    byId('map').replaceChildren();
    highlight=drawMap(geo);
    journey.forEach(createDay);
    budget();
    selectDay(journey[saved?.index] || journey[0]);
    byId('content').hidden=false;
    const transport=plan.mode==='rail'?'高铁 + 公交步行':'自驾';
    showToast(transport+' · '+(APP_STATE.user?'已结合你的兴趣推荐':'已按默认兴趣推荐')+'，换线也会遵守预算上限。');
    if(!saved && matchMedia('(max-width:900px)').matches)byId('content').scrollIntoView();
  }catch(e){
    if(id===generation){
      byId('info').classList.add('error');
      showToast(e.message);
    }
  }finally{
    if(id===generation)byId('plan').disabled=false;
  }
}

async function init(){
  const saved=history.state;
  const [map,result]=await Promise.all([fetch('/fujian.json').then(r=>r.json()),Auth.request('trips/cities'),Auth.restore()]);
  if(result.code!==200)throw new Error(result.msg);
  geo=map;
  const open=new Set(result.data.map(d=>d.city));
  const defaults=saved?.cities || ['福州市','泉州市','厦门市'];
  for(const {properties:p} of geo.features){
    centers.set(p.name,p.center);
    const b=document.createElement('button');
    b.value=p.name;
    b.textContent=p.name.slice(0,-1);
    b.disabled=!open.has(p.name);
    if(b.disabled)b.title='该市暂未开放';
    b.setAttribute('aria-pressed',!b.disabled && defaults.includes(p.name));
    b.onclick=()=>{
      b.setAttribute('aria-pressed',b.getAttribute('aria-pressed')!=='true');
      updateChoices();
    };
    byId('cities').append(b);
  }
  for(const action of ['all','clear']){
    byId(action).onclick=()=>{
      for(const b of byId('cities').children)b.setAttribute('aria-pressed',!b.disabled && action==='all');
      updateChoices();
    };
  }
  for(let n=2;n<=30;n++)byId('duration').add(new Option(n+' 天',n));
  for(const key of ['duration','limit','mode']){
    if(saved?.inputs)byId(key).value=saved.inputs[key];
    byId(key).oninput=updateChoices;
  }
  byId('start').onchange=updateChoices;
  byId('plan').onclick=()=>generate();
  updateChoices();
  if(selectedCities().includes(saved?.start))byId('start').value=saved.start;
  await generate(saved || {});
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
    shapes.attr('fill',f=>f.properties.name===selected.city?'#edb77b':
      journey.some(d=>d.city===f.properties.name)?'#8fc6ac':'#cbe1d2');
    markers.attr('aria-pressed',d=>d.city===selected.city);
  };
}

let highlight;
function remember(day){
  history.replaceState({cities:selectedCities(),start:byId('start').value,index:journey.indexOf(day),
    inputs:{duration:byId('duration').value,mode:byId('mode').value,limit:byId('limit').value},routes:journey.map(d=>d.route.id)},'');
}
function selectDay(day,fromMap=false){
  remember(day);
  highlight(day);
  for(const d of journey){
    d.card.classList.toggle('open',d===day);
    d.head.setAttribute('aria-expanded',String(d===day));
    d.detail.hidden=d!==day;
  }
  if(fromMap)day.card.scrollIntoView({block:'nearest'});
}

function budget(){
  journey.forEach((day,i)=>{
    const next=journey[i+1];
    const change=day.detail.querySelector('button');
    change.disabled=alternatives(day).length<2;
    change.textContent=change.disabled?'暂无符合条件的替换线路':'换条线路';
    if(!next)return;
    const label=day.city===next.city?'继续游玩'+day.city.slice(0,-1):
      day.city.slice(0,-1)+' → '+next.city.slice(0,-1);
    day.transfer.innerHTML='<b>'+label+'</b>'+(day.leg.fare?day.leg.label:'')+
      '<span>住宿 ¥'+NIGHT+'</span>';
  });
  const sum=fn=>journey.reduce((n,d)=>n+fn(d),0);
  const local=sum(d=>d.route.cost),transit=sum(d=>d.leg.fare),hotel=(journey.length-1)*NIGHT;
  byId('balance').textContent=preferences.limit?'人均预算 ¥'+preferences.limit+' · 预计结余 ¥'+(preferences.limit-totalCost()):'';
  byId('local').textContent='¥'+local;
  byId('transit').textContent='¥'+transit;
  byId('hotel').textContent='¥'+hotel;
  byId('summary').innerHTML=journey.length+' 天 '+(journey.length-1)+' 夜 · '+sum(d=>d.route.stops.length)+' 站　人均约 <b>¥'+(local+transit+hotel)+'</b>';
}

function renderDay(day){
  const r=day.route;
  day.head.querySelector('b').textContent=day.city.slice(0,-1)+' · '+r.title;
  day.head.querySelector('small').textContent=r.duration+' · '+r.mode+' · '+r.stops.length+' 站 · 约 ¥'+r.cost+
    (journey.indexOf(day)<journey.length-1?' · 晚住'+journey[journey.indexOf(day)+1].city.slice(0,-1):' · 自由返程');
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
  day.detail.querySelector('a').href='/trips?'+new URLSearchParams({city:day.city,trip:r.id});
}

function createDay(day,i){
  day.card=document.createElement('article');
  day.card.innerHTML='<button class="dayHead"><span>第 '+(i+1)+' 天</span><span><b></b><small></small></span></button>'+
    '<div><ol></ol><div class="tools"><button>换条线路</button><a>查看站点地图 →</a></div></div>';
  day.head=day.card.querySelector('.dayHead');
  day.detail=day.head.nextElementSibling;
  day.head.onclick=()=>selectDay(day);
  const change=day.detail.querySelector('button');
  change.onclick=()=>{
    const options=alternatives(day);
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
  module.exports={centers,choosePlan,orderCities};
}else init().catch(e=>{
  console.error(e);
  byId('summary').textContent=e.message;
});
