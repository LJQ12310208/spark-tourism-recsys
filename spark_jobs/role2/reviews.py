"""Extract only attraction name and anonymous review corpus, no account or personal score."""
from pathlib import Path
from collections import Counter
import zipfile,io,openpyxl,re,json,csv
def run():
 import requests
 url='https://api.kaggle.com/v1/datasets/download/thuwangzh/ctrip-tourist-reviews'
 res=requests.get(url,timeout=90);res.raise_for_status()
 z=zipfile.ZipFile(io.BytesIO(res.content))
 Path('work').mkdir(exist_ok=True);Path('成果').mkdir(exist_ok=True)
 counts=Counter();seen=set()
 with open('work/匿名评论.jsonl','w',encoding='utf8') as f:
  for n in z.namelist():
   if not n.endswith('.xlsx') or n.startswith('~'):continue
   s=openpyxl.load_workbook(io.BytesIO(z.read(n)),read_only=True,data_only=True).active
   it=s.values;headers=next(it)
   for row in it:
    name=row[headers.index('景点名')];comment=row[headers.index('评论正文')]
    if not comment or not name:continue
    c=re.sub(r'\s+',' ',str(comment)).strip()
    c=re.sub(r'https?://\S+|@[\w.-]+|[\w.+-]+@[\w.-]+|\d{7,}|(?:微信|电话|QQ|联系)[:：\s]*[\w-]+','[已隐藏]',c)
    if len(c)<4 or (name,c) in seen:continue
    seen.add((name,c));counts[name]+=1
    f.write(json.dumps({'name':name,'text':c},ensure_ascii=False)+'\n')
 print('reviews',len(seen),counts)
 with open('成果/评论覆盖.csv','w',encoding='utf-8-sig',newline='') as f:
  writer=csv.writer(f);writer.writerow(['景点名称','去重后文本数']);writer.writerows(counts.most_common())
if __name__=='__main__':run()
