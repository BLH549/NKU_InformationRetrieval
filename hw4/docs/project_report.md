# 南开校内资源 Web 搜索引擎说明文档

## 1. 项目简介

本项目实现了一个面向南开大学校内公开资源的 Web 搜索引擎，主题为“南开资源搜索”。系统围绕 `nankai.edu.cn` 及其子域名资源构建数据集，提供网页检索、附件文档检索、短语查询、通配查询、查询日志、网页快照、个性化排序和搜索联想推荐。

项目核心技术栈：

| 模块 | 技术 |
| --- | --- |
| Web 服务 | FastAPI + Jinja2 |
| 数据库 | SQLite + SQLAlchemy |
| 搜索索引 | Elasticsearch 8.14 |
| 网页解析 | httpx + BeautifulSoup + lxml |
| 文档解析 | PyMuPDF、python-docx、openpyxl、xlrd |
| 排序 | BM25 + PageRank + 用户兴趣加权 |

当前数据规模：

| 指标 | 数量 |
| --- | ---: |
| 网页数量 | 100367 |
| 网页快照 | 100367 |
| 附件记录 | 13671 |
| 已下载并解析附件 | 6399 |
| 链接关系 | 4661736 |
| 数据目录大小 | 约 9.13GB |

执行可以快速统计数据规模：

```powershell
python -m scripts.stats
```

## 2. 作业要求对应关系

| 作业要求 | 本项目实现 | 相关代码 |
| --- | --- | --- |
| 网页抓取 | 已抓取 100367 个南开域名网页，并保存快照 | [app/crawler/spider.py](../app/crawler/spider.py) |
| 文本索引 | 使用 Elasticsearch 建立网页索引和文档索引 | [app/indexer/elastic.py](../app/indexer/elastic.py) |
| 链接分析排序 | 使用链接关系计算 PageRank，并参与搜索排序 | [app/indexer/pagerank.py](../app/indexer/pagerank.py)、[app/search/service.py](../app/search/service.py) |
| 站内查询 | 多字段检索标题、正文、锚文本、URL | [app/search/service.py](../app/search/service.py) |
| 文档查询 | 支持 PDF、DOCX、XLSX、XLS 附件正文检索 | [app/crawler/documents.py](../app/crawler/documents.py)、[app/search/service.py](../app/search/service.py) |
| 短语查询 | 使用 Elasticsearch phrase 查询 | [app/search/service.py](../app/search/service.py) |
| 通配查询 | 支持 `*`、`?` 通配表达式 | [app/search/service.py](../app/search/service.py) |
| 查询日志 | 登录用户查询会写入历史记录 | [app/db/models.py](../app/db/models.py)、[app/search/service.py](../app/search/service.py) |
| 网页快照 | 搜索结果可打开抓取时保存的 HTML 快照 | [app/web/main.py](../app/web/main.py) |
| 个性化查询 | 注册时选择兴趣，搜索结果按兴趣加权 | [app/web/main.py](../app/web/main.py)、[app/search/service.py](../app/search/service.py) |
| Web 界面 | 提供首页、搜索结果、历史、快照、登录注册页面 | [app/web/main.py](../app/web/main.py) |
| 个性化推荐 | 登录用户使用自己的历史和兴趣生成推荐词 | [app/recommend/suggest.py](../app/recommend/suggest.py) |

## 3. 项目结构


```text
app/
  crawler/      网页抓取、HTML 解析、附件处理
  db/           SQLite 表结构和密码安全
  indexer/      Elasticsearch 索引与 PageRank
  search/       查询服务和个性化排序
  recommend/    搜索联想推荐
  web/          FastAPI 路由和页面模板
scripts/        运行脚本
docs/           说明文档
```

关键入口：

- Web 路由：[app/web/main.py](../app/web/main.py)
- 查询服务：[app/search/service.py](../app/search/service.py)
- 推荐逻辑：[app/recommend/suggest.py](../app/recommend/suggest.py)
- 数据模型：[app/db/models.py](../app/db/models.py)
- 索引构建：[scripts/build_index.py](../scripts/build_index.py)
- 启动 Web：[scripts/run_web.py](../scripts/run_web.py)

