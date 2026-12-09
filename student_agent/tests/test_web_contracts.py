import json
from pathlib import Path
import unittest
from pydantic import ValidationError


class WebContractTests(unittest.TestCase):
    def test_nine_static_mocks_validate_complete_request_and_response_envelopes(self):
        from student_agent.web_contracts import validate_mock
        mocks = json.loads(Path('docs/sprint03/web-mocks.json').read_text())
        self.assertEqual(len(mocks['cases']), 9)
        for case in mocks['cases']:
            with self.subTest(case=case['id']):
                validate_mock(case)
                changed = json.loads(json.dumps(case))
                changed['response']['body']['unexpected'] = 'never echoed'
                with self.assertRaises(ValidationError):
                    validate_mock(changed)
