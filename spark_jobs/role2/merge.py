"""Conservative entity resolution. Child attributes never propagate to parents."""
from pathlib import Path
from collections import Counter,defaultdict
import re,json,hashlib,math,csv,sys
import pandas as pd
import shapely as sh
w=Path('work')
out=Path('成果');out.mkdir(exist_ok=True)
def write(n,a):
 df=pd.DataFrame(a)
 df.to_csv(out/(n+'.csv'),index=False,encoding='utf-8-sig')
def read(n):
 with open(n,encoding='utf8') as f:
  for line in f:yield json.loads(line)
def norm(n):
 return re.sub('[ ·•，。—、【】]+','',re.sub(r'（[^（）]+）|\([^()]+\)','',n)).strip()
def key(x):
 n=norm(x['name'])
 for a in (x['city'],x['city'].removesuffix('市'),x['district'] if x['district'].endswith(('区','县','市')) else '',x['district'][:-1] if x['district'].endswith(('区','县','市')) else ''):
  if a and n.startswith(a) and len(n)>len(a)+1 and n[len(a):][0] not in '市县区' and n[len(a):] not in ('风景区','风景旅游区','风景名胜区','旅游区','旅游景区','景区','公园','博物馆','美术馆','科技馆','图书馆','古城','国家森林公园','森林公园','植物园','动物园','海洋馆','文化馆','烈士陵园','人民公园','古镇','老街','广场','纪念馆','国家公园','县城','湿地公园','博览园','体育公园','湿地','国家湿地公园','遗址'):n=n[len(a):]
 n=re.sub('^平潭国际旅游岛','',n)
 n=re.sub(r'(?<=..)(国家级风景名胜区|风景名胜区|风景旅游区|旅游风景区|旅游景区|旅游区|风景区|景区)$','',n)
 if x['city']=='莆田市' and n=='湄洲岛妈祖文化':return '湄洲岛'
 if x['city']=='福州市':
  n={'上下杭文化休闲':'上下杭','烟台山历史风貌区':'烟台山','福州西湖公园':'西湖','西湖公园':'西湖','鼓山十八景园':'鼓山十八景园'}.get(n,n)
 if x['city']=='北京市' and n=='天坛公园':return '天坛'
 if x['city']=='漳州市' and n=='金銮湾沙滩':return '金銮湾'
 if x['city']=='南平市' and n in ('武夷山国家级','武夷山国家风景名胜区'):n='武夷山'
 return {'三坊七巷历史文化街区':'三坊七巷','福州植物园':'福州国家森林公园' if x['city']=='福州市' else n}.get(n,n)
def number(v):
 try:
  n=float(v)
  if math.isfinite(n) and 0<n<=5:return round(n,1)
 except (ValueError,TypeError):pass
def stable(src,k):
 return int.from_bytes(hashlib.sha256((src+':'+k).encode()).digest()[:4],'big')%2147483646+1
def trim(v,k):
 return str(v or '').strip()[:k]
