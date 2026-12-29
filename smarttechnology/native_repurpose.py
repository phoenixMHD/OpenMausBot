"""Reserve native Stories/listings after a verified feed; this helper never controls a browser."""
import argparse
import struct
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from uuid import uuid4
from zoneinfo import ZoneInfo

from collect_products import atomic_json, collect
from supplier_policy import remaining_by_supplier, supplier_id, same_product
from daily_products import load, locked, product_hold, read_ledger, recent, sale_price, sha256, source_fingerprint, validate_background_removal, verify_reply_price


ROUTES = {'facebook_story': ('facebook', 'story'), 'instagram_story': ('instagram', 'story'),
          'facebook_marketplace': ('facebook', 'marketplace')}


def marketplace_remaining(workflow, ledger, now):
    limit = workflow.get('repurpose', {}).get('routes', {}).get('facebook_marketplace', {}).get('daily_limit')
    if type(limit) is not int or limit < 1:
        return None
    today = now.astimezone(ZoneInfo('Asia/Baghdad')).date()
    used = set()
    for row in ledger['intents']:
        if row.get('route') != 'facebook_marketplace' or row.get('status') == 'held':
            continue
        try:
            created = datetime.fromisoformat(row['created_at'])
            if created.tzinfo is None:
                raise ValueError('Missing time zone')
            if created.astimezone(ZoneInfo('Asia/Baghdad')).date() != today:
                continue
        except (KeyError, ValueError, TypeError):
            pass
        used.add(row.get('product_id') or row['id'])
    return max(0, limit - len(used))


def native_url(url, network, format=None):
    parsed = urlparse(url or '')
    host = (parsed.hostname or '').removeprefix('www.')
    if parsed.scheme != 'https' or parsed.username or parsed.password or parsed.fragment:
        return False
    if network in {'facebook', 'instagram'} and format == 'story' and parsed.netloc == 'business.facebook.com':
        query = parse_qs(parsed.query, keep_blank_values=True)
        required = {'asset_id', 'business_id', 'content_id'}
        return (parsed.path == '/latest/insights/object_insights/'
                and required <= query.keys() <= required | {'nav_ref'}
                and all(len(values) == 1 for values in query.values())
                and all(query[key][0].isascii() and query[key][0].isdecimal()
                        and int(query[key][0]) > 0 for key in required))
    if parsed.query:
        return False
    if host != ('instagram.com' if network == 'instagram' else 'facebook.com'):
        return False
    if format == 'story':
        return parsed.path.startswith('/stories/') and len(parsed.path.strip('/').split('/')) >= 3
    if format == 'marketplace':
        return parsed.path.startswith('/marketplace/item/') and len(parsed.path.strip('/').split('/')) >= 3
    return bool(parsed.path.strip('/'))


def route_hold(workflow, accounts, key, now):
    route = workflow.get('repurpose', {}).get('routes', {}).get(key, {})
    account = accounts.get(key, {})
    if workflow.get('repurpose', {}).get('enabled') is not True or route.get('enabled') is not True:
        return 'Native republishing route is disabled'
    approved_url = route.get('account_url')
    valid_account = native_url(approved_url, ROUTES[key][0])
    if key == 'facebook_marketplace':
        parsed = urlparse(approved_url or '')
        query = parse_qs(parsed.query, keep_blank_values=True)
        if (parsed.scheme == 'https' and parsed.netloc in {'facebook.com', 'www.facebook.com'}
                and parsed.path == '/profile.php' and not parsed.fragment):
            ids = query.get('id', [])
            valid_account = (query.keys() == {'id'} and len(ids) == 1
                and ids[0].isascii() and ids[0].isdecimal() and int(ids[0]) > 0)
    if not valid_account or approved_url != account.get('account_url'):
        return 'An approved native account identity is required'
    if (account.get('identity_verified') is not True or account.get('eligible') is not True
            or not account.get('evidence') or not recent(account.get('observed_at'), now, 30)):
        return 'Native identity, eligibility and composer checks must be fresh (30 minutes)'
    return None


