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

async function loadDay(city,saved){
  const result=await Auth.request('trips?'+new URLSearchParams({city,duration:'半日'}));
  if(result.code!==200)throw new Error(result.msg);
  const {items,sites}=result.data;
  const center=centers.get(city);
  function rank(r){
    const farthest=Math.max(...r.stops.map(id=>distance(center,sites[id].point)));
    return r.score-farthest*0.5;
  }
  const options=items.filter(r=>{
    const [h,m]=r.days[0][0].split(':').map(Number);
    return h*60+m+r.minutes<=15*60 && !r.districts.includes('金门县');
  }).sort((a,b)=>rank(b)-rank(a));
  if(!options.length)throw new Error(city+'暂无适合转场的半日线路，请调整城市后重试。');
  const route=options.find(r=>saved?.routes?.includes(r.id)) || options[0];
  return {city,sites,options,route};
}

function updateChoices(){
  generation++;
  const cities=selectedCities(), n=cities.length;
  const start=byId('start'),prev=start.value;
  start.replaceChildren(new Option('自动安排',''),...cities.map(c=>new Option(c.slice(0,-1),c)));
  if(cities.includes(prev))start.value=prev;
  byId('count').textContent='想去的城市 · 已选 '+n+' 城';
  byId('plan').disabled=n<2;
  byId('content').hidden=true;
  byId('summary').textContent=n<2?'请选择至少两座城市':n+' 天 '+(n-1)+' 夜';
  showToast(n<2?'至少选择两座城市': '可指定首站，系统自动安排后续顺序');
}

async function generate(saved){
  const cities=selectedCities();
  if(cities.length<2)return;
  const id=++generation;
  byId('plan').disabled=true;
  showToast('正在匹配已上架线路…');
  try{
    const order=orderCities(cities,byId('start').value);
    const days=await Promise.all(order.map(city=>loadDay(city,saved)));
    if(id!==generation)return;
    journey=days;
    byId('order').textContent=order.map(city=>city.slice(0,-1)).join(' →\u00a0');
    byId('days').replaceChildren();
    byId('map').replaceChildren();
    highlight=drawMap(geo);
    journey.forEach(createDay);
    budget();
    selectDay(journey.find(d=>d.city===saved?.city) || journey[0]);
    byId('content').hidden=false;
    showToast(APP_STATE.user?'已结合你的兴趣推荐，可按天换线':'已按默认兴趣推荐，登录后可按个人兴趣匹配');
    if(!saved && matchMedia('(max-width:900px)').matches)byId('content').scrollIntoView();
  }catch(e){
    if(id===generation)showToast(e.message);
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
  const points=journey.map(d=>project(geo.features.find(f=>f.properties.name===d.city).properties.center));
  svg.append('path').attr('d',d3.line()(points)).attr('stroke','#155343')
    .attr('stroke-width',3).attr('stroke-dasharray','6 5').attr('fill','none');
  const markers=svg.selectAll('g').data(journey).join('g')
    .attr('transform',(_,i)=>'translate('+points[i]+')').attr('role','button').attr('tabindex',0)
    .attr('aria-label',(d,i)=>'第'+(i+1)+'天 '+d.city)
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
    markers.attr('aria-pressed',d=>d===selected);
  };
}

let highlight;
function remember(day){
  history.replaceState({cities:selectedCities(),start:byId('start').value,city:day.city,routes:journey.map(d=>d.route.id)},'');
}
function selectDay(day,fromMap=false){
  remember(day);
  highlight(day);
  for(const d of journey){
    d.card.classList.toggle('open',d===day);
    d.head.setAttribute('aria-expanded',String(d===day));
    d.detail.hidden=d!==day;
  }
  if(fromMap && matchMedia('(max-width:900px)').matches)day.card.scrollIntoView({block:'nearest'});
}

function budget(){
  journey.forEach((day,i)=>{
    const next=journey[i+1];
    day.room=next?160:0;
    day.fare=0;
    if(!next)return;
    const from=day.sites[day.route.stops.at(-1)].point;
    const to=next.sites[next.route.stops[0]].point;
    const km=distance(from,to);
    const hours=Math.ceil((km/80+1.5)*2)/2;
    day.fare=Math.ceil((km*0.55+20)/5)*5;
    day.transfer.innerHTML='<b>'+day.city.slice(0,-1)+' → '+next.city.slice(0,-1)+'</b>'+
      '预留约 '+hours+' 小时 · ¥'+day.fare+'<span>住宿 ¥'+day.room+'</span>';
  });
  const sum=fn=>journey.reduce((n,d)=>n+fn(d),0);
  const local=sum(d=>d.route.cost),transit=sum(d=>d.fare),hotel=sum(d=>d.room);
  byId('local').textContent='¥'+local;
  byId('transit').textContent='¥'+transit;
  byId('hotel').textContent='¥'+hotel;
  byId('summary').innerHTML=journey.length+' 天 '+(journey.length-1)+' 夜 · '+sum(d=>d.route.stops.length)+' 站　人均约 <b>¥'+(local+transit+hotel)+'</b>';
}

function renderDay(day){
  const r=day.route;
  day.head.querySelector('b').textContent=day.city.slice(0,-1)+' · '+r.title;
  day.head.querySelector('small').textContent=r.mode+' · '+r.stops.length+' 站 · 约 ¥'+r.cost+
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
  change.hidden=day.options.length<2;
  change.onclick=()=>{
    day.route=day.options[(day.options.indexOf(day.route)+1)%day.options.length];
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

init().catch(e=>{
  console.error(e);
  byId('summary').textContent=e.message;
});
