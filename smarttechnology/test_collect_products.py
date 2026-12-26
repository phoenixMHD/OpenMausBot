import importlib.util
import json
import os
import tempfile
import unittest
import io
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "collector", Path(__file__).with_name("collect_products.py")
)
collector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collector)

PRODUCT = """<html><head><meta property="og:title" content="Example Laptop / 16">
<meta property="og:image" content="https://www.jibalzone.com/media/example.jpg">
<meta property="product:price:amount" content="1,000.00"><meta property="product:price:currency" content="USD">
<meta property="product:availability" content="بەردەست نیە"><meta property="product:condition" content="new"></head>
<body class="instock"><h1 class="product_title">Example Laptop / 16</h1>
<span class="sku" data-entity-id="main">EX-16</span><span class="sku d-none">OTHER-VARIANT</span>
<p class="price" data-entity-id="main"><del><span class="amount">ع.د 2,000,000</span></del><ins><span class="amount">ع.د 1,500,000</span></ins></p>
<p class="price" data-entity-id="other"><span>ع.د 9,999</span></p></body></html>"""
URL = "https://www.jibalzone.com/ku/product/example"
COLLECTION = "https://www.jibalzone.com/ku/collection/laptops-computers"
GALLERY = '''<div class="jibal-product-gallery__image"><img src="https://www.jibalzone.com/media/10/conversions/gold-slider.jpg"></div>
<div class="jibal-product-gallery__image"><img src="https://www.jibalzone.com/media/11/conversions/black-slider.jpg"></div>
<input data-enity-photo-id="10" data-matrix-entity-id="a">
<input data-enity-photo-id="11" data-matrix-entity-id="b">
<span class="sku" data-entity-id="a">OTHER-VARIANT</span><span class="sku" data-entity-id="b">EX-16</span>
<img src="https://www.jibalzone.com/media/99/conversions/unrelated-slider.jpg">'''


