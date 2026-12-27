"""Resumable JSON-only supplement. 2 workers share one global cooldown."""
from qunar import cities,folder,base
from pathlib import Path
from datetime import datetime
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import requests,json,time,threading,sys,zipfile
from urllib.robotparser import RobotFileParser
from urllib.parse import urlparse
tls=threading.local();guard=threading.Lock();halt=threading.Event()
min_gap=.55;gap=.85;last=0;streak=0
stats=Counter()
def slot():
 global last
 with guard:
  halt.wait(max(0,last+gap-time.monotonic()));last=time.monotonic()
def result(code):
 global gap,streak
 with guard:
  stats[code]+=1
  if code=='ok':
   streak=0;gap=max(min_gap,gap*.76)
  else:
   streak+=1;gap=min(10,max(2,gap*2))
   if streak>=3 or code=='limited':halt.set()
def fetch(job):
 city,page=job
 p=folder/f'{city}_{page}.json'
 if p.exists():return
 if page>1 and not (folder/f'{city}_{page-1}.json').exists():return
 if halt.is_set():return
 slot()
 if halt.is_set():return
 if not hasattr(tls,'session'):tls.session=requests.Session()
 try:
  r=tls.session.get(base,params={'keyword':city,'page':page},timeout=(5,12),allow_redirects=False)
  if r.status_code in (401,403,429) or r.is_redirect or (r.content.strip() and not r.content.lstrip().startswith(b'{')):
   result('limited');return
  if not r.ok or not r.content.strip():result('empty');return
  j=r.json()
  if not j.get('ret'):result('limited');return
  d=j['data'];a=d['sightList']
  if int(d['currentPage'])!=page or not a:return
  if page>1:
   prev=json.loads((folder/f'{city}_{page-1}.json').read_text(encoding='utf8'))['items']
   if {i['sightId'] for i in a}=={i['sightId'] for i in prev}:return
  for i in a:i.pop('searchTrace',None)
  tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(dict(url=r.url,time=datetime.now().isoformat(),items=a),ensure_ascii=False),encoding='utf8');tmp.replace(p)
  result('ok')
 except (KeyError,ValueError,requests.RequestException,TypeError):result('error')
if __name__=='__main__':
 rob=requests.get('https://piao.qunar.com/robots.txt',timeout=18)
 rob.raise_for_status()
 rp=RobotFileParser();rp.parse(rob.text.splitlines())
 if not rp.can_fetch('*',base):raise RuntimeError('robots')
 min_gap=max(min_gap,rp.crawl_delay('*') or 0)
 gap=max(gap,min_gap)
 start=time.monotonic()
 kws=[Path(n).stem for n in zipfile.ZipFile('raw/kaggle.zip').namelist()]
 kws=[c for c in kws if c not in cities and c not in '太湖 坝上 武功山 青木川 长白山 巢湖 莱芜 雄安新区'.split()]
 with ThreadPoolExecutor(2) as pool:
  for jobset in [[(c,pg) for c in cities] for pg in range(1,31)]+[[(c,pg) for c in kws] for pg in range(1,int(sys.argv[1])+1)]:
   if halt.is_set():break
   for i in range(0,len(jobset),40):
    if halt.is_set():break
    list(pool.map(fetch,jobset[i:i+40]))
    if len(jobset)>10:print(dict(stats),round(time.monotonic()-start,1),round(gap,2))
 print('end',dict(stats),'seconds',round(time.monotonic()-start,1),'stop',halt.is_set())
