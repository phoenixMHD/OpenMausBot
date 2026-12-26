import copy
import tempfile
import pathlib
import importlib.util
from collect_products import collect
import json
import unittest
from ecity_products import parse_product
from collect_products import discover

URL = "https://ecity-iq.com/p/esp32-board"
IMAGE = "https://media.otek.io/media/board.jpg"
DATA = {"id":"board-id", "slug":"esp32-board", "title":"ESP32 Board #S5 012626",
        "gallery":[IMAGE], "specs":{"Flash":"16 MB", "PSRAM":"2 MB"}, "options":[],
        "variants":[{"id":"v1", "sku":"012626", "price":15000, "inStock":True}], "inStock":True}
SCHEMA = {"@type":"Product", "url":URL, "name":DATA["title"], "sku":"012626", "itemCondition":"https://schema.org/NewCondition",
          "offers":{"price":15000,"priceCurrency":"IQD","availability":"https://schema.org/InStock"}}
def html(data=DATA, schema=SCHEMA):
    return '<script type="application/ld+json">'+json.dumps([schema])+'</script><script id="ng-state" type="application/json">'+json.dumps({"1":{"u":"https://api.ecity-iq.com/api/store/products/esp32-board","b":{"data":data}}})+'</script>'

class EcityTests(unittest.TestCase):
    def test_public_copy_omits_shelf_tags_without_losing_hardware_specs(self):
        data=copy.deepcopy(DATA);data['variants'][0]['sku']=None
        schema=copy.deepcopy(SCHEMA);schema.pop('sku')
        for suffix in ['#3 012453','#S5 012626','#i8 012736']:
            data['title']='ESP32 Board 16MB Flash '+suffix
            self.assertEqual(parse_product(html(data,schema),URL)['public_title'],'ESP32 Board 16MB Flash')

    def test_exact_default_variant_and_original_photo(self):
        row=parse_product(html(),URL)
        self.assertEqual(row['supplier_id'],'ecity')
        self.assertEqual(row['prices'][0]['amount'],'15000')
        self.assertEqual(row['availability'],'in_stock')
        self.assertEqual(row['condition'],'new')
        self.assertEqual(row['sku'],'012626')
        self.assertEqual(row['image_url'],IMAGE)
        self.assertEqual(row['specifications'],[{'label':'Flash','value':'16 MB'},{'label':'PSRAM','value':'2 MB'}])
        self.assertEqual(row['holds'],[])
    def test_ambiguous_variant_and_conflicting_evidence_are_held(self):
        data=copy.deepcopy(DATA);data['variants']*=2
        self.assertIn('ambiguous_variant',parse_product(html(data),URL)['holds'])
        data=copy.deepcopy(DATA);data['variants'][0]['price']=16000
        self.assertIn('conflicting_price',parse_product(html(data),URL)['holds'])
        data=copy.deepcopy(DATA);data['variants'][0]['inStock']=False
        self.assertIn('conflicting_stock',parse_product(html(data),URL)['holds'])
    def test_a_unique_unambiguous_product_does_not_require_an_invented_sku(self):
        data=copy.deepcopy(DATA);data['variants'][0]['sku']=None
        schema=copy.deepcopy(SCHEMA);schema.pop('sku')
        row=parse_product(html(data,schema),URL)
        self.assertIsNone(row['sku'])
        self.assertEqual(row['supplier_variant_id'],'v1')
        self.assertEqual(row['holds'],[])

    def test_used_condition_does_not_become_new(self):
        data=copy.deepcopy(DATA);data['title']='Cooling Fan Used'
        self.assertIn('conflicting_condition',parse_product(html(data),URL)['holds'])
    def test_schema_and_selected_sku_cannot_conflict(self):
        data=copy.deepcopy(DATA);data['variants'][0]['sku']='OTHER'
        self.assertIn('conflicting_sku',parse_product(html(data),URL)['holds'])

    def test_untrusted_image_and_wrong_product_state_are_not_used(self):
        data=copy.deepcopy(DATA);data['gallery']=['https://evil.test/board.jpg']
        self.assertIn('missing_image',parse_product(html(data),URL)['holds'])
        self.assertRaises(ValueError,parse_product,html(),URL+'-other')
    def test_collector_fetches_real_product_evidence_and_keeps_namespaced_id(self):
        with tempfile.TemporaryDirectory() as folder:
            state=pathlib.Path(folder);collection='https://ecity-iq.com/c/esp-board'
            (state/'workflow.json').write_text(json.dumps({'supplier_sources':[{'url':collection}], 'pricing':{'preferred_currency':'IQD'}}))
            def fetch(url):
                if url=='https://ecity-iq.com/robots.txt':return b'User-agent: *\nAllow: /','text/plain'
                if url==collection:return ('<a href="'+URL+'">Board</a>').encode(),'text/html'
                if url==URL:return html().encode(),'text/html'
                if url==IMAGE:return b'\xff\xd8\xffboard','image/jpeg'
                raise AssertionError('Unexpected request '+url)
            self.assertEqual(collect(state,1,fetch=fetch)['observed_products'],1)
            row=next(iter(json.loads((state/'products.json').read_text())['products'].values()))
            self.assertEqual(row['source_observation']['selected_source_price']['amount'],'15000')
            self.assertEqual(row['source_observation']['supplier_id'],'ecity')
            before=row['id'];self.assertEqual(collect(state,1,fetch=fetch,refresh_url=URL)['new_products'],0)
            self.assertEqual(next(iter(json.loads((state/'products.json').read_text())['products'])),before)

    def test_alternate_image_must_belong_to_the_same_verified_product_gallery(self):
        with tempfile.TemporaryDirectory() as folder:
            state=pathlib.Path(folder);collection='https://ecity-iq.com/c/esp-board'
            alternate='https://media.otek.io/media/board-back.jpg';data=copy.deepcopy(DATA);data['gallery'].append(alternate)
            (state/'workflow.json').write_text(json.dumps({'supplier_sources':[{'url':collection}],'pricing':{'preferred_currency':'IQD'}}))
            def fetch(url):
                if url.endswith('/robots.txt'):return b'User-agent: *\nAllow: /','text/plain'
                if url==collection:return ('<a href="'+URL+'">Board</a>').encode(),'text/html'
                if url==URL:return html(data).encode(),'text/html'
                if url in [IMAGE,alternate]:return b'\xff\xd8\xff'+url.encode(),'image/jpeg'
                raise AssertionError('Unexpected request '+url)
            self.assertEqual(collect(state,1,fetch=fetch,refresh_url=URL,image_url=alternate)['observed_products'],1)
            row=next(iter(json.loads((state/'products.json').read_text())['products'].values()))
            self.assertEqual(row['source_observation']['image_url'],alternate)
            self.assertEqual(collect(state,1,fetch=fetch,refresh_url=URL)['observed_products'],1)
            self.assertEqual(next(iter(json.loads((state/'products.json').read_text())['products'].values()))['source_observation']['image_url'],alternate)
            rejected=collect(state,1,fetch=fetch,refresh_url=URL,image_url='https://media.otek.io/media/other.jpg')
            self.assertEqual(rejected['observed_products'],0);self.assertIn('gallery',rejected['errors'][0]['error'])
            self.assertRaises(ValueError,collect,state,1,fetch=fetch,image_url=alternate)

    def test_configuration_preserves_existing_work_and_does_not_multiply_limits(self):
        spec=importlib.util.spec_from_file_location('configure_ecity',pathlib.Path(__file__).with_name('configure-ecity.py'))
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder:
            state=pathlib.Path(folder)
            old={'supplier_sources':[{'url':'https://www.jibalzone.com/ku/collection/laptops-computers'}], 'asset_reuse_permission':{'status':'owner_confirmed'},'new_products_per_day':10,'pricing':{'automation_rules':[{'legacy':True}]},'daily':{'provider':'meta','enabled':True,'approved_backgrounds':['old-background']},'publication_policy':{},'repurpose':{'routes':{'facebook_marketplace':{'daily_limit':10,'account_url':'keep','pilot':{'passed':True}}}},'inbox':{'keep':True}}
            (state/'workflow.json').write_text(json.dumps(old));(state/'daily-ledger.json').write_text('preserve history')
            module.configure(state);module.configure(state)
            current=json.loads((state/'workflow.json').read_text())
            self.assertEqual(current['new_products_per_day'],20)
            self.assertEqual(current['supplier_daily_targets'],{'jibalzone':10,'ecity':10})
            self.assertEqual(len(current['supplier_sources']),7)
            self.assertEqual(current['inbox'],old['inbox'])
            self.assertEqual(current['repurpose']['routes']['facebook_marketplace']['account_url'],'keep')
            self.assertEqual((state/'daily-ledger.json').read_text(),'preserve history')

    def test_discovery_keeps_only_ecity_products(self):
        links=discover('<a href="/p/esp32-board">Board</a><a href="https://evil.test/p/b">bad</a><a href="https://www.jibalzone.com/ku/product/p">other</a>', 'https://ecity-iq.com/c/esp-board')
        self.assertEqual(links,[URL])

if __name__=='__main__':unittest.main()
