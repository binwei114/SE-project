# 搜索供应商接口

补全流程需要"给定人名与单位，返回若干候选主页地址"。这个能力被抽成可插拔接口，本地部署的
SearXNG、云搜索服务或模型自带搜索都能接，抓取与证据规则不受影响。

## 契约

```python
class SearchProvider:
    name = 'searxng'
    costs_model_budget = False   # 该供应商是否消耗单人模型调用配额

    def search(self, query: str, limit: int = 10) -> list[dict]:
        """返回 [{url, title, snippet, engine}]；按引擎排序，调用方自行去重与验证。"""
```

失败一律抛 `SearchError(status)`，`status` 是短标签（`http_500`、`network_error`、
`invalid_json`、`json_format_disabled`）。补全流程把失败记进人物失败清单，不会中断整批。

**返回值只是线索**：任何 URL 都必须经本地真实抓取、且页面含该姓名（或官网明确标注为主页）
才写入字段。适配器不需要、也不允许自己判断"这个是不是本人"。

## 配置

| 变量 | 说明 |
| --- | --- |
| `SEARCH_PROVIDER` | `searxng` / `qwen` / `none`，默认 `qwen`（兼容旧行为） |
| `SEARCH_URL` | SearXNG 地址，例如 `http://127.0.0.1:8080` |
| `SEARCH_LANGUAGE` | 传给 SearXNG 的 `language`，默认 `zh-CN` |

命令行同名参数优先于环境变量，环境变量优先于 `.env`：

```sh
python -m tools.mentor_agent run --search searxng --search-url http://127.0.0.1:8080
```

## 自建 SearXNG

```sh
docker run -d --name searxng -p 8080:8080 \
  -v "$(pwd)/searxng:/etc/searxng" \
  -e SEARXNG_BASE_URL=http://localhost:8080/ \
  searxng/searxng
```

**必须开启 JSON 输出**，否则接口返回 HTML，适配器会报 `json_format_disabled`。
在 `searxng/settings.yml` 里：

```yaml
search:
  formats:
    - html
    - json      # 新增这一行
```

改完重启容器。探测是否可用：

```sh
python -m tools.mentor_agent search --query "黄雨 北京大学" --search searxng \
  --search-url http://127.0.0.1:8080
```

输出形如 `provider=searxng 命中 3 条` 并逐条列出 URL 就说明通了。

建议在 `settings.yml` 里启用中文引擎（baidu、bing、google），并把 `server.limiter` 设为
`false`——补全流程本身就是低频顺序请求，本机限流只会让结果随机变空。

## 查询计划

`queries_for(name, unit)` 固定三条，按顺序执行、结果合并去重：

1. `site:group.pku.edu.cn "姓名"` —— 北大教师个人主页平台，字段覆盖度最高
2. `"姓名" 北京大学 单位 个人主页`
3. `"姓名" 北京大学 主页`

第一条能命中时通常是最好结果；`group.pku.edu.cn` 没有 sitemap、`robots.txt` 直接跳认证页，
只能靠搜索引擎进入，所以这一条是接搜索后收益最大的改动。

## 新增适配器

1. 继承 `SearchProvider`，实现 `search()`，把供应商的响应映射成 `normalize_results`。
2. 在 `build()` 里注册新名字，并在 CLI 的 `--search` 选项里加上。
3. 补两条测试：正常响应能解析和去重；失败响应抛对应的 `SearchError`。

云服务通常返回结构化 JSON，映射很简单；注意把结果里的追踪参数去掉（`normalize` 会去掉
URL 片段，但保留查询串），否则同一页面会被当成多个候选。

## 与模型搜索的关系

`qwen` 供应商复用模型接口的 `enable_search`，但它**不返回结构化来源**，只能从回答正文里
抠链接，实测多数人名搜不到任何 URL，还会诱导模型编造地址。它只作为没有部署搜索服务时的
保底，`costs_model_budget = True`，会占用单人 10 次调用的额度。
