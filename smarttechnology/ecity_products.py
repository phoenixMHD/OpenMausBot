"""Read Ecity's public, server-rendered product evidence without selecting variants."""
import json
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit


class ProductState(HTMLParser):
    def __init__(self):
        super().__init__(); self.kind = None; self.parts = []; self.schemas = []; self.states = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'script' and attrs.get('type') in {'application/ld+json', 'application/json'}:
            self.kind = attrs['type']; self.parts = []

    def handle_data(self, text):
        if self.kind: self.parts.append(text)

    def handle_endtag(self, tag):
        if tag != 'script' or not self.kind: return
        value = json.loads(''.join(self.parts))
        if self.kind == 'application/ld+json': self.schemas.extend(value if isinstance(value, list) else [value])
        else: self.states.append(value)
        self.kind = None


def parse_product(html, url):
    if len(html) > 2 * 1024 * 1024: raise ValueError('Product HTML exceeds 2 MiB')
    parser = ProductState(); parser.feed(html)
    schema = next((p for p in parser.schemas if p.get('@type') == 'Product' and p.get('url') == url), None)
    endpoint = 'https://api.ecity-iq.com/api/store/products/' + urlsplit(url).path.removeprefix('/p/')
    data = next((v.get('b', {}).get('data') for state in parser.states for v in state.values()
                 if isinstance(v, dict) and v.get('u') == endpoint), None)
    if not schema or not isinstance(data, dict): raise ValueError('No matching public Ecity product evidence')
    offer = schema.get('offers', {}); variants = data.get('variants', [])
    holds = []
    if len(variants) != 1 or data.get('options'): holds.append('ambiguous_variant')
    selected = variants[0] if len(variants) == 1 and not data.get('options') else {}
    from collect_products import amount, checked_url
    price = amount(str(selected.get('price', '')))
    if price != amount(str(offer.get('price', ''))): holds.append('conflicting_price')
    currency = offer.get('priceCurrency')
    prices = [{'amount': price, 'currency': currency, 'evidence': 'selected_display'}] if price and currency in {'IQD', 'USD'} else []
    schema_stock = offer.get('availability', '').rsplit('/', 1)[-1]
    stock = selected.get('inStock')
    availability = 'in_stock' if stock is True and schema_stock == 'InStock' else 'out_of_stock' if stock is False and schema_stock == 'OutOfStock' else 'unknown'
    if availability == 'unknown': holds.append('conflicting_stock')
    condition = {'NewCondition': 'new', 'UsedCondition': 'used', 'RefurbishedCondition': 'refurbished'}.get(schema.get('itemCondition', offer.get('itemCondition', '')).rsplit('/', 1)[-1], 'unknown')
    if re.search(r'\b(?:used|refurbished)\b|مستعمل', data.get('title', ''), re.I) and condition == 'new': holds.append('conflicting_condition')
    images = []
    for image in data.get('gallery', []):
        try:
            checked_url(image)
            if urlsplit(image).hostname == 'media.otek.io' and urlsplit(image).path.startswith('/media/'): images.append(image)
        except ValueError: pass
    specs = [{'label': str(k), 'value': str(v)} for k, v in data.get('specs', {}).items() if isinstance(v, (str, int, float))]
    sku = selected.get('sku') or schema.get('sku')
    if selected.get('sku') and schema.get('sku') and selected['sku'] != schema['sku']:
        holds.append('conflicting_sku')
    if data.get('inStock') is not None and data['inStock'] is not stock:
        holds.append('conflicting_stock')
    for missing, reason in [(not data.get('title'), 'missing_title'), (not sku and not data.get('id'), 'missing_product_identity'), (not prices, 'missing_price'), (not images, 'missing_image'), (availability == 'out_of_stock', 'out_of_stock'), (condition == 'unknown', 'unknown_condition')]:
        if missing: holds.append(reason)
    return {'url': url, 'supplier_id': 'ecity', 'title': data.get('title'), 'sku': sku,
            'public_title': re.sub(r'\s*#[A-Z]*\d+\b(?:\s+\d{5,})?\s*$', '', data.get('title', '').replace(sku or '\0', ''), flags=re.I).strip(),
            'supplier_product_id': data.get('id'), 'supplier_variant_id': selected.get('id'), 'description': schema.get('description', '')[:4000],
            'specifications': specs[:40], 'category': schema.get('category') or (data.get('categoryNames') or [None])[0],
            'condition': condition, 'availability': availability, 'prices': prices,
            'image_url': images[0] if images else None, 'image_candidates': images,
            'holds': holds, 'sellable': False}
