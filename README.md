# NKU Information Retrieval

南开大学信息检索课程项目汇总仓库，包含本学期 4 次作业 / 项目实践：倒排索引与 BSBI、论文阅读与 SelfGNN 复现、推荐模型实验，以及面向南开大学站点的 Web 搜索引擎。

## 项目结构

```text
.
├── hw1/                   # BSBI 倒排索引与压缩实验
├── hw2/                   # 论文阅读汇报与 SelfGNN 相关代码
├── hw3/                   # SelfGNN-Lite / 推荐模型实验代码与报告
└── hw4/                   # NKU Web Search Engine 搜索引擎项目
```

## 内容说明

### HW1：BSBI 倒排索引

实现并实验 BSBI（Blocked Sort-Based Indexing）索引构建流程，包含课程数据、开发查询、输出结果截图和作业 notebook。大型原始语料、索引构建产物和临时输出已通过 `.gitignore` 排除，避免仓库体积过大。

### HW2：论文阅读与 SelfGNN

包含 SIGIR 2024 论文 SelfGNN 的阅读汇报材料，以及 SelfGNN 相关实现代码和数据预处理脚本。原始报告 PDF、PPT 和论文材料会保留在仓库中。

### HW3：推荐模型实验

包含 SelfGNN-Lite 的 PyTorch 实验实现，覆盖数据处理、模型定义、训练、评估和可视化结果。代码位于 `hw3/code/`，报告和设计说明位于 `hw3/`。

### HW4：NKU Web Search Engine

面向南开大学网页、新闻、公告和附件资源的搜索引擎项目。项目包含爬虫、SQLite 元数据存储、Elasticsearch 索引、搜索接口、个性化推荐和 FastAPI Web 页面。

## HW4 快速启动

```powershell
cd hw4
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m scripts.run_web
```

如需使用 Elasticsearch，可通过 Docker 启动单节点服务：

```powershell
docker compose -f docker-compose.elasticsearch.yml up -d
python -m scripts.build_index
```

## 仓库整理说明

本仓库保留代码、课程报告、PDF、PPT、设计文档和关键演示材料；不纳入本地虚拟环境、缓存文件、Agent 记录、日志、大型爬虫数据、SQLite 数据库、索引构建产物和其他可再生成结果。
