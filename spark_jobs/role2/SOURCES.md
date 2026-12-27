# 数据来源与使用说明

本批数据面向旅游推荐实训。加工包括地名标准化、价格和评分清洗、标签映射、父子景点归并、重复记录筛选与跨源关联。每条来源记录的标识和关联理由见 `成果/来源映射.csv`，原始下载地址、获取时间和文件校验值见 `成果/获取清单.csv`。外部图片和网页保留原有权利归属。

| 来源 | 快照和标识 | 用途与注意事项 |
|---|---|---|
| [福建省文旅厅](https://wlt.fujian.gov.cn/zwgk/sjfb/cgcx/AJJQ/)、[博物馆名单](https://wlt.fujian.gov.cn/zwgk/sjfb/cgcx/bwgcx/)、[福州市文旅局](https://wlj.fuzhou.gov.cn/zwgk/ztzl/fzlyzn/wlml/202111/t20211103_4228716.htm) | FJ、FJM、FZ | 2025 年末省级景区基线 554 项，另有 135 条博物馆和 68 条福州名录。三份名单有交叉。 |
| [去哪儿门票](https://piao.qunar.com/ticket/list.json?keyword=福州&page=1) | Qunar | 1,596 个已缓存响应。来源平台图片仅保留 URL，报价可能是联票或起价。 |
| [Audrey Hengrui Zhang](https://www.kaggle.com/datasets/audreyhengruizhang/china-city-attraction-details) 与 [jyxhttp](https://www.kaggle.com/datasets/jyxhttp/tour123) | Kaggle、Tour | 33,174 和 2,443 行。前者来自去哪儿。保留数据卡，许可按原作者标注 [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0)。 |
| [thuwangzh](https://www.kaggle.com/datasets/thuwangzh/ctrip-tourist-reviews) | 匿名评论 | 数据卡标注 Apache 2.0。提取 25 个景点的 46,357 条去重文本，移除用户名和个人评分，做基础文本脱敏。原始用户包未分发。 |
| [Geofabrik 全国](https://download.geofabrik.de/asia/china.html) 和 [福建](https://download.geofabrik.de/asia/china/fujian.html) | OSM | © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)，开放街图源库和相应衍生数据库按 [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) 共享。提取节点和路径、简化边界、匹配行政区并去重。 |
| [GeoNames](https://download.geonames.org/export/dump/) | GeoNames | 按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 署名，提取部分文化、自然和旅游类别。 |
| [DataV](https://datav.aliyun.com/portal/school/atlas/area_selector) | areas | 行政区域匹配，海岛及边界位置需复核。 |
| [观光资讯资料库](https://data.gov.tw/dataset/7777) | TW | 开放景点名称转简体，保留原始文件与出处。 |

名单以采集快照为准，未逐一核实开闭园情况。多源数据的许可各自适用。若需另行分发、商用或展示第三方图片和评论，请先复核相关权利和使用条件。底图下载端的 latest 文件会变化，精确复现须使用本次 Release 的快照。未用于主表的样本保留在原始材料中供复核，采集端已删除的临时包仅有元数据。
