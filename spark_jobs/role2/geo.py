from sources import *
import time
def download(n,u):
 p=raw/n
 if p.exists():return
 tmp=p.with_suffix('.part')
 for t in range(3):
  try:
   with requests.get(u,stream=True,timeout=90) as r:
    r.raise_for_status()
    h=hashlib.sha256()
    with tmp.open('wb') as f:
     for chunk in r.iter_content(1024**2):
      if not f.tell(): assert b'OSMHeader' in chunk[:80]
      h.update(chunk);f.write(chunk)
    assert not r.headers.get('Content-Length') or tmp.stat().st_size==int(r.headers['Content-Length'])
    tmp.replace(p)
    p.with_name(n+'.meta').write_text(json.dumps(dict(url=u,time=datetime.now().isoformat(),sha256=h.hexdigest(),modified=r.headers.get('Last-Modified'))))
    print(n,p.stat().st_size);return
  except Exception as e:print(str(e)[:150]);time.sleep(6)
 raise RuntimeError(n)
if __name__=='__main__':
 for name in ['china/fujian','china']:
  download(name.split('/')[-1]+'.osm.pbf','https://download.geofabrik.de/asia/'+name+'-latest.osm.pbf')
