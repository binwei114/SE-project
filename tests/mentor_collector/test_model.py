import unittest

from tools.mentor_collector.model import ModelClient


class ModelTests(unittest.TestCase):
    def test_invalid_ocr_is_rejected_and_budget_prevents_more_requests(self):
        calls = []
        def send(url, payload, headers):
            calls.append(payload)
            return {'choices': [{'message': {'content': '{"text":"invented", "uncertain":"false"}'}}],
                    'usage': {'total_tokens': 8}}
        client = ModelClient(api_key='secret', base_url='https://model.test/v1', max_calls=1, sender=send)
        with self.assertRaises(ValueError):
            client.recognize(b'pixels')
        with self.assertRaises(ValueError):
            client.recognize(b'pixels')
        self.assertEqual(len(calls), 1)
        self.assertEqual(client.usage[0]['status'], 'failed')
        self.assertEqual(client.usage[0]['usage']['total_tokens'], 8)
        self.assertNotIn('secret', str(client.usage))

    def test_same_image_reuses_transcription_without_spending_another_call(self):
        calls = []
        def send(url, payload, headers):
            calls.append(payload)
            return {'choices': [{'message': {'content': '{"text":"@", "uncertain":false}'}}]}
        client = ModelClient(api_key='secret', base_url='https://model.test/v1', max_calls=1, sender=send)
        self.assertEqual(client.recognize(b'image')['text'], '@')
        self.assertEqual(client.recognize(b'image', context='another email')['text'], '@')
        self.assertEqual(len(calls), 1)

    def test_qwen_profile_summary_uses_non_thinking_mode(self):
        requests = []
        def send(url, payload, headers):
            requests.append(payload)
            return {'choices': [{'message': {'content': '{"claims":[], "papers":[]}'}}]}
        client = ModelClient(api_key='test', base_url='https://model.test/v1', sender=send)
        client.summarize_profile('测试甲', [{'url': 'https://unit.test/alice', 'text': '研究网络系统。', 'links': []}])
        self.assertIs(requests[0].get('enable_thinking'), False)

    def test_uncertain_image_result_is_retried_then_certain_result_is_reused(self):
        calls = []
        def send(url, payload, headers):
            calls.append(payload)
            return {'choices': [{'message': {'content': '{"text":"@", "uncertain":' + ('true' if len(calls) == 1 else 'false') + '}'}}]}
        client = ModelClient(api_key='test', base_url='https://model.test/v1', max_calls=2, sender=send)
        self.assertTrue(client.recognize(b'image')['uncertain'])
        self.assertFalse(client.recognize(b'image')['uncertain'])
        self.assertFalse(client.recognize(b'image')['uncertain'])
        self.assertEqual(len(calls), 2)