## 4. 数据抓取与快照

爬虫只抓取 `nankai.edu.cn` 及其子域名下的公开页面，数据来源包括南开主站、新闻网、教务、招生、研究生院、就业、图书馆、学院站点和实验室站点。

抓取策略简述：

- 限定域名：只允许南开相关域名。
- 礼貌抓取：设置 User-Agent、检查 robots、支持请求延时。
- 断点恢复：每抓完一个网页就写入 SQLite，中断后可继续。
- 空间控制：不下载图片、视频、CSS、JS，只保存 HTML 快照和必要附件。
- 快照保存：每个网页保存到 `data/snapshots/`，用于网页快照功能。

相关代码：

- 爬虫主体：[app/crawler/spider.py](../app/crawler/spider.py)
- HTML 解析：[app/crawler/parser.py](../app/crawler/parser.py)
- 详细爬虫说明：[docs/crawler_guide.md](./crawler_guide.md)

演示时不用重新运行爬虫，只展示当前统计：

```powershell
python -m scripts.stats
```

## 5. 文档附件处理

作业要求支持文档查询，因此系统对网页中发现的附件链接进行登记，并下载解析部分文档。当前已下载并解析 6399 个附件，支持类型包括：

- PDF
- DOCX
- XLSX
- XLS

文档处理策略：

- 附件链接先登记到 SQLite。
- PDF 使用 PyMuPDF 抽取文本。
- DOCX 使用 python-docx 抽取文本。
- XLSX 使用 openpyxl 抽取文本。
- XLS 使用 xlrd 抽取文本。
- 超大或失败文档会标记为 `SKIPPED:` 或 `FAILED:`，避免反复下载。

相关代码：

- 文档下载与解析：[app/crawler/documents.py](../app/crawler/documents.py)
- 文档补发现：[scripts/discover_docs.py](../scripts/discover_docs.py)
- 文档下载脚本：[scripts/download_docs.py](../scripts/download_docs.py)

## 6. 索引构建

系统使用 Elasticsearch 建立两个索引：

| 索引名 | 内容 |
| --- | --- |
| `nku_pages` | 网页标题、正文、URL、锚文本、站点、快照路径、PageRank |
| `nku_docs` | 附件文件名、文件类型、正文、来源网页 |

构建索引命令：

```powershell
python -m scripts.build_index
```

如果索引已经构建完成，可以通过如下命令进行验证：

```powershell
Invoke-RestMethod -Uri "http://localhost:9200/_cat/indices?v"
Invoke-RestMethod -Uri "http://localhost:9200/nku_pages/_count"
Invoke-RestMethod -Uri "http://localhost:9200/nku_docs/_count"
```

相关代码：

- 建索引脚本：[scripts/build_index.py](../scripts/build_index.py)
- ES 映射和批量导入：[app/indexer/elastic.py](../app/indexer/elastic.py)

## 7. 排序方法

作业要求“基于向量空间模型，结合链接分析结果排序”。本项目使用 Elasticsearch 的 BM25 文本相关性作为基础相关性，并结合 PageRank 和个性化兴趣加权。

排序组成：

```text
最终排序 = 文本相关性 BM25 + PageRank 加权 + 用户兴趣加权
```

其中：

- BM25 由 Elasticsearch 提供。
- PageRank 根据 `links` 表中的 4661736 条链接关系计算。
- 登录用户的兴趣标签会对命中兴趣的结果额外加分。

相关代码：

- PageRank：[app/indexer/pagerank.py](../app/indexer/pagerank.py)
- 搜索排序：[app/search/service.py](../app/search/service.py)

## 8. 查询功能演示

启动 Web：

```powershell
python -m scripts.run_web
```

浏览器打开：

```text
http://127.0.0.1:8000/
```

### 8.1 站内查询

操作：

```text
查询词：南开大学
模式：站内查询
```

讲解要点：站内查询会检索标题、正文、锚文本和 URL，并结合 PageRank 排序。

### 8.2 网页快照

操作：在搜索结果中点击“网页快照”。

讲解要点：快照来自爬虫抓取时保存的 HTML 文件，即使原网页变化，也能查看当时内容。

