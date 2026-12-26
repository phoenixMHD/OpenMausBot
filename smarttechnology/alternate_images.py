"""Stage and review exact-product public photos; supplier quotes remain authoritative."""
import argparse
import fcntl
import hashlib
import ipaddress
import json
import socket
import subprocess
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from uuid import uuid4
from collect_products import atomic_json

LIMIT = 20 * 1024 * 1024
CHECKS = ['model_variant', 'layout', 'connectors', 'markings', 'accessories', 'clean_photo']


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def public_url(url):
    parts = urlsplit(url)
    if (parts.scheme != 'https' or not parts.hostname or '.' not in parts.hostname
            or parts.username or parts.password or parts.port not in (None, 443)
            or parts.fragment or any(c.isspace() for c in url)):
        raise ValueError('Use a public HTTPS URL without credentials or fragments')
    try:
        if not ipaddress.ip_address(parts.hostname).is_global:
            raise ValueError('Private addresses are forbidden')
    except ValueError as error:
        if parts.hostname.replace('.', '').isdigit() or ':' in parts.hostname:
            raise ValueError('Use a public hostname') from error
    if parts.hostname.endswith(('.localhost', '.local', '.internal', '.test')):
        raise ValueError('Use a public hostname')
    return url


def fetch_public(url):
    host = urlsplit(public_url(url)).hostname
    addresses = {r[4][0] for r in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):
        raise ValueError('Image source must resolve only to public addresses')
    address = sorted(addresses)[0]
    pinned = f'[{address}]' if ':' in address else address
    result = subprocess.run(['curl', '--fail', '--silent', '--show-error', '--noproxy', '*',
        '--max-time', '25', '--max-filesize', str(LIMIT), '--proto', '=https', '--globoff',
        '--resolve', f'{host}:443:{pinned}', '--dump-header', '-', url], capture_output=True, timeout=30)
    if result.returncode:
        raise OSError('Public image source request failed')
    header, body = result.stdout.split(b'\r\n\r\n', 1)
    if int(header.splitlines()[0].split()[1]) != 200 or len(body) > LIMIT:
        raise ValueError('Public image sources require bounded HTTP 200; inspect redirects separately')
    mime = next((line.split(b':', 1)[1].decode().strip().split(';')[0].lower()
                 for line in header.splitlines() if line.lower().startswith(b'content-type:')), '')
    return body, mime


def identity(obs):
    return {k: obs.get(k) for k in ['url', 'sku', 'title', 'supplier_variant_id',
                                   'condition', 'specifications', 'image_candidates']}


def image_reference(url):
    parts = urlsplit(url)
    return parts._replace(netloc=parts.netloc.removeprefix('www.')).geturl()


def private_file(state, path):
    path = Path(path).resolve()
    if not path.is_relative_to(Path(state).resolve()) or not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError('Use bounded private working-folder files')
    return path


class PageImages(HTMLParser):
    def __init__(self, url):
        super().__init__(); self.url = url; self.images = set(); self.text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        value = (attrs.get('src') or attrs.get('data-src')) if tag == 'img' else (
            attrs.get('content') if tag == 'meta' and attrs.get('property') == 'og:image' else None)
        if tag == 'a' and urlsplit(attrs.get('href', '')).path.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
            value = attrs['href']
        if value:
            self.images.add(urljoin(self.url, value))

    def handle_data(self, text):
        self.text.append(text)


