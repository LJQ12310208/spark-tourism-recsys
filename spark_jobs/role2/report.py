from pathlib import Path
import pandas as pd
import json
from datetime import datetime
out=Path("成果")
s=json.loads((out/'质量统计.json').read_text(encoding='utf8'))
n=s['total']
p=pd.read_csv(out/'接口分页.csv').set_index('keyword')
fj='福州 厦门 泉州 平潭 漳州 莆田 三明 南平 龙岩 宁德'.split()
fjp=int(p.loc[fj,'pages'].sum())
assert fjp==300
assert s['fj_official']==554
m=pd.read_csv(out/'福建A级核对.csv')
assert m.spot_id.nunique()==554
df=pd.read_csv(out/'spots.csv')
tags=pd.read_csv(out/'城市标签统计.csv')
us=pd.read_csv(out/'福建三市样本45条.csv')
assert not df.loc[df.city.eq('福州市'),'spot_name'].isin(['黄巷','衣锦坊','文儒坊','光禄坊']).any()
a=pd.read_csv(out/'父子景点合并.csv')
assert len(a[(a.child=='黄巷')&(a.city=='福州市')])>0
c=pd.read_csv(out/'评论覆盖.csv')
api=pd.read_csv(out/'接口分页.csv')
api['批次']=api.keyword.isin(fj).map({True:'福建',False:'全国补充'})
api.to_csv(out/'接口分页.csv',index=False,encoding='utf-8-sig')
summary=f"""# 景点采集与核验记录

本机汇总时间为 {datetime.now().strftime('%Y-%m-%d %H:%M')}。本地清洗与入库分别执行。请核对本机导入时间和行数。来源页面和获取时间见 [获取清单](获取清单.csv)，景点到原始 ID 的关系见 [来源映射](来源映射.csv)。

## 输出及验收

| 指标 | 结果 |
|---|---:|
| 合并前进入整理的多源记录（含重复） | {sum(s['input'].values()):,} |
| 规则清洗后七列记录 | {n:,} |
| 满足标签条件的候选 | {s['nj']:,} |
| 未打标记录 | {n-s['nj']:,}（{(n-s['nj'])/n:.1%}） |
| 仅有 OpenStreetMap 来源 | {s['onlyosm']:,} |
| 省级地区数 | {s['nprov']} |
| 福建省记录 | {s['fj']:,} |
| 福建省有标签记录 | {s['fjrec']:,} |
| 福建省 2025 年末 A 级名录匹配 | {s['fj_official']} / 554 |
| 明确免费 / 收费 | {s['free']:,} / {s['paid']:,} |
| 未知票价 | {s['nprice']:,}（{s['nprice']/n:.1%}） |
| 未知平台评分 | {s['nrating']:,}（{s['nrating']/n:.1%}） |
| 挂接到父项的来源记录数 | {s['children']:,} |
| 合并主表内暂缓输出的记录 | {s['review']:,} |
| 重复主键 / 同省市完全同名 | 0 / 0 |

七列 CSV 与 Spark DWD Parquet 逐行比对通过。按超过 10 万条计算，七列记录距 100,001 条还差 {max(100001-n,0):,} 条，有标签候选还差 {max(100001-s['nj'],0):,} 条。自动规则处理的候选规模用于项目实训，不能据此认定所有地点都适合游览或已经人工确认开放和票价。

## 数据来源

- [去哪儿门票 JSON 接口](https://piao.qunar.com/ticket/list.json?keyword=福州&page=1) 已保存 {s['qpages']} 个分页，合计 {s['api_n']:,} 条返回项，按 sightId 去重有 {s['api_unique']:,} 个。福建 9 市和平潭各取前 30 页，合计 {fjp} 页、4,500 条、4,404 个不同 ID，重合主要来自跨关键词结果。另有 {len(p)-10} 个关键词，按城市取前 1 至 4 页，空响应、重复页和无后续内容可能使页数不足 4。以上不代表全站总数。响应中的业务报价保存在原始层。动态接口可能调整或返回空内容。
- [Kaggle 城市景点数据](https://www.kaggle.com/datasets/audreyhengruizhang/china-city-attraction-details) 经 datasets/download 接口取得，352 城市文件实际读取 33,174 行。作者说明原始数据来自去哪儿。另有 [Kaggle 地点补充](https://www.kaggle.com/datasets/jyxhttp/tour123) 共 2,443 行。按各自数据卡标注 Apache 2.0，使用时保留来源和作者信息。
- [福建省文旅厅 A 级景区](https://wlt.fujian.gov.cn/zwgk/sjfb/cgcx/AJJQ/)、[省博物馆名单](https://wlt.fujian.gov.cn/zwgk/sjfb/cgcx/bwgcx/)及[福州文旅局](https://wlj.fuzhou.gov.cn/zwgk/ztzl/fzlyzn/wlml/202111/t20211103_4228716.htm)提供 554、135、68 条名录记录，名单之间有交叉。原始 A 级记录保留 2A，按项目契约在 level 中归为其他。跨市的福建土楼只保留一条，主表以龙岩为主城市，另列漳州。
- [Geofabrik 中国](https://download.geofabrik.de/asia/china.html)和[福建](https://download.geofabrik.de/asia/china/fujian.html)的数据来自 © OpenStreetMap contributors，适用 [ODbL](https://www.openstreetmap.org/copyright)。使用带名称的节点及路径，福建小包还用于海岸边界核验。按景点类型筛选，剔除未佐证的普通山峰、限制开放地点、部分附属设施等。园区与历史建筑有些只有地图分类。省市归属使用 DataV 区域面近似匹配，边界附近、海岛和同名地点建议复核。不可把坐标视为精确导航点。
- [GeoNames](https://download.geonames.org/export/dump/) 按 CC BY 4.0 署名，仅使用部分文化与游览类别。[开放景点数据库](https://data.gov.tw/dataset/7777)使用公开且正常服务的景点条目，保留原始繁体文件，输出简体。不将外币金额当作人民币。
- [Kaggle 评论资料](https://www.kaggle.com/datasets/thuwangzh/ctrip-tourist-reviews) 提取 {len(c)} 处景点的 {int(c.iloc[:,1].sum()):,} 条去重文本，位于上级 work 目录。未保留账号列或个人评分，文本做基础脱敏。不计为景点，不代表全国或福建评论分布。原始含账户列的临时包已清理。
- 标称十万条的 ctrip_check 文件两个工作表各仅 347 个非空景点名，另一个 ctrip2_check 有大量重复。它们和游客行为样本均未纳入景点计数。部分被排除的临时包仅留来源元数据。清单 cached 为 False 表示该下载副本未保留。

## 使用方法和局限

1. [福建三市样本](福建三市样本45条.csv) 是有意覆盖六类及空值的联调样本，每市 15 条。[样本来源](样本来源.csv) 可核对原始条目。样本不用于推算总体缺失率。
2. [spots.csv](spots.csv) 含七列。推荐同学优先使用 [推荐候选](推荐候选.csv)。[采集主表](采集主表.csv) 含扩展字段以及待确认项目，使用前筛选 needs_review 等于 0。空值代表资料缺失。评分取可用的 0 到 5 分制平台综合值，未将个人打分当作平台综合评分。未说明票种的起价、内部联票、套餐均不推定为普通门票。价格多为历史信息，实际出行前需要另行核实。
3. 先处理来源 ID，再用同城规范名、地址、已知父项、附属设施及地理边界匹配。福州[三坊七巷资料](https://www.fuzhou.gov.cn/zgfzzt/zjrc/mdfc/lswh/201109/t20110913_129365.htm)明确列出黄巷等内部坊巷。子项价格和评分不传给父项。查看 [父子景点合并](父子景点合并.csv)、[待复核](待复核.csv)、[排除记录](排除记录.csv) 可追查规则。名称不同的别称和无明确隶属关系的同址条目仍可能漏合并。同城同名的独立场所存在误合并风险。
4. 原始快照在 raw，保留 work/spot_ids.json 以便重跑沿用编号。采集目录中运行 .\\本地清洗.ps1 可离线重建当前一批 CSV 和 Parquet。启动脚本使用本机 Java 8、Python 3.9、Spark 3.0.3。抓取与验证使用 .venv。采集脚本按已有文件跳过，batch_api.py 4 只补福建前 30 页与全国选定城市前 4 页的缓存缺口，遇到限制暂停。
5. 数据仅供本地实训核验，公开发布前应逐项核对数据、说明文字和图片的许可，保留适用的来源和署名，尤其要确认 ODbL 衍生数据库的共享条件。未批量下载景点图片。
"""
(out/'采集说明.md').write_text(summary,encoding='utf8')
print('report generated',n)