def parent_feed(ledger, product_id, network, parent_id):
    for row in ledger['intents']:
        urls = [row.get('native_url')] + [event.get('provider', {}).get('native_url') for event in row.get('history', [])]
        if (row['id'] == parent_id and row.get('product_id') == product_id and row['network'] == network
                and row.get('format', 'feed') == 'feed' and row['status'] == 'published'
                and any(native_url(url, network) for url in urls)):
            return row
    raise ValueError('A verified published feed for this product and network is required')


def plan(state, now):
    workflow = load(state / 'workflow.json', {})
    ledger, jobs = read_ledger(state), []
    refresh_required = set()
    remaining = marketplace_remaining(workflow, ledger, now)
    accounts = load(state / 'native-accounts.json', {})
    products = load(state / 'products.json', {'products': {}})['products']
    supplier_left = remaining_by_supplier(workflow, ledger, products, now, 'facebook', 'marketplace')
    for parent in ledger['intents']:
        if parent.get('format', 'feed') != 'feed' or parent['status'] != 'published' or parent.get('product_id') not in products:
            continue
        corrected = parent.get('current_advertised_offer')
        if corrected and corrected.get('mode') == 'priced' and corrected.get('image_status') == 'corrected':
            parent = {**parent, **{k: corrected[k] for k in ['media_path', 'media_review', 'sale_price']}}
        for key, (network, format) in ROUTES.items():
            if network != parent['network']:
                continue
            existing = next((row for row in ledger['intents'] if row.get('route') == key
                and row.get('product_id') == parent['product_id'] and row['status'] != 'held'), None)
            hold = route_hold(workflow, accounts, key, now) or product_hold(products[parent['product_id']], workflow, now)
            if not hold and key == 'facebook_marketplace' and sale_price(products[parent['product_id']]['source_observation'], workflow, now).get('mode') == 'manual_quote':
                hold = 'Marketplace requires an owner-agreed batch quantity and total; individual sale unavailable'
            if corrected and (corrected.get('mode') != 'priced' or corrected.get('image_status') != 'corrected'):
                hold = 'Published parent needs a reviewed corrected-price image before derivative reuse'
            route = workflow.get('repurpose', {}).get('routes', {}).get(key, {})
            if (existing is None and hold == 'Native identity, eligibility and composer checks must be fresh (30 minutes)'
                    and accounts.get(key, {}).get('eligible') is True and not route.get('hold')
                    and route.get('pilot', {}).get('passed') is True
                    and (key != 'facebook_marketplace' or remaining)):
                refresh_required.add(key)
            if not hold and workflow['repurpose']['routes'][key].get('pilot', {}).get('passed') is not True:
                hold = 'Native format pilot pending'
            if key == 'facebook_marketplace' and not remaining:
                hold = 'Marketplace daily capacity exhausted or not configured'
            if key == 'facebook_marketplace' and supplier_left and supplier_left.get(supplier_id(products[parent['product_id']]['source_observation']), 0) < 1:
                hold = 'Supplier daily Marketplace allocation is exhausted'
            job = {'product_id': parent['product_id'], 'parent_intent_id': parent['id'], 'route': key,
                'format': format, 'status': existing['status'] if existing else 'pending', 'hold': hold,
                'existing_intent_id': existing['id'] if existing else None,
                'submission_state': existing['status'] if existing else 'not_submitted',
                'next_action': ('prepare_review_and_reserve' if existing is None else
                                'already_recorded' if existing['status'] in {'published', 'failed'} else 'reconcile_only')}
            if format == 'marketplace':
                paths = {'source': products[parent['product_id']]['source_observation'].get('local_image'),
                    'poster': parent.get('media_path'),
                    'cutout': parent.get('media_review', {}).get('render_receipt', {}).get('cutout_path')}
                for name, value in paths.items():
                    path = Path(value).resolve() if isinstance(value, str) else None
                    paths[name] = str(path) if path and path.is_relative_to(state.resolve()) and path.is_file() and path.stat().st_size <= 20 * 1024 * 1024 else None
                paths['source_sha256'] = sha256(Path(paths['source'])) if paths['source'] else None
                paths['poster_sha256'] = parent.get('media_review', {}).get('sha256')
                job['review_files'] = paths
            jobs.append(job)
    return {'remaining_by_supplier': supplier_left, 'refresh_required_routes': sorted(refresh_required),
        'remaining_by_route': {'facebook_marketplace': remaining},
        'jobs': jobs, 'pending_jobs': [job for job in jobs if job['existing_intent_id'] is None
        and (job['route'] != 'facebook_marketplace' or remaining)
        and workflow.get('repurpose', {}).get('enabled') is True
        and workflow.get('repurpose', {}).get('routes', {}).get(job['route'], {}).get('enabled') is True
        and not workflow.get('repurpose', {}).get('routes', {}).get(job['route'], {}).get('hold')
        and job.get('hold') != 'Supplier daily Marketplace allocation is exhausted'],
        'publishes': False, 'metricool_slots_consumed': 0}


