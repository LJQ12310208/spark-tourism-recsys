# 智游推荐 · 后端联调

在仓库根目录执行命令。Windows 启动入口默认连接本机 MySQL，不导入样例。演示模式使用独立的 SQLite 数据库。

## Windows 快速启动

已经装好依赖的电脑可以双击 [启动智游.cmd](../启动智游.cmd)。首次使用时先安装依赖。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\启动智游.cmd
```

启动入口会打开 [登录与注册](http://127.0.0.1:5010/?showLogin=1)，可用 [健康检查](http://127.0.0.1:5010/api/health) 查看数据库连接。若本地已有可用的智游服务则直接复用。首次连接已有 MySQL 库时，未配置密码会在本机窗口提示输入数据库账号和密码，密码不会回显或写入文件。没有配置固定 JWT_SECRET 时，重启服务后需重新登录。按 Ctrl+C 停止新启动的服务。

网页使用智游账号。注册时确认密码并选择 2～3 个兴趣标签，成功后自动登录。再次登录时向右拖动滑块，也可以聚焦滑块后按回车。滑块只用于前端交互，账号密码由 Flask 校验。默认在当前标签页保留令牌，勾选“记住我”后可跨会话恢复，最长 24 小时。点击右上角用户名可退出。

请通过 HTTP 访问，直接双击 HTML 无法连接登录接口。登录后，兴趣、浏览、收藏与评分由后端保存到当前数据库，地图与推荐列表使用同一套组内算法。

### 独立演示

运行 `.\启动智游.cmd mock` 打开 [演示页面](http://127.0.0.1:5012/)。首次启动导入 12 条虚构景点和以下演示账号，数据保存在 `backend/instance/demo.db`。直接执行 `python -m backend.app` 时，数据源由 BACKEND_MODE 决定，未配置时使用演示模式，端口默认 5000。

| 演示账号 | 密码 | 初选标签 | 无历史时的推荐第一名 |
| --- | --- | --- | --- |
| demo1 | 123456 | 自然风光、休闲度假 | 102 云峰观景台 |
| demo2 | 123456 | 历史古迹、博物展览 | 110 山城古堡 |

另开一个 PowerShell 窗口，登录后查询不超过 50 元的景点。

```powershell
$api = 'http://127.0.0.1:5012/api'
$login = Invoke-RestMethod "$api/auth/login" -Method Post -ContentType 'application/json' -Body '{"username":"demo1","password":"123456"}'
$headers = @{Authorization = "Bearer $($login.data.token)"}
$result = Invoke-RestMethod "$api/recommend/1?max_price=50" -Headers $headers
$result.data.items | Format-Table spot_id, spot_name, price, pred_score
```

## 前端对接

根路径为当前站点的 `/api`。请求体用 JSON，成功返回 `{"code":200,"msg":"success","data":...}`。失败时 HTTP 状态码与 code 一致，data 为 null。400 参数错误、401 需登录、403 越权、404 资源不存在、503 数据库不可用。登录后携带 `Authorization: Bearer <token>`，令牌有效期 24 小时。双击启动时前后端同源。单独运行 backend.app 时，前端开发源通过根目录 .env 的 FRONTEND_ORIGIN 设置，默认 http://127.0.0.1:5173 。

| 方法与路径 | 参数和结果 |
| --- | --- |
| POST /auth/register | username 为 3～32 个字符，password 为 6～256 个字符，prefer_tags 必填。可选 budget_level、prefer_season。返回 user_id、username、prefer_tags、token |
| POST /auth/login | username、password，返回与注册相同 |
| GET /explore | 可选 province、tag、max_price。一次返回总榜、分地区榜单、当前权重与统计，各榜最多 12 条。单独传 spot_id 可查询单个景点的推荐分。游客默认使用自然风光、历史古迹，登录后按本人画像和反馈计算 |
| GET /user/profile | 读取本人设置的兴趣标签、季节与预算 |
| PUT /user/profile | 提交 prefer_tags，可附预算档和季节。保留所有历史，返回更新后的画像 |
| GET /spots | 可选 province、city、level、max_price、min_rating、season、keyword、page、size。默认每页 20，最多 100 |
| GET /spots/{spot_id} | 公开详情。带登录凭证时附上本人的 is_favorite、user_rating。GET 不记录浏览 |
| POST /behavior | 登录后依次按 [行为样例](../tests/fixtures/recommender/actions_1.json) 单条提交。仅 rate 传 1～5 整数 rating。返回当前收藏状态和个人评分 |
| GET /recommend/{user_id} | 本人访问。可选 province、city、max_price、season，默认 10 条。条数使用 limit（1～50）或仓库协议的 size（1～20），两者不能同时传。返回 items，含最终推荐分 |
| GET /dashboard/user-radar/{user_id} | 本人访问，返回五维 dimensions |
| GET /dashboard/china-map、city-top、price-rating、wordcloud、sentiment | 各路径均以 /dashboard/ 开头。城市榜、词云可传 limit，词云可传 province |
| GET /health | 数据库连通性与服务时间 |

兴趣从自然风光、历史古迹、博物展览、亲子游乐、休闲度假、城市观光中选 2～3 个不同的标签。示例注册请求如下。

```json
{"username":"tourist01","password":"example123","prefer_tags":["自然风光","休闲度假"]}
```

详情成功后由前端上报一次 view。服务端从令牌确定用户，从数据库读取标签，写入服务端时间。收藏与评分各取最新记录，同一秒按行为 ID 决定先后。最近 15 个不同景点仅影响浏览权重。筛选只作用于候选，未指定价格上限时请省略 max_price，0 表示免费。省市名称按库中值精确匹配。

## v3.1 推荐与 v1 接口差异

- 景点和线路排序调用 [组内算法](../spark_jobs/recommender.py)。注册要求初选标签，支持 GET 画像与 unfav。旧标签“人文古迹”统一映射为“历史古迹”。个人接口在演示模式下也需要令牌。
- 个人评分贡献为星数减 3。打 1～2 星暂停该景点的浏览和收藏加分，保留收藏状态与浏览名额。改为 3～5 星后恢复。所有景点反馈贡献的绝对值合计最多 6，超出时按比例缩放。类别权重下限为 0.5。
- 推荐接口仅返回最终分数和展示信息，内部权重、分项与理由保留在算法层。默认按实景优先选取不同目的地，再按分数排序。explore 与 recommend 接口可传 prefer_photos=0 关闭实景优先。已收藏的 107 仍可入选。无匹配景点时返回空列表。[对接说明](../docs/04-推荐算法对接.md) 中待确认的排除收藏、类目打散、热门兜底以及 strategy/source 字段未启用。
- 旧大屏保留五个轴，前三轴仅展示本人是否选择对应偏好（0 或 100），历史古迹和博物展览归入人文古迹。性价比与热度暂按有效互动景点中票价 ≤50 元、销量 ≥1000 的占比计算，忽略缺失值，无样本为 0。此展示口径待组内确认，不影响排序。
- 演示模式下，首页推荐与详情使用同一批样例景点。大屏的 china-map、词云、情感、城市榜接口使用独立的模拟统计。

## 切换到 MySQL 8

1. 在仓库根目录复制 .env.example 为 .env，填写 MYSQL_HOST、MYSQL_PORT、MYSQL_DB、MYSQL_USER、MYSQL_PASSWORD。增加 BACKEND_MODE=mysql，JWT_SECRET 设为独立随机值（可用 `python -c "import secrets;print(secrets.token_hex(32))"` 生成）。不要提交 .env。
2. 使用已建好的 utf8mb4 数据库。仅在新库缺少核心表时执行 `.\.venv\Scripts\python.exe -m backend.app --init-db`，创建 sys_user、dim_scenic_spot、fact_user_behavior。已有表不会自动升级。旧表需要支持 unfav 与用户 ID 自增，见 [迁移脚本](upgrade_behavior.sql)。
3. 真实景点由数仓同学导入，spot_id 为主键，tags 用英文逗号分隔。基础推荐需要 [七列字段](../tests/fixtures/recommender/spots.csv)，季节筛选还需 suggested_season，完整检索和大屏还需仓库契约中的扩展字段与五张 ADS 表。缺表返回 503，不回退到虚构数据。
4. 模拟日志独立存放。新建 MySQL 用户从 100000001 开始，低号段保留给旧模拟用户。如果切换前已有一批纯模拟日志，可以将最后一条模拟日志 ID 写入 BEHAVIOR_AFTER_ID，之后只读取更大 ID。若真实日志与模拟日志交错，需先由数据方分离来源，不能使用单一边界。
5. 按快速启动的最后一行启动。MySQL 下公共大屏默认需登录，设置 DEMO_MODE=true 可放开公共统计。个人数据仍校验本人。

## 验收记录

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -v
```

