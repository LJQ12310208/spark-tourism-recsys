const test=require('node:test');
const assert=require('node:assert/strict');
global.d3=require('../frontend/d3.min.js');
const {centers,choosePlan,orderCities}=require('../frontend/preview.js');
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
