import pandas as pd
import numpy as np
from pathlib import Path
import json,time,csv
from datetime import datetime
from merge import rules,write
from sources import raw
out=Path("成果")
df=pd.read_parquet(out/'DWD景点.parquet').sort_values('spot_id').reset_index(drop=True)
for c in ('price','rating'):df[c]=pd.to_numeric(df[c],errors='raise').astype('float64')
df.tags=df.tags.fillna('')
master=pd.read_parquet('work/master.parquet')
cols=list(df.columns)
expected=master.loc[master.needs_review==0,cols].sort_values('spot_id').reset_index(drop=True)
pd.testing.assert_frame_equal(df,expected,check_dtype=False)
assert df.spot_id.is_unique and not df.duplicated(['city','province','spot_name']).any()
assert df.price.dropna().ge(0).all() and df.rating.dropna().between(0,5).all()
assert all(len(s.split(','))<=2 and set(s.split(','))<=set(rules) for s in df.tags if s)
df.to_csv(out/'spots.csv',index=False,encoding='utf8')
pd.testing.assert_frame_equal(df,pd.read_csv(out/'spots.csv',keep_default_na=False,na_values={'price':[''],'rating':['']}),check_dtype=False)
tagged=df[df.tags!=''].copy()
tagged.to_csv(out/'推荐候选.csv',index=False,encoding='utf-8-sig')
fj=df[df.province=='福建省']
details=master[master.spot_id.isin(df.spot_id)].copy()
sub=details[details.province=='福建省']
write('福建景点',sub)
write('福建区县统计',sub.assign(district=sub.district.replace('','待确认')).groupby(['city','district']).size().reset_index(name='spots'))
write('省份统计',df.groupby('province').agg(spots=('spot_id','size'),rated=('rating','count'),priced=('price','count'),tagged=('tags',lambda a:(a!='').sum())).reset_index())
tagstats=tagged.assign(tag=tagged.tags.str.split(',')).explode('tag').groupby(['province','city','tag']).size().reset_index(name='spots')
write('城市标签统计',tagstats)
chosen=[]
for city in ['福州市','厦门市','泉州市']:
 a=details.loc[(details.city==city)&(details.province=='福建省')&(details.tags!='')].copy()
 a['priority']=(a.rating.notna()*2+a.price.notna()*3+a.sources.str.contains('FJ')*3+a.spot_name.isin(['三坊七巷','鼓浪屿','泉州市清源山景区'])*20)
 a=a.sort_values(['priority','spot_id'],ascending=[False,True])
 ids=[]
 for tag in rules:
  ids+=a[a.tags.str.contains(tag)&~a.spot_id.isin(ids)].spot_id.head(2).tolist()
 ids+=a[~a.spot_id.isin(ids)].spot_id.tolist()
 chosen+=ids[:15]
sample=details.set_index('spot_id').loc[chosen].reset_index()[cols]
assert len(sample)==45 and sample.spot_id.is_unique
assert sample.tags.str.contains(',').any() and (~sample.tags.str.contains(',')).any()
assert sample.price.eq(0).any() and sample.price.isna().any() and sample.rating.isna().any()
write('福建三市样本45条',sample)
links=pd.read_csv(out/'来源映射.csv',dtype=str,keep_default_na=False)
links.spot_id=links.spot_id.astype(int)
assert not links.duplicated(['source','source_id']).any()
assert len(links[links.source=='FJ'])==554
write('福建A级核对',links[links.source=='FJ'].merge(master[['spot_id','spot_name','original_level','city','district','also_city','needs_review']],on='spot_id',validate='1:1'))
write('样本来源',links[links.spot_id.isin(chosen)])
from collections import defaultdict
pages=defaultdict(list);bycity=defaultdict(set);rawcount=defaultdict(int);ids_api=set();fj_api=set();api_n=0
for file in (raw/'qunar').glob('*.json'):
 obj=json.loads(file.read_text(encoding='utf8'))
 city,pg=file.stem.split('_')
 pages[city].append(int(pg))
 bycity[city].update(x['sightId'] for x in obj['items']);rawcount[city]+=len(obj['items'])
 for i in obj['items']:
  ids_api.add(i['sightId']);api_n+=1
  if i['districts'].startswith('福建·'):fj_api.add(i['sightId'])
write('接口分页',[{'keyword':city,'pages':len(a),'raw':rawcount[city],'unique_in_keyword':len(bycity[city]),'last_page':max(a),'gap':','.join(map(str,sorted(set(range(1,max(a)+1))-set(a))))} for city,a in sorted(pages.items())])
refs=[]
for n in sorted(raw.rglob('*.meta')):
 d=json.loads(n.read_text(encoding='utf8'))
 target=n.with_suffix('.json') if n.parent.name=='areas' else n.with_suffix('')
 refs.append(dict(cached=target.exists(),path=str(target),url=d.get('url'),fetched=d.get('time'),sha256=d.get('sha256')))
for n in sorted((raw/'qunar').glob('*.json')):
 d=json.loads(n.read_text(encoding='utf8'))
 refs.append(dict(cached=True,path=str(n),url=d['url'],fetched=d['time']))
write('获取清单',refs)
q=links[links.source=='Qunar']
a=master[master.sources.str.contains('Qunar')]
stats=json.loads(Path('work/stats.json').read_text(encoding='utf8'))
counts={**stats,'total':len(df),'nprov':int(df.province.nunique()),'nj':len(tagged),'fj':len(fj),'fjrec':int((fj.tags!='').sum()),'review':int((master.needs_review==1).sum()),'fj_official':int((links.source.eq('FJ')&links.spot_id.isin(df.spot_id)).sum()),'children':int((links.relation!='同一景点').sum()),'free':int(df.price.eq(0).sum()),'paid':int(df.price.gt(0).sum()),'nprice':int(df.price.isna().sum()),'nrating':int(df.rating.isna().sum()),'onlyosm':int((details.sources=='OSM').sum()),'api_n':api_n,'api_unique':len(ids_api),'fj_api_unique':len(fj_api),'qids':len(q),'qpages':len(list((raw/'qunar').glob('*.json')))}
(out/'质量统计.json').write_text(json.dumps(counts,ensure_ascii=False,indent=2),encoding='utf8')
print(counts)
print(sample.groupby('city').agg({'spot_id':'size','price':'count','rating':'count'}))
print(sample[sample.spot_name.isin(['三坊七巷','鼓浪屿','泉州市清源山景区'])].to_string(index=False))
print(df.groupby('province').size().nsmallest(5))
print('Verified CSV and Spark parity')
