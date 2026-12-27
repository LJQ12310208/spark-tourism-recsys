from sources import *
import time,sys
base='https://piao.qunar.com/ticket/list.json'
folder=raw/'qunar';folder.mkdir(exist_ok=True)
cities='福州 厦门 泉州 平潭 漳州 莆田 三明 南平 龙岩 宁德'.split()
def fetch(city,page):
 p=folder/f'{city}_{page}.json'
 if p.is_file():return bool(json.loads(p.read_text(encoding='utf8'))['items'])
 time.sleep(5)
 try:
  r=requests.get(base,params={'keyword':city,'page':page},timeout=25,allow_redirects=False)
  if r.status_code==200 and not r.content.strip():
   print('empty',city,page)
   return False
  if r.status_code!=200 or not r.content.lstrip().startswith(b'{'):
   print('stop',city,page,r.status_code,r.headers.get('Content-Type'),r.text[:80]);sys.exit(2)
  j=r.json()
  if not j.get('ret'):print('stop',str(j)[:90]);sys.exit(2)
  a=j['data']['sightList']
  if int(j['data']['currentPage'])!=page:return False
  if page>1 and a:
   prev=json.loads((folder/f'{city}_{page-1}.json').read_text(encoding='utf8'))['items']
   if {i['sightId'] for i in a}=={i['sightId'] for i in prev}:return False
  for i in a:i.pop('searchTrace',None)
  p.write_text(json.dumps(dict(url=r.url,time=datetime.now().isoformat(),items=a),ensure_ascii=False),encoding='utf8')
  print(city,page,len(a),flush=True)
  return len(a)>0
 except (requests.RequestException,KeyError,ValueError) as e:print('stop',str(e)[:100]);sys.exit(2)
if __name__=='__main__':
 for pg in range(1,1+int(sys.argv[1])):
  for city in cities.copy():
   if not fetch(city,pg):
    cities.remove(city)
    if len(cities)<7:break
  if len(cities)<7:break
