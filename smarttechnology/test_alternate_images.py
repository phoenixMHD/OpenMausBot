import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import alternate_images as images

PNG = b"\x89PNG\r\n\x1a\nfixture"
URL = 'https://maker.example/relay'
IMAGE = 'https://maker.example/relay.png'

class AlternateImageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name)
        source = self.state/'source-images'/'supplier.jpg'; source.parent.mkdir(); source.write_bytes(b'supplier')
        self.obs = {'url':'https://ecity-iq.com/p/relay','title':'30A 12V 1 Channel Relay Module','supplier_id':'ecity', 'supplier_variant_id':'v1','sku':'s1','condition':'new','specifications':[], 'image_candidates':['https://media.otek.io/media/relay.jpg'], 'image_url':'https://media.otek.io/media/relay.jpg','local_image':str(source),'selected_source_price':{'amount':'1000','currency':'IQD'}, 'availability':'in_stock','holds':[]}
        (self.state/'products.json').write_text(json.dumps({'schema_version':1,'products':{'p1':{'source_observation':self.obs}}}))
        self.input = {'product_id':'p1','page_url':URL,'image_url':IMAGE,'identifiers':['30A','12V','1 Channel'],'reuse_basis':'Manufacturer product catalogue image'}
    def fetch(self,url):
        return ((f'<h1>30A 12V 1 Channel Relay Module</h1><img src="{IMAGE}">'.encode(),'text/html') if url==URL else (PNG,'image/png'))
    def stage(self):return images.stage(self.state,self.input,fetch=self.fetch)
    def review(self,bundle):return {'bundle_path':bundle['bundle_path'],'hashes':bundle['hashes'],'passed':True,'checks':{k:'Exact matching visible hardware' for k in ['model_variant','layout','connectors','markings','accessories','clean_photo']}}
    def test_stage_never_approves_and_approval_keeps_supplier_commercial_facts(self):
        bundle=self.stage();before=(self.state/'products.json').read_bytes()
        self.assertEqual((self.state/'products.json').read_bytes(),before)
        self.assertFalse(images.apply_saved(self.state,'p1',copy.deepcopy(self.obs)))
        images.approve(self.state,self.review(bundle))
        current=copy.deepcopy(self.obs);self.assertTrue(images.apply_saved(self.state,'p1',current))
        for key in ['selected_source_price','availability','holds','title','sku']:self.assertEqual(current[key],self.obs[key])
        self.assertEqual(current['image_url'],IMAGE)
        self.assertEqual(current['supplier_image_url'],self.obs['image_url'])
    def test_unrelated_page_or_unlinked_image_cannot_stage(self):
        self.assertRaises(ValueError,images.stage,self.state,self.input,lambda u:(b'<h1>Other board 5V</h1>','text/html'))
        wrong=self.input|{'image_url':'https://maker.example/unlinked.png'}
        self.assertRaises(ValueError,images.stage,self.state,wrong,self.fetch)
    def test_explicit_www_image_alias_keeps_the_original_page_link(self):
        candidate=self.input|{'image_url':'https://www.maker.example/relay.png'}
        bundle=images.stage(self.state,candidate,self.fetch)
        self.assertEqual(bundle['linked_image_url'],IMAGE)
        self.assertEqual(bundle['image_url'],candidate['image_url'])
    def test_hash_mismatch_and_missing_visual_checks_fail(self):
        bundle=self.stage(); review=self.review(bundle);review['checks'].pop('connectors')
        self.assertRaises(ValueError,images.approve,self.state,review)
        Path(bundle['paths']['candidate']).write_bytes(b'tampered')
        self.assertRaises(ValueError,images.approve,self.state,self.review(bundle))
    def test_variant_or_supplier_photo_change_invalidates_saved_override(self):
        images.approve(self.state,self.review(self.stage()))
        for change in [{'supplier_variant_id':'other'},{'image_candidates':['https://media.otek.io/media/new.jpg']},{'title':'30A 5V Relay'}]:
            obs=copy.deepcopy(self.obs);obs.update(change);self.assertFalse(images.apply_saved(self.state,'p1',obs))
    def test_private_urls_and_oversized_images_are_rejected(self):
        for u in ['http://maker.example/a','https://127.0.0.1/a','https://user:secret@maker.example/a','https://localhost/a']:
            self.assertRaises(ValueError,images.public_url,u)
        self.assertRaises(ValueError,images.stage,self.state,self.input,lambda u:self.fetch(u) if u==URL else (PNG+b'x'*(20*1024*1024),'image/png'))
    def test_dns_is_pinned_and_redirects_not_followed(self):
        with patch('alternate_images.socket.getaddrinfo',return_value=[(2,1,6,'',('93.184.216.34',443))]),patch('alternate_images.subprocess.run') as run:
            run.return_value.returncode=0;run.return_value.stdout=b'HTTP/1.1 302 Found\r\nContent-Type: text/html\r\n\r\n';run.return_value.stderr=b''
            self.assertRaises(ValueError,images.fetch_public,URL)
            args=run.call_args.args[0];self.assertIn('--resolve',args);self.assertNotIn('--location',args)
    def test_collector_reuses_reviewed_photo_but_fresh_stock_and_price_remain_supplier_owned(self):
        from collect_products import collect
        from test_collect_products import PRODUCT, URL as supplier_url, COLLECTION
        (self.state/'workflow.json').write_text(json.dumps({'supplier_sources':[{'url':COLLECTION}]}))
        def supplier_fetch(url):
            if url.endswith('/robots.txt'):return b'User-agent: *\nAllow: /','text/plain'
            if url==COLLECTION:return f'<a href="{supplier_url}">Product</a>'.encode(),'text/html'
            if url==supplier_url:return PRODUCT.replace('بەردەست نیە','بەردەستە').encode(),'text/html'
            return b'\xff\xd8\xffsupplier','image/jpeg'
        collect(self.state,1,fetch=supplier_fetch)
        catalog=json.loads((self.state/'products.json').read_text())['products']
        key=next(k for k in catalog if k!='p1')
        candidate=self.input|{'product_id':key,'identifiers':['Example','Laptop']}
        def fetch(url):
            return (f'<h1>Example Laptop / 16</h1><a href="{IMAGE}">full photo</a>'.encode(),'text/html') if url==URL else (PNG,'image/png')
        bundle=images.stage(self.state,candidate,fetch);images.approve(self.state,self.review(bundle))
        result=collect(self.state,1,fetch=supplier_fetch,refresh_url=supplier_url)
        self.assertEqual(result['observed_products'],1)
        obs=json.loads((self.state/'products.json').read_text())['products'][key]['source_observation']
        self.assertEqual(obs['image_url'],IMAGE)
        self.assertEqual(obs['availability'],'in_stock')
        self.assertEqual(obs['prices'][1]['amount'],'1500000')
