import os
"""Read-only MySQL image-link preview. Uses no local database credentials file."""
import getpass,json,collections
from pathlib import Path
import pymysql
out=Path(__file__).resolve().parent/'成果'
with pymysql.connect(host='127.0.0.1',port=int(os.getenv('TOURISM_MYSQL_PORT','3306')),user=os.getenv('TOURISM_MYSQL_USER','root'),database='tourism_recsys',password=getpass.getpass("MySQL password: "),charset='utf8mb4') as con:
 with con.cursor() as cur:
  cur.execute("START TRANSACTION READ ONLY")
  cur.execute("SELECT spot_id,spot_name,province,city,img_url FROM dim_scenic_spot ORDER BY (spot_id=1944990190) DESC,(spot_id=684288403) DESC,(province='福建省') DESC, rating IS NULL,spot_id")
  rows=cur.fetchall()
urls=collections.Counter(x[4] for x in rows if x[4])
data=[[*x,urls[x[4]]] for x in rows if x[4] and x[4].startswith('https://')]
info=dict(total=len(rows),linked=len(data),urls=len(urls),no_link=len(rows)-len(data),first_page=sum(bool(x[4]) for x in sorted(rows)[:1000]),fujian_linked=sum(x[2]=='福建省' for x in data),high_reuse=sum(v for v in urls.values() if v>10))
print(info)
html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>景点图片预览</title><style>
*{box-sizing:border-box}body{font:16px/1.6 "Microsoft Yahei",sans-serif;background:#f5f7f4;color:#172e2d;margin:auto;padding:24px;max-width:1180px}h1{margin:0;font-size:27px}p,small{color:#4e6764}nav,footer{display:flex;align-items:center;flex-wrap:wrap;gap:12px;margin:20px 0}input,select,button{font:inherit;border:1px solid #b6ccc6;padding:7px 13px;border-radius:7px;background:white}button{background:#155e55;color:white;cursor:pointer}button:disabled{opacity:.45}main{display:grid;gap:16px;grid-template-columns:repeat(auto-fill,minmax(min(240px,100%),1fr))}article{border-radius:10px;overflow:hidden;background:white;border:1px solid #dce5e0}a{background:#e0ebe5;color:#205e56;display:grid;place-items:center;aspect-ratio:1.65}img{height:100%;width:100%;min-height:0;object-fit:cover;aspect-ratio:1.65}strong,small{display:block;padding:6px 12px;overflow-wrap:anywhere}small{padding-top:0}footer{justify-content:center}label{font-size:14px}
</style><h1>景点图片预览</h1><p>本机 MySQL 景点表快照，共 TOTAL 条，其中 LINKED 条有图片链接。点击照片可打开来源地址。照片从原站加载，需要联网。默认隐藏超过 10 个景点共用的链接。</p>
<nav><input id="term" type="search" placeholder="输入景点、城市或 ID" aria-label="搜索"><select id="zone" aria-label="省份"><option value="">全部省份</option></select><label><input id="all" type="checkbox">显示高频共用链接</label></nav>
<div id="status"></div><main></main><footer><button id="prev">上一页</button><span id="pages"></span><button id="next">下一页</button></footer>
<script>
const rows=PAYLOAD, get=id=>document.getElementById(id), grid=document.querySelector('main');
let page=0,items=[],size=12;
for(const p of [...new Set(rows.map(r=>r[2]))].sort((a,b)=>a.localeCompare(b,'zh')))get('zone').add(new Option(p,p));
function render(){
grid.replaceChildren();
get('status').textContent=items.length.toLocaleString()+' 条符合条件';
get('prev').disabled=page===0;get('next').disabled=(page+1)*size>=items.length;
get('pages').textContent=(items.length?page+1:0)+' / '+Math.ceil(items.length/size);
for(const [id,name,prov,city,url,k] of items.slice(page*size,(page+1)*size)){
const card=document.createElement('article'),link=document.createElement('a'),im=new Image(),t=document.createElement('strong'),s=document.createElement('small');
link.href=url;link.target='_blank';link.rel='noopener noreferrer';im.referrerPolicy='no-referrer';im.alt=name;im.onerror=()=>link.textContent='图片加载失败，查看原链接';im.src=url;link.append(im);
t.textContent=name;s.textContent=city+' · '+id+(k>1?' · '+k+' 处共用':'');card.append(link,t,s);grid.append(card)
}}
function filter(){const q=get('term').value.trim().toLowerCase(),p=get('zone').value,all=get('all').checked;items=rows.filter(r=>(all||r[5]<=10)&&(!p||r[2]===p)&&(!q||r.slice(0,4).join(' ').toLowerCase().includes(q)));page=0;render()}
get('term').oninput=filter;get('zone').onchange=filter;get('all').onchange=filter;get('prev').onclick=()=>{page--;render();scrollTo(0,0)};get('next').onclick=()=>{page++;render();scrollTo(0,0)};filter();
</script></html>"""
(out/'景点图片预览.html').write_text(html.replace('TOTAL',f"{len(rows):,}").replace('LINKED',f"{len(data):,}").replace('PAYLOAD',json.dumps(data,ensure_ascii=False).replace('<',r'\u003c')),encoding='utf8')
(out/'图片字段核验.json').write_text(json.dumps(info,indent=2),encoding='utf8')
