# 旅游景点数据与入库工具

本批有 **109,147 条**景点记录，覆盖 34 个省级地区，含福建 6,599 条。推荐模块可直接使用 **101,362 条**有标签的候选。数据包中的校验报告来自发布端。下载后需要在自己的 MySQL 实例执行导入。

## 从哪里开始

- 后端同学下载 [tourism-core.zip](https://github.com/LJQ12310208/spark-tourism-recsys/releases/download/role2-data-20261227/tourism-core.zip)，解压后在含 `import_mysql.py` 的目录执行下方命令。
- 推荐同学用核心包内的 `成果/推荐候选.csv`。七列为 `spot_id,spot_name,province,city,tags,price,rating`。双标签用英文逗号分隔，读取时使用 CSV 解析器。
- 前端可在浏览器打开 `成果/景点图片预览.html`，按名称或 ID 搜索。链接从原站联网加载，包内没有图片二进制文件。
- 数据同学参阅 [采集、复现和质量说明](https://github.com/LJQ12310208/spark-tourism-recsys/blob/role2-data-20261227/docs/05-role2-data.md) 和 [来源清单](SOURCES.md)。

## 导入本机 MySQL 8

在 PowerShell 中使用 Python 3.12。只需核心包，无需安装 Spark。
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-import.txt
.\.venv\Scripts\python.exe import_mysql.py --check-only
.\.venv\Scripts\python.exe import_mysql.py
```

默认连接本机 3306 端口，用户为 root。可通过 `$env:TOURISM_MYSQL_USER` 和 `$env:TOURISM_MYSQL_PORT` 设置本机账号与端口。密码由终端提示输入，不写入脚本。账号须有建库、建表、查询和插入权限。

导入器按 `init_db.sql` 新建缺少的库表。先比对 CSV、DWD 和主表，再按主键分批写入。相同记录跳过，已有 ID 的已核对字段不一致时终止导入，保留原记录。18 个导入字段逐条读回验证，保留算法侧的 `cluster_id`。导入仅影响景点表，运行后本机报告保存在 `成果/MySQL入库校验.json`。

```sql
SELECT COUNT(*) AS total, COUNT(DISTINCT spot_id) AS ids,
       COUNT(NULLIF(tags,'')) AS tagged, COUNT(NULLIF(img_url,'')) AS image_links,
       SUM(province='福建省') AS fujian
FROM tourism_recsys.dim_scenic_spot;
```

空库首次导入应依次返回 109147、109147、101362、31587、6599。客户端只展示 1,000 行时以 COUNT 结果为准。

## 已知限制

只有 4,100 条有明确票价、14,617 条有评分、31,587 条有图片链接。未知保留为空，明确免费才为 0。图片链接可能失效或共用。1,993 条暂缓记录仅保留在扩展主表，未进入七列输出。请勿把待复核主表直接整表导入。
