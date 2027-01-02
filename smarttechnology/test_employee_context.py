import json
import tempfile
import unittest
from pathlib import Path
from employee_context import employee_context


class EmployeeContextTest(unittest.TestCase):
    def test_only_technical_failures_retry_after_a_mask_revision(self):
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder); (state/'source-checks').mkdir()
            (state/'workflow.json').write_text(json.dumps({'daily':{'script':'/repo/daily_products.py'},'pricing':{'automation_rules':[{'owner_approved':True,'currency':'IQD','min_source_price':100000,'markup_percent':20,'delivery_included':True}]}}))
            observation={'title':'Product','sku':'one','availability':'in_stock','condition':'new','holds':[],'selected_source_price':{'amount':'200000','currency':'IQD'}}
            (state/'products.json').write_text(json.dumps({'products':{'one':{'id':'one','source_observation':observation}}}))
            (state/'daily-ledger.json').write_text(json.dumps({'intents':[]}))
            hold={'product_id':'one','code':'artwork_preparation_failed','preparation_revision':'old-mask'}
            path=state/'source-checks/prepared-feed-packages.json';path.write_text(json.dumps({'holds':[hold]}))
            self.assertEqual([c['id'] for c in employee_context(state,'manager')['preparation_candidates']],['one'])
            from daily_products import sha256
            hold['preparation_revision']=sha256(Path(__file__).with_name('prepare-product.swift'))
            path.write_text(json.dumps({'holds':[hold]}));self.assertEqual(employee_context(state,'manager')['preparation_candidates'],[])
            hold.pop('code');hold.pop('preparation_revision');hold['reason']='visual review rejected'
            path.write_text(json.dumps({'holds':[hold]}));self.assertEqual(employee_context(state,'manager')['preparation_candidates'],[])
            image=state/'source.png';image.write_bytes(b'original');hold.update(visual_review='saved-review.json',hashes={'source':sha256(image)})
            observation['local_image']=str(image)
            (state/'products.json').write_text(json.dumps({'products':{'one':{'id':'one','source_observation':observation}}}))
            path.write_text(json.dumps({'holds':[hold]}));self.assertEqual(employee_context(state,'manager')['preparation_candidates'],[])
            image.write_bytes(b'verified-new-gallery-photo')
            self.assertEqual([c['id'] for c in employee_context(state,'manager')['preparation_candidates']],['one'])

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

    def test_manager_candidates_exclude_stock_holds_and_existing_intents(self):
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder)
            workflow={'daily':{'script':'/repo/daily_products.py'},'pricing':{'automation_rules':[{'owner_approved':True,'currency':'IQD','min_source_price':100000,'markup_percent':20,'delivery_included':True}]}}
            (state/'workflow.json').write_text(json.dumps(workflow))
            base={'title':'Product','sku':'A','availability':'in_stock','condition':'new','holds':[],'selected_source_price':{'amount':'200000','currency':'IQD'},'specifications':[]}
            rows={id:{'id':id,'source_observation':dict(base,sku=id,**extra)} for id,extra in [('good',{}),('out',{'holds':['out_of_stock'],'availability':'out_of_stock'}),('used',{})]}
            (state/'products.json').write_text(json.dumps({'products':rows}))
            (state/'daily-ledger.json').write_text(json.dumps({'intents':[{'id':'i','product_id':'used','network':'facebook','status':'uncertain'}]}))
            context=employee_context(state,'manager')
            self.assertIn('out_of_stock',next(p for p in context['products'] if p['id']=='out')['source_holds'])
            self.assertIn('good',[p['id'] for p in context['preparation_candidates']])
            self.assertNotIn('out',[p['id'] for p in context['preparation_candidates']])
            self.assertNotIn('used',[p['id'] for p in context['preparation_candidates']])
            (state/'source-checks').mkdir(exist_ok=True)
            packages=[{'product_id':id,'network':net,'media_review':{'passed':True}} for id,net in [('used','facebook'),('used','instagram'),('good','facebook')]]
            (state/'source-checks/prepared-feed-packages.json').write_text(json.dumps({'packages':packages}))
            ready=employee_context(state,'manager')['prepared_packages']
            self.assertEqual([(p['product_id'],p['network']) for p in ready],[('used','instagram'),('good','facebook')])
            (state/'source-checks').mkdir(exist_ok=True)
            (state/'source-checks/prepared-feed-packages.json').write_text(json.dumps({'packages':[],'holds':[{'product_id':'good','reason':'review rejected'}]}))
            self.assertEqual(employee_context(state,'manager')['preparation_candidates'],[])

    def test_programmatic_selection_can_read_beyond_the_compact_shortlist(self):
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder)
            w={'daily':{'script':'/repo/daily_products.py'},'pricing':{'automation_rules':[{'owner_approved':True,'currency':'IQD','min_source_price':100000,'markup_percent':20,'delivery_included':True}]}}
            (state/'workflow.json').write_text(json.dumps(w))
            rows={str(i):{'id':str(i),'source_observation':{'title':'Product','sku':str(i),'observed_at':f'2026-12-19T00:00:{i:02d}+00:00','availability':'in_stock','condition':'new','holds':[],'selected_source_price':{'amount':'200000','currency':'IQD'}}} for i in range(13)}
            (state/'products.json').write_text(json.dumps({'products':rows}))
            self.assertEqual(len(employee_context(state,'manager')['preparation_candidates']),12)
            self.assertEqual(employee_context(state,'manager')['preparation_candidates'][0]['id'],'12')
            self.assertEqual(len(employee_context(state,'manager',candidate_limit=None)['preparation_candidates']),13)

    def test_a_large_old_supplier_queue_does_not_hide_missing_ecity_stock(self):
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder)
            w={'daily':{'script':'/repo/daily_products.py'},'supplier_daily_targets':{'jibalzone':10,'ecity':10},'pricing':{'automation_rules':[{'owner_approved':True,'currency':'IQD','min_source_price':100000,'markup_percent':20,'delivery_included':True}]}}
            (state/'workflow.json').write_text(json.dumps(w))
            rows={str(i):{'id':str(i),'source_observation':{'url':'https://www.jibalzone.com/ku/product/'+str(i),'sku':str(i),'title':'Product','availability':'in_stock','condition':'new','holds':[],'selected_source_price':{'amount':'200000','currency':'IQD'}}} for i in range(15)}
            (state/'products.json').write_text(json.dumps({'products':rows}))
            context=employee_context(state,'manager')
            self.assertEqual(context['discovery_needed_suppliers'],['ecity'])
            self.assertEqual(context['available_candidates_by_supplier'],{'jibalzone':15,'ecity':0})

    def test_enabled_new_offer_research_is_not_starved_by_published_or_rejected_products(self):
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder);(state/'source-checks').mkdir()
            policy=json.loads(Path(__file__).with_name('pricing-policy.json').read_text())
            policy['reference_authorization']={'owner_approved':True,'scope':'new_offers'}
            workflow={'daily':{'script':'/repo/helper.py','enabled':True},'pricing':policy}
            (state/'workflow.json').write_text(json.dumps(workflow))
            ids=['used1','used2','used3','used4','rejected','new']
            rows={id:{'id':id,'source_observation':{'url':'https://www.jibalzone.com/ku/product/'+id,'title':id,'sku':id,'availability':'in_stock','condition':'new','holds':[],'selected_source_price':{'amount':'200000','currency':'IQD'}}} for id in ids}
            (state/'products.json').write_text(json.dumps({'products':rows}))
            (state/'daily-ledger.json').write_text(json.dumps({'intents':[{'id':id,'product_id':id,'network':'facebook','status':'published'} for id in ids[:4]]}))
            (state/'source-checks/prepared-feed-packages.json').write_text(json.dumps({'holds':[{'product_id':'rejected','reason':'visual review rejected'}]}))
            context=employee_context(state,'manager')
            self.assertEqual([r['product_id'] for r in context['pricing_research_candidates']],['new'])
            self.assertEqual(context['pricing_policy']['reference_authorization'],policy['reference_authorization'])
            workflow['daily']['enabled']=False;(state/'workflow.json').write_text(json.dumps(workflow))
            self.assertEqual(employee_context(state,'manager')['pricing_research_candidates'][0]['product_id'],'used1')

    def test_missing_configuration_is_an_error_not_an_empty_success(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(FileNotFoundError):
                employee_context(folder, 'publisher')

    def test_pending_review_survives_old_media_hold_but_excludes_used_or_external_bundles(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            (state/'workflow.json').write_text(json.dumps({'daily':{'script':'/repo/helper.py'}}))
            (state/'products.json').write_text(json.dumps({'products':{id:{'id':id,'source_observation':{'sku':id}} for id in ['good','used']}}))
            (state/'daily-ledger.json').write_text(json.dumps({'intents':[{'id':'i','product_id':'used','status':'uncertain'}]}))
            bundle=state/'bundle.json'; bundle.write_text('{}')
            (state/'source-checks').mkdir()
            (state/'source-checks/prepared-feed-packages.json').write_text(json.dumps({'holds':[{'product_id':'good','reason':'old rejected mask'}], 'pending_reviews':[
                {'product_id':'good','bundle_path':str(bundle)}, {'product_id':'used','bundle_path':str(bundle)},
                {'product_id':'good','bundle_path':'/etc/hosts'}, {'product_id':'good','bundle_path':str(state/'missing.json')}]}))
            pending=employee_context(state,'manager')['pending_artwork']
            self.assertEqual(pending,[{'product_id':'good','bundle_path':str(bundle)}])
