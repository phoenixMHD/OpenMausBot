import json
import tempfile
import unittest
from pathlib import Path
from employee_context import employee_context


class EmployeeContextTest(unittest.TestCase):
    def test_context_keeps_paths_and_holds_without_ledger_history_or_supplier_cost(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'workflow.json').write_text(json.dumps({'daily': {'script': '/repo/daily_products.py'}, 'inbox': {'enabled': True}, 'supplier_password': 'secret'}))
            (root / 'products.json').write_text(json.dumps({'products': [{'id': 'p', 'title': 'iMac', 'source_price': 123, 'hold': 'unverified'}]}))
            (root / 'daily-ledger.json').write_text(json.dumps({'intents': [{'id': 'i', 'status': 'uncertain', 'history': ['old'] * 500}]}))
            output = employee_context(root, 'publisher')
            self.assertEqual(output['daily_helper'], '/repo/daily_products.py')
            self.assertEqual(output['intents'][0]['status'], 'uncertain')
            self.assertEqual(output['products'][0]['hold'], 'unverified')
            self.assertNotIn('history', json.dumps(output))
            self.assertNotIn('source_price', json.dumps(output))
            self.assertNotIn('secret', json.dumps(output))
            self.assertNotIn('inbox', output)
            self.assertTrue(employee_context(root, 'customer_care')['inbox']['enabled'])
            self.assertEqual(employee_context(root, 'customer_care')['inbox_channel_contract'], {
                'Messenger': {'message_channel': 'facebook', 'coverage_key': 'messenger'},
                'Instagram': {'message_channel': 'instagram', 'coverage_key': 'instagram'}})

    def test_native_product_dictionary_uses_source_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'workflow.json').write_text(json.dumps({'daily': {'script': '/repo/helper.py'}}))
            (root / 'products.json').write_text(json.dumps({'products': {'p': {'id': 'p', 'source_observation': {'title': 'iMac M4', 'sku': 'SKU'}}}}))
            context = employee_context(root, 'customer_care')
            self.assertEqual(context['products'][0]['title'], 'iMac M4')
            self.assertEqual(context['products'][0]['id'], 'p')

    def test_missing_configuration_is_an_error_not_an_empty_success(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(FileNotFoundError):
                employee_context(folder, 'publisher')
