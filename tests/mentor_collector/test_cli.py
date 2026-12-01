import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.mentor_collector.cli import main


class CliTests(unittest.TestCase):
    def test_smoke_reads_dotenv_and_records_usage_without_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env = root / '.env'
            env.write_text('API_KEY=private-test-key\nQWEN_URL=https://model.test/compatible-mode/v1\n')
            seen = []
            def send(url, payload, headers):
                seen.append((url, headers['Authorization']))
                return {'choices': [{'message': {'content': '{"text":"OK", "uncertain":false}'}}], 'usage': {'total_tokens': 4}}
            stdout = io.StringIO()
            with patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(stdout):
                code = main(['smoke', '--env-file', str(env), '--output', str(root / 'out')], sender=send)
            self.assertEqual(code, 0)
            self.assertEqual(seen[0], ('https://model.test/compatible-mode/v1/chat/completions', 'Bearer private-test-key'))
            report = (root / 'out' / 'smoke.json').read_text()
            self.assertNotIn('private-test-key', report + stdout.getvalue())
            self.assertTrue(json.loads(report)['text']['passed'])
            self.assertEqual(json.loads(report)['image']['status'], 'not_tested')