本地 Python 3.12 下 18 项算法测试、15 组 SQLite 接口测试通过。同一组接口测试还在独立 MySQL 8.0.44 实例中使用样例数据和临时 ADS 表通过。筛选 50 元以内的景点，demo1 初始返回 101、103、106、107、108、109。

| 顺序操作 | 历史古迹权重 | 博物展览权重 |
| --- | ---: | ---: |
| 初始 | 1 | 1 |
| 浏览 107 | 1.5 | 1.5 |
| 浏览 111 | 1.5 | 2 |
| 收藏 107 | 2.5 | 3 |
| 评分 5 星 | 3.5 | 4 |
| 改成 2 星 | 0.5 | 1 |
| 取消收藏 | 0.5 | 1 |

测试同时覆盖重复行为、同秒排序、窗口淘汰和重看、用户隔离、旧日志边界、越权、免费与未知价格、无效评分和空列表。另在本机 MySQL 上通过 Chrome 验证注册、登录、画像修改、浏览、收藏、改分与刷新回读，并核对首页前 12 条推荐与推荐接口一致。

## 景点照片补充表

服务启动时加载 spot_photos.csv 和 wikipedia_photos.csv，按景点编号与名称核对。无需更改 MySQL 表。新增照片使用 [中文维基百科数据库快照](https://dumps.wikimedia.org/zhwiki/) 的公开配图文件名，结合 © OpenStreetMap contributors 的实体链接、距离或城市边界筛选。source 中 zhwiki 后的数字是页面编号，可通过 https://zh.wikipedia.org/?curid=153378 这类链接复核。详情页的 img_credit 指向 Wikimedia Commons 文件页，作者与许可按各文件页标注。清单只保存元数据，照片需联网加载。自动匹配仍可能有误。

离线重建时安装 shapely 与 opencc-python-reimplemented，准备采集目录（含成果、work、raw/areas）和同一批次的 zhwiki 数据库快照。将 geo_tags、page_props 和 page 的 SQL 压缩包依次命名为 zh-geo_tags.gz、zh-page_props.gz 和 zh-page.gz，放入单独的快照目录。在项目根目录运行以下命令。

```powershell
python -m scripts.match_wikipedia <采集目录> <快照目录>
```

脚本生成补充表和快照目录下的 zh-review.csv。复核表末列非负值表示距离（公里），-1 表示城市边界匹配，-2 表示 OSM 实体链接，-3 表示条目或照片名称包含城市证据。不同快照请用不同目录，避免复用旧缓存。

## 线路投稿与审核

安装 backend/requirements.txt 中的 Pillow 等依赖。演示模式下用 demo1 投稿，换 demo_admin 审核，两个演示账号密码均为 123456。演示模式仅供本机使用。

从福建省进入福州市，选择「发布线路」或「我的投稿」。管理员登录后可进入「线路管理」。地区关闭时仍可从个人中心或 /trips?studio=1 进入工作区。

正式 MySQL 环境需在启动前设置环境变量 TRIP_ADMIN_IDS，填写已核实的管理员用户数字 ID，多人用英文逗号分隔。未配置时无人拥有审核权限。首次访问需要建表权限，图片以二进制保存在 trip_photo 中，备份时请包含该表。

### 福建九市线路与景点审核

从福建地图或线路页顶部可切换福建全部 9 个地市。线路查询、行为、工作区、提交、审核及城市开关均使用查询参数 `city`，如 `/api/trips/studio?city=厦门市`。省略时默认为福州市。各市分别管理开放状态、审核队列和站点。首次加载自动登记新增城市和线路，不重置已有开关、投稿或下架记录。

每市 30 条精选线路，共 270 条。福州、泉州、三明、厦门、莆田、漳州、南平、龙岩、宁德依次使用 0 至 8 的千位前缀，尾号从 001 到 030。新增站点编号与图片链接来自[组内数据发布](https://github.com/LJQ12310208/spark-tourism-recsys/releases/tag/role2-data-20261227)的福建景点表及仓库配图表。缺少采集坐标时，用同批次去哪儿原始点位加上同城已匹配站点的坐标偏移中位数估算。省市地图取自项目原始数据包内的 DataV 快照。站点按项目数据分区，点位、停留时间、交通和费用仅供演示，实际出行前需核对。

`/trips/preview` 支持福建 2 至 9 座开放城市，可指定首站、总天数（2 至 30 天）、人均预算和出行方式。默认每城一天，手选天数时每城至少一天。按市中心直线距离总和求最短单向顺序。市内选择已上架的半日或一日线路，换城日要求半日线路在 15 点前结束。同城按兴趣和费用生成不重复站点的候选组合，再按总天数和预算筛选。预算不足时显示候选组合中的最低估价。

高铁模式搭配公交或步行，自驾模式搭配自驾或步行。自动模式比较两套可行方案的推荐分，同分选费用较低的方案。城际费用和时间按市中心直线距离估算，住宿按每人每晚 160 元估算，不含出发地往返，不接入实时车票或酒店服务。草稿按账号暂存在当前标签页。登录后点击「确认行程」保存到「我的跨市行程」，也可点击「发布线路」送审。运行 `node --test tests/preview.test.js` 检查行程分配与预算。

线路参考[泉州文旅主题游](https://www.quanzhou.gov.cn/gastronomy/ch/msdh/xwqz/202606/t20260625_3303430.htm)和[三明市文旅局行程介绍](https://www.sm.gov.cn/zw/zwxx/sjdt/202301/t20230109_1870429.htm)编排。停留时间、交通和费用为演示估算。示意连线不提供道路导航，开放情况与票价需另行核实。

景点页面为 `/spot-studio`。普通用户可投稿，审核通过才写入公开景点表。管理员仅审核景点，不能新增或重投。演示库中 `demo_admin` 管理景点和线路，`demo_review` 只审核景点。正式库复用 TRIP_ADMIN_IDS。景点审核与线路投稿权限独立，管理员仍不可自审历史稿件。景点投稿及图片保存在 `spot_submission`，首次使用需建表权限。

## 跨市行程保存与发布

自选和推荐可以逐日混排。每天安排 1 到 10 个景点，同一城市不重复，换城日需在 15 点前结束。新投稿的景点审核通过后可在同城编辑器和跨市游选择。未填的市内费用会单独标明。

跨市行程保存在 `cross_trip` 表，首次初始化需建表权限。确认保存的行程仅作者可见。作者可从「我的跨市行程」载入修改或提交发布。管理员在「跨市审核」通过或退回投稿，在「社区线路」下架已发布的线路，可在「已下架线路」恢复。管理员不能自审。任一途经城市暂停开放后，对应行程不再公开展示。

接口使用 `/api/trips/cross`。POST 的 action 为 save 或 publish。GET 支持 mine、public、pending、offline 四种 scope。管理员通过 POST `/api/trips/cross/<id>/review` 处理审核。
