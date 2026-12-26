# 基于 Spark 的中国旅游景点大数据分析与个性化推荐系统

五人小组 7 天实训项目。本仓库为**全组共享对接骨架**：代码目录保持为空，各成员在约定目录内开发并按分支规范合入，所有跨模块对接以 `docs/` 下的契约为准。

## 目录与责任人

| 目录 | 责任人 | 用途 | 当前状态 |
|---|---|---|---|
| `docker/` | 角色 1（项目经理兼架构师） | Docker Compose 与环境配置 | 空，待填充 |
| `data/raw/` | 角色 2（Spark ETL 与数仓） | 原始 CSV（大文件不入库） | 空，待填充 |
| `data/parquet/` | 角色 2 | DWD 层 Parquet 产物 | 空，待填充 |
| `spark_jobs/` | 角色 2 / 角色 3 | ETL、ADS 统计、ALS、冷启动、性能对比脚本 | 空，待填充 |
| `backend/` | 角色 4（后端） | Flask REST API | 空，待填充 |
| `frontend/` | 角色 5（前端与可视化） | Vue3 页面与 ECharts 大屏 | 空，待填充 |
| `tests/` | 角色 5 | 测试用例与接口测试脚本 | 空，待填充 |
| `scripts/` | 角色 1 | 一键调度与初始化脚本 | 空，待填充 |
| `docs/` | 全员 | 契约文档与 GB/T 8567-2006 规范文档 | 已放契约 |

## 远端仓库

**https://github.com/LJQ12310208/spark-tourism-recsys**

### 组员交付入口（免 GitHub 账号）

不用注册 GitHub、不用配置 Git，打开下面的直投台即可把代码/文档**直接提交到本仓库 `dev` 分支的对应目录**：

- 直投台：https://repo-drop-upload.app.workbuddy.host/?sharecode=PR5OLTPQXV
- 小组访问码：`tourism2026`（问队长获取）
- 操作：选角色 → 自动带出分工目录 → 填文件名与说明 → 粘贴代码或上传文件 → 点「直接提交到 GitHub 仓库」
- 提交后右侧「仓库当前文件」实时刷新，也可直接回到本仓库页面查看

> 需要 Git 命令行的成员仍可按下方流程 clone 并在自己的 `feature/roleN-xxx` 分支开发；两种方式提交到同一个仓库，互不冲突。

## 必读契约（动手前先看）

0. [组员上手指南](docs/03-组员上手指南.md) —— 安装、克隆、分支、每日流程与常见问题
1. [团队协作与分支规范](docs/00-团队协作与分支规范.md)
2. [前后端接口协议](docs/01-前后端接口协议.md) —— 后端照此实现，前端照此调用
3. [数据库表契约](docs/02-数据库表契约.md) —— ETL、算法、后端共用
4. [OpenAPI 3.0 机器可读契约](docs/api-contract.yaml) —— 可导入 Apifox / Postman / Swagger 生成 Mock

## 快速开始（组员首次使用）

```bash
git clone https://github.com/LJQ12310208/spark-tourism-recsys.git
cd spark-tourism-recsys
git checkout dev
git checkout -b feature/roleN-xxx   # N 换成自己的角色编号 2~5
cp .env.example .env                # 填写本机 MySQL 密码等
```

## 对接原则

- **契约优先**：任何字段、路径、表名变更，先改 `docs/` 并通知架构师，禁止单方面改动。
- **Mock 先行**：Day 2 后端按接口协议先出 Mock，前端不空等；Day 4 切换真实 MySQL，响应结构保持不变。
- **大文件不入库**：CSV、Parquet、模型文件、`.env` 均由 `.gitignore` 排除，只提交下载脚本与说明。
