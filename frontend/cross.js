// 跨市游的整趟行程独立于逐日编辑草稿。只提交城市、站点编号、时间和费用。
const crossLabels={saved:'仅自己可见',pending:'待审核',approved:'已发布',rejected:'已退回',offline:'已下架'};
const shelfTitles={mine:'我的跨市行程',public:'社区线路',pending:'跨市审核',offline:'已下架线路'};
let crossTags=[], shelfRequest=0;

function crossNode(tag,text,cls=''){
  const node=document.createElement(tag);
  node.textContent=text;
  node.className=cls;
  return node;
}

function crossButton(label,handler,primary=false){
  const button=crossNode('button',label,primary?'primary':'');
  button.type='button';
  button.onclick=handler;
  return button;
}

function renderSelectableTagGrid(id,tags,count){
  byId(count).textContent='已选 '+tags.length+' / 3';
  byId(id).replaceChildren(...crossTags.map(tag=>{
    const button=crossButton(tag,()=>{
      if(tags.includes(tag))tags.splice(tags.indexOf(tag),1);
      else if(tags.length<3)tags.push(tag);
      renderSelectableTagGrid(id,tags,count);
    });
    button.className='tag-pill'+(tags.includes(tag)?' selected':'');
    return button;
  }));
}

function refreshUserWeightsAndUI(){
  const user=APP_STATE.user;
  byId('btnLogout').hidden=!user;
  byId('crossAccount').textContent=user?.username || '登录 / 注册';
  byId('reviewJourneys').hidden=!user?.trip_admin;
  if(user && journey.length && !byId('content').hidden){
    remember(journey.find(d=>d.card.classList.contains('open')) || null);
    try{ sessionStorage.removeItem('zhiyou.crossCity.v1.guest'); }catch{}
  }
}

function signedIn(fn){
  if(APP_STATE.user)return fn();
  APP_STATE.pendingAction=fn;
  Auth.open('登录后可保存整趟行程，或提交跨市线路供管理员审核。');
}

async function bindCross(){
  const [health,options]=await Promise.all([Auth.request('health'),Auth.request('spot-submissions/options')]);
  crossTags=options.data?.tags || [];
  Auth.bind(health.data?.mode==='mock');
  refreshUserWeightsAndUI();
  byId('crossAccount').onclick=()=>signedIn(()=>openShelf('mine'));
  byId('myJourneys').onclick=()=>openShelf('mine');
  byId('publicJourneys').onclick=()=>openShelf('public');
  byId('reviewJourneys').onclick=()=>openShelf('pending');
  byId('confirmTrip').onclick=()=>finishJourney('save');
  byId('publishTrip').onclick=()=>finishJourney('publish');
  document.querySelector('.shelf').inert=false;
  const url=new URL(location.href);
  const scope=url.searchParams.get('library');
  if(Object.hasOwn(shelfTitles,scope)){
    url.searchParams.delete('library');
    history.replaceState(null,'',url);
    openShelf(scope);
  }
}

function crossWindow(title){
  shelfRequest++;
  const dialog=byId('crossDialog');
  byId('crossTitle').textContent=title;
  byId('crossBody').replaceChildren();
  byId('crossActions').replaceChildren();
  byId('crossMessage').textContent='';
  if(!dialog.open)dialog.showModal();
  byId('crossBody').scrollTop=0;
}

function journeySummary(plan){
  const box=crossNode('div','','routeSummary');
  const mode=plan.mode==='car'?'自驾':'高铁 + 公交步行';
  let sum=(plan.days.length-1)*NIGHT, missing=0;
  plan.days.forEach((day,i)=>{
    const leg=transfer(day.city,plan.days[i+1]?.city,plan.mode);
    sum+=leg.fare+(day.cost??0);
    if(day.cost==null)missing++;
    box.append(crossNode('b','第 '+(i+1)+' 天 · '+day.city+'　'+day.start+' 出发 · '+(day.cost==null?'市内费用待填':'市内 ¥'+day.cost)));
    box.append(crossNode('p',day.visits.map(([,stay,gap],j)=>
      (gap?'转场 '+gap+' 分钟 → ':'')+plan.names[i][j]+'（'+stay+' 分钟）').join(' → ')));
    if(leg.fare)box.append(crossNode('small','前往'+plan.days[i+1].city+' · '+leg.label));
  });
  box.prepend(crossNode('strong',plan.days.length+' 天 · '+mode+' · 人均约 ¥'+sum+
    (missing?'（未含 '+missing+' 天市内费用）':'')));
  return box;
}

function finishJourney(action){
  const empty=journey.findIndex(d=>!d.route.stops.length);
  if(empty>=0){
    const day=journey[empty];
    if(!day.card.classList.contains('open'))selectDay(day);
    editDay(day);
    byId('feedback').textContent='第 '+(empty+1)+' 天尚未安排，请先添加景点。';
    return;
  }
  const plan={
    title:itineraryOrder.map(c=>c.slice(0,-1)).join(' · ')+' '+journey.length+' 日游',
    intro:'',mode:preferences.mode,
    names:journey.map(d=>d.route.stops.map(id=>d.sites[id].name)),
    days:journey.map(({city,route:r})=>({city,start:r.days[0][0],visits:r.days[0][1],cost:r.custom?r.custom.cost:r.cost}))
  };
  signedIn(()=>confirmJourney(plan,action));
}

