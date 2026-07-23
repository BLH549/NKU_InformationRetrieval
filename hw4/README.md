# NKU Web Search Engine

信息检索 HW4：面向南开网页、新闻、公告和附件资源的 Web 搜索引擎。

## Quick Start

```powershell
cd d:\InformationRetrieval\hw4
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

如果你的 `python` 默认指向 MSYS2，建议显式使用标准 Windows Python：

```powershell
& 'C:\Users\Asus\AppData\Local\Programs\Python\Python311\python.exe' -m venv .venv
.\.venv\Scripts\Activate.ps1
```

启动 Web 页面：

```powershell
python -m scripts.run_web
```

小规模试抓取：

```powershell
python -m scripts.crawl --limit 100 --delay 0.8
```

正式抓取建议分批运行，默认会从 SQLite 中恢复已发现但未抓取的链接：

```powershell
python -m scripts.crawl --limit 5000 --delay 0.8 --max-doc-size-mb 20 --max-doc-total-gb 5
```

如果磁盘空间紧张，可以暂时不下载附件：

```powershell
python -m scripts.crawl --limit 5000 --delay 0.8 --no-docs
```

查看当前抓取规模和磁盘占用：

```powershell
python -m scripts.stats
```

长时间爬取时可防止 Windows 自动睡眠，并查看周期性进度：

```powershell
python -m scripts.crawl --limit 20000 --delay 0.5 --no-docs --keep-awake --progress-every 100
```

更完整的爬虫说明见 `docs/crawler_guide.md`。

构建索引：

```powershell
python -m scripts.build_index
```

默认使用本地 Elasticsearch：`http://localhost:9200`。如果没有启动 ES，Web 页面仍可打开，但搜索接口会提示连接失败。

可以用 Docker 启动单节点 Elasticsearch：

```powershell
docker compose -f docker-compose.elasticsearch.yml up -d
```

确认 ES 可用后再构建索引：

```powershell
python -m scripts.build_index
```

## Modules

- `app/crawler`: 礼貌爬取、网页解析、快照保存、附件发现。
- `app/indexer`: Elasticsearch 索引结构和批量导入。
- `app/search`: 普通查询、短语查询、通配查询、文档查询、个性化排序。
- `app/db`: SQLite 用户、查询日志、网页元数据。
- `app/recommend`: 基于查询日志的联想推荐。
- `app/web`: FastAPI 页面和接口。
