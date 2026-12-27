import os
"""Import validated scenic spot data only. Prompt for the local MySQL password."""
import getpass, json, math
from pathlib import Path
from decimal import Decimal
from datetime import datetime
import pandas as pd
import pymysql

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'成果'
TABLE='dim_scenic_spot'
COLUMNS='spot_id spot_name province city level rating price sales tags intro comment_text suggested_season suggested_duration address img_url lng lat coord_sys'.split()
NAMES=','.join('`'+c+'`' for c in COLUMNS)
def check(ok,msg):
    if not ok: raise ValueError(msg)

def validated_rows():
    stats=json.loads((OUT/'质量统计.json').read_text(encoding='utf8'))
    data=pd.read_parquet(ROOT/'work/master.parquet')
    data=data.loc[data.needs_review.eq(0)].sort_values('spot_id').reset_index(drop=True)
    check(len(data)==stats['total'] and data.spot_id.is_unique,'Unexpected count or duplicate ID')
    csv=pd.read_csv(OUT/'spots.csv',keep_default_na=False,na_values={'price':[''],'rating':['']}).sort_values('spot_id').reset_index(drop=True)
    dwd=pd.read_parquet(OUT/'DWD景点.parquet').sort_values('spot_id').reset_index(drop=True)
    dwd.tags=dwd.tags.fillna('')
    for col in ('price','rating'):dwd[col]=pd.to_numeric(dwd[col]).astype('float64')
    for df in (data[csv.columns],dwd):
        pd.testing.assert_frame_equal(csv,df,check_dtype=False,check_exact=True)
    result={}
    for row in data[COLUMNS].itertuples(index=False,name=None):
        values=[]
        for c,v in zip(COLUMNS,row):
            if pd.isna(v) or v=='':v=None
            elif c in ('spot_id','sales'):v=int(v)
            elif c in ('rating','price'):v=Decimal(str(v))
            elif c in ('lng','lat'):v=float(v)
            values.append(v)
        result[values[0]]=tuple(values)
    check(len(result)>0,'Source is empty')
    return result,stats

def verify(cursor,source,required):
    cursor.execute('SELECT '+NAMES+' FROM '+TABLE+' ORDER BY spot_id')
    seen=set()
    for row in cursor:
        if row[0] not in source:continue
        target=source[row[0]]
        for col,v,orig in zip(COLUMNS,row,target):
            if v==orig:continue
            if col in ('lng','lat') and v is not None and orig is not None and math.isclose(v,orig,rel_tol=0,abs_tol=1e-10):continue
            raise ValueError(f'Conflict at ID {row[0]} in {col}. Existing row left untouched.')
        seen.add(row[0])
    if required:check(len(seen)==len(source),'Missing imported rows')
    return seen

def main():
    source,stats=validated_rows()
    print('Preflight CSV, DWD and master:',len(source),flush=True)
    import sys
    if '--check-only' in sys.argv: return
    secret=getpass.getpass('MySQL password: ')
    conn=pymysql.connect(host='127.0.0.1',port=int(os.getenv('TOURISM_MYSQL_PORT','3306')),user=os.getenv('TOURISM_MYSQL_USER','root'),password=secret,charset='utf8mb4',autocommit=False,connect_timeout=8,read_timeout=120,write_timeout=120)
    del secret
    with conn:
        with conn.cursor() as cur:
            for sql in (ROOT/'init_db.sql').read_text(encoding='utf-8-sig').split(';'):
                if sql.strip():cur.execute(sql)
            cur.execute("SELECT engine FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='dim_scenic_spot'")
            check(cur.fetchone()==('InnoDB',),'InnoDB required')
            cur.execute("SELECT COLUMN_NAME FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='dim_scenic_spot' AND COLUMN_KEY='PRI'")
            check(cur.fetchall()==(('spot_id',),),'Unexpected primary key')
            conn.begin()
            try:
                seen=verify(cur,source,False)
                todo=[v for k,v in source.items() if k not in seen]
                sql='INSERT INTO '+TABLE+' ('+NAMES+') VALUES ('+','.join(['%s']*len(COLUMNS))+')'
                for offset in range(0,len(todo),1000):
                    cur.executemany(sql,todo[offset:offset+1000])
                    if (offset+1000)%25000==0:print('Loaded',offset+1000,flush=True)
                verify(cur,source,True)
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
            verify(cur,source,True)
            cur.execute("""SELECT COUNT(*) AS total,COUNT(DISTINCT spot_id) AS ids,
                        COUNT(DISTINCT province) AS provinces, COUNT(tags) AS tagged,
                        COUNT(price) AS priced, COUNT(rating) AS rated,
                        COUNT(lng) AS geocoded, SUM(province='福建省') AS fujian,
                        SUM(city='福州市' AND spot_name='三坊七巷') AS sanfangqixiang,
                        SUM(city='福州市' AND spot_name='黄巷') AS huangxiang
                        FROM dim_scenic_spot""")
            actual={d[0]:int(v) for d,v in zip(cur.description,cur.fetchone())}
            cur.execute("SELECT spot_name,province,city,tags,level FROM dim_scenic_spot WHERE spot_id=1944990190")
            example=cur.fetchone()
            report=dict(verified_at=datetime.now().isoformat(timespec='seconds'),database='tourism_recsys',table=TABLE,inserted=len(todo),unchanged=len(seen),verified_after_commit=len(source),checked_fields=COLUMNS,summary=actual,example=example)
            (OUT/'MySQL入库校验.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
            print('Committed and verified',len(source),'inserted',len(todo),'summary',actual)
if __name__=='__main__':main()
