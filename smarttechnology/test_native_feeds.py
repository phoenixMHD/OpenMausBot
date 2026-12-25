import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
import native_feeds as native
import daily_products as daily

NOW = datetime(2026, 12, 17, 9, tzinfo=timezone.utc)

class NativeFeedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name)
        self.workflow = {'platforms': ['facebook','instagram'], 'new_products_per_day': 10,
            'inbox': {'asset_id':'123','business_id':'456'},
            'asset_reuse_permission': {'status':'owner_confirmed'},
            'pricing': {'automation_rules':[{'owner_approved':True,'currency':'IQD','min_source_price':'100000','markup_percent':'20','delivery_included':True}]},
            'daily': {'enabled':True,'provider':'meta','meta':{'pilot_authorizations':{'facebook':{'owner_approved':True},'instagram':{'owner_approved':True}},
                'channel_pilots':{n:{'passed':True,'intent_id':'pilot-'+n,'native_url':('https://facebook.com/123/posts/999' if n=='facebook' else 'https://www.instagram.com/p/example/')} for n in ['facebook','instagram']}}}}
        self.products = {str(i):{'id':str(i),'source_observation':{'sku':'SKU'+str(i),'url':'https://www.jibalzone.com/ku/product/p'+str(i),
            'observed_at':NOW.isoformat(),'availability':'in_stock','condition':'new','holds':[],
            'selected_source_price':{'amount':'1000000','currency':'IQD'}}} for i in range(12)}
        self.image=self.state/'poster.png';self.image.write_bytes(b'reviewed-poster')
        self.cutout = self.state/'cutout.png'; self.cutout.write_bytes(b'fixture-transparent-cutout')
        self.snapshot={'observed_at':NOW.isoformat(),'asset_id':'123','business_id':'456','identity_verified':True,
            'source_url':'https://business.facebook.com/latest/planner?asset_id=123&business_id=456',
            'connections':['facebook','instagram'],'scheduling_available':True,'evidence':'Fixture selected Page and both destinations'}
        self.save()
        daily.atomic_json(self.state/'daily-ledger.json', {'schema_version':1,'intents':[{'id':'pilot-'+n,'provider':'meta','pilot':True,'network':n,'product_id':'pilot-'+n,'format':'feed','status':'published','native_url':self.workflow['daily']['meta']['channel_pilots'][n]['native_url'],'scheduled_at':'2026-12-16T12:00:00+03:00'} for n in ['facebook','instagram']]})
        native.save_snapshot(self.state,self.snapshot,NOW)
    def render_receipt(self):
        return {'background_removed':True,'transparent_fraction':0.3,
            'cutout_path':str(self.cutout),'cutout_sha256':daily.sha256(self.cutout),
            'media_sha256':daily.sha256(self.image)}

    def save(self):
        daily.atomic_json(self.state/'workflow.json',self.workflow)
        daily.atomic_json(self.state/'products.json',{'products':self.products})
    def package(self,i='0',network='facebook'):
        obs=self.products[i]['source_observation']
        return {'product_id':i,'network':network,'format':'feed','caption':'Verified product',
            'scheduled_at':'2026-12-17T12:25:00+03:00','media_path':str(self.image),
            'media_review':{'passed':True,'sha256':daily.sha256(self.image),'render_receipt':self.render_receipt()},
            'source_fingerprint':daily.source_fingerprint(obs),'sale_price':daily.sale_price(obs,self.workflow)}
    def test_ecity_accepts_its_scoped_price_without_false_cross_supplier_duplicates(self):
        self.workflow['new_products_per_day']=20
        self.workflow['supplier_daily_targets']={'jibalzone':10,'ecity':10}
        self.workflow['suppliers']={'ecity':{'enabled':True,'asset_reuse_permission':{'status':'owner_confirmed'}}}
        self.workflow['pricing']['automation_rules'].insert(0,{'supplier_id':'ecity','owner_approved':True,'currency':'IQD','min_source_price':'0','markup_percent':'20','delivery_included':False})
        self.products['11']['source_observation'].update(url='https://ecity-iq.com/p/board',sku='SKU0',supplier_id='ecity',selected_source_price={'amount':'15000','currency':'IQD'})
        self.save()
        ledger=daily.read_ledger(self.state);ledger['intents'].append({'id':'jibal-old','product_id':'0','sku':'SKU0','network':'facebook','status':'published','scheduled_at':NOW.isoformat()})
        daily.atomic_json(self.state/'daily-ledger.json',ledger)
        package=self.package('11');package['caption']='18,000 IQD. Free delivery'
        with self.assertRaisesRegex(ValueError,'Delivery is quoted separately'):native.reserve(self.state,package,NOW)
        package['caption']='18,000 IQD. Delivery quoted separately.'
        self.assertEqual(native.reserve(self.state,package,NOW)['sale_price']['delivery_included'],False)
        with self.assertRaisesRegex(ValueError,'already has a publication intent'):native.reserve(self.state,package,NOW)

    def test_each_supplier_keeps_its_own_daily_allocation(self):
        self.workflow['new_products_per_day']=20
        self.workflow['supplier_daily_targets']={'jibalzone':10,'ecity':10}
        self.products['11']['source_observation']['url']='https://ecity-iq.com/p/board'
        self.save()
        ledger=daily.read_ledger(self.state)
        ledger['intents'] += [{'id':'used'+str(i),'network':'facebook','product_id':str(i),'status':'scheduled','scheduled_at':NOW.isoformat()} for i in range(10)]
        daily.atomic_json(self.state/'daily-ledger.json',ledger)
        self.assertEqual(native.plan(self.state,NOW)['remaining_by_supplier']['facebook'],{'jibalzone':0,'ecity':10})
        with self.assertRaisesRegex(ValueError,'Supplier daily'):
            native.reserve(self.state,self.package('10'),NOW)

    def test_catch_up_batch_is_bounded_and_does_not_change_daily_capacity(self):
        self.workflow['daily']['max_products_per_slot']=3
        self.save()
        late=NOW.replace(hour=13)  # 16:00 Baghdad; three slots including this one remain.
        self.snapshot['observed_at']=late.isoformat()
        native.save_snapshot(self.state,self.snapshot,late)
        plan=native.plan(self.state,late)
        self.assertEqual(plan['product_pairs_this_slot'],3)
        self.assertEqual(plan['remaining_by_network'],{'facebook':10,'instagram':10})
        ledger=daily.read_ledger(self.state)
        ledger['intents'] += [{'id':str(i),'network':n,'product_id':str(i),'status':'scheduled','scheduled_at':late.isoformat()} for n in ['facebook','instagram'] for i in range(9)]
        daily.atomic_json(self.state/'daily-ledger.json',ledger)
        self.assertEqual(native.plan(self.state,late)['product_pairs_this_slot'],1)
        self.snapshot['observed_at']='2000-01-01T00:00:00+00:00'
        daily.atomic_json(self.state/'meta-publishing.json',self.snapshot)
        self.assertEqual(native.plan(self.state,late)['product_pairs_this_slot'],0)
        self.assertEqual(native.plan(self.state,late)['preparation_product_pairs_this_slot'],1)

    def test_old_opaque_artwork_approval_is_rejected_without_reserving(self):
        package = self.package()
        package['media_review'].pop('render_receipt', None)
        before = (self.state/'daily-ledger.json').read_bytes()
        with self.assertRaisesRegex(ValueError, 'background removal'):
            native.reserve(self.state, package, NOW)
        self.assertEqual((self.state/'daily-ledger.json').read_bytes(), before)

    def test_cutout_and_render_proof_cannot_be_changed_or_reused(self):
        package = self.package()
        proof = package['media_review']['render_receipt']
        for change in [{'background_removed':False},{'transparent_fraction':0},{'media_sha256':'wrong'},{'cutout_sha256':'wrong'}]:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError,'background removal'):
                daily.validate_background_removal(self.state,self.image,{**package['media_review'],'render_receipt':{**proof,**change}})
        self.cutout.write_bytes(b'changed-mask')
        with self.assertRaisesRegex(ValueError,'background removal'):
            daily.validate_background_removal(self.state,self.image,package['media_review'])

    def test_owner_withdrawal_preserves_history_and_permanent_duplicate_block(self):
        intent=native.reserve(self.state,self.package(),NOW)
        proof={k:intent[k] for k in ['network','product_id','caption','scheduled_at']}
        proof.update(status='withdrawn',verified=True,observed_at=NOW.isoformat(),asset_id='123',business_id='456',
            source_url=self.snapshot['source_url'],matching_records=1,media_sha256=intent['media_review']['sha256'],
            native_url='https://facebook.com/123/posts/789',owner_requested=True,removed=True,removal_method='recycle_bin')
        path=self.state/'withdrawal.json';daily.atomic_json(path,proof)
        receipt={'status':'withdrawn','evidence_path':str(path),'evidence_sha256':daily.sha256(path)}
        result=native.result(self.state,intent['id'],receipt,NOW)
        self.assertEqual(result['status'],'withdrawn')
        self.assertEqual(native.remaining(self.state,NOW)['facebook'],10)
        self.assertEqual(native.result(self.state,intent['id'],{**receipt,'status':'published'},NOW)['status'],'withdrawn')
        self.assertEqual(result['history'][0],intent['history'][0])
        with self.assertRaisesRegex(ValueError,'already'):native.reserve(self.state,self.package(),NOW)

    def test_owner_can_authorize_one_new_product_pilot_after_withdrawal_without_erasing_history(self):
        daily.atomic_json(self.state/'daily-ledger.json',{'schema_version':1,'intents':[]})
        first=native.reserve(self.state,self.package(),NOW,pilot=True)
        auth=self.workflow['daily']['meta']['pilot_authorizations']['facebook']
        auth.update(replaces_intent_id=first['id'],authorized_at=NOW.isoformat())
        self.save()
        with self.assertRaisesRegex(ValueError,'unused'):native.reserve(self.state,self.package('1'),NOW,pilot=True)
        ledger=daily.read_ledger(self.state);ledger['intents'][0]['status']='withdrawn'
        daily.atomic_json(self.state/'daily-ledger.json',ledger)
        auth['authorized_at']='2026-12-16T09:00:00+00:00';self.save()
        with self.assertRaisesRegex(ValueError,'unused'):native.reserve(self.state,self.package('1'),NOW,pilot=True)
        auth['authorized_at']=NOW.isoformat();self.save()
        second=native.reserve(self.state,self.package('1'),NOW,pilot=True)
        self.assertEqual(second['pilot_replaces_intent_id'],first['id'])
        self.assertEqual(daily.read_ledger(self.state)['intents'][0],ledger['intents'][0])
        with self.assertRaisesRegex(ValueError,'unused'):native.reserve(self.state,self.package('2'),NOW,pilot=True)
        with self.assertRaisesRegex(ValueError,'already'):native.reserve(self.state,self.package(),NOW,pilot=True)

    def test_ten_distinct_products_per_network_and_stories_do_not_spend_feed_capacity(self):
        daily.atomic_json(self.state/'daily-ledger.json', {'schema_version':1,'intents':daily.read_ledger(self.state)['intents']+[{'id':'story','product_id':'story-product','network':'facebook','format':'story','status':'published','scheduled_at':'2026-12-17T12:00:00+03:00'}]})
        for i in range(10):
            for network in ['facebook','instagram']:native.reserve(self.state,self.package(str(i),network),NOW)
        with self.assertRaisesRegex(ValueError,'Daily'):native.reserve(self.state,self.package('10'),NOW)
        self.assertEqual(native.plan(self.state,NOW)['remaining_by_network'],{'facebook':0,'instagram':0})
        self.assertEqual(len(daily.read_ledger(self.state)['intents']),23)
    def test_shared_history_blocks_metricool_sku_alias_and_uncertain_restart(self):
        ledger={'schema_version':1,'intents':daily.read_ledger(self.state)['intents']+[{'id':'old','product_id':'old-id','sku':'SKU0','network':'facebook','format':'feed','status':'published','provider':'metricool','scheduled_at':'2026-12-10T12:25:00+03:00'}]}
        daily.atomic_json(self.state/'daily-ledger.json',ledger)
        with self.assertRaisesRegex(ValueError,'already'):native.reserve(self.state,self.package(),NOW)
        native.reserve(self.state,self.package('1'),NOW)
        with self.assertRaisesRegex(ValueError,'already'):native.reserve(self.state,self.package('1'),NOW)
        self.workflow['daily']['provider']='meta';self.save()
        with self.assertRaisesRegex(ValueError,'Meta'):daily.reserve(self.state,self.package('2'),NOW)
    def test_fresh_identity_media_price_pilot_and_window_remain_required(self):
        with self.assertRaises(ValueError):native.save_snapshot(self.state,{**self.snapshot,'asset_id':'other'},NOW)
        self.workflow['daily']['meta']['channel_pilots']={};self.save()
        daily.atomic_json(self.state/'daily-ledger.json', {'schema_version':1,'intents':[]})
        with self.assertRaisesRegex(ValueError,'pilot'):native.reserve(self.state,self.package(),NOW)
        intent=native.reserve(self.state,self.package(),NOW,pilot=True)
        with self.assertRaisesRegex(ValueError,'already|pilot'):native.reserve(self.state,self.package('1'),NOW,pilot=True)
        with self.assertRaisesRegex(ValueError,'evidence'):native.result(self.state,intent['id'],{'status':'published'},NOW)
        self.assertEqual(daily.read_ledger(self.state)['intents'][0]['status'],'uncertain')
    def test_existing_daily_cli_reports_the_selected_native_route_without_metricool_quota(self):
        result = subprocess.run([sys.executable, str(Path(daily.__file__)), 'plan', '--state', str(self.state)], capture_output=True, text=True, check=True)
        report = json.loads(result.stdout)
        self.assertEqual(report['provider'], 'meta')
        self.assertEqual(report['daily_product_target'], 10)
        self.assertEqual(report['remaining_by_network'], {'facebook':10,'instagram':10})

    def test_failed_scheduled_container_needs_actual_published_lookup_before_freeing_capacity(self):
        intent=native.reserve(self.state,self.package(),NOW)
        proof={k:intent[k] for k in ['network','product_id','caption','scheduled_at']}
        proof.update(status='failed',verified=True,observed_at=NOW.isoformat(),asset_id='123',business_id='456',
            source_url=self.snapshot['source_url'],matching_records=1,media_sha256=intent['media_review']['sha256'],failure='Scheduled container says failed')
        path=self.state/'wrapper-failure.json';daily.atomic_json(path,proof)
        receipt={'status':'failed','evidence_path':str(path),'evidence_sha256':daily.sha256(path)}
        with self.assertRaisesRegex(ValueError,'published'):native.result(self.state,intent['id'],receipt,NOW)
        self.assertEqual(native.remaining(self.state,NOW)['facebook'],9)
        self.assertEqual(next(r for r in daily.read_ledger(self.state)['intents'] if r['id']==intent['id'])['status'],'uncertain')

    def test_explicit_failure_allows_a_different_product_but_never_retries_the_failed_one(self):
        intent=native.reserve(self.state,self.package(),NOW)
        proof={k:intent[k] for k in ['network','product_id','caption','scheduled_at']}
        proof.update(status='failed',verified=True,observed_at=NOW.isoformat(),asset_id='123',business_id='456',
            source_url=self.snapshot['source_url'],matching_records=1,media_sha256=intent['media_review']['sha256'],failure='Native record explicitly rejected',published_lookup_completed=True,published_matches=0)
        path=self.state/'failure.json';daily.atomic_json(path,proof)
        native.result(self.state,intent['id'],{'status':'failed','evidence_path':str(path),'evidence_sha256':daily.sha256(path)},NOW)
        self.assertEqual(native.remaining(self.state,NOW)['facebook'],10)
        with self.assertRaisesRegex(ValueError,'already'):native.reserve(self.state,self.package(),NOW)
        self.assertEqual(native.reserve(self.state,self.package('1'),NOW)['status'],'uncertain')

    def test_changed_price_media_stale_account_and_schedule_are_blocked_without_intents(self):
        before = (self.state/'daily-ledger.json').read_bytes()
        for change in [
            {'sale_price': {'amount':'1','currency':'IQD','delivery_included':True}},
            {'media_review': {'passed':True,'sha256':'wrong'}},
            {'scheduled_at':'2026-12-17T12:05:00+03:00'},
            {'scheduled_at':'2026-12-18T12:25:00+03:00'}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                native.reserve(self.state,{**self.package(),**change},NOW)
            self.assertEqual((self.state/'daily-ledger.json').read_bytes(),before)
        daily.atomic_json(self.state/'meta-publishing.json',{**self.snapshot,'observed_at':'2026-12-16T09:00:00+00:00'})
        with self.assertRaisesRegex(ValueError,'Fresh'):native.reserve(self.state,self.package(),NOW)
        self.assertEqual((self.state/'daily-ledger.json').read_bytes(),before)

    def test_receipt_matches_reserved_package_and_preserves_uncertainty(self):
        intent=native.reserve(self.state,self.package(),NOW)
        evidence={k:intent[k] for k in ['network','product_id','caption','scheduled_at']}
        evidence.update(status='scheduled',verified=True,observed_at=NOW.isoformat(),asset_id='123',business_id='456',
            source_url=self.snapshot['source_url'],matching_records=1,media_sha256=intent['media_review']['sha256'],record_reference='Native scheduled row 123')
        path=self.state/'receipt.json';daily.atomic_json(path,evidence)
        receipt={'status':'scheduled','evidence_path':str(path),'evidence_sha256':daily.sha256(path)}
        self.assertEqual(native.result(self.state,intent['id'],receipt,NOW)['status'],'scheduled')
        daily.atomic_json(path,{**evidence,'caption':'Different'})
        with self.assertRaises(ValueError):native.result(self.state,intent['id'],{**receipt,'evidence_sha256':daily.sha256(path)},NOW)
        daily.atomic_json(path,{**evidence,'status':'published','native_url':'https://facebook.com/123/posts/789'})
        self.assertEqual(native.result(self.state,intent['id'],{**receipt,'status':'published','evidence_sha256':daily.sha256(path)},NOW)['status'],'published')
        self.assertEqual(native.plan(self.state,NOW)['remaining_by_network']['facebook'],9)

if __name__=='__main__':unittest.main()