bad=re.compile(r'测试|(?i:test)|俱乐部[（(]|传家菜|茶餐厅|饭馆|饭庄|鱼馆|美食城|海鲜店|海鲜楼|烧烤店|餐饮店|烤肉店|牛肉店|小吃城|小吃街店|咖啡厅|酸菜鱼|餐厅|商业街店|酒楼|餐廳|飯店|旅館|飯館|賓館|酒館|快餐|茶饮|甜品|小吃\(|酒家|面馆|料理店|车站$|公交|小学$|中学$|银行$|医院$|客运|门市部|电动小火车|租车|门诊部|美食店|夜宵|便利店|运动俱乐部|[水油]厂$|分公司|商业服务|农贸市场|理发|网红店|公寓$|码头$|入园处|上客点|下车点|集散点|售卖处|站出口|售货|车库|充电桩|换乘点|派车|地铁站|游乐设施|咨询台|便民|加气站|供电|配电|汽修|外卖|便利商店|商贸|供销社$|自助售|号码牌|非开放|非游览|暂不开放|第[零一二三四五六七八九十百\d]+窟|(?:长城|長城).*(?:[0-9] *段|墙体)|段长城|缆车|索道$|大雄宝殿$|天王殿$|观音殿$|藏经阁$|进站口|出站口|站台$|客运中心|直通车|商业银行|彩票|取款机|银行网点|客栈|旅店|餐馆|饭馆|饭铺|牛杂|海鲜排档|火锅|烤肉|面馆|水饺|馄饨|咖啡屋|食杂|美发|理发|眼镜店|生活超市|造型$|专卖店|眼健康|培训中心|彩票站|杂货店|水果店|养猪场|养殖场|合作社$|批发|投资$|茶厂$|化妆品|出租店|摊位|餐吧|故宫礼物|故宫商店|货运|影剧院|电影院|影院$|电子游戏|网咖|小厨|候车|休息处$|摊位|小吃$|食品店|球馆$|(?:商业|餐饮)店|商店$|用品店|快递|美食店|棋牌|营业点|健身器材|绿化$|公共交通|地铁$|高铁$|景区出口|地铁口|临时停车|茶饮|咖啡\(|[面粉肉饭丸]店|武夷山站|客运站|^平潭站$|[南北东西]站$|火车站|高铁站|快艇|旅游驿站|[站亭]候车|牌匾$|售卖店|休息区$|海钓俱乐部|撞球|台球|棋牌|桌球|桌游|健身房|营业所|汽车站|汽车客运|航站楼|机场$|洗手间|摊规点|鱼头王|投币|取票|营业所|^夜市$|小吃店|[影剧]票|演艺$|演出$|灯会$|沉浸式.*秀$|演唱会|剧本杀|俱乐部$|打卡点$|标志石$|服务点$|停车场|收费站|售票[点厅处窗室]|售票中心|票务中心|检票|出入口|[东西南北正]门$|出[口站]$|入口$|游客(服务|接待|咨询)?中心|服务区$|服务站$|卫生间|厕所|公厕|酒店|宾馆|寄存处|快捷旅|旅舍|餐厅|饭店|小吃店|民宿|便利店|营业厅|营业部|标识牌|指示牌|标志牌|纪念品店|纪念品商店|公交站|地铁站|加油站|轮渡|观光列车|巴士|包车|接送|跟团游|一日游|门票$|联票$|售楼|派出所|警务室|售票|有限公司|旅行社|[路街]口$|停车点|网吧|咖啡[馆店]?$|按摩|足浴|小卖部|超市$|[A-Z]区$|[A-Z]座$|[一二三四五六七八九十\d]+号楼$|餐饮|饭庄|停车库|充电站|游客集散|行政服务|办事处|购物中心$|商场$|大排档|洗浴|酒吧$|影城$|住宿$|售楼部|码头候船|索道站|咨询处|接待处|问询处|露营装备|租赁|旅馆$|山庄酒店|出发地|快餐|税务局|KTV|国网|[景园]区大门|停车位|[南北东西]大门|景区门口|大门口|游客接待|不对外开放|永久关闭|已拆除|施工中')
reject={'无名','无名山','无名峰','未知','公园','广场','观景台','观景点','山顶','亭子','寺庙','教堂','凉亭','入口','寺院','庙宇','景点','旅游景点','山峰','花园','草坪','水池','儿童乐园','游乐场','游乐园','博物馆','遗址','温泉','漂流','大门','动物园','佛教','龙王','土地公','天主教','基督教','关公','观音','喷泉','水库','湖泊','花海','观音像','公厕','栈道','滑梯','摩天轮','停车场','观景平台','健身器材','天主教堂','基督教堂','篮球场','海滩','沙滩','游客中心','大雄宝殿','天王殿','藏经阁','钟楼','鼓楼','玉皇殿','山门','观音殿','游客服务中心','牌坊','廊桥','木栈道','水上乐园','观光车','观光船','游船','游泳池','孔雀','大熊猫','羊驼','梅花鹿','猴山','旋转木马','无名岛','石碑','雕塑','亭','瀑布','岩石','圆形广场'}
rules={
 '博物展览':r'博物|博览馆|陈列室|书画院|画院|画廊|艺术展|文化展|展示馆|文学馆|科技探索|文化世界|陶瓷馆|纪念馆|展[馆览]|美术馆|美術館|陈列馆|科技馆|科学馆|文化馆|图书馆|艺术馆|艺术中心|艺术空间|文化中心|天文馆|海洋博览',
 '亲子游乐':r'摩天轮|过山车|主题乐园|游乐|乐园|动物园|海洋馆|海洋世界|动物世界|水族|亲子|儿童|方特|迪士尼|欢乐谷|水世界|主题公园|野生动物|游艺|卡丁车|水母世界|探险乐园|游乐场|童话|水上世界|动物王国',
 '休闲度假':r'温泉|酒庄|采摘|野营|漂流|滑翔伞|皮划艇|游艇|度假|露营|营地|滑雪|滑草|漂流|度假村|休闲|农庄|采摘|帐篷|高尔夫|农场|渔场|农家乐|牧场|生态园|庄园|海水浴场|疗养|垂钓|山庄',
 '历史古迹':r'历史|传统村落|妈祖|红色旅游|传统文化|民俗|炮台|文化古|船政文化|古[镇村街寺城迹塔桥建筑窑堡巷道民宅树屋寨]|遗[址迹产]|故[居宫城]|旧址|遗存|寺|庙|祠|宫|佛|道观|禅|教堂|天主|清真|墓|陵|殿|书院|城墙|炮台|长城|牌坊|石窟|石刻|古厝|民居|老街|革命|纪念[碑园堂塔]|烈士|土楼|三坊七巷|会馆|大院|城楼|城堡|府第|关隘|故里|故乡|壁画|堡垒|文化街|名人|碑林|文物|古代|宗教|[观阁]$',
 '自然风光':r'森林|林场|胡杨|石柱|银杏|古樟|古榕|石滩|草原|花田|红叶|湿地|风景|风光|山|峰|岭|岩|石林|湿地|[石林树]$|湖|江|洞|海|瀑|峡|谷|河|湾|花[园海]|植物|草[原场甸]|沙漠|滩|溪|泉|岛|自然|竹林|花田|田园|生态|地质|盆地|水库|盐田|公园|梯田|悬崖|保护区|雪原|[坡岭崖滩潭沟滩岬峪梁垭尖顶岩岭池潭坝]$',
 '城市观光':r'步行街|地标|城市公园|大剧院|旅游步道|观光步道|步道|大学$|观光|沙坡尾|文创园|工业遗产|隧道|创意产业园|广场|街区|夜景|街|观景|观光|栈道|码头|公路|体育|剧院|小镇|村|场馆|雕塑|市集|艺术区|文化园|创意园|大厦|[巷坊桥楼路塔园馆港镇]$'}
