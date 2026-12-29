const test=require('node:test');
const assert=require('node:assert/strict');
global.d3=require('../frontend/d3.min.js');
const {centers,choosePlan,orderCities,restorePlan,customRoute,blankPlan,dayRecord}=require('../frontend/preview.js');
const catalogs=new Map();
for(const {properties:{name:city,center}} of require('../frontend/fujian.json').features){
  centers.set(city,center);
  const slug={福州市:'fuzhou',厦门市:'xiamen',泉州市:'quanzhou',漳州市:'zhangzhou',三明市:'sanming',
    莆田市:'putian',南平市:'nanping',宁德市:'ningde',龙岩市:'longyan'}[city];
  const {sites,routes}=require('../backend/'+slug+'.json');
  const items=routes.map(r=>{
    const stops=r.days[0][1].map(s=>s[0]);
    return {...r,stops,score:75,cost:r.costs.reduce((a,b)=>a+b),
      minutes:r.days[0][1].reduce((n,[,stay,gap])=>n+stay+gap,0),
      districts:stops.map(id=>sites[id].district)};
  });
  catalogs.set(city,{city,sites,items});
}

for(const mode of ['rail','car','auto']){
  test(mode+' · 九市十四天，城市连续、站点不重复、预算一致',()=>{
    const order=orderCities([...centers.keys()],'宁德市');
    const data=order.map(c=>catalogs.get(c));
    const plan=choosePlan(data,{days:14,mode});
    const days=plan.itinerary;
    assert.equal(days.length,14);
    assert.equal(order[0],'宁德市');
    assert.deepEqual(days.filter((d,i)=>!i || days[i-1].city!==d.city).map(d=>d.city),order);
    assert.equal(days.filter(d=>d.leg.fare).length,8);
    assert.equal(plan.cost,days.reduce((n,d)=>n+d.route.cost+d.leg.fare,13*160));
    for(const day of days){
      if(day.leg.fare)assert.ok(day.route.canLeave);
      assert.notEqual(day.route.mode,plan.mode==='rail'?'自驾':'公交地铁');
    }
    for(const city of order){
      const ids=days.filter(d=>d.city===city).flatMap(d=>d.route.stops);
      assert.equal(new Set(ids).size,ids.length);
    }
  });
}
test('预算上限会改变行程，无解时返回缺口',()=>{
  const data=['福州市','泉州市','厦门市'].map(c=>catalogs.get(c));
  const prefs={days:5,mode:'auto'};
  const plan=choosePlan(data,prefs);
  assert.ok(plan.cost>1000);
  const limited=choosePlan(data,{...prefs,limit:1000});
  assert.ok(limited.cost<=1000);
  assert.equal(limited.itinerary.length,5);
  assert.throws(()=>choosePlan(data,{...prefs,limit:100}),/预算不足.*差 ¥/);
});

test('恢复原行程时保留逐日线路和交通，拒绝下架线路与超预算行程',()=>{
  const data=['福州市','泉州市','厦门市'].map(c=>catalogs.get(c));
  const prefs={days:5,mode:'auto'};
  const plan=choosePlan(data,prefs);
  const routes=plan.itinerary.map(d=>({city:d.city,id:d.route.id}));
  const draft={routes,transport:plan.mode};
  const changed=data.map(c=>({...c,items:c.items.map((r,i)=>({...r,score:i}))}));
  const restored=restorePlan(changed,prefs,draft);
  assert.deepEqual(restored.itinerary.map(d=>d.route.id),routes.map(r=>r.id));
  assert.equal(restored.cost,plan.cost);
  assert.equal(restorePlan(data,{...prefs,limit:plan.cost-1},draft),null);
  changed[0].items=changed[0].items.filter(r=>r.id!==routes[0].id);
  assert.equal(restorePlan(changed,prefs,draft),null);
});

test('自己规划支持分配天数、手选景点与推荐混排，恢复时校验日期和费用',()=>{
  const data=['福州市','厦门市'].map(c=>catalogs.get(c));
  const prefs={days:3,mode:'auto'};
  const {itinerary,mode}=blankPlan(data,prefs,[2,1]);
  assert.deepEqual(itinerary.map(d=>d.city),['福州市','福州市','厦门市']);
  assert.ok(itinerary.every(d=>!d.route.stops.length));
  assert.throws(()=>blankPlan(data,prefs,[1,1]),/天数/);
  assert.throws(()=>blankPlan(data,{...prefs,limit:10},[2,1]),/住宿/);
  const [first,second,last]=itinerary;
  const [a,b]=first.picks;
  const custom={start:'08:00',cost:180,visits:[[b,45,0],[a,90,20]]};
  first.route=customRoute(first,mode,custom);
  last.route=last.options[0];
  const saved={transport:mode,routes:itinerary.map(dayRecord)};
  const plan=restorePlan(data,prefs,saved);
  assert.deepEqual(plan.itinerary[0].route.stops,[b,a]);
  assert.equal(plan.itinerary[0].route.minutes,155);
  assert.equal(plan.itinerary[2].route.id,last.route.id);
  assert.equal(plan.cost,180+last.route.cost+second.leg.fare+320);
  assert.equal(restorePlan(data,{...prefs,limit:plan.cost-1},saved),null);
  saved.routes[1].custom=custom;
  assert.equal(restorePlan(data,prefs,saved),null);
  saved.routes[1].custom={...custom,start:'14:30',visits:[[first.picks[2],90,0]]};
  assert.equal(restorePlan(data,prefs,saved),null);
  for(const visits of [[[a,60,0],[a,60,0]],[[a,0,0]],[[a,20,5]],[[0,60,0]]]){
    assert.equal(customRoute(first,mode,{...custom,visits}),null);
  }
});

test('已审核的新景点没有坐标或尚未加入推荐线路时也可自选',()=>{
  const original=catalogs.get('福州市');
  const id=2147483647;
  const site={id,community:true,name:'湖畔公园',district:'区县待确认',point:null};
  const data=[{...original,sites:{...original.sites,[id]:site}},catalogs.get('厦门市')];
  const prefs={days:2,mode:'auto'};
  const {itinerary,mode}=blankPlan(data,prefs,[1,1]);
  const day=itinerary[0];
  day.route=customRoute(day,mode,{start:'09:00',cost:null,visits:[[id,60,0]]});
  assert.deepEqual(day.route.stops,[id]);
  data[0].items=[{...original.items[0],stops:[id]},...original.items.slice(1)];
  assert.ok(restorePlan(data,prefs,{transport:mode,routes:itinerary.map(dayRecord)}));
});
