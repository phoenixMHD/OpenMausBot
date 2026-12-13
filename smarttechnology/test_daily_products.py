import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import daily_products as daily


NOW = datetime(2026, 12, 12, 9, tzinfo=timezone.utc)
STAMP = NOW.isoformat()


class DailyProductsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name)
        self.workflow = {
            'metricool_brand': {'id': '2880346'},
            'asset_reuse_permission': {'status': 'owner_confirmed'},
            'pricing': {'automation_rules': [{'currency': 'IQD', 'min_source_price': '100000',
                'markup_percent': '20', 'delivery_included': True, 'owner_approved': True}]},
            'daily': {'enabled': True, 'channel_pilots': {'facebook': {'passed': True, 'native_url': 'https://facebook.com/123/posts/456'}}},
        }
        self.product = {'id': 'sku1', 'source_observation': {
            'sku': 'SKU-1', 'url': 'https://www.jibalzone.com/ku/product/example',
            'observed_at': STAMP, 'availability': 'in_stock', 'condition': 'new', 'holds': [],
            'source_sha256': 'source1', 'selected_source_price': {'currency': 'IQD', 'amount': '5294999'},
        }}
        self.snapshot = {'brand_id': '2880346', 'observed_at': STAMP, 'identity_verified': True,
            'connections': ['facebook'], 'posts': [],
            'quota': {'month': '2026-12', 'limit': 20, 'published': 0, 'evidence': 'Account plan counter checked'}}
        (self.state / 'media').mkdir()
        self.image = self.state / 'media/product.jpg'
        self.image.write_bytes(b'test-reviewed-media')
        self.package = {'product_id': 'sku1', 'network': 'facebook', 'format': 'feed',
            'caption': 'Verified product details', 'scheduled_at': '2026-12-12T12:05:00+03:00',
            'media_path': str(self.image), 'media_url': 'https://static.metricool.com/common/test.jpg',
            'media_review': {'passed': True, 'sha256': daily.sha256(self.image)},
            'source_fingerprint': daily.source_fingerprint(self.product['source_observation']),
            'sale_price': {'amount': '6353999', 'currency': 'IQD', 'delivery_included': True}}
        self.save()

    def save(self):
        for name, obj in [('workflow', self.workflow), ('products', {'products': {'sku1': self.product}}), ('metricool', self.snapshot)]:
            (self.state / (name + '.json')).write_text(json.dumps(obj))

    def test_plan_holds_missing_pricing_and_disconnected_platform_independently(self):
        self.workflow['pricing']['automation_rules'] = []
        self.workflow['platforms'] = ['facebook', 'instagram']
        self.save()
        plan = daily.plan(self.state, NOW)
        self.assertIn('instagram: disconnected', plan['holds'])
        self.assertEqual(plan['products'][0]['hold'], 'No approved pricing rule for this source price')
        self.assertEqual(plan['allowance_today'], 7)

    def test_failed_source_still_saves_a_truthful_report_and_keeps_history(self):
        def unavailable(state, batch):
            raise OSError('Network unavailable')

        report = daily.prepare(self.state, NOW, collector=unavailable)
        self.assertEqual(report['source_check']['status'], 'failed')
        self.assertEqual(json.loads((self.state / 'daily-report.json').read_text()), report)
        self.assertEqual(json.loads((self.state / 'products.json').read_text())['products']['sku1'], self.product)

    def test_reservation_survives_restart_and_never_retries_an_uncertain_send(self):
        first = daily.reserve(self.state, self.package, NOW)
        self.assertEqual(first['status'], 'uncertain')
        request = first['metricool_request']
        self.assertEqual(request['blogId'], '2880346')
        self.assertEqual(json.loads(request['info'])['publicationDate']['timezone'], 'Asia/Baghdad')
        self.assertEqual(json.loads(request['info'])['providers'], [{'network': 'facebook'}])
        with self.assertRaisesRegex(ValueError, 'already has a publication intent'):
            daily.reserve(self.state, self.package, NOW)
        daily.record_result(self.state, first['id'], {'status': 'scheduled', 'id': 'post1', 'uuid': 'uuid1'}, NOW)
        daily.reconcile(self.state, {'posts': [{'uuid': 'uuid1', 'network': 'facebook', 'status': 'ERROR', 'detail': 'Invalid account'}]}, NOW)
        with self.assertRaisesRegex(ValueError, 'already has a publication intent'):
            daily.reserve(self.state, self.package, NOW)
        self.assertEqual(daily.read_ledger(self.state)['intents'][0]['status'], 'failed')

    def test_stale_price_changed_media_wrong_brand_and_cap_are_blocked(self):
        self.product['source_observation']['observed_at'] = '2026-12-11T00:00:00+00:00'
        self.save()
        with self.assertRaisesRegex(ValueError, 'fresh'):
            daily.reserve(self.state, self.package, NOW)
        self.product['source_observation']['observed_at'] = STAMP
        self.save()
        self.image.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'reviewed media'):
            daily.reserve(self.state, self.package, NOW)
        self.package['media_review']['sha256'] = daily.sha256(self.image)
        self.snapshot['brand_id'] = 'other-brand'
        self.save()
        with self.assertRaisesRegex(ValueError, 'identity'):
            daily.reserve(self.state, self.package, NOW)
        self.snapshot['brand_id'] = '2880346'
        self.snapshot['quota']['published'] = 20
        self.save()
        with self.assertRaisesRegex(ValueError, 'quota'):
            daily.reserve(self.state, self.package, NOW)

    def test_price_uses_decimal_and_never_guesses_usd_delivery(self):
        self.assertEqual(daily.sale_price(self.product['source_observation'], self.workflow), self.package['sale_price'])
        self.product['source_observation']['selected_source_price']['currency'] = 'USD'
        with self.assertRaisesRegex(ValueError, 'approved pricing'):
            daily.sale_price(self.product['source_observation'], self.workflow)

    def test_one_use_pilot_requires_explicit_saved_authorization(self):
        self.workflow['daily']['channel_pilots'] = {}
        self.save()
        with self.assertRaisesRegex(ValueError, 'pilot has not passed'):
            daily.reserve(self.state, self.package, NOW)
        with self.assertRaisesRegex(ValueError, 'owner-authorized'):
            daily.reserve(self.state, self.package, NOW, pilot=True)
        self.workflow['daily']['pilot_authorizations'] = {'facebook': {'owner_approved': True}}
        self.save()
        first = daily.reserve(self.state, self.package, NOW, pilot=True)
        self.assertTrue(first['pilot'])
        with self.assertRaisesRegex(ValueError, 'already has a publication intent'):
            daily.reserve(self.state, self.package, NOW, pilot=True)

    def test_dynamic_html_does_not_change_product_identity_but_actual_price_does(self):
        self.product['source_observation']['source_sha256'] = 'new-page-nonce'
        self.save()
        daily.reserve(self.state, self.package, NOW)
        self.product['source_observation']['selected_source_price']['amount'] = '5300000'
        self.assertNotEqual(daily.source_fingerprint(self.product['source_observation']), self.package['source_fingerprint'])

    def test_far_future_schedule_cannot_reuse_a_current_price_check(self):
        self.package['scheduled_at'] = '2026-12-12T18:00:00+03:00'
        with self.assertRaisesRegex(ValueError, '2–15 minutes'):
            daily.reserve(self.state, self.package, NOW)

    def test_paired_posting_waits_for_both_channels_and_two_slots(self):
        self.workflow['daily']['paired_networks'] = ['facebook', 'instagram']
        self.save()
        with self.assertRaisesRegex(ValueError, 'paired channel'):
            daily.reserve(self.state, self.package, NOW)
        self.snapshot['connections'].append('instagram')
        self.workflow['daily']['channel_pilots']['instagram'] = {'passed': True, 'native_url': 'https://instagram.com/p/1'}
        self.snapshot['quota']['published'] = 6
        self.save()
        with self.assertRaisesRegex(ValueError, 'two publication slots'):
            daily.reserve(self.state, self.package, NOW)

    def test_startup_cannot_start_another_paired_product_on_the_same_day(self):
        self.workflow['daily']['paired_networks'] = ['facebook', 'instagram']
        self.workflow['daily']['channel_pilots']['instagram'] = {'passed': True, 'native_url': 'https://instagram.com/p/1'}
        self.snapshot['connections'].append('instagram')
        self.save()
        daily.reserve(self.state, self.package, NOW)
        self.product['id'] = 'sku2'
        self.product['source_observation']['sku'] = 'SKU-2'
        (self.state / 'products.json').write_text(json.dumps({'products': {'sku2': self.product}}))
        self.package['product_id'] = 'sku2'
        self.package['source_fingerprint'] = daily.source_fingerprint(self.product['source_observation'])
        with self.assertRaisesRegex(ValueError, 'paired product.*today'):
            daily.reserve(self.state, self.package, NOW)

    def test_per_network_results_and_month_boundary_preserve_history(self):
        first = daily.reserve(self.state, self.package, NOW)
        daily.record_result(self.state, first['id'], {'status': 'scheduled', 'id': 'post1', 'uuid': 'uuid1'}, NOW)
        daily.reconcile(self.state, {'posts': [{'uuid': 'uuid1', 'network': 'instagram', 'status': 'PUBLISHED', 'native_url': 'https://instagram.com/p/1'}]}, NOW)
        self.assertEqual(daily.read_ledger(self.state)['intents'][0]['status'], 'scheduled')
        daily.reconcile(self.state, {'posts': [{'uuid': 'uuid1', 'network': 'facebook', 'status': 'PUBLISHED', 'native_url': 'https://facebook.com/123/posts/456'}]}, NOW)
        self.assertEqual(daily.read_ledger(self.state)['intents'][0]['status'], 'published')
        report = daily.plan(self.state, NOW)
        self.assertEqual(report['results']['facebook']['published'], 1)
        self.snapshot['quota']['month'] = '2027-01'
        self.snapshot['quota']['published'] = 0
        self.snapshot['observed_at'] = '2027-01-31T09:00:00+00:00'
        self.save()
        report = daily.plan(self.state, datetime(2027, 1, 31, 9, tzinfo=timezone.utc))
        self.assertEqual(report['allowance_today'], 20)
        self.assertEqual(len(daily.read_ledger(self.state)['intents']), 1)

    def test_uncertain_missing_remote_post_is_not_assumed_failed_or_free(self):
        first = daily.reserve(self.state, self.package, NOW)
        daily.reconcile(self.state, {'posts': []}, NOW)
        self.assertEqual(daily.read_ledger(self.state)['intents'][0]['status'], 'uncertain')
        self.assertEqual(daily.plan(self.state, NOW)['allowance_today'], 6)
        self.assertEqual(first['status'], 'uncertain')


if __name__ == '__main__':
    unittest.main()