maps={'自然风光':'peak volcano cave_entrance beach arch rock stone cliff bay cape lake waterfall island islet nature_reserve national_park protected_area','历史古迹':'place_of_worship archaeological_site castle fort ruins memorial monument monastery temple city_gate citywalls building battlefield manor palace tomb shrine tower wreck wayside_shrine pagoda cathedral','博物展览':'museum gallery arts_centre planetarium','休闲度假':'camp_site hot_spring picnic_site resort beach_resort','亲子游乐':'theme_park zoo aquarium water_park','城市观光':'viewpoint artwork lighthouse'}
maps['自然风光']+=' garden CNYN CAVE PRKN WTRF'
maps['历史古迹']+=' TMPL SHRN MNMT RUIN ANS CSTL MSTY MSHQ HSTS'
maps['博物展览']+=' MUS'
maps['城市观光']+=' PRK'
catmap={k:t for t,allk in maps.items() for k in allk.split()}
def tag(x,cat):
 n=x['name']
 if '古田旅游区' in n or '古田会议' in n:return '历史古迹'
 if '三坊七巷' in n:return '历史古迹,城市观光'
 if '上下杭' in n:return '历史古迹,城市观光'
 if '集美鳌园' in n:return '历史古迹'
 if '海沧大桥' in n:return '城市观光'
 if '故宫博物院' in n:return '历史古迹,博物展览'
 if '鼓浪屿' in n:return '历史古迹,自然风光'
 a=[]
 if cat in catmap:a.append(catmap[cat])
 for t,r in rules.items():
  if re.search(r,n) and t not in a:
   if t=='自然风光' and a and not re.search('森林|山水|湖景|山峰|自然|峡谷|瀑布|湿地',n):continue
   if t=='城市观光' and a and not re.search('步行街|广场|街区|夜景|地标',n):continue
   a.append(t)
 if not a:
  for t,r in rules.items():
   if re.search(r,(x.get('intro') or '')[:120]):a.append(t);break
 return ','.join(a[:2])
