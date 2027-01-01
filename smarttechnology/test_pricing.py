import copy, hashlib, json, tempfile, unittest
from datetime import datetime, timezone
from pathlib import Path
import pricing

NOW=datetime(2026,12,29,10,tzinfo=timezone.utc)
class PricingTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.obs={'url':'https://ecity-iq.com/p/device','sku':'x','title':'Example','supplier_variant_id':'v1','condition':'new','specifications':[], 'selected_source_price':{'amount':'300000','currency':'IQD'}}
  self.policy=json.loads(Path(__file__).with_name('pricing-policy.json').read_text())
  self.policy['evidence']={self.obs['url']:{'identity':pricing.identity(self.obs),'source_price':self.obs['selected_source_price'],'observed_at':NOW.isoformat(),'additional_costs_iqd':'15000','costs_confirmed':True,'cost_evidence':self.proof('cost'),'comparisons':[{'url':'https://'+host+'/device','seller_name':host,'amount':'450000','currency':'IQD','delivery_included':False,'available':True,'exact_match':True,'evidence':self.proof(host)} for host in ['shop-one.example','shop-two.example']]}}
 def proof(self,name):
  p=self.root/(name+'.json');p.write_text(name);return {'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
 def offer(self):return pricing.offer(self.obs,self.policy,NOW)
 def test_profit_tiers_and_public_price_keep_floors_private(self):
  x=self.offer();self.assertEqual(x['sale_price'],{'amount':'395000','currency':'IQD','delivery_included':False})
  self.assertEqual(x['negotiation']['minimum_amount'],'355000');self.assertEqual(x['negotiation']['target_amount'],'375000')
 def test_manual_batch_and_unspecified_lower_band_cannot_get_unit_prices(self):
  for n in ['1000','49999','50000','99999']:
   self.obs['selected_source_price']['amount']=n
   result=self.offer();self.assertEqual(result['sale_price']['mode'],'manual_quote');self.assertNotIn('amount',result['sale_price']);self.assertIsNone(result['negotiation'])
 def test_market_ceiling_never_reduces_profit_floor_or_silently_changes_offer(self):
  for c in self.policy['evidence'][self.obs['url']]['comparisons']:c['amount']='340000'
  self.assertRaisesRegex(ValueError,'market',self.offer)
 def test_missing_unconfirmed_stale_or_changed_evidence_is_held(self):
  original=copy.deepcopy(self.policy)
  for changes in [{'costs_confirmed':False},{'observed_at':'2020-01-01T00:00:00+00:00'},{'additional_costs_iqd':'-1'},{'comparisons':[]}]:
   self.policy=copy.deepcopy(original);self.policy['evidence'][self.obs['url']].update(changes);self.assertRaises(ValueError,self.offer)
  self.policy=original;self.obs['supplier_variant_id']='v2';self.assertRaises(ValueError,self.offer)
 def test_two_independent_available_exact_comparisons_are_required(self):
  row=self.policy['evidence'][self.obs['url']]
  row['comparisons'][1]['url']=row['comparisons'][0]['url'];self.assertRaises(ValueError,self.offer)
 def test_negotiation_does_not_accept_below_floor_or_missing_reason(self):
  x=self.offer();self.assertEqual(pricing.negotiated(x,'375000','Customer asked for a lower price')['amount'],'375000')
  self.assertRaises(ValueError,pricing.negotiated,x,'354999','Customer requested discount')
  self.assertRaises(ValueError,pricing.negotiated,x,'375000','')
 def test_tampered_evidence_cannot_be_quoted(self):
  p=self.policy['evidence'][self.obs['url']]['cost_evidence']['path'];Path(p).write_text('changed');self.assertRaises(ValueError,self.offer)

 def test_each_tier_boundary_preserves_private_floors_and_advertised_allowance(self):
  for value,profit in [('100000',40000),('499999',40000),('500000',60000),('999999',60000),('1000000',100000),('1999999',100000),('2000000',125000)]:
   self.obs['selected_source_price']['amount']=value
   record=self.policy['evidence'][self.obs['url']];record['source_price']=self.obs['selected_source_price'];record['identity']=pricing.identity(self.obs)
   for row in record['comparisons']:row['amount']='20000000'
   result=self.offer();self.assertGreaterEqual(int(result['negotiation']['minimum_amount'])-int(value)-15000,profit)
   self.assertEqual(result['sale_price']['delivery_included'],False)
 def test_configuration_is_idempotent_preserves_caps_and_does_not_enable_publishing(self):
  import importlib.util
  spec=importlib.util.spec_from_file_location('configure_pricing',Path(__file__).with_name('configure-pricing.py'));module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
  workflow={'pricing':{'automation_rules':[{'markup_percent':20}]},'daily':{'enabled':False},'new_products_per_day':20,'supplier_daily_targets':{'ecity':10,'jibalzone':10},'inbox':{'keep':True}}
  (self.root/'workflow.json').write_text(json.dumps(workflow));(self.root/'daily-ledger.json').write_text('protected history')
  module.configure(self.root);before=(self.root/'workflow.json').read_bytes();module.configure(self.root)
  self.assertEqual((self.root/'workflow.json').read_bytes(),before);saved=json.loads(before)
  self.assertFalse(saved['daily']['enabled']);self.assertEqual(saved['new_products_per_day'],20);self.assertEqual(saved['inbox'],workflow['inbox'])
  self.assertEqual((self.root/'daily-ledger.json').read_text(),'protected history');self.assertNotIn('automation_rules',saved['pricing'])

 def approve_reference(self):
  self.obs.update(sku='exact-sku',condition='new',availability='in_stock',holds=[],observed_at=NOW.isoformat())
  self.obs['selected_source_price']['amount']='1300000'
  self.policy['reference_evidence']={self.obs['url']:{'owner_approved':True,'basis':'supplier_reference_plus_configured_addition',
   'delivery_included':False,
   'identity':pricing.identity(self.obs),'source_price':copy.deepcopy(self.obs['selected_source_price']),
   'observed_at':NOW.isoformat(),'source_evidence':self.proof('source-reference'),'owner_evidence':self.proof('owner-reference')}}
 def test_owner_reference_uses_existing_fixed_addition_without_claiming_private_profit(self):
  self.approve_reference()
  x=self.offer();self.assertEqual(x['sale_price']['amount'],'1460000');self.assertIsNone(x['negotiation'])
  self.assertFalse(x['profit_verified']);self.assertEqual(x['pricing_basis'],'owner_supplier_reference')
 def test_reference_cannot_bypass_approval_stock_freshness_or_exact_source_proof(self):
  self.approve_reference();original=copy.deepcopy(self.policy);obs=copy.deepcopy(self.obs)
  for change in [{'owner_approved':False},{'observed_at':'2020-01-01T00:00:00+00:00'},{'basis':'invented'},{'delivery_included':None}]:
   self.policy=copy.deepcopy(original);self.policy['reference_evidence'][self.obs['url']].update(change)
   self.assertRaises(ValueError,self.offer)
  self.policy=original
  for change in [{'availability':'out_of_stock'},{'holds':['ambiguous_variant']},{'sku':'other'},{'observed_at':'2020-01-01T00:00:00+00:00'}]:
   self.obs={**obs,**change};self.assertRaises(ValueError,self.offer)
  self.obs=obs;Path(self.policy['reference_evidence'][self.obs['url']]['source_evidence']['path']).write_text('changed')
  self.assertRaises(ValueError,self.offer)
 def test_reference_preserves_explicit_existing_delivery_promise_without_negotiation(self):
  self.approve_reference();self.policy['reference_evidence'][self.obs['url']]['delivery_included']=True
  result=self.offer();self.assertTrue(result['sale_price']['delivery_included'])
  self.assertRaises(ValueError,pricing.negotiated,result,'1450000','Buyer requested a discount')
