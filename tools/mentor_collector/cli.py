"""Command line entry point and local configuration."""
import argparse
import json
import mimetypes
import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

from . import collect, _write
from .fetch import Fetcher, render_browser
from .model import ModelClient


def _model(args, sender):
    local = dotenv_values(args.env_file)
    key = os.environ.get('API_KEY') or local.get('API_KEY')
    url = os.environ.get('QWEN_URL') or local.get('QWEN_URL')
    model = args.model or os.environ.get('QWEN_MODEL') or local.get('QWEN_MODEL') or 'qwen3.5-flash'
    if not key or not url:
        raise ValueError('模型配置缺失：请配置 API_KEY 和 QWEN_URL，或使用 --no-model')
    parts = urlsplit(url)
    if parts.scheme != 'https' or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError('QWEN_URL 应为不含凭据和查询参数的 HTTPS 接口地址')
    return ModelClient(api_key=key, base_url=url, model=model, max_calls=args.max_model_calls, sender=sender)


def main(argv=None, *, sender=None):
    parser = argparse.ArgumentParser(description='本地导师候选采集工具；输出须独立人工复核')
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('collect', 'smoke'):
        command = commands.add_parser(name)
        command.add_argument('--env-file', default='.env')
        command.add_argument('--output', default='collection_output/' + name)
        command.add_argument('--model')
        command.add_argument('--max-model-calls', type=int, default=5)
        if name == 'collect':
            command.add_argument('--sources', required=True)
            command.add_argument('--collector', required=True)
            command.add_argument('--limit', type=int, default=20)
            command.add_argument('--previous')
            command.add_argument('--refresh', choices=['all', 'profile', 'admissions'], default='all')
            command.add_argument('--no-model', action='store_true')
            command.add_argument('--summarize', action='store_true', help='使用模型整理正文并逐项校验原文证据')
            command.add_argument('--browser', action='store_true')
            command.add_argument('--delay', type=float, default=1)
        else:
            command.add_argument('--image', help='已知文字的合成 PNG/JPEG 测试图')
            command.add_argument('--expected-text', help='图片必须包含的已知文字')
    args = parser.parse_args(argv)
    try:
        if args.max_model_calls < 1:
            raise ValueError('--max-model-calls 必须为正数')
        if getattr(args, 'summarize', False) and getattr(args, 'no_model', False):
            raise ValueError('--summarize cannot be combined with --no-model')
        client = None if getattr(args, 'no_model', False) else _model(args, sender)
        if args.command == 'smoke':
            output = Path(args.output)
            output.mkdir(parents=True, exist_ok=True)
            result = {'model': client.model, 'text': {'passed': False}, 'image': {'status': 'not_tested'},
                      'price': 'unknown; provider pricing not verified'}
            try:
                text = client.recognize()
                result['text'] = {'passed': text['text'] == 'OK' and not text['uncertain'], 'result': text}
            except ValueError:
                result['text'] = {'passed': False, 'status': 'failed'}
            if args.image:
                try:
                    path = Path(args.image)
                    mime = mimetypes.guess_type(str(path))[0] or 'image/png'
                    recognized = client.recognize(path.read_bytes(), mime)
                    passed = bool(args.expected_text and args.expected_text in recognized['text'] and not recognized['uncertain'])
                    result['image'] = {'status': 'passed' if passed else 'needs_review', 'passed': passed,
                                       'result': recognized, 'expected_text': args.expected_text}
                except (ValueError, OSError):
                    result['image'] = {'status': 'failed', 'passed': False}
            result['usage'] = client.usage
            _write(output / 'smoke.json', result)
            print('模型冒烟结果：' + str(output / 'smoke.json'))
            return 0 if result['text']['passed'] and (not args.image or result['image'].get('passed')) else 1
        if args.limit < 1 or not 0 <= args.delay <= 60:
            raise ValueError('--limit 必须为正数；--delay 范围为 0–60 秒')
        manifest = json.loads(Path(args.sources).read_text(encoding='utf-8'))
        result = collect(manifest, args.output, collector=args.collector, limit=args.limit, previous=args.previous, refresh=args.refresh,
                         fetcher=Fetcher(delay=args.delay, browser=render_browser if args.browser else None), model=client, summarize=args.summarize)
        print('候选 %s 人，失败 %s 项；待独立复核：%s' % (len(result['people']), len(result['failures']), Path(args.output) / 'report.md'))
        return 0 if result['people'] and not result['failures'] else 1
    except (ValueError, KeyError, OSError) as error:
        # Config errors can contain user file paths; never emit raw server exceptions.
        print('运行未完成（%s）。请检查来源清单、文件路径与本地配置。' % type(error).__name__)
        return 2