class CollectorTests(unittest.TestCase):
    def test_supplier_batch_samples_approved_categories_instead_of_only_the_first(self):
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder);other='https://www.jibalzone.com/ku/collection/accessories';calls=[]
            (state/'workflow.json').write_text(json.dumps({'supplier_sources':[{'url':COLLECTION},{'url':other}]}))
            def fetch(url):
                calls.append(url)
                if url.endswith('/robots.txt'):return b'User-agent: *\nAllow: /','text/plain'
                if url==COLLECTION:return ''.join(f'<a href="{URL}-{x}">Product</a>' for x in ['a','b','c']).encode(),'text/html'
                if url==other:return f'<a href="{URL}-z">Product</a>'.encode(),'text/html'
                if '/ku/product/' in url:return PRODUCT.replace('EX-16',url.rsplit('-',1)[-1]).encode(),'text/html'
                return b'\xff\xd8\xffexample','image/jpeg'
            self.assertEqual(collector.collect(state,2,fetch=fetch,supplier='jibalzone')['observed_products'],2)
            self.assertEqual([u for u in calls if '/ku/product/' in u],[URL+'-a',URL+'-z'])

    def test_original_gallery_photo_matches_the_selected_sku(self):
        row=collector.parse_product(PRODUCT+GALLERY,URL)
        self.assertEqual(row['image_url'],'https://www.jibalzone.com/media/11/black.jpg')
        self.assertEqual(row['image_candidates'],['https://www.jibalzone.com/media/11/black.jpg','https://www.jibalzone.com/media/11/conversions/black-slider.jpg'])
        ambiguous=collector.parse_product(PRODUCT+GALLERY.replace('OTHER-VARIANT</span>','EX-16</span>'),URL)
        self.assertIn('missing_image',ambiguous['holds'])
        parent=collector.parse_product((PRODUCT+GALLERY).replace('EX-16','PARENT',1).replace('/media/example.jpg','/media/10/conversions/gold-og_image.jpg'),URL)
        self.assertEqual(parent['image_url'],'https://www.jibalzone.com/media/10/gold.jpg')

    def test_missing_original_falls_back_to_the_same_gallery_photo_and_caches_it(self):
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder);calls=[]
            (state/'workflow.json').write_text(json.dumps({'supplier_sources':[{'url':COLLECTION}]}))
            def fetch(url):
                calls.append(url)
                if url.endswith('robots.txt'):return b'User-agent: *\nAllow: /','text/plain'
                if url==COLLECTION:return f'<a href="{URL}">Product</a>'.encode(),'text/html'
                if url==URL:return (PRODUCT+GALLERY).encode(),'text/html'
                if url.endswith('/black.jpg'):raise OSError('original unavailable')
                if url.endswith('/black-slider.jpg'):return b'\xff\xd8\xffgallery','image/jpeg'
                raise AssertionError('Unrelated or wrong-variant image requested: '+url)
            self.assertEqual(collector.collect(state,1,fetch=fetch)['observed_products'],1)
            row=next(iter(json.loads((state/'products.json').read_text())['products'].values()))['source_observation']
            self.assertTrue(row['image_url'].endswith('/black-slider.jpg'))
            self.assertNotIn('source_image_unavailable',row['holds'])
            collector.collect(state,1,fetch=fetch,refresh_url=URL)
            self.assertEqual(sum(u.endswith('/black.jpg') for u in calls),1)
            self.assertEqual(sum(u.endswith('/black-slider.jpg') for u in calls),1)

    def test_slow_stream_stops_at_total_read_budget(self):
        response = io.BytesIO(b'x' * 100000)
        response.read1 = response.read
        with self.assertRaises(TimeoutError):
            collector.read_response(response, clock=iter([0, 1, 26]).__next__)

    def test_one_failed_collection_does_not_block_other_suppliers_products(self):
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder); other=COLLECTION.replace('laptops-computers','tablets')
            (state/'workflow.json').write_text(json.dumps({'supplier_sources':[{'url':COLLECTION},{'url':other}]}))
            def fetch(url):
                if url.endswith('robots.txt'):return b'User-agent: *\nAllow: /','text/plain'
                if url==COLLECTION:raise TimeoutError('slow collection')
                if url==other:return f'<a href="{URL}">Product</a>'.encode(),'text/html'
                if url==URL:return PRODUCT.encode(),'text/html'
                return b'\xff\xd8\xffimage','image/jpeg'
            result=collector.collect(state,1,fetch=fetch)
            self.assertEqual(result['observed_products'],1)
            self.assertEqual(result['errors'][0]['url'],COLLECTION)

    def test_unchanged_verified_image_is_reused_without_repeating_download(self):
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder);calls=[]
            (state/'workflow.json').write_text(json.dumps({'supplier_sources':[{'url':COLLECTION}]}))
            def fetch(url):
                calls.append(url)
                if url.endswith('robots.txt'):return b'User-agent: *\nAllow: /','text/plain'
                if url==COLLECTION:return f'<a href="{URL}">Product</a>'.encode(),'text/html'
                if url==URL:return PRODUCT.encode(),'text/html'
                return b'\xff\xd8\xffimage','image/jpeg'
            collector.collect(state,1,fetch=fetch)
            collector.collect(state,1,fetch=fetch,refresh_url=URL)
            self.assertEqual(calls.count('https://www.jibalzone.com/media/example.jpg'),1)
            self.assertEqual(calls.count(URL),2)
            image=next((state/'source-images').iterdir());image.write_bytes(b'tampered')
            collector.collect(state,1,fetch=fetch,refresh_url=URL)
            self.assertEqual(calls.count('https://www.jibalzone.com/media/example.jpg'),2)

    def test_pagination_finds_unseen_products_and_refreshes_later_pages(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            (state / 'workflow.json').write_text(json.dumps({'supplier_sources': [{'url': COLLECTION}]}))
            later = URL + '-later'
            calls = []
            def fetch(url):
                calls.append(url)
                if url.endswith('robots.txt'): return b'User-agent: *\nAllow: /', 'text/plain'
                if url == COLLECTION:
                    return f'<a href="{URL}">a</a><a href="?page=2">next</a><a href="https://evil.test/?page=3">bad</a>'.encode(), 'text/html'
                if url == COLLECTION + '?page=2':
                    return f'<a href="{later}">b</a><a href="?page=2">loop</a>'.encode(), 'text/html'
                if url in [URL, later]: return PRODUCT.replace('EX-16', 'LATER' if url == later else 'EX-16').encode(), 'text/html'
                return b'\xff\xd8\xffexample', 'image/jpeg'
            result = collector.collect(state, 2, fetch=fetch)
            self.assertEqual(result['new_products'], 2)
            self.assertEqual(calls.count(COLLECTION + '?page=2'), 1)
            self.assertFalse(any('evil.test' in u for u in calls))
            self.assertEqual(collector.collect(state, 1, fetch=fetch, refresh_url=later)['observed_products'], 1)

    def test_unseen_products_across_collections_precede_known_refreshes(self):
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder); other=COLLECTION.replace('laptops-computers','tablets'); later=URL+'-tablet'
            (state/'workflow.json').write_text(json.dumps({'supplier_sources':[{'url':COLLECTION},{'url':other}]}))
            (state/'products.json').write_text(json.dumps({'schema_version':1,'products':{'old':{'id':'old','source_observation':{'url':URL,'sku':'EX-16','observed_at':'2000-01-01T00:00:00+00:00','prices':[]}}}}))
            calls=[]
            def fetch(url):
                calls.append(url)
                if url.endswith('robots.txt'):return b'User-agent: *\nAllow: /','text/plain'
                if url in [COLLECTION,other]:return f'<a href="{URL if url==COLLECTION else later}">product</a>'.encode(),'text/html'
                if url in [URL,later]:return PRODUCT.replace('EX-16','TABLET' if url==later else 'EX-16').encode(),'text/html'
                return b'\xff\xd8\xffexample','image/jpeg'
            self.assertEqual(collector.collect(state,1,fetch=fetch)['new_products'],1)
            catalog=json.loads((state/'products.json').read_text())['products']; row=next(p for p in catalog.values() if p['source_observation']['url']==later)
            self.assertEqual(row['source_observation']['collection_url'],other)
            calls.clear();collector.collect(state,1,fetch=fetch,refresh_url=later)
            self.assertIn(other,calls);self.assertNotIn(COLLECTION,calls)

    def test_explicit_refresh_checks_only_the_requested_approved_product(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            (state / 'workflow.json').write_text(json.dumps({'supplier_sources': [{'url': COLLECTION}]}))
            calls = []

            def fetch(url):
                calls.append(url)
                if url.endswith('robots.txt'):
                    return b'User-agent: *\nAllow: /', 'text/plain'
                if url == COLLECTION:
                    return f'<a href="{URL}">Product</a>'.encode(), 'text/html'
                return PRODUCT.encode(), 'text/html'

            result = collector.collect(state, 1, fetch=fetch, refresh_url=URL)
            self.assertEqual(result['observed_products'], 1)
            self.assertIn(URL, calls)
            with self.assertRaisesRegex(ValueError, 'approved collection'):
                collector.collect(state, 1, fetch=fetch, refresh_url=URL + '-unlisted')

    def test_stock_currency_and_selected_variant_are_preserved(self):
        row = collector.parse_product(PRODUCT, URL)
        self.assertEqual(row["sku"], "EX-16")
        self.assertEqual(row["availability"], "out_of_stock")
        self.assertIn("out_of_stock", row["holds"])
        self.assertIn("multiple_source_currencies", row["holds"])
        self.assertEqual(
            row["prices"],
            [
                {"amount": "1000.00", "currency": "USD", "evidence": "metadata"},
                {
                    "amount": "1500000",
                    "currency": "IQD",
                    "evidence": "selected_display",
                },
            ],
        )

    def test_owner_currency_preference_uses_displayed_price_without_conversion(self):
        row = collector.parse_product(PRODUCT, URL)
        collector.select_source_price(
            row, {"preferred_currency": "IQD", "allow_original_USD": True}
        )
        self.assertEqual(row["selected_source_price"]["amount"], "1500000")
        self.assertEqual(row["selected_source_price"]["currency"], "IQD")
        self.assertNotIn("multiple_source_currencies", row["holds"])
        self.assertIn("out_of_stock", row["holds"])
        self.assertFalse(row["sellable"])

    def test_missing_and_invalid_fields_never_become_sellable(self):
        row = collector.parse_product('<h1 class="product_title">Example</h1>', URL)
        self.assertEqual(row["availability"], "unknown")
        self.assertFalse(row["prices"])
        self.assertIn("missing_image", row["holds"])
        self.assertIn("unknown_availability", row["holds"])
        bad = PRODUCT.replace("1,000.00", "NaN").replace(
            "ع.د 1,500,000", "ask for price"
        )
        self.assertFalse(collector.parse_product(bad, URL)["prices"])

    def test_supplier_selection_does_not_fetch_another_catalogue(self):
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder);ecity='https://ecity-iq.com/c/esp-board';calls=[]
            (state/'workflow.json').write_text(json.dumps({'supplier_sources':[{'url':COLLECTION},{'url':ecity}]}))
            def fetch(url):
                calls.append(url)
                if url.endswith('robots.txt'):return b'User-agent: *\nAllow: /','text/plain'
                return b'<html></html>','text/html'
            collector.collect(state,1,fetch=fetch,supplier='ecity')
            self.assertEqual(calls,['https://ecity-iq.com/robots.txt',ecity])
            self.assertRaisesRegex(ValueError,'configured supplier',collector.collect,state,1,fetch=fetch,supplier='unknown')

    def test_urls_and_robots_are_respected(self):
        for url in [
            "http://www.jibalzone.com/ku/product/a",
            "https://evil.test/ku/product/a",
            "https://www.jibalzone.com@127.0.0.1/a",
            "https://www.jibalzone.com:8443/a",
        ]:
            with self.assertRaises(ValueError):
                collector.checked_url(url)
        self.assertEqual(
            collector.discover(
                f'<a href="{URL}">x</a><a href="{URL}">x</a><a href="https://evil.test/ku/product/a">bad</a>',
                COLLECTION,
            ),
            [URL],
        )
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            (state / "workflow.json").write_text(
                json.dumps({"supplier_sources": [{"url": COLLECTION}]})
            )
            calls = []

            def denied(url):
                calls.append(url)
                return b"User-agent: *\nDisallow: /", "text/plain"

            with self.assertRaises(ValueError):
                collector.collect(state, 2, fetch=denied)
            self.assertEqual(calls, ["https://www.jibalzone.com/robots.txt"])
            self.assertFalse((state / "products.json").exists())

    def test_repeat_collection_preserves_owner_data_and_history(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            (state / "workflow.json").write_text(
                json.dumps({"supplier_sources": [{"url": COLLECTION}]})
            )

            def fetch(url):
                if url.endswith("robots.txt"):
                    return b"User-agent: *\nDisallow:", "text/plain"
                if url == COLLECTION:
                    return f'<a href="{URL}">x</a>'.encode(), "text/html"
                if url == URL:
                    return PRODUCT.encode(), "text/html"
                return b"\xff\xd8\xffexample", "image/jpeg"

            first = collector.collect(state, 2, fetch=fetch)
            data = json.loads((state / "products.json").read_text())
            key = next(iter(data["products"]))
            data["products"][key]["owner_note"] = "Keep this note"
            (state / "products.json").write_text(json.dumps(data))
            second = collector.collect(state, 2, fetch=fetch)
            after = json.loads((state / "products.json").read_text())
            self.assertEqual(first["new_products"], 1)
            self.assertEqual(second["new_products"], 0)
            self.assertEqual(len(after["products"]), 1)
            self.assertEqual(after["products"][key]["owner_note"], "Keep this note")
            self.assertEqual(len(list((state / "observations").glob("*.json"))), 2)
            self.assertFalse(after["products"][key]["source_observation"]["sellable"])

            def failed_image(url):
                if "/media/" in url:
                    raise OSError("Image unavailable")
                return fetch(url)

            image = Path(after["products"][key]["source_observation"]["local_image"])
            os.utime(image, (1, 1))
            third = collector.collect(state, 2, fetch=failed_image)
            self.assertEqual(third["observed_products"], 1)
            self.assertEqual(third["attempted_products"], 1)
            after = json.loads((state / "products.json").read_text())
            self.assertIn(
                "source_image_unavailable",
                after["products"][key]["source_observation"]["holds"],
            )
            self.assertEqual(after["products"][key]["owner_note"], "Keep this note")


if __name__ == "__main__":
    unittest.main()