def reserve(state, package, now, pilot=False):
    with locked(state):
        workflow = load(state / 'workflow.json', {})
        key = package['route']
        if key not in ROUTES:
            raise ValueError('Unsupported native republishing route')
        network, format = ROUTES[key]
        hold = route_hold(workflow, load(state / 'native-accounts.json', {}), key, now)
        if hold:
            raise ValueError(hold)
        if workflow.get('asset_reuse_permission', {}).get('status') != 'owner_confirmed':
            raise ValueError('Supplier asset reuse must be confirmed')
        ledger = read_ledger(state)
        if key == 'facebook_marketplace' and not marketplace_remaining(workflow, ledger, now):
            raise ValueError('Marketplace daily capacity exhausted or not configured')
        products = load(state / 'products.json')['products']
        product = products[package['product_id']]
        obs, route = product['source_observation'], workflow['repurpose']['routes'][key]
        if format == 'marketplace' and sale_price(obs, workflow, now).get('mode') == 'manual_quote':
            raise ValueError('Marketplace needs an owner-agreed batch quantity and total; never list an individual or placeholder price')
        supplier_left = remaining_by_supplier(workflow, ledger, products, now, network, format)
        if format == 'marketplace' and supplier_left and supplier_left.get(supplier_id(obs), 0) < 1:
            raise ValueError('Supplier daily Marketplace allocation is exhausted')
        parent = parent_feed(ledger, product['id'], network, package['parent_intent_id'])
        corrected = parent.get('current_advertised_offer')
        if corrected:
            if corrected.get('mode') != 'priced' or corrected.get('image_status') != 'corrected':
                raise ValueError('Published parent needs a reviewed corrected-price image before derivative reuse')
            parent = {**parent, **{k: corrected[k] for k in ['media_path', 'media_review', 'sale_price']}}
        if any(row.get('route') == key and row['status'] != 'held'
                and same_product(obs, product['id'], row, products) for row in ledger['intents']):
            raise ValueError('Product already has a native intent here; reconcile it, never automatically resend')
        if pilot:
            if route.get('pilot_authorized') is not True or any(row.get('route') == key and row.get('pilot') for row in ledger['intents']):
                raise ValueError('No unused owner-authorized native pilot')
        elif route.get('pilot', {}).get('passed') is not True or not native_url(route['pilot'].get('native_url'), network, format):
            raise ValueError('Native format pilot has not passed')
        hold = product_hold(product, workflow, now)
        if hold:
            raise ValueError(hold)
        if package.get('source_fingerprint') != source_fingerprint(obs) or package.get('sale_price') != sale_price(obs, workflow):
            raise ValueError('Source or sale price changed; rebuild this derivative')
        verify_reply_price(package.get('caption', ''), package['sale_price'])
        verify_reply_price(package.get('listing', {}).get('description', ''), package['sale_price'])
        media = Path(package['media_path']).resolve()
        review = package.get('media_review', {})
        if (not media.is_relative_to(state.resolve()) or not media.is_file() or media.stat().st_size > 20 * 1024 * 1024
                or review.get('passed') is not True or review.get('sha256') != sha256(media)):
            raise ValueError('Use unchanged reviewed media from this employee folder')
        validate_background_removal(state, media, review)
        if format == 'story':
            with media.open('rb') as image:
                header = image.read(24)
            if len(header) != 24 or header[:8] != b'\x89PNG\r\n\x1a\n' or struct.unpack('>II', header[16:24]) != (1080, 1920):
                raise ValueError('Native image Stories require a reviewed 1080x1920 PNG')
        else:
            if parent.get('media_review', {}).get('passed') is not True or review.get('sha256') != parent.get('media_review', {}).get('sha256'):
                raise ValueError('Marketplace must reuse this product\'s exact published feed image')
            with media.open('rb') as image:
                signature = image.read(8)
            if signature != b'\x89PNG\r\n\x1a\n' and signature[:3] != b'\xff\xd8\xff':
                raise ValueError('Marketplace image must be a reviewed PNG or JPEG')
            listing = package.get('listing', {})
            if (listing.get('title') != obs.get('public_title', obs.get('title')) or listing.get('condition') != obs.get('condition')
                    or not listing.get('category') or not listing.get('description') or not route.get('location')
                    or listing.get('location') != route['location']):
                raise ValueError('Marketplace listing needs source title/condition, native category, approved location and description')
        intent = {**package, 'id': str(uuid4()), 'transport': 'browser', 'network': network, 'format': format,
            'sku': obs.get('sku'), 'account_url': route['account_url'], 'parent_intent_id': parent['id'],
            'status': 'uncertain', 'pilot': pilot, 'created_at': now.isoformat(),
            'history': [{'at': now.isoformat(), 'status': 'uncertain', 'detail': 'Saved before a single native Publish action'}]}
        ledger['intents'].append(intent)
        atomic_json(state / 'daily-ledger.json', ledger)
        return intent


