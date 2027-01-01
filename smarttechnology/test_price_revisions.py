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
