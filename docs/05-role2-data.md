# 数据工程交付与复现指南

数据版本为 `role2-data-20261227`，采集快照日期为 2026 年 12 月 27 日。代码在 `spark_jobs/role2/`，数据通过本仓库的 [GitHub Release](https://github.com/LJQ12310208/spark-tourism-recsys/releases/tag/role2-data-20261227) 分发。保留现有分支的数据忽略规则。

## 选择下载内容

| 文件 | 哪些人需要 | 解压或保存位置 |
|---|---|---|
| [tourism-core.zip](https://github.com/LJQ12310208/spark-tourism-recsys/releases/download/role2-data-20261227/tourism-core.zip) | 后端、前端、推荐与数据同学。包含七列 CSV、推荐候选、Parquet、扩展字段、图片预览、SQL 和导入工具 | 可独立解压，也可解压到 `spark_jobs/role2/` |
| [tourism-etl.zip](https://github.com/LJQ12310208/spark-tourism-recsys/releases/download/role2-data-20261227/tourism-etl.zip) | 数据清洗中间表、区域边界、评论语料、Spark 输入与已解析全国地图要素 | 解压到 `spark_jobs/role2/`，生成 `work/` 下的文件 |
| [tourism-raw.zip](https://github.com/LJQ12310208/spark-tourism-recsys/releases/download/role2-data-20261227/tourism-raw.zip) | 原始数据、1,596 个去哪儿接口分页快照、Kaggle 下载件、官方名录、行政区边界和来源元数据 | 同上，生成 `raw/` 下的文件 |
| [fujian.osm.pbf](https://github.com/LJQ12310208/spark-tourism-recsys/releases/download/role2-data-20261227/fujian.osm.pbf) | 从海岸线重建鼓浪屿边界 | 保存到 `spark_jobs/role2/raw/` |
| [china.osm.pbf](https://github.com/LJQ12310208/spark-tourism-recsys/releases/download/role2-data-20261227/china.osm.pbf) | 从全国原始底图重新提取要素时才需要。常规重跑使用 ETL 包内的 `china.jsonl` | 保存到 `spark_jobs/role2/raw/` |
| [SHA256SUMS.txt](https://github.com/LJQ12310208/spark-tourism-recsys/releases/download/role2-data-20261227/SHA256SUMS.txt) | 校验下载内容 | 与各下载文件放在同一目录 |

发布页自动生成的 Source code 压缩包仅含源码和文档。按需另取上表数据包。下载校验示例（PowerShell，在下载目录执行）：

```powershell
Get-Content .\SHA256SUMS.txt | ForEach-Object {
    $hash, $file = $_ -split '\s+', 2
    if (Test-Path -LiteralPath $file) {
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash -ne $hash) { throw "文件校验失败 $file" }
        Write-Output "通过 $file"
    }
}
```

## 快速联调

1. 按 [入库操作](../spark_jobs/role2/README.md) 在解压后的核心包目录执行 `import_mysql.py --check-only`。确认三份数据一致后，用 `import_mysql.py` 写入本机 `tourism_recsys.dim_scenic_spot`。无需下载全国底图或配置 Spark。
2. 推荐读取 `成果/推荐候选.csv`，或按 `tags IS NOT NULL AND tags <> ''` 查询景点表。预算筛选要区别未知票价与免费。数据库契约见 [02-数据库表契约](02-数据库表契约.md)。
3. 前端可先用 `成果/福建三市样本45条.csv` 联调，每市 15 条。用 `成果/景点图片预览.html` 核对图片。对空链接、外链失效及疑似占位图需提供默认展示。核查 SQL 见 [核对总数和图片.sql](../spark_jobs/role2/核对总数和图片.sql)。
4. `成果/来源映射.csv` 可将原始 ID 对应到景点主键。`成果/父子景点合并.csv` 保留归并理由。黄巷挂接三坊七巷，子景点的票价、评分不转给父景点。重跑保留 `work/spot_ids.json`。

## 复现清洗

使用独立工作副本，避免覆盖个人尚未归档的结果。先切到本版本的分支或标签，把前三个包解压到同一 `spark_jobs/role2/` 目录，在 `raw/` 放置福建 PBF。包内重复的来源说明内容相同。导入器在核心包中可独立使用。仅重跑清洗时无需 MySQL。

本次实训环境为 Windows、Python 3.12、Java 8、Spark 3.0.3、Spark 工作进程使用 Python 3.9。Windows 上同时准备兼容的 Hadoop 工具。设置 `JAVA_HOME`、`SPARK_HOME`、`HADOOP_HOME`、`PYSPARK_PYTHON`，其中最后一个值为 Python 3.9 的完整可执行文件路径。

```powershell
Set-Location .\spark_jobs\role2
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\本地清洗.ps1
```

`extract.py` 从全国 PBF 提取要素，存在缓存时可跳过。`island.py` 解析鼓浪屿边界。`prepare.py` 标准化各来源，`merge.py` 生成主表、映射和待核查清单。`etl_clean.py` 用 Spark SQL 生成 DWD。最后由 `verify.py` 对比三份输出，`report.py` 生成报告。重跑会更新本地工作区和成果文件，不自动写库。

如需新一轮联网采集，另建空目录保存快照，先运行 `sources.py`、`more.py`、`official.py`、`areas.py`、`geo.py`、`geon.py`、`reviews.py`，再按需运行 `batch_api.py 4`。脚本复用成功的缓存，遇到空响应降低速率。历史接口可能变更，建议用原始快照复现本轮。`extra.py` 仅用于查看辅助来源元数据。

## 数据验收与适用范围

| 验收项 | 结果 |
|---|---:|
| 七列数据 / 独立主键 | 109,147 / 109,147 |
| 有标签 / 未打标 | 101,362 / 7,785 |
| 福建 / 福建有标签 | 6,599 / 5,949 |
| 福建省 2025 年底 A 级景区名录匹配 | 554 / 554 |
| 明确免费 / 明确收费 / 价格未知 | 2,980 / 1,120 / 105,047 |
| 有平台综合评分 / 有经纬度 | 14,617 / 70,594 |
| 有图片链接 / 独立 URL | 31,587 / 28,233 |
| 暂缓输出 / 归入父项的来源记录 | 1,993 / 5,448 |

`work/master.parquet` 与 `成果/采集主表.csv` 均含暂缓记录，必须筛选 `needs_review = 0`。主表中 58,662 条已导出记录仅来自 OpenStreetMap，部分设施的旅游属性和实际开放状况仍需核实。省级名录全量匹配不代表已覆盖每个未评级景点。数据中的 `img_url` 为原站链接，未打包图片文件。多处记录共用同一地址，预览默认隐藏超过 10 条记录共用的链接。

[完整来源与署名](../spark_jobs/role2/SOURCES.md) 包括 © OpenStreetMap contributors、GeoNames、Kaggle 数据作者、福建省文旅厅和其他公开来源。仅使用去除账号列和个人评分后的评论语料，未上传虚拟环境、数据库密码或个人配置。