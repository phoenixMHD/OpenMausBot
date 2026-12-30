import json
import hashlib
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import daily_products as daily
from employee_context import employee_context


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
            'inbox': {'enabled': True, 'asset_id': '123', 'business_id': '456'},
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
        self.cutout = self.state/'cutout.png'; self.cutout.write_bytes(b'fixture-transparent-cutout')
        self.package = {'product_id': 'sku1', 'network': 'facebook', 'format': 'feed',
            'caption': 'Verified product details', 'scheduled_at': '2026-12-12T12:05:00+03:00',
            'media_path': str(self.image), 'media_url': 'https://static.metricool.com/common/test.jpg',
            'media_review': {'passed': True, 'sha256': daily.sha256(self.image), 'render_receipt': self.render_receipt()},
            'source_fingerprint': daily.source_fingerprint(self.product['source_observation']),
            'sale_price': {'amount': '6353999', 'currency': 'IQD', 'delivery_included': True}}
        self.save()

    def render_receipt(self):
        return {'background_removed':True,'transparent_fraction':0.3,
            'cutout_path':str(self.cutout),'cutout_sha256':daily.sha256(self.cutout),
            'media_sha256':daily.sha256(self.image)}

    def save(self):
        for name, obj in [('workflow', self.workflow), ('products', {'products': {'sku1': self.product}}), ('metricool', self.snapshot)]:
            (self.state / (name + '.json')).write_text(json.dumps(obj))

    def test_ecity_messages_cannot_promise_included_delivery(self):
        price={'amount':'18000','currency':'IQD','delivery_included':False}
        for text in ['18,000 IQD with free delivery','١٨٬٠٠٠ دینار — گەیاندن لەخۆدەگرێت.', 'التوصيل مجاني']:
            self.assertRaisesRegex(ValueError,'Delivery is quoted separately',daily.verify_reply_price,text,price)
        daily.verify_reply_price('18,000 IQD. Delivery quoted separately.',price)

    def test_supplier_pricing_is_scoped_and_delivery_separate(self):
        self.workflow['pricing']['automation_rules'].insert(0,{'supplier_id':'ecity','currency':'IQD','min_source_price':'0','markup_percent':'20','delivery_included':False,'owner_approved':True})
        obs={**self.product['source_observation'],'supplier_id':'ecity','url':'https://ecity-iq.com/p/board','selected_source_price':{'currency':'IQD','amount':'15000'}}
        self.assertEqual(daily.sale_price(obs,self.workflow),{'amount':'18000','currency':'IQD','delivery_included':False})
        self.assertRaises(ValueError,daily.sale_price,{**obs,'supplier_id':'jibalzone','url':'https://www.jibalzone.com/ku/product/board'},self.workflow)

    def test_inbox_report_saves_json_null_and_multilingual_text_without_touching_sends(self):
        report = {'observed_at': STAMP, 'coverage': {
            channel: {'status': 'checked', 'visible_rows': [
                {'participant': 'Test customer', 'preview': 'بە چەند', 'latest': 'Today', 'classification': 'unknown'}
            ], 'evidence': 'fixture visible list', 'list_text': 'Test customer\nبە چەند\nToday',
                'route_url': 'https://business.facebook.com/latest/inbox/' + ('messenger' if channel == 'messenger' else 'instagram_direct')} for channel in ['messenger', 'instagram']},
            'counts': {'relevant_enquiries': None, 'drafts': 0, 'sent': 0},
            'unknowns': ['Unread context not classified'], 'holds': []}
        before = {p.name: p.read_bytes() for p in self.state.iterdir() if p.is_file()}
        self.assertEqual(daily.save_inbox_report(self.state, report, NOW), report)
        self.assertEqual(json.loads((self.state / 'inbox-check.json').read_text()), report)
        for name, value in before.items():
            self.assertEqual((self.state / name).read_bytes(), value)
        for invalid in [{**report, 'observed_at': '2020-01-01T00:00:00+00:00'},
                        {**report, 'coverage': {'messenger': report['coverage']['messenger']}},
                        {**report, 'counts': {'relevant_enquiries': None, 'drafts': False, 'sent': 0}}]:
            with self.assertRaises(ValueError):
                daily.save_inbox_report(self.state, invalid, NOW)
            self.assertEqual(json.loads((self.state / 'inbox-check.json').read_text()), report)

    def test_inbox_report_rejects_selected_conversation_senders_as_list_rows(self):
        channel = {'status': 'checked', 'visible_rows': [{'participant': 'History sender',
            'preview': 'Old message', 'latest': '2025', 'classification': 'old'}],
            'list_text': 'Actual customer\nProduct question\nToday', 'evidence': 'fixture',
            'route_url': 'https://business.facebook.com/latest/inbox/messenger'}
        report = {'observed_at': STAMP, 'coverage': {'messenger': channel, 'instagram': channel},
                  'counts': {'relevant_enquiries': 0, 'drafts': 0, 'sent': 0}}
        with self.assertRaisesRegex(ValueError, 'outside.*list'):
            daily.save_inbox_report(self.state, report, NOW)
        self.assertFalse((self.state / 'inbox-check.json').exists())
        channel['list_text'] += '\nAssign this conversation\nHistory sender'
        with self.assertRaisesRegex(ValueError, 'conversation history'):
            daily.save_inbox_report(self.state, report, NOW)

    def test_inbox_report_rejects_all_messages_as_channel_coverage(self):
        channel = {'status': 'checked', 'visible_rows': [], 'list_text': 'No messages',
                   'evidence': 'fixture', 'route_url': 'https://business.facebook.com/latest/inbox/all/'}
        report = {'observed_at': STAMP, 'coverage': {'messenger': channel, 'instagram': channel},
                  'counts': {'relevant_enquiries': 0, 'drafts': 0, 'sent': 0}}
        with self.assertRaisesRegex(ValueError, 'channel route'):
            daily.save_inbox_report(self.state, report, NOW)
        self.assertFalse((self.state / 'inbox-check.json').exists())

    def test_inbox_report_cli_reads_json_instead_of_executing_it_as_python(self):
        report = {'observed_at': datetime.now(timezone.utc).isoformat(),
            'coverage': {channel: {'status': 'unattempted', 'visible_rows': [], 'evidence': 'fixture: not opened'}
                         for channel in ['messenger', 'instagram']},
            'counts': {'relevant_enquiries': None, 'drafts': 0, 'sent': 0}, 'identity_verified': False}
        source = self.state / 'input.json'
        source.write_text(json.dumps(report))
        result = subprocess.run([sys.executable, str(Path(daily.__file__)), 'inbox-report',
            '--state', str(self.state), '--input', str(source)], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), report)
        self.assertEqual(json.loads((self.state / 'inbox-check.json').read_text()), report)

    def test_snapshot_writer_rejects_wrong_keys_without_overwriting_working_evidence(self):
        before = (self.state / 'metricool.json').read_bytes()
        wrong = {**self.snapshot, 'connected_networks': ['facebook']}
        del wrong['connections']
        with self.assertRaisesRegex(ValueError, 'connections'):
            daily.save_snapshot(self.state, wrong, NOW)
        self.assertEqual((self.state / 'metricool.json').read_bytes(), before)

    def test_snapshot_writer_keeps_only_canonical_nonsecret_fields(self):
        daily.save_snapshot(self.state, {**self.snapshot, 'hash': 'secret', 'token': 'secret'}, NOW)
        saved = json.loads((self.state / 'metricool.json').read_text())
        self.assertEqual(saved, self.snapshot)
        self.assertNotIn('secret', json.dumps(saved))
        with self.assertRaisesRegex(ValueError, 'brand'):
            daily.save_snapshot(self.state, {**self.snapshot, 'brand_id': 'wrong'}, NOW)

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
        self.package['media_review']['render_receipt'] = self.render_receipt()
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

    def test_product_queue_prefers_in_stock_unposted_and_affordable_without_guessing_profit(self):
        cheaper = json.loads(json.dumps(self.product))
        cheaper['id'] = 'affordable'
        cheaper['source_observation'].update(sku='SKU-2', url='https://www.jibalzone.com/ku/product/affordable', selected_source_price={'amount': '100000', 'currency': 'IQD'})
        sold_out = json.loads(json.dumps(cheaper))
        sold_out['id'] = 'soldout'
        sold_out['source_observation'].update(sku='SKU-3', availability='out_of_stock')
        daily.atomic_json(self.state / 'products.json', {'products': {r['id']: r for r in [self.product, cheaper, sold_out]}})
        report = daily.plan(self.state, NOW)
        self.assertEqual(report['products'][0]['id'], 'affordable')
        self.assertEqual(report['products'][0]['commercials']['markup_amount'], '20000')
        self.assertIsNone(report['products'][0]['commercials']['net_profit'])
        self.assertIsNotNone(report['products'][-1]['hold'])
        daily.atomic_json(self.state / 'daily-ledger.json', {'schema_version': 1, 'intents': [
            {'id': 'used', 'product_id': 'affordable', 'sku': 'SKU-2', 'network': 'facebook', 'status': 'uncertain'}]})
        self.workflow['platforms'] = ['facebook']
        self.save_workflow()
        self.assertEqual(daily.plan(self.state, NOW)['products'][0]['id'], 'sku1')

    def save_workflow(self):
        daily.atomic_json(self.state / 'workflow.json', self.workflow)

    def enquiry(self, **changes):
        proof = self.state / 'inbox-proof.json'
        proof.write_text('Observed test inbox evidence')
        return {'direction': 'inbound', 'channel': 'facebook', 'thread_id': 'thread1', 'message_at': STAMP,
            'text': 'How much is this laptop?', 'observed_at': STAMP,
            'source_url': 'https://business.facebook.com/latest/inbox/messenger?asset_id=123&selected_item_id=thread1',
            'product_id': 'sku1', 'stage': 'new', 'next_action': 'Ask intended use',
            'evidence_path': str(proof), 'evidence_sha256': daily.sha256(proof), **changes}

    def test_enquiry_is_idempotent_preserves_legacy_data_and_links_only_real_products(self):
        daily.atomic_json(self.state / 'sales.json', {'status': 'unknown_until_owner_confirmed',
            'owner_note': 'preserve', 'enquiries': [], 'orders': []})
        event = self.enquiry()
        first = daily.record_sale(self.state, 'enquiry', event, NOW)
        again = daily.record_sale(self.state, 'enquiry', event, NOW)
        self.assertEqual(first, again)
        self.assertEqual(len(daily.load(self.state / 'sales.json')['enquiries']), 1)
        self.assertEqual(daily.load(self.state / 'sales.json')['owner_note'], 'preserve')
        with self.assertRaisesRegex(ValueError, 'product'):
            daily.record_sale(self.state, 'enquiry', self.enquiry(product_id='invented'), NOW)
        with self.assertRaisesRegex(ValueError, 'evidence'):
            daily.record_sale(self.state, 'enquiry', self.enquiry(evidence_sha256='changed'), NOW)
        with self.assertRaisesRegex(ValueError, 'source'):
            daily.record_sale(self.state, 'enquiry', self.enquiry(source_url='https://evil.test/inbox'), NOW)
        with self.assertRaisesRegex(ValueError, 'incoming'):
            daily.record_sale(self.state, 'enquiry', self.enquiry(direction='outbound'), NOW)
        with self.assertRaisesRegex(ValueError, 'source'):
            daily.record_sale(self.state, 'enquiry', self.enquiry(source_url='https://business.facebook.com/latest/inbox/messenger?asset_id=999'), NOW)
        updated = daily.record_sale(self.state, 'enquiry', self.enquiry(text='My budget is 150000 IQD',
            stage='qualified', next_action='Recommend verified product'), NOW)
        self.assertEqual(len(updated['history']), 2)
        self.assertEqual(updated['stage'], 'qualified')
        self.assertEqual(daily.plan(self.state, NOW)['sales_summary']['qualified'], 1)

    def test_unrelated_messages_are_not_product_leads_and_drafts_never_send(self):
        result = daily.record_sale(self.state, 'enquiry', self.enquiry(stage='non_enquiry', product_id=None,
            text='Shared a reel', next_action='No reply', draft=None), NOW)
        self.assertEqual(result['stage'], 'non_enquiry')
        self.assertEqual(daily.plan(self.state, NOW)['sales_summary']['product_enquiries'], 0)
        self.assertEqual(daily.plan(self.state, NOW)['inbox']['auto_reply'], False)
        with self.assertRaisesRegex(ValueError, 'question'):
            daily.record_sale(self.state, 'enquiry', self.enquiry(draft='What is your budget? What do you use it for?'), NOW)

    def test_owner_confirmed_orders_keep_unknown_costs_unknown_and_preserve_history(self):
        enquiry = daily.record_sale(self.state, 'enquiry', self.enquiry(), NOW)
        order = {**self.enquiry(), 'order_id': 'order1', 'enquiry_id': enquiry['id'],
            'status': 'paid', 'currency': 'IQD', 'sale_total': '120000', 'supplier_total': '100000',
            'delivery_total': None, 'other_costs_total': '0', 'confirmation_reference': 'owner chat reference'}
        with self.assertRaisesRegex(ValueError, 'owner'):
            daily.record_sale(self.state, 'order', order, NOW)
        order['confirmed_by'] = 'owner'
        result = daily.record_sale(self.state, 'order', order, NOW)
        self.assertIsNone(result['net_profit'])
        self.assertEqual(daily.plan(self.state, NOW)['sales_summary']['paid_orders'], 1)
        order['delivery_total'] = '10000'
        result = daily.record_sale(self.state, 'order', order, NOW)
        self.assertEqual(result['net_profit'], '10000')
        self.assertEqual(len(result['history']), 2)
        order['sale_total'] = 'NaN'
        with self.assertRaises(ValueError): daily.record_sale(self.state, 'order', order, NOW)

    def test_reply_pilot_is_one_use_and_uncertain_reply_cannot_be_retried(self):
        enquiry = daily.record_sale(self.state, 'enquiry', self.enquiry(
            text='Saman test How much is this laptop?', draft='What will you use it for?'), NOW)
        package = {'enquiry_id': enquiry['id'], 'inbound_fingerprint': enquiry['inbound_fingerprint'],
                   'text': enquiry['draft']}
        with self.assertRaisesRegex(ValueError, 'pilot'):
            daily.reserve_reply(self.state, package, NOW)
        self.workflow['inbox']['controlled_test'] = {'owner_approved': True, 'channel': 'facebook', 'thread_id': 'thread1'}
        self.save_workflow()
        package = self.reply_package(enquiry)
        reply = daily.reserve_reply(self.state, package, NOW, pilot=True)
        self.assertEqual(reply['status'], 'uncertain')
        with self.assertRaisesRegex(ValueError, 'already|uncertain'):
            daily.reserve_reply(self.state, package, NOW, pilot=True)
        with self.assertRaisesRegex(ValueError, 'evidence'):
            daily.reply_result(self.state, reply['id'], {'status': 'sent'}, NOW)
        receipt = {**self.enquiry(), 'status': 'sent', 'text': reply['text'], 'verified': True}
        result = daily.reply_result(self.state, reply['id'], receipt, NOW)
        self.assertEqual(result['status'], 'sent')
        self.assertEqual(daily.plan(self.state, NOW)['sales_summary']['product_enquiries'], 0)
        self.assertEqual(daily.plan(self.state, NOW)['sales_summary']['test_enquiries'], 1)
        self.assertEqual(daily.plan(self.state, NOW)['sales_summary']['replies'], {})
        self.assertEqual(len(daily.read_ledger(self.state)['intents']), 0)
        with self.assertRaisesRegex(ValueError, 'already'):
            daily.reserve_reply(self.state, package, NOW, pilot=True)

    def test_auto_reply_requires_passed_channel_pilot_and_exact_saved_draft(self):
        enquiry = daily.record_sale(self.state, 'enquiry', self.enquiry(draft='What will you use it for?'), NOW)
        package = {'enquiry_id': enquiry['id'], 'inbound_fingerprint': enquiry['inbound_fingerprint'], 'text': enquiry['draft']}
        with self.assertRaisesRegex(ValueError, 'pilot'):
            daily.reserve_reply(self.state, package, NOW)
        self.workflow['inbox']['controlled_test'] = {'owner_approved': True, 'channel': 'facebook', 'thread_id': 'thread1'}
        self.save_workflow()
        test_row = daily.record_sale(self.state, 'enquiry', self.enquiry(text='SAMAN TEST hello', draft='How can I help?'), NOW)
        pilot = daily.reserve_reply(self.state, self.reply_package(test_row), NOW, pilot=True)
        daily.reply_result(self.state, pilot['id'], {**self.enquiry(), 'status': 'sent', 'text': pilot['text'], 'verified': True}, NOW)
        self.workflow['inbox'].update(mode='reply_verified', reply_pilots={'facebook': {'passed': True, 'reply_intent_id': pilot['id']}})
        self.save_workflow()
        enquiry = daily.record_sale(self.state, 'enquiry', self.enquiry(text='My new product question', draft='What will you use it for?'), NOW)
        package = self.reply_package(enquiry)
        with self.assertRaisesRegex(ValueError, 'draft'):
            daily.reserve_reply(self.state, {**package, 'text': 'Changed'}, NOW)
        self.workflow['inbox']['mode'] = 'owner_test_only'
        self.save_workflow()
        other = daily.record_sale(self.state, 'enquiry', self.enquiry(thread_id='other', text='Another customer',
            source_url='https://business.facebook.com/latest/inbox/messenger?asset_id=123&selected_item_id=other', draft='How can I help?'), NOW)
        with self.assertRaisesRegex(ValueError, 'owner test thread'):
            daily.reserve_reply(self.state, {'enquiry_id': other['id'], 'inbound_fingerprint': other['inbound_fingerprint'], 'text': other['draft']}, NOW)
        reply = daily.reserve_reply(self.state, package, NOW)
        self.assertEqual(reply['status'], 'uncertain')
        with self.assertRaisesRegex(ValueError, 'read-back'):
            daily.reply_result(self.state, reply['id'], {**self.enquiry(), 'status': 'sent', 'verified': True,
                              'text': reply['text'], 'thread_id': 'someone_else'}, NOW)

    def test_reply_cannot_reactivate_old_messages_or_send_a_comment_as_a_dm(self):
        self.workflow['inbox']['controlled_test'] = {'owner_approved': True, 'channel': 'facebook', 'thread_id': 'thread1'}
        self.save_workflow()
        for changes in [{'message_at': '2026-12-01T09:00:00+00:00'},
                        {'source_url': 'https://business.facebook.com/latest/inbox/facebook?asset_id=123'}]:
            with self.subTest(changes=changes):
                row = daily.record_sale(self.state, 'enquiry', self.enquiry(text='SAMAN TEST Hello',
                    draft='What will you use it for?', **changes), NOW)
                with self.assertRaisesRegex(ValueError, '24-hour|direct messages'):
                    daily.reserve_reply(self.state, {'enquiry_id': row['id'],
                        'inbound_fingerprint': row['inbound_fingerprint'], 'text': row['draft']}, NOW, pilot=True)

    def test_quote_refreshes_exact_product_and_returns_no_supplier_cost(self):
        def refreshed(state, count, refresh_url):
            self.assertEqual(count, 1)
            self.assertEqual(refresh_url, self.product['source_observation']['url'])
            self.product['source_observation']['selected_source_price']['amount'] = '100000'
            self.save()
            return {'observed_products': 1}
        quote = daily.quote(self.state, 'sku1', NOW, collector=refreshed)
        self.assertEqual(quote['sale_price']['amount'], '120000')
        self.assertEqual(quote['source_fingerprint'], daily.source_fingerprint(self.product['source_observation']))
        self.assertNotIn('supplier_cost', quote)
        self.assertNotIn('selected_source_price', quote)
        with self.assertRaisesRegex(ValueError, 'refresh'):
            daily.quote(self.state, 'sku1', NOW, collector=lambda *a, **k: {'observed_products': 0})
        self.product['source_observation']['availability'] = 'out_of_stock'
        self.save()
        with self.assertRaisesRegex(ValueError, 'stock'):
            daily.quote(self.state, 'sku1', NOW, collector=lambda *a, **k: {'observed_products': 1})

    def enable_verified_replies(self):
        self.workflow['inbox']['controlled_test'] = {'owner_approved': True, 'channel': 'facebook',
            'thread_id': 'thread1', 'owner_display_name': 'Owner test'}
        self.save_workflow()
        row = daily.record_sale(self.state, 'enquiry', self.enquiry(text='SAMAN TEST hello',
            product_id=None, draft='How can I help?'), NOW)
        reply = daily.reserve_reply(self.state, self.reply_package(row), NOW, pilot=True)
        daily.reply_result(self.state, reply['id'], {**self.enquiry(), 'status': 'sent',
            'verified': True, 'text': reply['text']}, NOW)
        self.workflow['inbox'].update(mode='reply_verified', reply_pilots={
            'facebook': {'passed': True, 'reply_intent_id': reply['id']}})
        self.save_workflow()

    def reply_package(self, row):
        package = {'enquiry_id': row['id'], 'inbound_fingerprint': row['inbound_fingerprint'],
                   'text': row['draft']}
        timed = daily.incoming_time(self.state, self.time_capture(row), NOW)
        package.update(incoming_time_evidence_path=timed['incoming_time_evidence_path'],
                       incoming_time_evidence_sha256=timed['incoming_time_evidence_sha256'])
        if row.get('product_id'):
            quoted = daily.quote(self.state, row['product_id'], NOW,
                collector=lambda *a, **k: {'observed_products': 1})
            package.update(quote_evidence_path=quoted['quote_evidence_path'],
                           quote_evidence_sha256=quoted['quote_evidence_sha256'])
        return package

    def test_reply_deduplication_handles_equivalent_times_and_legacy_fingerprints(self):
        self.enable_verified_replies()
        event = self.enquiry(text='بە چەند', draft='The price is 6,353,999 IQD.',
            message_at='2026-12-12T12:00:00+03:00')
        row = daily.record_sale(self.state, 'enquiry', event, NOW)
        package = self.reply_package(row)
        reply = daily.reserve_reply(self.state, package, NOW)
        daily.reply_result(self.state, reply['id'], {**event, 'status': 'sent',
            'verified': True, 'text': reply['text']}, NOW)
        repeated = daily.record_sale(self.state, 'enquiry', {**event, 'message_at': STAMP}, NOW)
        with self.assertRaisesRegex(ValueError, 'already'):
            daily.reserve_reply(self.state, self.reply_package(repeated), NOW)
        sales = daily.load(self.state / 'sales.json')
        incoming = {key: row[key] for key in ['channel', 'thread_id', 'message_at', 'text']}
        legacy = hashlib.sha256(json.dumps(incoming, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        sales['enquiries'][0]['reply_intents'][-1]['inbound_fingerprint'] = legacy
        daily.atomic_json(self.state / 'sales.json', sales)
        row = daily.record_sale(self.state, 'enquiry', {**event, 'message_at': STAMP}, NOW)
        before = (self.state / 'sales.json').read_bytes()
        with self.assertRaisesRegex(ValueError, 'already|uncertain'):
            daily.reserve_reply(self.state, self.reply_package(row), NOW)
        self.assertEqual((self.state / 'sales.json').read_bytes(), before)

    def test_reply_rejects_mismatched_native_thread_at_record_and_reservation(self):
        self.enable_verified_replies()
        event = self.enquiry(text='New question', draft='How can I help?', product_id=None,
            source_url='https://business.facebook.com/latest/inbox/messenger?asset_id=123&selected_item_id=other')
        with self.assertRaisesRegex(ValueError, 'thread'):
            daily.record_sale(self.state, 'enquiry', event, NOW)
        row = daily.record_sale(self.state, 'enquiry', self.enquiry(text='New question',
            product_id=None, draft='How can I help?'), NOW)
        sales = daily.load(self.state / 'sales.json')
        sales['enquiries'][0]['source_url'] = event['source_url']
        daily.atomic_json(self.state / 'sales.json', sales)
        with self.assertRaisesRegex(ValueError, 'thread'):
            daily.reserve_reply(self.state, self.reply_package(row), NOW)

    def test_negotiated_reply_cannot_cross_current_profit_floor(self):
        from pricing import identity
        self.enable_verified_replies()
        policy=json.loads(Path(__file__).with_name('pricing-policy.json').read_text())
        obs=self.product['source_observation'];evidence=self.state/'commercial-proof.json';evidence.write_text('fixture supplier cost and current market observations')
        proof={'path':str(evidence),'sha256':daily.sha256(evidence)}
        policy['evidence']={obs['url']:{'identity':identity(obs),'source_price':obs['selected_source_price'],
            'observed_at':STAMP,'additional_costs_iqd':'0','costs_confirmed':True,'cost_evidence':proof,
            'comparisons':[{'url':'https://'+host+'/exact-model','seller_name':host,'amount':'6000000','currency':'IQD',
            'available':True,'exact_match':True,'delivery_included':False,'evidence':proof}
            for host in ['seller-one.example','seller-two.example']]}}
        self.workflow['pricing']=policy;self.save_workflow()
        row=daily.record_sale(self.state,'enquiry',self.enquiry(text='Can you discount this product?',draft='5,419,999 IQD.'),NOW)
        package={**self.reply_package(row),'offered_amount':'5419999','negotiation_reason':'Buyer explicitly requested a discount'}
        with self.assertRaisesRegex(ValueError,'minimum'):
            daily.reserve_reply(self.state,package,NOW)
        row=daily.record_sale(self.state,'enquiry',self.enquiry(text='Can you discount this product?',draft='5,420,000 IQD.'),NOW)
        package={**self.reply_package(row),'offered_amount':'5420000','negotiation_reason':'Buyer explicitly requested a discount'}
        reply=daily.reserve_reply(self.state,package,NOW)
        self.assertEqual(reply['offered_price']['amount'],'5420000')
        with self.assertRaisesRegex(ValueError,'already'):
            daily.reserve_reply(self.state,package,NOW)

    def test_matched_product_reply_requires_fresh_unchanged_quote_evidence(self):
        self.enable_verified_replies()
        row = daily.record_sale(self.state, 'enquiry', self.enquiry(text='New price question',
            draft='The price is 6,353,999 IQD.'), NOW)
        missing = {key: value for key, value in self.reply_package(row).items() if not key.startswith('quote_')}
        with self.assertRaisesRegex(ValueError, 'quote'):
            daily.reserve_reply(self.state, missing, NOW)
        package = self.reply_package(row)
        wrong = daily.record_sale(self.state, 'enquiry', self.enquiry(text='New price question',
            draft='The price is 1 IQD, delivery included.'), NOW)
        with self.assertRaisesRegex(ValueError, 'price'):
            daily.reserve_reply(self.state, {**package, 'text': wrong['draft']}, NOW)
        row = daily.record_sale(self.state, 'enquiry', self.enquiry(text='New price question',
            draft='The price is 6,353,999 IQD.'), NOW)
        with self.assertRaisesRegex(ValueError, 'quote'):
            daily.reserve_reply(self.state, {**package, 'quote_evidence_sha256': 'changed'}, NOW)
        receipt = Path(package['quote_evidence_path'])
        original = receipt.read_bytes()
        stale = json.loads(original)
        stale['observed_at'] = '2026-12-01T09:00:00+00:00'
        daily.atomic_json(receipt, stale)
        with self.assertRaisesRegex(ValueError, 'quote'):
            daily.reserve_reply(self.state, {**package, 'quote_evidence_sha256': daily.sha256(receipt)}, NOW)
        receipt.write_bytes(original)
        self.product['source_observation']['selected_source_price']['amount'] = '100000'
        self.save()
        with self.assertRaisesRegex(ValueError, 'quote'):
            daily.reserve_reply(self.state, package, NOW)
        self.product['source_observation']['availability'] = 'out_of_stock'
        self.save()
        with self.assertRaisesRegex(ValueError, 'stock|quote'):
            daily.reserve_reply(self.state, package, NOW)
        self.product['source_observation'].update(availability='in_stock', observed_at='2026-12-01T09:00:00+00:00')
        self.save()
        with self.assertRaisesRegex(ValueError, 'fresh|quote'):
            daily.reserve_reply(self.state, package, NOW)
        self.product['source_observation']['observed_at'] = STAMP
        self.save()
        row = daily.record_sale(self.state, 'enquiry', self.enquiry(text='New price question',
            draft='The price is 120,000 IQD.'), NOW)
        self.assertEqual(daily.reserve_reply(self.state, self.reply_package(row), NOW)['status'], 'uncertain')

    def test_quoted_money_uses_verified_amount_in_english_arabic_and_sorani(self):
        price = {'amount': '6353999', 'currency': 'IQD', 'delivery_included': True}
        for text in ['The price is 6,353,999 IQD.', 'السعر ٦٬٣٥٣٬٩٩٩ دينار.',
                     'نرخ: ٦٬٣٥٣٬٩٩٩ دینار، گەیاندن لەخۆدەگرێت.', 'IQD 6,353,999',
                     '٦٬٣٥٣٬٩٩٩ دینارە.', '٦٬٣٥٣٬٩٩٩ دیناری عێراقییە.']:
            daily.verify_reply_price(text, price)
        for text in ['1 IQD', 'IQD 1', '١ دینار', '١ دینارە', '١ دیناری عێراقییە', '6353999 USD',
                     '6,353,999 IQD, or 1 IQD for you.']:
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, 'price'):
                daily.verify_reply_price(text, price)

    def inbox_report(self, classification='unknown', preview='بە چەند'):
        return {'observed_at': STAMP, 'coverage': {channel: {'status': 'checked', 'visible_rows': [
            {'participant': 'Owner test', 'preview': preview, 'latest': 'Today', 'classification': 'non_enquiry' if channel == 'instagram' and classification == 'owner test' else classification}],
            'list_text': 'Owner test\n' + preview + '\nToday', 'evidence': 'fixture',
            'route_url': 'https://business.facebook.com/latest/inbox/' + route}
            for channel, route in [('messenger', 'messenger'), ('instagram', 'instagram_direct')]},
            'counts': {'relevant_enquiries': 0, 'drafts': 0, 'sent': 0}}

    def test_unknown_inbox_rows_cannot_be_reported_as_zero_enquiries(self):
        report = self.inbox_report()
        with self.assertRaisesRegex(ValueError, 'unknown|unclassified'):
            daily.save_inbox_report(self.state, report, NOW)
        report['counts']['relevant_enquiries'] = None
        self.assertEqual(daily.save_inbox_report(self.state, report, NOW), report)

    def test_excluded_owner_timestamp_does_not_hide_a_real_customer_count(self):
        self.enable_verified_replies()
        report = self.inbox_report('owner test')
        report['inspected_threads'] = [{'channel': 'facebook', 'thread_id': 'thread1',
            'latest_inbound_text': 'بە چەند', 'latest_inbound_at': None}]
        report['coverage']['instagram']['visible_rows'][0].update(participant='Customer',
            classification='fresh potential enquiry')
        report['coverage']['instagram']['list_text'] = 'Customer\nبە چەند\nToday'
        report['counts']['relevant_enquiries'] = 1
        before = (self.state/'sales.json').read_bytes()
        self.assertEqual(daily.save_inbox_report(self.state, report, NOW), report)
        self.assertEqual((self.state/'sales.json').read_bytes(), before)
        report['counts']['relevant_enquiries'] = 0
        with self.assertRaisesRegex(ValueError, 'count|classification'):
            daily.save_inbox_report(self.state, report, NOW)

    def test_unknown_prose_and_unverified_test_labels_cannot_report_zero(self):
        for label in ['unknown; attachment needs review', 'owner test', 'Unclear: missing context']:
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, 'unknown|unclassified|Unclassified'):
                daily.save_inbox_report(self.state, self.inbox_report(label), NOW)

    def test_owner_test_new_preview_requires_inspection_without_counting_a_lead(self):
        self.enable_verified_replies()
        report = self.inbox_report('owner test')
        with self.assertRaisesRegex(ValueError, 'owner.*inspect|inspect.*owner'):
            daily.save_inbox_report(self.state, report, NOW)
        daily.record_sale(self.state, 'enquiry', self.enquiry(text='بە چەند', product_id=None,
            draft=None, next_action='Fresh incoming owner-test question recorded; sending remains guarded'), NOW)
        with self.assertRaisesRegex(ValueError, 'inspect.*owner'):
            daily.save_inbox_report(self.state, report, NOW)
        report['inspected_threads'] = [{'channel': 'facebook', 'thread_id': 'thread1',
            'latest_inbound_text': 'بە چەند', 'latest_inbound_at': STAMP}]
        self.assertEqual(daily.save_inbox_report(self.state, report, NOW), report)
        self.assertEqual(daily.sales_summary(daily.load(self.state / 'sales.json'))['product_enquiries'], 0)
        report['inspected_threads'][0]['latest_inbound_at'] = None
        self.assertEqual(daily.save_inbox_report(self.state, report, NOW), report)

    def test_customer_context_supplies_latest_owner_turn_without_exposing_it_to_publisher(self):
        self.enable_verified_replies()
        self.workflow['daily']['script'] = str(Path(daily.__file__))
        self.save_workflow()
        context = employee_context(self.state, 'customer_care')
        self.assertEqual(context['owner_test_conversation']['thread_id'], 'thread1')
        self.assertEqual(context['owner_test_conversation']['text'], 'SAMAN TEST hello')
        self.assertNotIn('owner_test_conversation', employee_context(self.state, 'publisher'))

    def test_new_incoming_turn_cannot_release_an_uncertain_reply(self):
        self.enable_verified_replies()
        row = daily.record_sale(self.state, 'enquiry', self.enquiry(text='First new turn',
            product_id=None, draft='Which product do you mean?'), NOW)
        daily.reserve_reply(self.state, self.reply_package(row), NOW)
        changed = daily.record_sale(self.state, 'enquiry', self.enquiry(text='Another incoming turn',
            product_id=None, draft='Which product do you mean?'), NOW)
        with self.assertRaisesRegex(ValueError, 'uncertain'):
            daily.reserve_reply(self.state, self.reply_package(changed), NOW)

    def test_correcting_current_draft_can_restore_a_prior_version_without_reopening_old_inbound(self):
        event = self.enquiry(draft='Correct draft')
        daily.record_sale(self.state, 'enquiry', event, NOW)
        daily.record_sale(self.state, 'enquiry', {**event, 'draft': 'Wrong draft'}, NOW)
        restored = daily.record_sale(self.state, 'enquiry', event, NOW)
        self.assertEqual(restored['draft'], 'Correct draft')
        newer = daily.record_sale(self.state, 'enquiry', {**event, 'text': 'New incoming question'}, NOW)
        again = daily.record_sale(self.state, 'enquiry', event, NOW)
        self.assertEqual(again['inbound_fingerprint'], newer['inbound_fingerprint'])
        self.assertEqual(again['text'], 'New incoming question')

    def time_capture(self, row, tooltip=None, observed_at=STAMP):
        return {key: row[key] for key in ['channel', 'thread_id', 'source_url', 'text']} | {
            'url_before': row['source_url'], 'url_after': row['source_url'],
            'tooltip_text': tooltip or row['message_at'], 'method': 'message_hover', 'observed_at': observed_at}

    def test_message_tooltip_time_uses_same_thread_anchor_and_not_seen_markers(self):
        now = datetime(2026, 12, 16, 13, tzinfo=timezone.utc)
        row = daily.record_sale(self.state, 'enquiry', self.enquiry(text='Previous price question',
            message_at='2026-12-15T09:18:00+00:00', observed_at=now.isoformat(), product_id=None), now)
        capture = self.time_capture({**row, 'text': 'بە چەند'}, 'Tuesday 13:24', now.isoformat())
        result = daily.incoming_time(self.state, capture, now)
        self.assertEqual(result['message_at'], '2026-12-15T10:24:00+00:00')
        self.assertTrue(Path(result['incoming_time_evidence_path']).is_file())
        for changes in [{'method': 'seen_marker'}, {'url_after': capture['url_after'].replace('thread1', 'other')},
                        {'tooltip_text': 'Seen by Smart Technology at Tue 13:24'}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                daily.incoming_time(self.state, {**capture, **changes}, now)

    def test_message_time_handles_explicit_dates_relative_days_and_ambiguous_weekdays(self):
        now = datetime(2026, 12, 16, 13, tzinfo=timezone.utc)
        row = self.enquiry(product_id=None)
        for label, expected in [('Today 13:24', '2026-12-16T10:24:00+00:00'),
                                ('Yesterday 13:24', '2026-12-15T10:24:00+00:00'),
                                ('18 August 2025, 12:53', '2025-08-18T09:53:00+00:00'),
                                ('2026-12-16T15:00:00+03:00', '2026-12-16T12:00:00+00:00')]:
            result = daily.incoming_time(self.state, self.time_capture(row, label, now.isoformat()), now)
            self.assertEqual(result['message_at'], expected)
        with self.assertRaisesRegex(ValueError, 'ambiguous|anchor'):
            daily.incoming_time(self.state, self.time_capture(row, 'Tuesday 13:24', now.isoformat()), now)
        daily.record_sale(self.state, 'enquiry', self.enquiry(message_at='2026-11-01T09:00:00+00:00',
            observed_at=now.isoformat(), product_id=None), now)
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            daily.incoming_time(self.state, self.time_capture(row, 'Tuesday 13:24', now.isoformat()), now)

    def test_owner_authorized_untested_channel_does_not_forge_pilot_or_retry_uncertain_first_send(self):
        event = self.enquiry(channel='instagram', thread_id='ig1', product_id=None, draft='سڵاو، چۆن یارمەتیت بدەم؟',
            source_url='https://business.facebook.com/latest/inbox/instagram_direct?asset_id=123&selected_item_id=ig1')
        row = daily.record_sale(self.state, 'enquiry', event, NOW)
        with self.assertRaisesRegex(ValueError, 'pilot|authorization'):
            daily.reserve_reply(self.state, self.reply_package(row), NOW)
        self.workflow['inbox'].update(mode='reply_verified', reply_authorizations={'instagram': {
            'owner_approved': True, 'status': 'owner_authorized_untested', 'authorized_at': STAMP,
            'authorization': 'Owner explicitly requested replies to real incoming Instagram messages instead of a pilot.'}})
        self.save_workflow()
        first = daily.reserve_reply(self.state, self.reply_package(row), NOW)
        self.assertEqual(first['authorization_basis'], 'owner_authorized_untested')
        event2 = {**event, 'thread_id': 'ig2', 'source_url': event['source_url'].replace('ig1', 'ig2')}
        row2 = daily.record_sale(self.state, 'enquiry', event2, NOW)
        with self.assertRaisesRegex(ValueError, 'first.*reply|uncertain'):
            daily.reserve_reply(self.state, self.reply_package(row2), NOW)
        daily.reply_result(self.state, first['id'], {**event, 'status': 'sent', 'verified': True,
            'text': first['text']}, NOW)
        self.assertEqual(daily.reserve_reply(self.state, self.reply_package(row2), NOW)['status'], 'uncertain')
        self.assertNotIn('instagram', daily.load(self.state / 'workflow.json')['inbox'].get('reply_pilots', {}))

    def test_reply_requires_unchanged_time_evidence_for_the_exact_incoming(self):
        self.enable_verified_replies()
        row = daily.record_sale(self.state, 'enquiry', self.enquiry(text='New incoming question',
            product_id=None, draft='کام بەرهەمت مەبەستە؟'), NOW)
        package = self.reply_package(row)
        with self.assertRaisesRegex(ValueError, 'incoming-time'):
            daily.reserve_reply(self.state, {k: v for k, v in package.items() if not k.startswith('incoming_time_')}, NOW)
        with self.assertRaisesRegex(ValueError, 'incoming-time'):
            daily.reserve_reply(self.state, {**package, 'incoming_time_evidence_sha256': 'changed'}, NOW)
        proof = Path(package['incoming_time_evidence_path'])
        original = proof.read_bytes()
        altered = json.loads(original)
        altered['message_at'] = '2026-12-12T08:59:00+00:00'
        daily.atomic_json(proof, altered)
        with self.assertRaisesRegex(ValueError, 'Incoming-time'):
            daily.reserve_reply(self.state, {**package, 'incoming_time_evidence_sha256': daily.sha256(proof)}, NOW)
        proof.write_bytes(original)
        self.assertEqual(daily.reserve_reply(self.state, package, NOW)['status'], 'uncertain')

    def test_sorani_fixture_multi_turn_reply_keeps_history_and_never_resends(self):
        fixture = json.loads((Path(__file__).parent / 'sorani-reply-cases.json').read_text())
        self.product['source_observation']['selected_source_price']['amount'] = '1000000'
        self.save()
        self.enable_verified_replies()
        for text, draft, at in [('نرخی ئەم iMac M4 چەندە؟',
                'نرخەکەی 1,200,000 دینارە، گەیاندنیش لەخۆدەگرێت.', '2026-12-12T08:58:00+00:00'),
                ('ڕامەکەی چەندە؟', 'ڕامی 16 GBە.', '2026-12-12T08:59:00+00:00')]:
            event = self.enquiry(text=text, draft=draft, message_at=at)
            row = daily.record_sale(self.state, 'enquiry', event, NOW)
            package = self.reply_package(row)
            reply = daily.reserve_reply(self.state, package, NOW)
            daily.reply_result(self.state, reply['id'], {**event, 'status': 'sent', 'verified': True,
                'text': draft}, NOW)
            with self.assertRaisesRegex(ValueError, 'already'):
                daily.reserve_reply(self.state, package, NOW)
        self.assertEqual(len(daily.load(self.state / 'sales.json')['enquiries'][0]['reply_intents']), 3)
        self.assertEqual(fixture['product']['sale_price']['amount'], '1200000')

    def test_opt_out_without_a_product_enquiry_does_not_inflate_the_funnel(self):
        daily.record_sale(self.state, 'enquiry', self.enquiry(text='Do not message me',
            product_id=None, stage='closed', next_action='No further contact', draft=None), NOW)
        self.assertEqual(daily.plan(self.state, NOW)['sales_summary']['product_enquiries'], 0)

    def test_uncertain_missing_remote_post_is_not_assumed_failed_or_free(self):
        first = daily.reserve(self.state, self.package, NOW)
        daily.reconcile(self.state, {'posts': []}, NOW)
        self.assertEqual(daily.read_ledger(self.state)['intents'][0]['status'], 'uncertain')
        self.assertEqual(daily.plan(self.state, NOW)['allowance_today'], 6)
        self.assertEqual(first['status'], 'uncertain')


if __name__ == '__main__':
    unittest.main()