def stage(state, candidate, fetch=fetch_public):
    state = Path(state).resolve()
    obs = json.loads((state/'products.json').read_text())['products'][candidate['product_id']]['source_observation']
    page_url, image_url = public_url(candidate['page_url']), public_url(candidate['image_url'])
    identifiers = candidate.get('identifiers', [])
    if not 2 <= len(identifiers) <= 8 or any(not isinstance(v, str) or len(v.strip()) < 2 for v in identifiers):
        raise ValueError('Supply 2–8 exact model/variant identifiers from both product sources')
    if not isinstance(candidate.get('reuse_basis'), str) or len(candidate['reuse_basis'].strip()) < 20:
        raise ValueError('Record the basis for using this product photo')
    raw, mime = fetch(page_url)
    if mime != 'text/html' or len(raw) > 2 * 1024 * 1024:
        raise ValueError('A bounded public product page is required')
    parser = PageImages(page_url); parser.feed(raw.decode('utf-8'))
    text = ' '.join(' '.join(parser.text).split()).casefold()
    source = json.dumps(identity(obs), ensure_ascii=False).casefold()
    if any(v.casefold() not in text or v.casefold() not in source for v in identifiers):
        raise ValueError('Model/variant identifiers must match both product sources')
    linked_image = next((url for url in parser.images if image_reference(url) == image_reference(image_url)), None)
    if not linked_image:
        raise ValueError('Candidate photo must be linked by that public product page')
    data, mime = fetch(image_url)
    ext = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp'}.get(mime)
    valid = (mime == 'image/jpeg' and data.startswith(b'\xff\xd8\xff')
             or mime == 'image/png' and data.startswith(b'\x89PNG\r\n\x1a\n')
             or mime == 'image/webp' and data.startswith(b'RIFF') and data[8:12] == b'WEBP')
    if not ext or not valid or len(data) > LIMIT:
        raise ValueError('Candidate must be a bounded JPEG, PNG or WebP photo')
    folder = state/'source-checks'/'alternate-images'/str(uuid4()); folder.mkdir(parents=True, mode=0o700)
    photo, page = folder/('candidate'+ext), folder/'product-page.html'
    photo.write_bytes(data); photo.chmod(0o600); page.write_bytes(raw); page.chmod(0o600)
    reference = private_file(state, obs.get('supplier_reference_image', obs['local_image']))
    paths = {'reference': str(reference), 'candidate': str(photo), 'page': str(page)}
    bundle = {**candidate, 'linked_image_url': linked_image, 'identity': identity(obs), 'paths': paths,
              'hashes': {k: sha(v) for k, v in paths.items()}, 'observed_at': datetime.now(timezone.utc).isoformat(),
              'supplier_image_url': obs.get('supplier_image_url', obs['image_url']),
              'bundle_path': str(folder/'bundle.json'), 'requires_visual_review': True}
    atomic_json(Path(bundle['bundle_path']), bundle)
    return bundle


def approve(state, review):
    state = Path(state).resolve()
    bundle = json.loads(private_file(state, review['bundle_path']).read_text())
    if (review.get('passed') is not True or review.get('hashes') != bundle['hashes']
            or any(not isinstance(review.get('checks', {}).get(k), str)
                   or len(review['checks'][k].strip()) < 12 for k in CHECKS)):
        raise ValueError('Review all exact-product identity and clean-photo checks against the staged hashes')
    for key, path in bundle['paths'].items():
        if sha(private_file(state, path)) != bundle['hashes'][key]:
            raise ValueError('Staged review files changed')
    with (state/'collector.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        catalog = json.loads((state/'products.json').read_text())
        obs = catalog['products'][bundle['product_id']]['source_observation']
        if identity(obs) != bundle['identity']:
            raise ValueError('Supplier product identity changed; recheck this candidate')
        receipt = bundle | {'review': review, 'approved_at': datetime.now(timezone.utc).isoformat()}
        destination = state/'source-checks'/'alternate-images'/(bundle['product_id']+'.json')
        atomic_json(destination, receipt)
        apply_saved(state, bundle['product_id'], obs)
        atomic_json(state/'products.json', catalog)
    return {'product_id': bundle['product_id'], 'receipt': str(destination), 'requires_artwork_review': True, 'published': False}


def apply_saved(state, product_id, obs):
    state = Path(state).resolve()
    receipt = state/'source-checks'/'alternate-images'/(product_id+'.json')
    if not receipt.is_file():
        return False
    saved = json.loads(receipt.read_text())
    if saved['identity'] != identity(obs):
        return False
    photo = private_file(state, saved['paths']['candidate'])
    if sha(photo) != saved['hashes']['candidate']:
        raise ValueError('Approved alternate product photo changed')
    obs.update(local_image=str(photo), image_url=saved['image_url'],
               supplier_image_url=saved['supplier_image_url'], supplier_reference_image=saved['paths']['reference'],
               image_provenance=str(receipt), image_verification='exact_product_photo_reviewed_by_hash')
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['stage', 'approve'])
    parser.add_argument('--state', required=True, type=Path)
    parser.add_argument('--input', required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps((stage if args.action == 'stage' else approve)(args.state, json.loads(args.input.read_text())), ensure_ascii=False))