parents={
 '福州市':{'石竹山':r'^石竹山(竹林寺|道院)','青云山':r'^青云山(云天|九天|云眼|青龙|水帘)','烟台山':r'烟台山(公园|商业漫步街区|游船|历史博物馆)','三坊七巷':r'三坊七巷|^(衣锦坊|文儒坊|光禄坊|杨桥巷|郎官巷|塔巷|黄巷|安民巷|宫巷|吉庇巷|南后街|林觉民冰心故居|林觉民故居|严复故居|二梅书屋|水榭戏台|小黄楼|林聪彝故居|王麒故居|沈葆桢故居|尤氏民居|鄢家花厅|欧阳氏民居|福州三坊七巷)$','鼓山':r'^鼓山(风景|旅游|涌泉|十八景|摩崖|瞭望台|观景台)|^涌泉寺$','坛南湾海坛古城':r'^(平潭)?(坛南湾|海坛古城)$','仙人井':r'^仙人井景区-'},
 '厦门市':{'同安影视城':r'^天安门-','鼓浪屿':r'鼓浪屿|^(日光岩|日光岩寺|菽庄花园|皓月园|钢琴博物馆|风琴博物馆|八卦楼风琴博物馆|国际刻字艺术馆|郑成功雕像|海天堂构|毓园|琴园|港仔后沙滩|菽庄花园钢琴博物馆|鼓浪洞照|钢琴码头|龙头路商业街|最美转角|黄荣远堂|八卦楼)$','日月谷温泉主题公园':r'^厦门日月谷温泉|^日月谷温泉','园林植物园':r'^(厦门)?(万石涵翠|万石岩|万石莲寺|植物园科普展馆|万石植物园|园林植物园|植物园-多肉植物区|植物园雨林世界)'},
 '南平市':{'武夷山':r'天游景区-|天游阁|天游观|九曲溪图|虎啸岩观景台|大王峰观景台|武夷山牛栏坑|武夷山悬棺|^武夷山(风景|国家级风景|景区|九曲|天游|岩骨花香)|^(九曲溪|天游峰|大王峰|武夷宫|大红袍母树|武夷山岸上九曲慢游道|大红袍景区|九曲溪竹筏漂流|虎啸岩|一线天景区|武夷精舍|天游峰景区|水帘洞景区|武夷山一线天|九曲溪漂流)$'},
 '莆田市':{'湄洲岛':r'湄洲岛|湄洲妈祖祖庙|鹅尾神石园|湄洲妈祖文化'},
 '宁德市':{'白水洋鸳鸯溪':r'^(环白水洋步游道|白水洋风景区|白水洋|鸳鸯溪|鸳鸯溪景区|白水洋景区)$','太姥山':r'^(太姥山国家地质公园-|海上仙都太姥山)'},
 '三明市':{'泰宁':r'^(大金湖|泰宁大金湖|泰宁风景区|金湖|大金湖景区)$'},
 '龙岩市':{'古田':r'^(古田会议会址|古田会议纪念馆|古田会址|古田会议旧址群|古田会议旧址景区|古田会议旧址)$'},
 '泉州市':{'府文庙':r'泉州府文庙文物陈列馆','清源山':r'清源山|^老君岩$'},
 '北京市':{'天坛':r'^(祈年殿|皇穹宇|回音壁|圜丘坛|天坛公园-)','八达岭长城':r'^八达岭长城(荣誉墙|观景台|滑车)','故宫博物院':r'^(故宫|紫禁城|太和殿|中和殿|保和殿|乾清宫|坤宁宫|交泰殿|东华门|神武门|午门|御花园|故宫.*馆|故宫博物院.*)$','颐和园':r'颐和园-|^(佛香阁|十七孔桥|谐趣园)$'},
 '杭州市':{'灵隐寺':r'^灵隐寺(文物展厅|客堂)','西湖':r'^西湖游船|^西湖音乐喷泉|^西湖风景名胜区-|^(苏堤春晓|平湖秋月|三潭印月|曲院风荷|花港观鱼|断桥残雪)$'}}

