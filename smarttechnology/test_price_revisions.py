import json, tempfile, unittest, hashlib
from pathlib import Path
from datetime import datetime,timezone
import price_revisions as edits
NOW=datetime(2026,12,29,10,tzinfo=timezone.utc)
class EditTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.state=Path(self.tmp.name)
  (self.state/'workflow.json').write_text(json.dumps({'pricing':json.loads(Path(__file__).with_name('pricing-policy.json').read_text())}))
  (self.state/'products.json').write_text(json.dumps({'products':{'p':{'source_observation':{'url':'https://ecity-iq.com/p/part','title':'Relay','selected_source_price':{'amount':'6000','currency':'IQD'}}}}}))
  self.intent={'id':'old','product_id':'p','network':'facebook','route':'facebook_marketplace','format':'marketplace','status':'published','native_url':'https://www.facebook.com/marketplace/item/123/','sale_price':{'amount':'7200','currency':'IQD','delivery_included':False},'caption':'Old caption'}
  self.save()
 def save(self): (self.state/'daily-ledger.json').write_text(json.dumps({'schema_version':1,'intents':[self.intent]}))
 def package(self):
  p=self.state/'before.json';p.write_text('Actual native old listing observed')
  return {'intent_id':'old','native_url':self.intent['native_url'],'caption':'Batch orders only; contact us for a manually negotiated quote. The old image price is not an individual offer.','operation':'edit_existing','prior_evidence_path':str(p),'prior_evidence_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'manual_quote_notice_reviewed':True}
 def test_plan_does_not_spend_capacity_and_uncertain_original_writes_stay_untouched(self):
  before=(self.state/'daily-ledger.json').read_bytes();plan=edits.plan(self.state,NOW);self.assertEqual(plan['jobs'][0]['mode'],'manual_quote');self.assertEqual((self.state/'daily-ledger.json').read_bytes(),before)
  self.intent['status']='uncertain';self.save();self.assertEqual(edits.plan(self.state,NOW)['jobs'],[])
 def test_edit_reserves_separately_and_never_creates_a_publication_intent(self):
  before=(self.state/'daily-ledger.json').read_bytes();r=edits.reserve(self.state,self.package(),NOW);self.assertEqual(r['status'],'uncertain');self.assertEqual((self.state/'daily-ledger.json').read_bytes(),before)
  self.assertRaises(ValueError,edits.reserve,self.state,self.package(),NOW)
 def test_wrong_url_new_post_operation_or_unit_price_is_rejected(self):
  for updates in [{'native_url':'https://www.facebook.com/marketplace/item/999/'},{'operation':'create_post'},{'caption':'Buy one for 7200 IQD'}]:
   self.assertRaises(ValueError,edits.reserve,self.state,self.package()|updates,NOW)
 def test_completion_requires_verified_same_item_and_evidence(self):
  r=edits.reserve(self.state,self.package(),NOW);p=self.state/'after.json';p.write_text('Native changed caption on exact listing')
  receipt={'status':'edited','native_url':self.intent['native_url'],'verified':True,'caption':r['caption'],'evidence_path':str(p),'evidence_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'image_status':'unchanged_with_explicit_notice','native_offer_status':'individual_offer_disabled'}
  edits.result(self.state,r['id'],receipt,NOW)
  self.assertRaises(ValueError,edits.reserve,self.state,self.package(),NOW)
  self.assertEqual(len(json.loads((self.state/'daily-ledger.json').read_text())['intents']),1)
 def test_missing_native_binding_requires_exact_verified_evidence_and_no_new_post(self):
  original=self.intent['native_url'];self.intent['native_url']=None;self.save();p=self.state/'located.json';p.write_text('Actual native item observation')
  receipt={'intent_id':'old','product_id':'p','verified':True,'native_url':original,
    'matched_account':True,'matched_product':True,'matched_media':True,'matched_price':True,
    'evidence_path':str(p),'evidence_sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
  self.assertRaises(ValueError,edits.locate,self.state,'old',receipt|{'matched_media':False},NOW)
  edits.locate(self.state,'old',receipt,NOW)
  ledger=json.loads((self.state/'daily-ledger.json').read_text());self.assertEqual(len(ledger['intents']),1);self.assertEqual(ledger['intents'][0]['native_url'],original)

 def test_missing_individual_discount_price_is_held_without_rewriting_copy(self):
  self.intent.update(format='feed',native_url='https://www.facebook.com/SmartTechnology217/posts/pfbidOriginal/')
  self.save()
  products=json.loads((self.state/'products.json').read_text())
  products['products']['p']['source_observation']['selected_source_price']['amount']='500000'
  (self.state/'products.json').write_text(json.dumps(products))
  plan=edits.plan(self.state,NOW)
  self.assertEqual(plan['jobs'],[])
  self.assertEqual(plan['holds'][0]['status'],'awaiting_discount_price')
  with self.assertRaisesRegex(ValueError,'verified lower price'):
   edits.reserve(self.state,self.package(),NOW)
  self.assertFalse((self.state/'price-revisions.json').exists())

 def test_discount_must_reduce_previous_price_even_without_a_discount_flag(self):
  for amount in ['7200','8000']:
   self.assertIsNotNone(edits.discount_blocker(self.intent,{'mode':'priced','sale_price':{'amount':amount}}))
  self.assertIsNone(edits.discount_blocker(self.intent,{'mode':'priced','sale_price':{'amount':'7000'}}))

 def test_batch_caption_revision_preserves_history_and_blocks_stale_or_uncertain_retries(self):
  self.intent.update(format='feed',native_url='https://www.facebook.com/SmartTechnology217/posts/pfbidOriginal/')
  self.save()
  first=edits.reserve(self.state,self.package(),NOW)
  p=self.state/'after.json';p.write_text('Exact existing post independently read back')
  edits.result(self.state,first['id'],{'status':'edited','native_url':self.intent['native_url'],'verified':True,'caption':first['caption'],'evidence_path':str(p),'evidence_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'image_status':'unchanged_with_explicit_notice'},NOW)
  package=self.package()|{'caption':'Relay. Batch orders only; contact us.','supersedes_revision_id':first['id']}
  with self.assertRaises(ValueError):edits.reserve(self.state,package|{'supersedes_revision_id':'stale'},NOW)
  second=edits.reserve(self.state,package,NOW)
  self.assertNotEqual(first['key'],second['key'])
  self.assertRaises(ValueError,edits.reserve,self.state,package,NOW)
  rows=json.loads((self.state/'price-revisions.json').read_text())['revisions']
  self.assertEqual([r['status'] for r in rows],['edited','uncertain'])
  self.assertEqual(len(json.loads((self.state/'daily-ledger.json').read_text())['intents']),1)

 def failed_draft(self):
  self.intent.update(format='feed',native_url='https://www.facebook.com/SmartTechnology217/posts/pfbidOriginal/')
  self.save();package=self.package();first=edits.reserve(self.state,package,NOW)
  p=self.state/'not-saved.json';p.write_text('Exact caption failed validation before Save; original post unchanged')
  edits.result(self.state,first['id'],{'status':'failed','verified':True,'native_url':self.intent['native_url'],
   'evidence_path':str(p),'evidence_sha256':hashlib.sha256(p.read_bytes()).hexdigest()},NOW)
  attestation=self.state/'draft-retry.json';attestation.write_text(json.dumps({'revision_id':first['id'],
   'native_url':self.intent['native_url'],'approved':True,'stage':'draft_validation',
   'save_attempted':False,'original_caption_unchanged':True}))
  return first,package|{'caption':package['caption']+'\n\n','retry_failed_draft_id':first['id'],
   'retry_evidence_path':str(attestation),'retry_evidence_sha256':hashlib.sha256(attestation.read_bytes()).hexdigest()}

 def test_one_reviewed_unsaved_draft_retry_preserves_failed_history_and_exact_price(self):
  first,package=self.failed_draft();second=edits.reserve(self.state,package,NOW)
  self.assertNotEqual(first['key'],second['key']);self.assertEqual(second['status'],'uncertain')
  self.assertRaises(ValueError,edits.reserve,self.state,package,NOW)
  rows=json.loads((self.state/'price-revisions.json').read_text())['revisions']
  self.assertEqual([r['status'] for r in rows],['failed','uncertain'])
  self.assertEqual(len(json.loads((self.state/'daily-ledger.json').read_text())['intents']),1)

 def test_draft_retry_refuses_uncertain_sends_modified_copy_and_unverified_no_save_claim(self):
  first,package=self.failed_draft()
  self.assertRaises(ValueError,edits.reserve,self.state,package|{'caption':'A different commercial claim and another price'},NOW)
  path=Path(package['retry_evidence_path']);attestation=json.loads(path.read_text())
  for field,value in [('save_attempted',True),('approved',False),('stage','save'),('original_caption_unchanged',False),('revision_id','other')]:
   path.write_text(json.dumps(attestation|{field:value}));changed=package|{'retry_evidence_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
   self.assertRaises(ValueError,edits.reserve,self.state,changed,NOW)
  path.write_text(json.dumps(attestation));package['retry_evidence_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
  data=json.loads((self.state/'price-revisions.json').read_text());data['revisions'][0]['status']='uncertain';(self.state/'price-revisions.json').write_text(json.dumps(data))
  self.assertRaises(ValueError,edits.reserve,self.state,package,NOW)
  data['revisions'][0]['status']='failed';data['revisions'][0]['history'][-1]['receipt']['save_attempted']=True
  (self.state/'price-revisions.json').write_text(json.dumps(data));self.assertRaises(ValueError,edits.reserve,self.state,package,NOW)

 def paragraph_receipt(self):
  self.intent.update(format='feed',native_url='https://www.facebook.com/SmartTechnology217/posts/pfbidOriginal/');self.save()
  first=edits.reserve(self.state,self.package()|{'caption':'Relay product\n\n\n\n\nBatch orders only; contact us for a manual quote.'},NOW)
  observed=first['caption'].replace('\n\n\n\n\n','\n\n\n');p=self.state/'paragraph-after.json';p.write_text(observed)
  review=self.state/'paragraph-review.json';review.write_text(json.dumps({'approved':True,'normalization':'meta_empty_paragraph_collapse',
   'revision_id':first['id'],'reserved_caption':first['caption'],'observed_caption':observed}))
  return first,{'status':'edited','verified':True,'native_url':self.intent['native_url'],'caption':observed,
   'image_status':'unchanged_with_explicit_notice','evidence_path':str(p),'evidence_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),
   'formatting_review_path':str(review),'formatting_review_sha256':hashlib.sha256(review.read_bytes()).hexdigest()}

 def test_reviewed_meta_paragraph_reconciliation_preserves_reservation_and_actual_readback(self):
  first,receipt=self.paragraph_receipt();edits.result(self.state,first['id'],receipt,NOW)
  saved=json.loads((self.state/'price-revisions.json').read_text())['revisions'][0]
  self.assertEqual(saved['caption'],first['caption']);self.assertEqual(saved['status'],'edited')
  ledger=json.loads((self.state/'daily-ledger.json').read_text());self.assertEqual(len(ledger['intents']),1)
  self.assertEqual(ledger['intents'][0]['current_advertised_offer']['caption'],receipt['caption'])

 def test_paragraph_reconciliation_refuses_changed_content_missing_review_and_tampering(self):
  first,receipt=self.paragraph_receipt()
  for change in [{'caption':receipt['caption']+' New claim'},
                 {'caption':receipt['caption'].replace('\n\n\n','\n\n')},{'formatting_review_path':None}]:
   self.assertRaises(ValueError,edits.result,self.state,first['id'],receipt|change,NOW)
  self.intent['format']='marketplace';self.save()
  self.assertRaises(ValueError,edits.result,self.state,first['id'],receipt,NOW)
  self.intent['format']='feed';self.save()
  Path(receipt['formatting_review_path']).write_text('tampered')
  self.assertRaises(ValueError,edits.result,self.state,first['id'],receipt,NOW)

 def copy_restore(self):
  self.intent.update(format='feed',sku='part',native_url='https://www.facebook.com/SmartTechnology217/posts/pfbidOriginal/',
   sale_price={'amount':'240000','currency':'IQD','delivery_included':False},caption='Relay product\n240,000 IQD',
   current_advertised_offer={'mode':'manual_quote','revision_id':'legacy'})
  self.save();workflow=json.loads((self.state/'workflow.json').read_text());workflow['suppliers']={'ecity':{'enabled':True,'asset_reuse_permission':{'status':'owner_confirmed'}}}
  (self.state/'workflow.json').write_text(json.dumps(workflow));products=json.loads((self.state/'products.json').read_text())
  products['products']['p']['source_observation'].update(sku='part',condition='new',availability='in_stock',holds=[],observed_at=NOW.isoformat(),selected_source_price={'amount':'200000','currency':'IQD'})
  (self.state/'products.json').write_text(json.dumps(products));(self.state/'price-revisions.json').write_text(json.dumps({'revisions':[{'id':'legacy','key':'legacy-manual-quote','intent_id':'old','status':'edited','mode':'manual_quote','batch_only':False}]}))
  review=self.state/'copy-review.json';review.write_text(json.dumps({'approved':True,'intent_id':'old','previous_revision_id':'legacy',
   'original_caption':self.intent['caption'],'sale_price':self.intent['sale_price'],'source_sku':'part','source_url':'https://ecity-iq.com/p/part'}))
  return self.package()|{'operation':'restore_original_copy','caption':self.intent['caption'],'discount_claim':False,
   'image_status':'unchanged','copy_review_path':str(review),'copy_review_sha256':hashlib.sha256(review.read_bytes()).hexdigest()}

 def test_owner_copy_restoration_keeps_original_price_without_a_discount_or_new_publication(self):
  package=self.copy_restore();first=edits.reserve(self.state,package,NOW)
  self.assertTrue(first['copy_only']);self.assertEqual(first['sale_price'],self.intent['sale_price'])
  p=self.state/'copy-after.json';p.write_text(package['caption']);edits.result(self.state,first['id'],{
   'status':'edited','verified':True,'native_url':self.intent['native_url'],'caption':package['caption'],
   'image_status':'unchanged','evidence_path':str(p),'evidence_sha256':hashlib.sha256(p.read_bytes()).hexdigest()},NOW)
  ledger=json.loads((self.state/'daily-ledger.json').read_text());self.assertEqual(len(ledger['intents']),1)
  self.assertEqual(ledger['intents'][0]['sale_price'],self.intent['sale_price']);self.assertRaises(ValueError,edits.reserve,self.state,package,NOW)

 def test_copy_restoration_rejects_price_claims_changes_and_marketplace(self):
  package=self.copy_restore()
  for change in [{'caption':'Relay product\n250,000 IQD'},{'discount_claim':True},{'image_status':'corrected'},{'copy_review_path':None}]:
   self.assertRaises(ValueError,edits.reserve,self.state,package|change,NOW)
  self.intent['format']='marketplace';self.save();self.assertRaises(ValueError,edits.reserve,self.state,package,NOW)

 def test_copy_restoration_preserves_batch_stock_identity_and_freshness_gates(self):
  package=self.copy_restore();path=self.state/'products.json';original=json.loads(path.read_text())
  for change in [{'sku':'different'},{'availability':'out_of_stock'},{'observed_at':'2020-01-01T00:00:00+00:00'},
                 {'selected_source_price':{'amount':'50000','currency':'IQD'}},{'selected_source_price':{'amount':'300000','currency':'IQD'}}]:
   data=json.loads(json.dumps(original));data['products']['p']['source_observation'].update(change);path.write_text(json.dumps(data))
   self.assertRaises(ValueError,edits.reserve,self.state,package,NOW)

 def test_discount_copy_preserves_inline_product_facts_and_replaces_only_the_amount(self):
  original='MacBook Air 13.6-inch، 16GB RAM و شاشەی 13.6-inch. بە IQD 2,795,998، گەیاندن لەخۆدەگرێت. بۆ زانیاری زیاتر پەیوەندیمان پێوە بکەن.'
  caption=edits.discount_caption(original,{'amount':'2795998','currency':'IQD'},
   {'amount':'2555000','currency':'IQD','delivery_included':True})
  self.assertIn(original.replace('2,795,998','2,555,000'),caption);self.assertNotIn('2,795,998',caption)
  plain='Honor company product\nپەیوەندیمان پێوە بکەن.'
  self.assertIn(plain,edits.discount_caption(plain,{'amount':'500000','currency':'IQD'},
   {'amount':'450000','currency':'IQD','delivery_included':False}))

 def test_discount_copy_cannot_claim_a_non_discount_change_currency_or_hide_other_prices(self):
  old={'amount':'500000','currency':'IQD'}
  for new in [{'amount':'500000','currency':'IQD'},{'amount':'0','currency':'IQD'},{'amount':'450000','currency':'USD'}]:
   self.assertRaises(ValueError,edits.discount_caption,'Product 500,000 IQD',old,new)
  self.assertRaises(ValueError,edits.discount_caption,'Product 600,000 IQD',old,{'amount':'450000','currency':'IQD'})

 def old_reviewed_media(self):
  poster=self.state/'original-poster.png';poster.write_bytes(b'original reviewed poster')
  cutout=self.state/'original-cutout.png';cutout.write_bytes(b'original reviewed transparent cutout')
  digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
  self.intent.update(media_path=str(poster),media_review={'passed':True,'sha256':digest(poster),
   'render_receipt':{'background_removed':True,'transparent_fraction':0.4,'media_sha256':digest(poster),
    'cutout_path':str(cutout),'cutout_sha256':digest(cutout)}});self.save()
  path=self.state/'products.json';data=json.loads(path.read_text());data['products']['p']['source_observation']['holds']=['missing_image'];path.write_text(json.dumps(data))
  return poster

 def test_copy_only_can_keep_verified_original_artwork_when_supplier_image_is_missing(self):
  package=self.copy_restore();self.old_reviewed_media();self.assertTrue(edits.reserve(self.state,package,NOW)['copy_only'])

 def test_missing_source_image_requires_unchanged_verified_original_cutout_and_keeps_other_holds(self):
  package=self.copy_restore();poster=self.old_reviewed_media();poster.write_bytes(b'tampered')
  self.assertRaises(ValueError,edits.reserve,self.state,package,NOW)
  self.old_reviewed_media();path=self.state/'products.json';data=json.loads(path.read_text());data['products']['p']['source_observation']['holds'].append('ambiguous_variant');path.write_text(json.dumps(data))
  self.assertRaises(ValueError,edits.reserve,self.state,package,NOW)
