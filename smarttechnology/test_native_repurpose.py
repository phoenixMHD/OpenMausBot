import json
import struct
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone

import daily_products as daily
import native_repurpose as native


NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)


class NativeRepurposeTests(unittest.TestCase):
    def test_marketplace_daily_capacity_counts_uncertain_and_failed_without_counting_feeds(self):
        self.workflow['repurpose']['routes']['facebook_marketplace'] = {'daily_limit': 2}
        rows = [{'route': 'facebook_marketplace', 'product_id': str(i), 'status': status,
                 'created_at': NOW.isoformat()} for i, status in enumerate(['uncertain', 'failed', 'held'])]
        rows.append({**rows[0], 'route': 'facebook_story', 'product_id': 'other'})
        self.assertEqual(native.marketplace_remaining(self.workflow, {'intents': rows}, NOW), 0)
        self.assertEqual(native.marketplace_remaining(self.workflow, {'intents': rows}, NOW.replace(day=13)), 2)
        boundary = {'intents': [{**rows[0], 'created_at': '2026-12-12T22:00:00+00:00'}]}
        self.assertEqual(native.marketplace_remaining(self.workflow, boundary, NOW.replace(day=13)), 1)
        self.workflow['repurpose']['routes']['facebook_marketplace']['daily_limit'] = 0
        self.assertIsNone(native.marketplace_remaining(self.workflow, {'intents': []}, NOW))

    def test_marketplace_supplier_allocation_is_independent(self):
        self.workflow['supplier_daily_targets']={'jibalzone':1,'ecity':1}
        self.workflow['repurpose']['routes']['facebook_marketplace']={'daily_limit':2}
        self.product['source_observation']['url']='https://www.jibalzone.com/ku/product/laptop'
        self.save()
        ledger=daily.read_ledger(self.state)
        product_id=self.product['id']
        ledger['intents'].append({'id':'already-listed','network':'facebook','route':'facebook_marketplace','format':'marketplace','product_id':product_id,'status':'uncertain','created_at':NOW.isoformat()})
        daily.atomic_json(self.state/'daily-ledger.json',ledger)
        left=native.plan(self.state,NOW)['remaining_by_supplier']
        self.assertEqual(left.get('jibalzone'),0)
        self.assertEqual(left.get('ecity'),1)

    def test_stale_native_snapshot_requires_refresh_without_authorizing_a_send(self):
        self.accounts['facebook_story']['observed_at'] = '2000-01-01T00:00:00+00:00'
        self.save()
        result = native.plan(self.state, NOW)
        self.assertEqual(result['refresh_required_routes'], ['facebook_story'])
        with self.assertRaisesRegex(ValueError, 'fresh'):
            native.reserve(self.state, self.package, NOW)

    def test_personal_marketplace_account_does_not_relax_publication_urls(self):
        url = 'https://www.facebook.com/profile.php?id=123'
        def hold(candidate):
            self.workflow['repurpose']['routes']['facebook_marketplace'] = {
                'enabled': True, 'account_url': candidate}
            accounts = {'facebook_marketplace': {
                **self.accounts['facebook_story'], 'account_url': candidate}}
            return native.route_hold(self.workflow, accounts, 'facebook_marketplace', NOW)
        self.assertIsNone(hold(url))
        for bad in [url+'&id=456', url+'&redirect=x', url.replace('123','abc'),
                    url.replace('123','0'), url+'#other', url.replace('https:','http:'),
                    url.replace('www.facebook.com','www.facebook.com.evil.test'),
                    url.replace('www.facebook.com','user@www.facebook.com')]:
            with self.subTest(url=bad): self.assertIsNotNone(hold(bad))
        self.assertFalse(native.native_url(url, 'facebook', 'marketplace'))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state = Path(temp.name)
        self.image = self.state / 'story.png'
        self.image.write_bytes(b'\x89PNG\r\n\x1a\n' + b'\x00\x00\x00\rIHDR' + struct.pack('>II', 1080, 1920))
        self.cutout = self.state/'cutout.png'; self.cutout.write_bytes(b'fixture-transparent-cutout')
        self.product = {'id': 'p1', 'source_observation': {'sku': 'SKU1', 'title': 'Laptop',
            'observed_at': NOW.isoformat(), 'availability': 'in_stock', 'condition': 'new',
            'holds': [], 'selected_source_price': {'amount': '100000', 'currency': 'IQD'}}}
        self.workflow = {'asset_reuse_permission': {'status': 'owner_confirmed'},
            'pricing': {'automation_rules': [{'currency': 'IQD', 'min_source_price': '100000',
                'markup_percent': '20', 'delivery_included': True, 'owner_approved': True}]},
            'repurpose': {'enabled': True, 'routes': {'facebook_story': {'enabled': True,
                'account_url': 'https://www.facebook.com/example/', 'pilot_authorized': True,
                'pilot': {'passed': True, 'native_url': 'https://facebook.com/stories/1/2/'}}}}}
        self.accounts = {'facebook_story': {'account_url': 'https://www.facebook.com/example/',
            'identity_verified': True, 'eligible': True, 'observed_at': NOW.isoformat(), 'evidence': 'Native Page Story composer'}}
        self.parent = {'id': 'feed1', 'product_id': 'p1', 'sku': 'SKU1', 'network': 'facebook', 'format': 'feed',
            'media_path':str(self.image),'media_review':{'passed':True,'sha256':daily.sha256(self.image),'render_receipt':self.render_receipt()},
            'status': 'published', 'scheduled_at': NOW.isoformat(),
            'history': [{'provider': {'native_url': 'https://facebook.com/example/posts/1'}}]}
        self.package = {'product_id': 'p1', 'route': 'facebook_story', 'parent_intent_id': 'feed1',
            'source_fingerprint': daily.source_fingerprint(self.product['source_observation']),
            'sale_price': {'amount': '120000', 'currency': 'IQD', 'delivery_included': True},
            'media_path': str(self.image), 'media_review': {'passed': True, 'sha256': daily.sha256(self.image), 'render_receipt': self.render_receipt()},
            'caption': 'Verified introduction'}
        self.save()
        daily.atomic_json(self.state / 'daily-ledger.json', {'schema_version': 1, 'intents': [self.parent]})

    def render_receipt(self):
        return {'background_removed':True,'transparent_fraction':0.3,
            'cutout_path':str(self.cutout),'cutout_sha256':daily.sha256(self.cutout),
            'media_sha256':daily.sha256(self.image)}

    def test_review_manifest_binds_current_source_and_exact_published_parent(self):
        source=self.state/'current-source.jpg';source.write_bytes(b'current-product-source')
        self.product['source_observation']['local_image']=str(source);self.save()
        self.workflow['repurpose']['routes']['facebook_marketplace']={'enabled':True,'daily_limit':20}
        self.save()
        job=next(j for j in native.plan(self.state,NOW)['jobs'] if j['route']=='facebook_marketplace')
        self.assertEqual(job['review_files']['source'],str(source.resolve()))
        self.assertEqual(job['review_files']['source_sha256'],daily.sha256(source))
        self.assertEqual(job['review_files']['poster'],str(self.image.resolve()))
        self.assertEqual(job['review_files']['cutout'],str(self.cutout.resolve()))
        self.assertEqual(job['parent_intent_id'],self.parent['id'])
        self.assertEqual(len(daily.read_ledger(self.state)['intents']),1)

    def save(self):
        for name, value in [('workflow', self.workflow), ('native-accounts', self.accounts), ('products', {'products': {'p1': self.product}})]:
            daily.atomic_json(self.state / (name + '.json'), value)

    def test_native_story_is_separate_from_feed_and_does_not_consume_metricool_slots(self):
        self.package['scheduled_at'] = NOW.isoformat()
        row = native.reserve(self.state, self.package, NOW)
        self.assertEqual(row['transport'], 'browser')
        self.assertEqual(row['status'], 'uncertain')
        snapshot = {'quota': {'month': '2026-12', 'limit': 20, 'published': 1, 'evidence': 'Fresh planner'}}
        self.assertEqual(daily.allowance(snapshot, daily.read_ledger(self.state), NOW), 6)
        with self.assertRaisesRegex(ValueError, 'already has'):
            native.reserve(self.state, self.package, NOW)
        self.assertEqual(daily.read_ledger(self.state)['intents'][0], self.parent)

    def test_published_parent_fresh_identity_and_approved_pilot_are_required(self):
        for field, value, message in [('status', 'scheduled', 'published feed'), ('network', 'instagram', 'published feed')]:
            changed = {**self.parent, field: value}
            daily.atomic_json(self.state / 'daily-ledger.json', {'schema_version': 1, 'intents': [changed]})
            with self.assertRaisesRegex(ValueError, message): native.reserve(self.state, self.package, NOW)
        daily.atomic_json(self.state / 'daily-ledger.json', {'schema_version': 1, 'intents': [self.parent]})
        self.accounts['facebook_story']['observed_at'] = '2026-12-11T12:00:00+00:00'
        self.save()
        with self.assertRaisesRegex(ValueError, 'fresh'): native.reserve(self.state, self.package, NOW)
        self.accounts['facebook_story']['observed_at'] = NOW.isoformat()
        self.workflow['repurpose']['routes']['facebook_story']['pilot']['passed'] = False
        self.save()
        with self.assertRaisesRegex(ValueError, 'pilot'): native.reserve(self.state, self.package, NOW)
        self.assertEqual(native.reserve(self.state, self.package, NOW, pilot=True)['pilot'], True)

    def test_wrong_story_dimensions_changed_price_or_media_are_held(self):
        self.image.write_bytes(self.image.read_bytes()[:20] + struct.pack('>I', 1350))
        self.package['media_review']['sha256'] = daily.sha256(self.image)
        self.package['media_review']['render_receipt'] = self.render_receipt()
        with self.assertRaisesRegex(ValueError, '1080'): native.reserve(self.state, self.package, NOW)
        self.image.write_bytes(self.image.read_bytes()[:20] + struct.pack('>I', 1920))
        self.package['media_review']['sha256'] = daily.sha256(self.image)
        self.package['media_review']['render_receipt'] = self.render_receipt()
        self.package['sale_price']['amount'] = '110000'
        with self.assertRaisesRegex(ValueError, 'price'): native.reserve(self.state, self.package, NOW)
        self.package['sale_price']['amount'] = '120000'
        self.image.write_bytes(self.image.read_bytes() + b'changed')
        with self.assertRaisesRegex(ValueError, 'reviewed media'): native.reserve(self.state, self.package, NOW)

    def test_unknown_send_stays_reserved_and_native_proof_is_required(self):
        row = native.reserve(self.state, self.package, NOW)
        native.record_result(self.state, row['id'], {'status': 'uncertain', 'detail': 'Connection dropped'}, NOW)
        with self.assertRaisesRegex(ValueError, 'already has'): native.reserve(self.state, self.package, NOW)
        receipt = {'status': 'published', 'native_url': 'https://facebook.com/stories/1/2/',
            'account_url': 'https://www.facebook.com/example/', 'verified': True,
            'evidence_path': str(self.image), 'evidence_sha256': daily.sha256(self.image)}
        with self.assertRaisesRegex(ValueError, 'native URL'):
            native.record_result(self.state, row['id'], {**receipt, 'native_url': 'https://example.com/stories/1/2'}, NOW)
        with self.assertRaisesRegex(ValueError, 'evidence'):
            native.record_result(self.state, row['id'], {**receipt, 'evidence_sha256': 'changed'}, NOW)
        result = native.record_result(self.state, row['id'], receipt, NOW)
        self.assertEqual(result['status'], 'published')
        self.assertEqual(result['native_url'], receipt['native_url'])

    def test_stories_accept_exact_meta_publication_records_only(self):
        url = ('https://business.facebook.com/latest/insights/object_insights/'
               '?asset_id=123&business_id=456&content_id=789&nav_ref=story')
        self.assertTrue(native.native_url(url, 'instagram', 'story'))
        for bad in [url.replace('business.facebook.com', 'business.facebook.com.evil.test'),
                    url.replace('https:', 'http:'), url.replace('content_id=789', 'content_id='),
                    url + '&content_id=999', url + '&redirect=https://example.com',
                    url.replace('asset_id=123', 'asset_id=abc'), url + '#other',
                    url.replace('business.facebook.com', 'user@business.facebook.com')]:
            with self.subTest(url=bad):
                self.assertFalse(native.native_url(bad, 'instagram', 'story'))
        self.assertFalse(native.native_url(url, 'instagram'))
        self.assertTrue(native.native_url(url, 'facebook', 'story'))
        self.assertFalse(native.native_url(url, 'facebook', 'marketplace'))

    def test_meta_story_reconciliation_preserves_history_and_evidence_checks(self):
        row = native.reserve(self.state, self.package, NOW)
        ledger = daily.read_ledger(self.state)
        ledger['intents'][-1].update(network='instagram', route='instagram_story',
                                   account_url='https://instagram.com/example/')
        daily.atomic_json(self.state / 'daily-ledger.json', ledger)
        prior_history = list(ledger['intents'][-1]['history'])
        receipt = {'status': 'published', 'native_url':
            'https://business.facebook.com/latest/insights/object_insights/?asset_id=123&business_id=456&content_id=789',
            'account_url': 'https://instagram.com/example/', 'verified': True,
            'evidence_path': str(self.image), 'evidence_sha256': daily.sha256(self.image)}
        with self.assertRaisesRegex(ValueError, 'evidence'):
            native.record_result(self.state, row['id'], {**receipt, 'verified': False}, NOW)
        result = native.record_result(self.state, row['id'], receipt, NOW)
        self.assertEqual(result['status'], 'published')
        self.assertEqual(result['history'][:len(prior_history)], prior_history)
        self.assertEqual(daily.read_ledger(self.state)['intents'][0], self.parent)
        self.assertEqual(len(daily.read_ledger(self.state)['intents']), 2)

    def test_marketplace_requires_approved_account_category_location_and_source_condition(self):
        self.package['route'] = 'facebook_marketplace'
        self.workflow['repurpose']['routes']['facebook_marketplace'] = {'enabled': True, 'pilot_authorized': True, 'daily_limit': 1,
            'account_url': 'https://facebook.com/example/', 'location': 'Owner verified city'}
        self.accounts['facebook_marketplace'] = {**self.accounts['facebook_story'], 'account_url': 'https://facebook.com/example/'}
        self.save()
        with self.assertRaisesRegex(ValueError, 'listing'): native.reserve(self.state, self.package, NOW, pilot=True)
        self.package['listing'] = {'title': 'Laptop', 'condition': 'new', 'category': 'Laptops',
            'location': 'Owner verified city', 'description': 'Source-verified laptop; contact the business to order.'}
        self.package['listing']['location'] = 'Guessed location'
        with self.assertRaisesRegex(ValueError, 'listing'): native.reserve(self.state, self.package, NOW, pilot=True)
        self.package['listing']['location'] = 'Owner verified city'
        wrong_parent={**self.parent,'media_review':{**self.parent['media_review'],'sha256':'another-reviewed-product'}}
        daily.atomic_json(self.state/'daily-ledger.json',{'schema_version':1,'intents':[wrong_parent]})
        with self.assertRaisesRegex(ValueError,'published feed image'):
            native.reserve(self.state,self.package,NOW,pilot=True)
        self.assertEqual(len(daily.read_ledger(self.state)['intents']),1)
        daily.atomic_json(self.state/'daily-ledger.json',{'schema_version':1,'intents':[self.parent]})
        self.assertEqual(native.reserve(self.state, self.package, NOW, pilot=True)['format'], 'marketplace')
        before = (self.state/'daily-ledger.json').read_bytes()
        with self.assertRaisesRegex(ValueError, 'daily capacity'):
            native.reserve(self.state, self.package, NOW, pilot=True)
        self.assertEqual((self.state/'daily-ledger.json').read_bytes(), before)
        self.accounts['facebook_marketplace']['observed_at'] = NOW.replace(day=13).isoformat()
        self.save()
        with self.assertRaisesRegex(ValueError, 'already has a native intent'):
            native.reserve(self.state, self.package, NOW.replace(day=13), pilot=True)

    def test_pending_jobs_exclude_existing_uncertain_stories_and_blocked_routes(self):
        row = native.reserve(self.state, self.package, NOW)
        report = native.plan(self.state, NOW)
        self.assertEqual(report['pending_jobs'], [])
        self.assertEqual(report['jobs'][0]['status'], 'uncertain')
        self.workflow['repurpose']['routes']['facebook_marketplace'] = {
            'enabled': True, 'hold': 'Page cannot sell on Marketplace'}
        self.save()
        self.assertEqual(native.plan(self.state, NOW)['pending_jobs'], [])
        self.assertEqual(daily.read_ledger(self.state)['intents'][-1]['id'], row['id'])

    def test_plan_lists_missing_destinations_without_spending_or_publishing(self):
        report = native.plan(self.state, NOW)
        self.assertEqual(report['jobs'][0]['parent_intent_id'], 'feed1')
        self.assertEqual(report['jobs'][0]['route'], 'facebook_story')
        self.assertEqual(len(daily.read_ledger(self.state)['intents']), 1)

    def test_planned_candidate_is_explicitly_unsubmitted_not_a_send_intent(self):
        job=next(j for j in native.plan(self.state,NOW)['jobs'] if j['route']=='facebook_marketplace')
        self.assertIsNone(job['existing_intent_id'])
        self.assertEqual(job['submission_state'],'not_submitted')
        self.assertEqual(job['next_action'],'prepare_review_and_reserve')

    def test_existing_uncertain_or_legacy_pending_intent_never_becomes_a_new_candidate(self):
        self.workflow['repurpose']['routes']['facebook_marketplace']={'enabled':True,'daily_limit':20}
        self.save()
        for status in ['uncertain','pending']:
            ledger=daily.read_ledger(self.state)
            ledger['intents']=[r for r in ledger['intents'] if r.get('route')!='facebook_marketplace']
            ledger['intents'].append({'id':'existing-listing','product_id':self.product['id'],
                'network':'facebook','route':'facebook_marketplace','status':status,'created_at':NOW.isoformat()})
            daily.atomic_json(self.state/'daily-ledger.json',ledger)
            report=native.plan(self.state,NOW)
            job=next(j for j in report['jobs'] if j['route']=='facebook_marketplace')
            self.assertEqual(job['existing_intent_id'],'existing-listing')
            self.assertEqual(job['next_action'],'reconcile_only')
            self.assertFalse(any(j['route']=='facebook_marketplace' for j in report['pending_jobs']))


if __name__ == '__main__':
    unittest.main()
