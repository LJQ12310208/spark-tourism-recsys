from pathlib import Path
import requests,zipfile,hashlib,json,concurrent.futures as cf
from datetime import datetime
raw=Path('raw');raw.mkdir(exist_ok=True)
ref='audreyhengruizhang/china-city-attraction-details'
urls={'kaggle.zip':'https://api.kaggle.com/v1/datasets/download/'+ref,'kaggle.json':'https://api.kaggle.com/v1/datasets/view/'+ref,'fujian.xlsx':'https://wlt.fujian.gov.cn/zwgk/sjfb/cgcx/AJJQ/202601/P020260105588644254919.xlsx','fuzhou.html':'https://www.fuzhou.gov.cn/zgfzzt/zjrc/mdfc/lswh/201109/t20110913_129365.htm'}
def get(item):
 n,u=item
 p=raw/n
 try:
  if p.exists(): return
  r=requests.get(u,timeout=55);r.raise_for_status()
  b=r.content
  if n.endswith('.json'):
   j=r.json()
   print(n,list(j)[:12],str(j.get('data',j.get('licenseName','')))[:800])
  if n.endswith(('.xlsx','.zip')): assert b.startswith(b'PK'),b[:100]
  p.write_bytes(b)
  p.with_name(n+'.meta').write_text(json.dumps(dict(url=u,time=datetime.now().isoformat(),sha256=hashlib.sha256(b).hexdigest()),ensure_ascii=False),encoding='utf8')
  print(n,len(b))
  if n.endswith('.zip'):
   z=zipfile.ZipFile(p);print(len(z.namelist()),z.namelist()[:4])
 except Exception as e:print(n,str(e)[:140])
if __name__=='__main__':
 with cf.ThreadPoolExecutor(4) as pool:list(pool.map(get,urls.items()))
