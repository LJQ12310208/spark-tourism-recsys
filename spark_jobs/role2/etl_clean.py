# -*- coding: utf-8 -*-
from pathlib import Path
from pyspark.sql import SparkSession
import sys
root=Path(__file__).resolve().parent
base=root/'work'
out=root/'成果'
s=(SparkSession.builder.appName('ScenicSpotsClean').config('spark.ui.enabled','false')
    .config('spark.driver.bindAddress','127.0.0.1').config('spark.sql.shuffle.partitions','6')
    .config('spark.sql.warehouse.dir',(base/'warehouse').as_posix()).getOrCreate())
try:
 s.sparkContext.setLogLevel('ERROR')
 data=s.read.option('header','true').option('mode','FAILFAST').option('multiLine','true').option('escape','"').csv((base/'spark_input.csv').as_posix())
 data.createOrReplaceTempView('src')
 spots=s.sql("""
 SELECT CAST(spot_id AS INT) spot_id, trim(spot_name) spot_name, trim(province) province, trim(city) city,
 CASE WHEN trim(tags) <> '' THEN concat_ws(',',array_distinct(split(trim(tags),','))) END tags,
 CASE WHEN CAST(price AS DOUBLE)>=0 THEN CAST(price AS DECIMAL(10,2)) END price,
 CASE WHEN CAST(rating AS DOUBLE)>0 AND CAST(rating AS DOUBLE)<=5 THEN CAST(rating AS DECIMAL(3,1)) END rating
 FROM src WHERE trim(city)<>'' AND trim(province)<>'' AND trim(spot_name)<>'' AND needs_review='0'
 """).cache()
 spots.createOrReplaceTempView('dwd')
 counts=s.sql("""SELECT count(*) n, count(distinct spot_id) nids, count(tags) recommended,
 count(price) priced,count(rating) rated FROM dwd""").first()
 assert counts.n==counts.nids and counts.n>0, counts
 assert s.sql("""SELECT * FROM dwd where tags is not null and (size(split(tags,','))>2 OR
 size(array_except(split(tags,','),array('自然风光','历史古迹','博物展览','亲子游乐','休闲度假','城市观光')))>0)""").count()==0
 path=(out/'DWD景点.parquet').as_posix()
 if not Path(path).exists() or (Path(path)/'_SUCCESS').exists():
  spots.write.mode('overwrite').parquet(path)
 else:raise RuntimeError('Unexpected directory '+path)
 assert s.read.parquet(path).count()==counts.n
 print('Verified Spark DWD:',counts)
finally:s.stop()