def record_result(state, intent_id, receipt, now):
    with locked(state):
        ledger = read_ledger(state)
        row = next(row for row in ledger['intents'] if row['id'] == intent_id and row.get('transport') == 'browser')
        if row['status'] in {'published', 'failed'}:
            return row
        status = receipt.get('status')
        if status not in {'published', 'failed', 'uncertain'}:
            raise ValueError('Native result must be published, failed or uncertain')
        if status != 'uncertain':
            evidence = Path(receipt.get('evidence_path', '')).resolve()
            if (receipt.get('account_url') != row['account_url'] or receipt.get('verified') is not True
                    or not evidence.is_relative_to(state.resolve()) or not evidence.is_file()
                    or receipt.get('evidence_sha256') != sha256(evidence)):
                raise ValueError('A native read-back evidence file and its unchanged hash are required')
            if status == 'published' and not native_url(receipt.get('native_url'), row['network'], row['format']):
                raise ValueError('A verified native URL for this destination is required')
            if status == 'failed' and not receipt.get('detail'):
                raise ValueError('Record the explicit native failure; a timeout remains uncertain')
            row['status'] = status
            if status == 'published':
                row['native_url'] = receipt['native_url']
        row['history'].append({'at': now.isoformat(), 'receipt': receipt})
        atomic_json(state / 'daily-ledger.json', ledger)
        return row


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'reserve', 'result'])
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--input', type=Path)
    parser.add_argument('--intent')
    parser.add_argument('--pilot', action='store_true')
    args = parser.parse_args()
    if args.input and args.input.stat().st_size > 65536:
        parser.error('Native publication package exceeds 64 KiB')
    value = load(args.input) if args.input else None
    if args.action == 'plan':
        result = plan(args.state, datetime.now(timezone.utc))
    elif args.action == 'reserve':
        if not value:
            parser.error('reserve requires --input')
        obs = load(args.state / 'products.json')['products'][value['product_id']]['source_observation']
        if collect(args.state, 1, refresh_url=obs['url'])['observed_products'] != 1:
            raise ValueError('Fresh source check failed; native publishing held')
        result = reserve(args.state, value, datetime.now(timezone.utc), args.pilot)
    else:
        if not value or not args.intent:
            parser.error('result requires --input and --intent')
        result = record_result(args.state, args.intent, value, datetime.now(timezone.utc))
    import json
    print(json.dumps(result, ensure_ascii=False, indent=2))
