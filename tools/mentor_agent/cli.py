"""命令行入口：样本、补全、细化、导出与检查。"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

from tools.mentor_collector.fetch import Fetcher, render_browser

from . import sample as sample_module
from . import search_providers
from .gateway import Budget, Gateway
from .run import run_batch


def _config(args):
    local = dotenv_values(args.env_file)
    return {
        'key': os.environ.get('API_KEY') or local.get('API_KEY'),
        'url': os.environ.get('QWEN_URL') or local.get('QWEN_URL'),
        'model': (getattr(args, 'model', None) or os.environ.get('QWEN_MODEL')
                  or local.get('QWEN_MODEL') or 'qwen3.5-flash'),
        'provider': (getattr(args, 'search', None) or os.environ.get('SEARCH_PROVIDER')
                     or local.get('SEARCH_PROVIDER') or 'qwen'),
        'search_url': (getattr(args, 'search_url', None) or os.environ.get('SEARCH_URL')
                       or local.get('SEARCH_URL')),
        'search_language': (os.environ.get('SEARCH_LANGUAGE') or local.get('SEARCH_LANGUAGE')
                            or 'zh-CN'),
        'search_key': (getattr(args, 'search_key', None) or os.environ.get('SEARCH_API_KEY')
                       or local.get('SEARCH_API_KEY')
                       or os.environ.get('BOCHA_KEY') or local.get('BOCHA_KEY')),
    }


def _gateway_factory(args, sender=None):
    config = _config(args)
    if not config['key'] or not config['url']:
        raise ValueError('模型配置缺失：请配置 API_KEY 和 QWEN_URL，或使用 --no-model')
    parts = urlsplit(config['url'])
    if parts.scheme != 'https' or not parts.hostname or parts.username or parts.password:
        raise ValueError('QWEN_URL 应为不含凭据的 HTTPS 接口地址')

    def factory():
        return Gateway(api_key=config['key'], base_url=config['url'], model=config['model'],
                       budget=Budget(args.budget), sender=sender)
    return factory


def _searcher_factory(args, sender=None):
    config = _config(args)
    provider = config['provider']
    if provider == 'searxng' and not config['search_url']:
        raise ValueError('SEARCH_PROVIDER=searxng 时必须配置 SEARCH_URL 或传 --search-url')
    if provider == 'bocha' and not config['search_key']:
        raise ValueError('SEARCH_PROVIDER=bocha 时必须配置 BOCHA_KEY 或 SEARCH_API_KEY')
    if provider == 'qwen' and args.no_model:
        return None

    if provider in ('searxng', 'bocha'):
        # 这两种都是无状态的，整个批次共用一个实例才能共享查询缓存与节流；
        # 缓存落盘后，分多次重跑（--retry-failed）不会重复消耗配额。
        shared = search_providers.build(
            provider, searxng_url=config['search_url'], api_key=config['search_key'],
            language=config['search_language'],
            cache_path=os.path.join(args.output, 'search_cache.json'))

        def reuse(gateway):
            return shared
        return reuse

    def factory(gateway):
        return search_providers.build(provider, gateway=gateway,
                                      language=config['search_language'])
    return factory


def main(argv=None, *, sender=None) -> int:
    parser = argparse.ArgumentParser(description='导师资料补全 agent；输出须独立人工复核')
    commands = parser.add_subparsers(dest='command', required=True)

    run_options = argparse.ArgumentParser(add_help=False)
    run_options.add_argument('--env-file', default='.env')
    run_options.add_argument('--limit', type=int)
    run_options.add_argument('--workers', type=int, default=4)
    run_options.add_argument('--budget', type=int, default=10, help='单人模型调用上限')
    run_options.add_argument('--model')
    run_options.add_argument('--delay', type=float, default=1.0)
    run_options.add_argument('--fetch-timeout', type=float, default=25.0, help='单次请求超时（秒）')
    run_options.add_argument('--fetch-retries', type=int, default=1, help='失败重试次数')
    run_options.add_argument('--max-candidates', type=int, default=4, help='每人最多验证的主页候选数')
    run_options.add_argument('--no-english', action='store_true', help='中文搜不到时不尝试英文名')
    run_options.add_argument('--search', choices=['bocha', 'searxng', 'qwen', 'none'],
                     help='搜索供应商，默认读 SEARCH_PROVIDER')
    run_options.add_argument('--search-key', help='博查等需要密钥的搜索服务')
    run_options.add_argument('--search-url', help='SearXNG 地址，例如 http://127.0.0.1:8080')
    run_options.add_argument('--no-model', action='store_true')
    run_options.add_argument('--no-openalex', action='store_true')
    run_options.add_argument('--no-resume', action='store_true')
    run_options.add_argument('--retry-failed', action='store_true', help='只重跑 manual/empty 的人')
    run_options.add_argument('--retry-network', action='store_true',
                     help='只重跑有网络/访问类失败的人（换网络后使用）')
    run_options.add_argument('--browser', action='store_true')

    run = commands.add_parser('run', parents=[run_options], help='对样本清单执行补全')
    run.add_argument('--samples', default='tools/mentor_agent/samples.enrichment.json')
    run.add_argument('--output', default='collection_output/enrichment-20')

    pipeline = commands.add_parser('pipeline', parents=[run_options], help='生成全量样本、补全并导出')
    pipeline.add_argument('--entrances', required=True)
    pipeline.add_argument('--output', required=True, help='批次输出目录')
    pipeline.add_argument('--batch-id', required=True)

    refine = commands.add_parser('refine', help='重新读取已知页面并细化批次')
    refine.add_argument('--batch', required=True)
    refine.add_argument('--entrances')
    refine.add_argument('--output')
    refine.add_argument('--use-llm', action='store_true')
    refine.add_argument('--no-fetch', action='store_true')
    refine.add_argument('--workers', type=int, default=8)
    refine.add_argument('--delay', type=float, default=0.2)
    refine.add_argument('--fetch-timeout', type=float, default=15.0)
    refine.add_argument('--env-file', default='.env')
    refine.add_argument('--budget', type=int, default=5)

    export = commands.add_parser('export', help='导出可导入的导师批次清单')
    export.add_argument('--batch', required=True)
    export.add_argument('--batch-id', required=True)
    export.add_argument('--output', required=True, help='清单 JSON 路径')
    export.add_argument('--entrances')

    build = commands.add_parser('sample', help='从目录快照生成样本清单')
    build.add_argument('--entrances', required=True)
    build.add_argument('--output', required=True)
    build.add_argument('--all', action='store_true')

    directory = commands.add_parser('directory', help='把批次结果渲染成可搜索的导师名录')
    directory.add_argument('--batch', required=True)
    directory.add_argument('--output')

    preview = commands.add_parser('preview', help='把批次结果渲染成 HTML 预览')
    preview.add_argument('--batch', required=True)
    preview.add_argument('--output')

    probe = commands.add_parser('search', help='探测搜索供应商是否可用')
    probe.add_argument('--query', required=True)
    probe.add_argument('--limit', type=int, default=8)
    probe.add_argument('--env-file', default='.env')
    probe.add_argument('--search', choices=['bocha', 'searxng', 'qwen', 'none'])
    probe.add_argument('--search-key')
    probe.add_argument('--search-url', '--search_url', dest='search_url')

    args = parser.parse_args(argv)

    if args.command == 'export':
        from .export_batch import export_batch
        data = export_batch(args.batch, args.batch_id, args.output, args.entrances)
        print('已导出 %d 位导师 → %s' % (data['summary']['ready_count'], args.output))
        return 0

    if args.command == 'refine':
        from .refine import refine_batch
        factory = _gateway_factory(args, sender) if args.use_llm and not args.no_fetch else None
        fetcher = None if args.no_fetch else Fetcher(delay=args.delay, timeout=args.fetch_timeout, retries=1)
        index = refine_batch(args.batch, args.entrances, args.output, fetch_missing=not args.no_fetch,
                             use_llm=args.use_llm, workers=args.workers, fetcher=fetcher, make_gateway=factory)
        print('已细化 %d 条 → %s' % (index['sample_count'], args.output or args.batch))
        return 0

    if args.command == 'sample':
        with open(args.entrances, encoding='utf-8') as handle:
            data = json.load(handle)
            sample = sample_module.build_all(data) if args.all else sample_module.build(data)
        sample_module.write(sample, args.output)
        print('样本 %d 条 → %s' % (len(sample['people']), args.output))
        return 0

    if args.command == 'directory':
        from . import directory as directory_module
        print('已生成 %s' % directory_module.render(args.batch, args.output))
        return 0

    if args.command == 'preview':
        from . import preview as preview_module
        target = preview_module.render(args.batch, args.output)
        print('已生成 %s' % target)
        return 0

    if args.command == 'search':
        config = _config(args)
        gateway = None
        if config['provider'] == 'qwen':
            if not config['key'] or not config['url']:
                raise SystemExit('qwen 搜索需要 API_KEY 与 QWEN_URL')
            gateway = Gateway(api_key=config['key'], base_url=config['url'],
                              model=config['model'], budget=Budget(1), sender=sender)
        provider = search_providers.build(config['provider'], searxng_url=config['search_url'],
                                          gateway=gateway, language=config['search_language'],
                                          api_key=config['search_key'])
        if provider is None:
            print('未配置搜索供应商')
            return 2
        try:
            results = provider.search(args.query, limit=args.limit)
        except search_providers.SearchError as error:
            hint = ''
            if error.status == 'json_format_disabled':
                hint = '（SearXNG 需在 settings.yml 的 search.formats 中加入 json）'
            print('搜索失败：%s%s' % (error.status, hint))
            return 1
        print('provider=%s 命中 %d 条' % (provider.name, len(results)))
        for item in results:
            print('- %s  %s' % (item['url'], item['title'][:60]))
        return 0

    if args.command == 'pipeline':
        with open(args.entrances, encoding='utf-8') as handle:
            manifest = sample_module.build_all(json.load(handle))
        sample_module.write(manifest, Path(args.output) / 'samples.json')
    else:
        with open(args.samples, encoding='utf-8') as handle:
            manifest = json.load(handle)
    gateway_factory = None if args.no_model else _gateway_factory(args, sender)
    searcher_factory = _searcher_factory(args, sender)
    fetcher = Fetcher(delay=args.delay, timeout=args.fetch_timeout,
                      retries=args.fetch_retries,
                      browser=render_browser if args.browser else None)
    index = run_batch(manifest, args.output, budget=args.budget, workers=args.workers,
                      fetcher=fetcher, make_gateway=gateway_factory, make_searcher=searcher_factory,
                      openalex=not args.no_openalex, resume=not args.no_resume,
                      limit=args.limit, retry_failed=args.retry_failed,
                      max_candidates=args.max_candidates,
                      retry_network=args.retry_network, english=not args.no_english)
    print('完成 %d 条：%s' % (index['sample_count'], index['status_counts']))
    print('报告：%s/report.md' % args.output)
    if args.command == 'pipeline':
        from .export_batch import export_batch
        target = Path(args.output) / 'manifest.json'
        data = export_batch(args.output, args.batch_id, target, args.entrances)
        print('已导出 %d 位导师 → %s' % (data['summary']['ready_count'], target))
    return 0