### 8.3 短语查询

操作：

```text
查询词：研究生招生
模式：短语查询
```

讲解要点：短语查询要求多个词按连续短语匹配，而不是只要分散出现。

### 8.4 通配查询

操作：

```text
查询词：南开*
模式：通配查询
```

也可以演示：

```text
查询词：计*
模式：通配查询
```

讲解要点：通配查询支持用户输入不完整关键词。

### 8.5 文档查询

操作：

```text
查询词：复试
模式：文档查询
```

也可以尝试：

```text
奖学金
申请表
研究生
```

讲解要点：文档查询在附件文件名和正文中检索，适合查找通知附件、表格、名单等材料。

相关代码：

- 六种查询：[app/search/service.py](../app/search/service.py)

## 9. 用户、日志与个性化

### 9.1 注册与登录

操作：

```text
用户 A：教务演示 / 123456 / 兴趣为“教务、招生”
用户 B：科研演示 / 123456 / 兴趣为“科研、讲座”
```

讲解要点：

- 用户密码使用哈希保存。
- 登录态使用 `user_id` cookie，避免中文用户名直接写入 cookie 的编码问题。
- 用户兴趣保存在 `users.interests` 字段。

相关代码：

- 用户表：[app/db/models.py](../app/db/models.py)
- 密码安全：[app/db/security.py](../app/db/security.py)
- 登录注册：[app/web/main.py](../app/web/main.py)

### 9.2 查询日志

操作：

1. 登录用户后搜索几个词，例如“通知”“奖学金”“讲座”。
2. 点击导航栏“历史”。

讲解要点：

- 每次查询都会写入 `query_logs` 表。
- 登录用户只查看自己的历史。
- 查询历史也会用于个性化推荐。

### 9.3 个性化排序

操作：

```text
用户 A 搜索：通知
用户 B 搜索：通知
```

讲解要点：

同一个查询词，在不同兴趣用户下会有不同的排序倾向。教务/招生用户更偏向教务和招生结果，科研/讲座用户更偏向科研和学术活动结果。

为了让演示效果稳定，可以先执行：

```powershell
python -m scripts.seed_demo_users
```

该命令会创建或更新两个演示账号：

```text
教务演示 / 123456 / 教务,招生
科研演示 / 123456 / 科研,讲座
```

推荐演示查询：

```text
通知
```

预期现象：

- `教务演示` 用户的结果中，“教务通知”等教务相关页面会更靠前。
- `科研演示` 用户的结果会更偏向科研、讲座、学术活动相关页面。

如果想展示更明显的差异，也可以搜索：

```text
讲座
```

此时 `科研演示` 用户更容易看到“学术讲座”等结果靠前。

相关代码：

- 个性化排序：[app/search/service.py](../app/search/service.py)

### 9.4 个性化推荐

操作：

1. 登录用户 A，回首页观察推荐词。
2. 退出并登录用户 B，回首页观察推荐词。

讲解要点：

- 登录用户推荐词来自当前用户的查询历史和兴趣标签。
- 未登录用户显示匿名/全局热门查询。
- 不同用户看到的推荐词不同。
- 首页蓝色标签就是搜索联想推荐。它不是单纯的历史记录：登录用户会优先显示兴趣扩展词，例如教务用户会看到“教务通知、课程、考试安排”，科研用户会看到“科研项目、学术论文、基金、讲座”等。
- 浏览器请求 `/favicon.ico` 如果出现过 404，只是浏览器自动请求网页图标。项目已添加空响应路由，不影响搜索功能。

相关代码：

- 推荐逻辑：[app/recommend/suggest.py](../app/recommend/suggest.py)



## 10. 小结

本项目已覆盖作业要求中的主要模块：

- 抓取网页超过 10 万。
- 建立网页和文档 Elasticsearch 索引。
- 实现站内查询、文档查询、短语查询、通配查询、查询日志和网页快照。
- 结合 PageRank 进行链接分析排序。
- 实现注册登录和基于兴趣的个性化查询。
- 实现基于用户历史和兴趣的搜索联想推荐。
- 提供可演示的 Web 界面。