def catalogue():
 records=[];audit=[];seen=set();counts=Counter()
 for x in read(w/'rows.jsonl'):
  src=x['src'];n=x['name'];t=x.get('osm',{});cat=(x.get('raw_cat') or '').split('=')[-1]
  counts[src]+=1
  identifier=(src,x['key'])
  def rejectrow(r):audit.append((src,x['key'],n,x['city'],r))
  if identifier in seen:rejectrow('来源ID重复');continue
  if not x['city'] or not x['province']:rejectrow('地点待核实');continue
  if src!='FJ':
   if len(n)<2 or len(n)>125 or not re.search('[一-鿿]',n) or n in reject or bad.search(n) or '已关闭' in str(x.get('original_name','')):rejectrow('名称或设施待查');continue
   if t.get('access') in ['private','no','customers','military']:rejectrow('限制开放');continue
   if src=='OSM' and (cat in ('islet','bay','rock','stone','village_green','recreation_ground','water_slide','carousel','big_wheel','roller_coaster','animal','train','amusement_arcade','artwork','picnic_site','wayside_shrine','tomb','yes','hot_spring') or (cat=='place_of_worship' and not re.search('寺|庙|宫|观$|教堂|祠|清真|大教|禅院|庵|天主|院$|佛|修道',n))) and not t.get('heritage') and not t.get('wikipedia') and t.get('tourism')!='attraction':rejectrow('游览价值待查');continue
   if src=='OSM' and cat in ['peak','island','lake','cape','cliff','cave_entrance','volcano','arch'] and not any(t.get(k) for k in ('tourism','heritage','wikipedia','wikidata','description','description:zh')):rejectrow('仅地貌，缺游览依据');continue
  x.setdefault('original_name',n)
  if x['city']=='泉州市' and x['district']=='永春县' and n=='开元寺':x['name']='永春县开元寺'
  if src!='FJ' and x['city']=='漳州市' and key(x)=='文庙' and x['district'] in ['芗城区','龙海区','漳浦县','长泰区']:x['name']=x['district']+'文庙'
  seen.add(identifier);x['rating']=number(x.get('rating'));x['tags']=tag(x,cat)
  if src=='OSM' and cat=='park' and not x['tags']:x['tags']='城市观光'
  x['norm']=key(x) or n
  if x['name'].endswith('文庙') and x['city']=='漳州市':x['norm']=x['district']+'文庙'
  if x['src']=='FJ' and x['name']=='长泰文庙景区':x['norm']='长泰区文庙'
  if x['city']=='泉州市' and x['name']=='永春县开元寺':x['norm']=x['name']
  records.append(x)
 groups=defaultdict(list);byid={};official={};reasons={};aliases={}
 for x in records:
  city=x['city'];k=(city,x['norm'])
  if x['src']=='FJ':
   for n in re.findall(r'（([^（）]+)）',x['name']):
    if len(n)>2 and '·' not in n:aliases[city,key(dict(x,name=n))]=k
   official[k]=x
  if x['src']=='Qunar':byid[x['key']]=k
 exact={}
 for x in records:
  k=(x['city'],x['norm']);k=aliases.get(k,k)
  exactkey=(x['city'],x['name'])
  k=exact.setdefault(exactkey,k)
  if x['src']=='FJ' and k in groups:raise ValueError(k)
  groups[k].append(x)
 print('retained groups',len(groups),flush=True)
 island=sh.from_wkb((w/'gulangyu.wkb').read_bytes())
 edges={};unresolved=set()
 def attach(k,parent,why):
  if k!=parent and k not in official and parent in groups and k not in edges:
   edges[k]=parent;reasons[k]=why
 for k,a in groups.items():
  city,core=k
  if k in official:continue
  for x in a:
   n=x['name'];addr=x.get('address','')
   if city in ('龙岩市','漳州市') and re.search('^(福建土楼永定景区|福建土楼南靖景区|永定土楼|南靖土楼|洪坑土楼民俗文化村|高北土楼群|承启楼|田螺坑土楼群|福建土楼客家民俗文化村|初溪土楼群|河坑土楼群|福建土楼王子景区|振成楼|怀远楼|和贵楼|裕昌楼|如升楼)$',n):attach(k,('龙岩市、漳州市','福建土楼'),'永定南靖土楼组成')
   if x.get('parent'):
    p=byid.get(str(x['parent']))
    if p:attach(k,p,'接口父ID')
    else:unresolved.add(k)
   for par,rx in parents.get(city,{}).items():
    p=(city,par)
    if re.search(rx,n) or (par in ('三坊七巷','鼓浪屿','颐和园','故宫博物院') and (par+'内' in addr or par+'景区内' in addr or par+'街区内' in addr)):
     attach(k,p,'已知景区组成')
   m=re.match(r'^(.{2,30}?)(?:[-—·]|景区内|公园内|风景区内)(.{2,})$',n)
   if m:attach(k,(city,key(dict(x,name=m[1]))),'名称分隔符及同城父项')
   if city=='厦门市' and x['src']=='OSM' and island.contains(sh.Point(x['lng'],x['lat'])):attach(k,(city,'鼓浪屿'),'鼓浪屿海岸线内')
   if city=='厦门市' and ('鼓浪屿' in addr or n in ('金瓜楼','内厝澳路','龙头路','贝壳梦幻世界','番婆楼','四十四桥','马约翰广场','郑成功纪念馆','鼓浪屿钢琴博物馆','大德记沙滩','龙头路小吃街','晓学堂')):attach(k,(city,'鼓浪屿'),'鼓浪屿地名或地址')
   for prefix in re.findall(r'([一-鿿]{2,24}(?:影视城|主题公园|动物园|博物院|植物园|森林公园|游乐园|风景名胜区|度假区|博物馆|海洋世界|公园|景区|古镇|古城|乐园))内',addr):
    for start in range(len(prefix)-2):
     path=(city,key(dict(x,name=prefix[start:])))
     if path in groups and path!=k and len(path[1])>=2 and path[1] not in ['森林','人民','儿童','公园','博物馆','广场','乐园']:
      attach(k,path,'地址中的完整上级景点');break
   for b in re.findall(r'([一-鿿]{2,20})(?:风景名胜区|风景区|旅游景区|景区)内',addr):
    for j in range(2,len(b)+1):
     if (city,b[-j:]) in official and k!=(city,b[-j:]):
      attach(k,(city,b[-j:]),'地址注明位于景区内');break
   if city=='厦门市' and re.search('鼓浪屿(街道|岛上|内|龙头|晃岩|漳州|福建|鼓新|中华|区|风景区|康泰|港仔|复兴|泉州|安海|永春|鹿礁|田尾|福州|鸡山|黄岩|中华)',addr):
    attach(k,(city,'鼓浪屿'),'鼓浪屿地址')
   if city=='福州市' and re.search('三坊七巷|鼓楼区(南后街|郎官巷|黄巷|衣锦坊|文儒坊|光禄坊|宫巷|安民巷|吉庇巷|塔巷)',addr):attach(k,(city,'三坊七巷'),'三坊七巷地址')
 # Keep independent places intact unless an enclosed small feature belongs to a named park.
 polys=[];pk=[];pts=[];pkeys=[];sizes={}
 for k,a in groups.items():
  for x in a:
   if x['src']!='OSM':continue
   geom=x.pop('poly','')
   if geom:
    area=sh.from_wkb(geom)
    sizes[k]=max(sizes.get(k,0),area.area)
    if .000002<area.area<.01 and (re.search('公园|风景区|景区|游乐园|动物园|植物园|乐园|博物院|度假区|森林园',x['name']) or x['raw_cat'] in ('tourism=theme_park','tourism=zoo')):
     polys.append(area);pk.append(k)
   if k not in official and (len(a)==1 or re.search('观景|亭$|殿$|廊$|喷泉|雕塑|游乐场',x['name'])):
    pts.append(sh.Point(x['lng'],x['lat']));pkeys.append(k)
 if pts and polys:
  for ii,jj in zip(*sh.STRtree(polys).query(pts,predicate='within')):
   k=pkeys[ii];p=pk[jj]
   if k[0]!=p[0] or sizes.get(k,0)>sizes[p]*.12:continue
   if re.search('亭$|殿$|榭$|轩$|观景|游乐|雕塑|廊$|喷泉|阁$|[桥门池台洞塔坡峰湖岩泉坪园]$|展区|纪念碑|儿童|栈道',k[1]) and not re.search('博物|遗址|寺庙|公园|乐园|纪念馆|教堂|动物园',k[1]):attach(k,p,'景区边界内附属设施')
 def root(k):
  visited=set()
  while k in edges:
   if k in visited:raise ValueError(('cycle',k))
   visited.add(k);k=edges[k]
  return k
 registry=w/'spot_ids.json'
 ids=json.loads(registry.read_text(encoding='utf8')) if registry.exists() else {}
 used=set(ids.values())
 rows=[];links=[];child=[];check=[];spotids={}
 for k,a in groups.items():
  if k in edges:continue
  if k in unresolved:
   for x in a:audit.append((x['src'],x['key'],x['name'],x['city'],'缺上级景区'))
   continue
  first=a[0];city,n=k;ref=city+'|'+n
  if ref not in ids:
   v=stable('spot',ref)
   while v in used:v=v%2147483646+1
   ids[ref]=v;used.add(v)
  sid=spotids[k]=ids[ref]
  def get(field,default=None):
   return next((x[field] for x in a if x.get(field) not in (None,'','--',r'\N','暂无','暂无信息')),default)
  osm=[x for x in a if x.get('lng') is not None]
  coords=next(iter(osm),{})
  conflict=any(abs(float(t['lng'])-float(coords['lng']))>.03 or abs(float(t['lat'])-float(coords['lat']))>.03 for t in osm)
  if conflict:check.append((sid,city,n,'同名坐标冲突',str([(v['lng'],v['lat']) for v in osm])[:300]));coords={}
  if len({x.get('district') for x in a if x.get('district')})>1:check.append((sid,city,n,'区县文本差异',' / '.join(sorted({x['district'] for x in a if x['district']}))))
  price=get('price')
  if len({x.get('price') for x in a if x.get('price') is not None})>1:price=None;check.append((sid,city,n,'票价冲突',''))
  title=first['name']
  if n in ('三坊七巷','鼓浪屿','武夷山') and first['src']=='FJ':title=n
  if n in ('三坊七巷','鼓浪屿','武夷山','福建土楼','湄洲岛'):price=None
  lev=get('level','其他')
  if first['province']=='福建省' and not any(x['src'] in ('FJ','FZ') for x in a):lev='其他'
  if lev not in ['3A','4A','5A']:lev='其他'
  img=get('img','')
  if not img.startswith(('https://','http://')):img=''
  row=dict(spot_id=sid,spot_name=title,province=first['province'],city=city,tags=get('tags',''),price=price,rating=get('rating'),level=lev,sales=get('sales'),intro=trim(get('intro'),1200),comment_text='',suggested_season=trim(get('season'),32),suggested_duration=trim(get('duration'),32),address=trim(get('address'),255),img_url=img[:512],lng=coords.get('lng'),lat=coords.get('lat'),coord_sys='WGS84' if coords else '',cluster_id=None,district=get('district',''),original_level=get('level',''),opening=trim(get('opening'),350),sources=','.join(dict.fromkeys(x['src'] for x in a)),raw_cat=get('raw_cat',''),needs_review=int(conflict))
  if row['sources'] in ['OSM','GeoNames'] and row['raw_cat'] in ['natural=peak','place=island','water=lake','natural=cape','natural=cliff','natural=arch']:row['needs_review']=1
  row['also_city']=''
  if city=='龙岩市、漳州市':
   row['city']='龙岩市';row['also_city']='漳州市'
  rows.append(row)
 for k,a in groups.items():
  r=root(k);sid=spotids.get(r)
  if not sid:continue
  for x in a:
   links.append((sid,x['src'],x['key'],x.get('original_name',x['name']),x.get('url'),reasons.get(k,'同一景点'),x.get('raw_date','')))
   if k in edges:child.append((sid,k[0],groups[r][0]['name'],x['name'],x['src'],x['key'],reasons[k]))
 registry.with_suffix('.tmp').write_text(json.dumps(ids,ensure_ascii=False),encoding='utf8')
 registry.with_suffix('.tmp').replace(registry)
 def report(n,values,cols):write(n,pd.DataFrame(values,columns=cols.split()))
 report('来源映射',links,'spot_id source source_id original_name url relation announced_at')
 report('父子景点合并',child,'spot_id city parent child source source_id reason')
 report('待复核',check,'spot_id city name reason detail')
 report('排除记录',audit,'source source_id name city reason')
 stats={'input':dict(counts),'excluded':dict(Counter(x[-1] for x in audit)),'relations':dict(Counter(reasons.values()))}
 print(stats)
 (w/'stats.json').write_text(json.dumps(stats,ensure_ascii=False),encoding='utf8')
 df=pd.DataFrame(rows)
 df.sales=pd.to_numeric(df.sales,errors='coerce').astype('Int64')
 assert not df.duplicated(['province','city','spot_name']).any()
 assert df.spot_id.is_unique and df.spot_name.ne('').all()
 assert len({t[2] for t in links if t[1]=='FJ'})==554
 assert not df.loc[df.city.eq('福州市'),'spot_name'].eq('黄巷').any()
 assert df.loc[df.city.eq('福州市'),'spot_name'].eq('三坊七巷').sum()==1
 assert any(t[3]=='黄巷' and t[1]=='福州市' for t in child)
 print('records',len(df),'tagged',df.tags.ne('').sum(),'Fujian',df.province.eq('福建省').sum())
 write('采集主表',df);write('福建景点',df[df.province.eq('福建省')])
 df.to_parquet(w/'master.parquet',index=False)
 df.to_csv(w/'spark_input.csv',index=False)
 write('标签规则',[dict(tag=k,keywords=v,osm=' '.join(maps.get(k,'').split())) for k,v in rules.items()])
if __name__=='__main__':catalogue()
