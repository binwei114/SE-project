"""命令行入口：批次补全、样本生成为两个独立子命令。"""

from __future__ import annotations

import argparse
import json
import os
from urllib.parse import urlsplit

from dotenv import dotenv_values

from tools.mentor_collector.fetch import Fetcher, render_browser

from . import sample as sample_module
from .gateway import Budget, Gateway
from .run import run_batch


def _gateway_factory(args, sender=None):
    local = dotenv_values(args.env_file)
    key = os.environ.get('API_KEY') or local.get('API_KEY')
    url = os.environ.get('QWEN_URL') or local.get('QWEN_URL')
    model = args.model or os.environ.get('QWEN_MODEL') or local.get('QWEN_MODEL') or 'qwen3.5-flash'
    if not key or not url:
        raise ValueError('模型配置缺失：请配置 API_KEY 和 QWEN_URL，或使用 --no-model')
    parts = urlsplit(url)
    if parts.scheme != 'https' or not parts.hostname or parts.username or parts.password:
        raise ValueError('QWEN_URL 应为不含凭据的 HTTPS 接口地址')

    def factory():
        return Gateway(api_key=key, base_url=url, model=model,
                       budget=Budget(args.budget), sender=sender)
    return factory


def main(argv=None, *, sender=None) -> int:
    parser = argparse.ArgumentParser(description='导师资料补全 agent；输出须独立人工复核')
    commands = parser.add_subparsers(dest='command', required=True)

    run = commands.add_parser('run', help='对样本清单执行补全')
    run.add_argument('--samples', default='tools/mentor_agent/samples.enrichment.json')
    run.add_argument('--output', default='collection_output/enrichment-20')
    run.add_argument('--env-file', default='.env')
    run.add_argument('--limit', type=int)
    run.add_argument('--workers', type=int, default=4)
    run.add_argument('--budget', type=int, default=10, help='单人模型调用上限')
    run.add_argument('--model')
    run.add_argument('--delay', type=float, default=1.0)
    run.add_argument('--no-model', action='store_true')
    run.add_argument('--no-openalex', action='store_true')
    run.add_argument('--no-resume', action='store_true')
    run.add_argument('--retry-failed', action='store_true', help='只重跑 manual/empty 的人')
    run.add_argument('--browser', action='store_true')

    build = commands.add_parser('sample', help='从目录快照生成样本清单')
    build.add_argument('--entrances', required=True)
    build.add_argument('--output', required=True)

    args = parser.parse_args(argv)
    if args.command == 'sample':
        with open(args.entrances, encoding='utf-8') as handle:
            sample = sample_module.build(json.load(handle))
        sample_module.write(sample, args.output)
        print('样本 %d 条 → %s' % (len(sample['people']), args.output))
        return 0

    with open(args.samples, encoding='utf-8') as handle:
        manifest = json.load(handle)
    factory = None if args.no_model else _gateway_factory(args, sender)
    fetcher = Fetcher(delay=args.delay, browser=render_browser if args.browser else None)
    index = run_batch(manifest, args.output, budget=args.budget, workers=args.workers,
                      fetcher=fetcher, make_gateway=factory,
                      openalex=not args.no_openalex, resume=not args.no_resume,
                      limit=args.limit, retry_failed=args.retry_failed)
    print('完成 %d 条：%s' % (index['sample_count'], index['status_counts']))
    print('报告：%s/report.md' % args.output)
    return 0