function confirmJourney(plan,action){
  const publish=action==='publish';
  crossWindow(publish?'发布跨市线路':'确认整趟行程');
  const box=byId('crossBody');
  const title=document.createElement('input'), intro=document.createElement('textarea');
  title.id='crossName';
  title.value=plan.title;
  title.maxLength=60;
  intro.rows=2;
  intro.maxLength=600;
  intro.placeholder='选填，例如适合的人群和出行建议';
  intro.value=plan.intro;
  const nameLabel=crossNode('label','线路名称'),introLabel=crossNode('label','线路介绍');
  nameLabel.append(title);
  introLabel.append(intro);
  box.append(crossNode('p',publish?'审核通过后，社区将展示你的用户名、行程和费用。':'保存到账号后仅你可见，之后可在「我的跨市行程」提交发布。'),
    nameLabel,introLabel,journeySummary(plan));
  byId('crossActions').append(crossButton('返回',()=>byId('crossDialog').close()),
    crossButton(publish?'提交审核':'确认保存',async()=>{
      if(title.value.trim().length<2){
        byId('crossMessage').textContent='请填写至少两个字的线路名称';
        title.focus();
        return;
      }
      const result=await crossWrite('trips/cross',{action,title:title.value,intro:intro.value,mode:plan.mode,days:plan.days});
      if(result)openShelf('mine',1,{saved:'行程已保存，仅自己可见。',pending:'已提交发布，等待管理员审核。',approved:'该线路已发布。'}[result.status]);
    },true));
}

async function crossWrite(path,payload){
  const dialog=byId('crossDialog');
  dialog.inert=true;
  dialog.oncancel=e=>e.preventDefault();
  try{
    const res=await Auth.request(path,'POST',payload);
    if(res.code===200)return res.data;
    byId('crossMessage').textContent=res.msg;
  }finally{
    dialog.inert=false;
    dialog.oncancel=null;
  }
}

function useJourney(plan){
  const order=[...new Set(plan.days.map(d=>d.city))];
  const buttons=[...byId('cities').children];
  if(order.some(c=>!buttons.some(b=>b.value===c && !b.disabled))){
    byId('crossMessage').textContent='部分城市暂停开放，暂时无法载入。';
    return;
  }
  if(!byId('content').hidden && !confirm('载入这条线路将替换当前编辑内容，已保存的行程不受影响。继续吗？'))return;
  byId('crossDialog').close();
  for(const b of buttons)b.setAttribute('aria-pressed',order.includes(b.value));
  manualOrder=order;
  byId('duration').value=String(plan.days.length);
  byId('limit').value='';
  byId('mode').value=plan.mode;
  updateChoices(false);
  generate({transport:plan.mode,routes:plan.days.map(({city,...custom})=>({city,custom}))});
}

async function openShelf(scope,page=1,message=''){
  if(scope!=='public' && !APP_STATE.user)return signedIn(()=>openShelf(scope,page));
  crossWindow(shelfTitles[scope]);
  const request=shelfRequest;
  const box=byId('crossBody'), actions=byId('crossActions');
  box.textContent='正在读取行程…';
  const res=await Auth.request('trips/cross?scope='+scope+'&page='+page);
  if(request!==shelfRequest)return;
  if(res.code!==200){box.textContent=res.msg;return}
  const {admin,items,more}=res.data;
  byId('crossMessage').textContent=message;
  box.replaceChildren();
  if(!items.length)box.textContent=scope==='mine'?'还没有保存的跨市行程。':'本页暂无线路。';
  for(const plan of items){
    const item=document.createElement('details');
    const head=crossNode('summary',plan.title);
    head.append(crossNode('small',plan.author+' · '+plan.days.length+' 天 · '+crossLabels[plan.status]));
    item.append(head);
    if(plan.intro)item.append(crossNode('p',plan.intro));
    if(plan.remark)item.append(crossNode('p','审核意见 · '+plan.remark));
    item.append(journeySummary(plan));
    const tools=crossNode('div','','crossTools');
    if(scope==='public'||scope==='mine')tools.append(crossButton('载入行程',()=>useJourney(plan)));
    if(scope==='mine' && ['saved','rejected'].includes(plan.status)){
      tools.append(crossButton('发布线路',()=>confirmJourney(plan,'publish'),true));
    }
    if(admin && !plan.mine){
      const labels={approve:'审核通过',reject:'退回',offline:'下架',restore:'恢复上架'};
      const choices={pending:['approve','reject'],approved:['offline'],offline:['restore']};
      for(const decision of choices[plan.status] || []){
        tools.append(crossButton(labels[decision],async()=>{
          const reason=['reject','offline'].includes(decision)?prompt('请填写'+labels[decision]+'原因'):'';
          if(reason===null)return;
          if(['approve','restore'].includes(decision) && !confirm('确认公开这条线路？'))return;
          const result=await crossWrite('trips/cross/'+plan.id+'/review',{decision,remark:reason});
          if(result)openShelf(scope,page,'操作成功 · '+crossLabels[result.status]);
        },decision==='approve'));
      }
    }
    item.append(tools);
    box.append(item);
  }
  if(page>1)actions.append(crossButton('上一页',()=>openShelf(scope,page-1)));
  if(more)actions.append(crossButton('下一页',()=>openShelf(scope,page+1)));
  if(admin){
    for(const key of ['pending','public','offline']){
      if(key!==scope)actions.append(crossButton(shelfTitles[key],()=>openShelf(key)));
    }
  }
  actions.append(crossButton('完成',()=>byId('crossDialog').close(),true));
}
