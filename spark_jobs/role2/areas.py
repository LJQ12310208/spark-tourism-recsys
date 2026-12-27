from sources import *
import time
(raw/'areas').mkdir(exist_ok=True)
def boundary(code):
 name='areas/'+code+'.json';p=raw/name
 if p.exists():return
 try:
  u='https://geo.datav.aliyun.com/areas_v3/bound/'+code+'_full.json'
  r=requests.get(u,timeout=22);r.raise_for_status();assert r.json()['features']
  p.write_bytes(r.content);p.with_suffix('.meta').write_text(json.dumps(dict(url=u,time=datetime.now().isoformat())))
 except Exception as e:print(name,str(e)[:100])
 time.sleep(1)
if __name__=='__main__':
 boundary('100000')
 for i in json.load(open(raw/'areas/100000.json',encoding='utf8'))['features']:
  c=str(i['properties']['adcode'])
  if c not in ['100000','100000_JD','0','None','710000','810000','820000'] and i['properties']['name']:boundary(c)
 for n in range(1,10):boundary('350'+str(n)+'00')
 print(len(list((raw/'areas').glob('*.json'))))
