import json
import tempfile
import unittest
from pathlib import Path

from tools.mentor_collector import collect
from tools.mentor_collector.model import ModelClient

try:
    import fitz
except ImportError:
    fitz = None


@unittest.skipIf(fitz is None, 'optional PyMuPDF not installed')
class DocumentTests(unittest.TestCase):
    def test_scanned_admission_pdf_keeps_pdf_and_page_image_evidence(self):
        document = fitz.open()
        document.new_page(width=200, height=80)  # no text layer: scanner equivalent
        pdf = document.tobytes()
        document.close()
        pages = {
            'https://unit.test/alice': {'body': '<h1>测试甲</h1><p>研究方向：人工智能</p><a href="/notice.pdf">招生附件</a>'.encode(), 'content_type': 'text/html'},
            'https://unit.test/notice.pdf': {'body': pdf, 'content_type': 'application/pdf'},
        }
        def fetch(url, **kwargs):
            return dict(pages[url], url=url)
        def sender(url, payload, headers):
            return {'choices': [{'message': {'content': json.dumps({'text': '长期招收博士研究生。', 'uncertain': False})}}]}
        model = ModelClient(api_key='test', base_url='https://model.test/v1', sender=sender)
        with tempfile.TemporaryDirectory() as directory:
            result = collect({'sources': [{'url': 'https://unit.test/alice', 'type': 'profile', 'unit': '测试学院', 'category_path': []}]}, directory, collector='测试', fetcher=fetch, model=model)
            admission = result['people'][0]['admissions'][0]
            self.assertEqual(admission['url'], 'https://unit.test/notice.pdf')
            self.assertEqual(admission['levels'], ['doctoral'])
            self.assertTrue(admission['artifact'].endswith('.pdf'))
            self.assertTrue(admission['image_artifacts'])
            for artifact in [admission['artifact']] + admission['image_artifacts']:
                self.assertTrue((Path(directory) / artifact).exists())
