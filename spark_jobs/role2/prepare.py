"""Normalize public source records into evidence-preserving candidates. Run from this directory."""
from pathlib import Path
import csv,io,json,zipfile,openpyxl,re,sys,collections,math
import shapely as sh
from shapely.geometry import shape
from sources import raw
work=Path("work");work.mkdir(exist_ok=True)
def load(p):return json.loads(Path(p).read_text(encoding="utf8"))
def text(s):return re.sub(r'\s+',' ',str(s or '')).strip()
def clean(n):
 n=text(n)
 n=re.sub(r'(?<=[\u3400-\u9fff）)])(?:[A-Za-z][A-Za-z ,.&’\'\-:()]+)$','',n)
 return re.sub(r'\s*[(（](?:暂停开放|暂时关闭|暂未开放|已关闭|暂停营业)[）)]','',n).strip()
def boundary(code):return load(raw/f'areas/{code}.json')['features']
def area_map():
 shapes=[]; names=[];bycity={};districts={};dshapes=[];dnames=[]
 for f in boundary('100000'):
  prop=f['properties'];pr=prop['name'];code=str(prop['adcode'])
  if not pr:continue
  muni=pr.endswith(('市','特别行政区'))
  if code=='710000':continue
  for city in ([f] if muni else boundary(code)):
   c=city['properties']['name']
   if not c or c=='省直辖县级行政区划':continue
   bycity[c]=(pr,c);bycity[c.removesuffix('市')]=(pr,c)
   bycity.setdefault(c[:2],(pr,c))
   names.append((pr,c));shapes.append(shape(city['geometry']))
   if pr=='福建省':
    for d in boundary(str(city['properties']['adcode'])):
     dn=d['properties']['name']
     if dn:
      dshapes.append(shape(d['geometry']));dnames.append(dn)
      districts[c,dn]=True
 for a,b in {'巢湖':'合肥','莱芜':'济南','雄安新区':'保定','青木川':'汉中','长白山':'延边','武功山':'萍乡'}.items():bycity[a]=bycity[b]
 return bycity,sh.STRtree(shapes),names,sh.STRtree(dshapes),dnames,districts
cities,st,nms,dt,dnames,districts=area_map()
def loc(x,y):
 pt=sh.Point(x,y)
 idx=st.query(pt,predicate='within')
 if not len(idx):return '','',''
 p,c=nms[idx[0]];d=''
 if p=='福建省':
  j=dt.query(pt,predicate='within')
  if len(j) and (c,dnames[j[0]]) in districts:d=dnames[j[0]]
 return p,c,d
def read_xlsx(n):
 z=zipfile.ZipFile(raw/(n+'.zip'))
 return openpyxl.load_workbook(io.BytesIO(z.read(z.namelist()[0])),read_only=True,data_only=True).active.values
citynames=sorted([k for k in cities if len(k)>2 and k.endswith(('市','州','盟','地区')) and cities[k][1]==k],key=len,reverse=True)
citypattern=re.compile('^(?:中国)?(?:[^市县区]{2,8}省|内蒙古自治区|新疆维吾尔自治区|西藏自治区|广西壮族自治区|宁夏回族自治区)?('+'|'.join(map(re.escape,citynames))+')')
def identify(kw,addr):
 p,c=cities.get(kw,cities.get(kw[:2],('','')))
 if kw in ['坝上','太湖','武功山','长白山'] or not c:
  hits=[cities[v] for v in cities if len(v)>2 and v in addr]
  if hits:p,c=hits[0]
 m=citypattern.match(addr)
 if m:p,c=cities[m[1]]
 d=''
 if p=='福建省':
  d=next((dn for ci,dn in districts if ci==c and dn in addr),'')
  if '平潭' in addr:d='平潭县'
 return p,c,d
def row(src,key,name,p,c,d='',**more):
 if p=='福建省':
  d={'梅列区':'三元区','长泰县':'长泰区','龙海市':'龙海区','沙县':'沙县区'}.get(d,d)
  if d=='平潭岛':d='平潭县'
  if c=='福州市' and d not in ('','平潭县') and (c,d) not in districts:d=''
 return dict(src=src,key=str(key),name=clean(name),province=p,city=c,district=d,**more)
def records(region):
 for no,n,c,d,lev,date,*_ in list(openpyxl.load_workbook(raw/'fujian.xlsx',read_only=True,data_only=True).active.values)[3:]:
  if not n or not lev:continue
  if c=='平潭':c,d='福州市','平潭县'
  if c=='龙岩、漳州':c='龙岩市、漳州市'
  yield row('FJ',n,n,'福建省',c,d,level=lev,raw_date=str(date))
 from bs4 import BeautifulSoup
 html=BeautifulSoup((raw/'fzlist.html').read_bytes(),'lxml')
 for tr in html.select('tr')[1:]:
  cells=[text(t.get_text(strip=True)) for t in tr.select('td')]
  if len(cells)<5:continue
  _,name,district,stars,address=cells[:5]
  yield row('FZ',name,name,'福建省','福州市',district,level=str(stars.count('A'))+'A',address=address,url=load(raw/'fzlist.html.meta')['url'])
 for seq,n,_,city,district,addr in openpyxl.load_workbook(raw/'museum.xlsx',read_only=True,data_only=True).active.iter_rows(min_row=4,max_col=6,values_only=True):
  if city and n:yield row('FJM',n,n,'福建省',city,text(district),address=text(addr),raw_cat='museum',url=load(raw/'museum.xlsx.meta')['url'])
 for file in sorted((raw/'qunar').glob('*.json')):
  page=load(file)
  for i in page['items']:
   parts=i['districts'].split('·')
   if len(parts)<2 or i.get('foreign') or not parts[1]:continue
   addr=text(i.get('address'));p,c,d=identify(parts[1],i['districts']+addr)
   if parts[1]=='平潭':p,c,d='福建省','福州市','平潭县'
   if not p or not p.startswith(parts[0]):continue
   if p!='福建省':
    kw=file.stem.split('_')[0]
    expected=cities.get(kw,cities.get(kw[:2]))
    if expected and expected!=(p,c):continue
    d=parts[2] if len(parts)>2 and parts[2].endswith(('县','市','区','旗')) else ''
   yield row('Qunar',i['sightId'],i['sightName'],p,c,d,address=addr,level=i.get('star'),point=i.get('point'),parent=i.get('parentSightId'),rating=i.get('score'),price=0 if i.get('free') is True else None,quote=i.get('qunarPrice'),intro=text(i.get('intro')),img=i.get('sightImgURL'),sales=i.get('saleCount'),url=page['url'],raw_cat=i.get('sightCategory'))
 z=zipfile.ZipFile(raw/'kaggle.zip')
 for n in sorted(z.namelist()):
  kw=Path(n).stem
  for i,x in enumerate(csv.DictReader(io.StringIO(z.read(n).decode('utf-8-sig'),newline='')),2):
   a=re.split('电话[:：]|官网[:：]|官方网站[:：]',re.sub(r'^地址[:：]\s*','',text(x['地址'])))[0].strip();pr=text(x['门票'])
   p,c,d=identify(kw,a)
   if p=='福建省' and '平潭' in x['名字']:d='平潭县'
   idm=re.search(r'p-oi(\d+)',x['链接'])
   val=0 if pr=='免费' else float(pr[:-1]) if re.fullmatch(r'[1-9]\d{0,3}(?:\.\d{1,2})?元',pr) else None
   yield row('Kaggle',idm[1] if idm else n+'/'+str(i),x['名字'],p,c,d,address=a,rating=x['评分'],price=val,quote=pr,intro=text(x['介绍']).split('...')[0][:800],url=x['链接'],img=text(x['图片链接']),season=text(x['建议季节']),duration=text(x['建议游玩时间']),opening=text(x['开放时间']),file=n,original_name=x['名字'])
 for kw,n,lev,rating,quote,sales,regionname,point,desc,free,addr in list(read_xlsx('tour'))[1:]:
  p,c,d=identify(kw,text(regionname)+text(addr))
  if n:yield row('Tour',text(regionname)+'/'+n,n,p,c,d,address=text(addr),rating=rating,point=point,level=lev,price=0 if free is True else None,quote=quote,sales=sales,intro=text(desc))
 if (raw/'taiwan.zip').is_file():
  from opencc import OpenCC
  conv=OpenCC('t2s').convert
  z=zipfile.ZipFile(raw/'taiwan.zip')
  for x in json.loads(z.read('AttractionList.json'))['Attractions']:
   if x.get('IsPublicAccess')!=1 or x.get('ServiceStatus')!=1:continue
   a=x.get('PostalAddress') or {};c=conv(a.get('City') or '');d=conv(a.get('Town') or '')
   p='台湾省'
   if c in ['金门县','连江县']:
    p='福建省';c='泉州市' if c=='金门县' else '福州市';d=conv(a['City'])
   image=(x.get('Images') or [{}])[0].get('URL')
   yield row('TW',x['AttractionID'],conv(x['AttractionName']),p,c,d,address=conv(text(a.get('StreetAddress'))),intro=conv(text(x.get('Description'))[:480]),price=0 if x.get('IsAccessibleForFree')==1 else None,quote=text(x.get('FeeInfo')),opening=text(x.get('ServiceTimeInfo')),url=x.get('WebsiteURL'),img=image,lng=x.get('PositionLon'),lat=x.get('PositionLat'))
 if region=='china':
  # Geonames is used only for explicitly classified cultural/tourist places.
  with zipfile.ZipFile(raw/'CN.zip') as z:
   for b in z.open('CN.txt'):
    a=b.decode('utf8').split('\t')
    if a[7] not in 'TMPL PRK PRKH PRKN MUS MNMT ANS RUIN PAL AMTH CAVE CNYN WTRF HSTS ZOO SHRN MSHQ MSTY CSTL'.split():continue
    n=next((s for s in a[3].split(',') if re.fullmatch('[一-鿿]{2,35}',s)),None)
    if n:
     x,y=float(a[5]),float(a[4])
     yield row('GeoNames',a[0],n,*loc(x,y),lng=x,lat=y,raw_cat=a[7],url='https://www.geonames.org/'+a[0])
 for s in open(work/(region+'.jsonl'),encoding='utf8'):
  k,n,typ,x,y,t,poly=json.loads(s)
  p,c,d=loc(x,y)
  if region=='fujian' and p!='福建省':continue
  yield row('OSM',k,n,p,c,d,raw_cat=typ,lng=x,lat=y,poly=poly,price=0 if t.get('fee')=='no' else None,intro=t.get('description:zh',t.get('description','')),address=t.get('addr:full',''),opening=t.get('opening_hours'),url='https://www.openstreetmap.org/'+('node/' if k[0]=='n' else 'way/')+k[1:],osm=t)
if __name__=='__main__':
 counts=collections.Counter()
 with open(work/'rows.tmp','w',encoding='utf8') as f:
  for o in records(sys.argv[1]):
   counts[o['src']]+=1;f.write(json.dumps(o,ensure_ascii=False)+'\n')
 (work/'rows.tmp').replace(work/'rows.jsonl')
 print(counts)
