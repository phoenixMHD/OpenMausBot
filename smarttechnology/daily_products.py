"""Saman's private daily queue. Network writes happen only through Metricool's tools."""
import argparse
import calendar
import fcntl
import hashlib
import json
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from collect_products import atomic_json, collect


RESERVED = {'uncertain', 'scheduled', 'published', 'awaiting_native_verification'}


def load(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_fingerprint(observation):
    fields = ['url', 'sku', 'title', 'specifications', 'condition', 'availability', 'selected_source_price', 'image_url', 'local_image']
    stable = {key: observation.get(key) for key in fields}
    return hashlib.sha256(json.dumps(stable, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def recent(stamp, now, minutes):
    try:
        age = (now - datetime.fromisoformat(stamp.replace('Z', '+00:00'))).total_seconds()
        return 0 <= age <= minutes * 60
    except (ValueError, TypeError, AttributeError):
        return False


@contextmanager
def locked(state):
    with (state / 'daily.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def read_ledger(state):
    ledger = load(state / 'daily-ledger.json')
    if ledger is not None:
        if ledger.get('schema_version') != 1 or not isinstance(ledger.get('intents'), list):
            raise ValueError('Unsupported ledger; existing history was preserved')
        return ledger
    # Import the pilot once without changing its original receipts or clearing its holds.
    legacy = load(state / 'publishing.json', {})
    intents = []
    for row in legacy.get('intents', []):
        intents.append({**row, 'network': row['platform'], 'scheduled_at': row['date'],
            'status': 'scheduled' if row.get('native_id') else 'held',
            'remote_id': str(row['native_id']) if row.get('native_id') else None,
            'remote_uuid': row.get('native_uuid'), 'history': [{'legacy': row.get('status')}]})
    return {'schema_version': 1, 'intents': intents}


def sale_price(observation, workflow):
    price = observation.get('selected_source_price') or {}
    amount = Decimal(price.get('amount', '0'))
    for rule in workflow.get('pricing', {}).get('automation_rules', []):
        if (rule.get('owner_approved') is True and rule.get('currency') == price.get('currency')
                and amount >= Decimal(str(rule['min_source_price']))
                and (rule.get('max_source_price') is None or amount < Decimal(str(rule['max_source_price'])))):
            markup = Decimal(str(rule['markup_percent']))
            if not 20 <= markup <= 30 or amount <= 0 or price['currency'] != 'IQD' or rule.get('delivery_included') is not True:
                raise ValueError('Pricing needs an explicit supported IQD delivery-inclusive rule')
            total = (amount * (1 + markup / 100)).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
            return {'amount': str(total), 'currency': price['currency'], 'delivery_included': True}
    raise ValueError('No approved pricing rule for this source price')


def readiness(workflow, snapshot, now):
    holds = []
    brand = workflow.get('metricool_brand') or {}
    brand_id = str(brand.get('id') or brand.get('brandId') or '') if isinstance(brand, dict) else str(brand)
    if not brand_id or str(snapshot.get('brand_id')) != brand_id or snapshot.get('identity_verified') is not True:
        holds.append('Metricool brand identity is not verified')
    if not recent(snapshot.get('observed_at'), now, 30):
        holds.append('Metricool connection and quota checks must be fresh (30 minutes)')
    if workflow.get('daily', {}).get('enabled') is not True:
        holds.append('Daily publication is not enabled by the owner')
    permission = workflow.get('asset_reuse_permission') or {}
    if permission.get('status') != 'owner_confirmed':
        holds.append('Supplier asset reuse is not confirmed')
    return holds


def allowance(snapshot, ledger, now):
    local = now.astimezone(ZoneInfo('Asia/Baghdad'))
    month = local.strftime('%Y-%m')
    quota = snapshot.get('quota') or {}
    if (quota.get('month') != month or not quota.get('evidence')
            or type(quota.get('limit')) is not int or quota['limit'] < 0
            or type(quota.get('published')) is not int or quota['published'] < 0):
        return 0
    rows = [r for r in ledger['intents'] if r.get('transport', 'metricool') == 'metricool' and r.get('scheduled_at', '')[:7] == month]
    published = sum(r['status'] == 'published' for r in rows)
    pending = sum(r['status'] in RESERVED - {'published'} for r in rows)
    used = max(quota['published'], published) + pending
    # Pace the verified monthly allowance; catch up after downtime without inventing a daily plan limit.
    cumulative = quota['limit'] * local.day // calendar.monthrange(local.year, local.month)[1]
    return max(0, min(quota['limit'] - used, cumulative - used))


def product_hold(row, workflow, now):
    obs = row['source_observation']
    if not recent(obs.get('observed_at'), now, 15):
        return 'Source stock and price need a fresh check (15 minutes)'
    if obs.get('holds') or obs.get('availability') != 'in_stock' or not obs.get('condition'):
        return 'Source has unresolved stock, variant, condition or evidence holds'
    try:
        sale_price(obs, workflow)
    except (ValueError, KeyError) as error:
        return str(error)
    return None


def plan(state, now):
    workflow = load(state / 'workflow.json', {})
    snapshot = load(state / 'metricool.json', {})
    ledger = read_ledger(state)
    holds = readiness(workflow, snapshot, now)
    networks = workflow.get('platforms') or ['facebook', 'instagram']
    for network in networks:
        network = network if isinstance(network, str) else network.get('network', network.get('name', 'unknown'))
        if network not in snapshot.get('connections', []):
            holds.append(f'{network}: disconnected')
        elif workflow.get('daily', {}).get('channel_pilots', {}).get(network, {}).get('passed') is not True:
            holds.append(f'{network}: native publication pilot pending')
    results = defaultdict(Counter)
    for row in ledger['intents']:
        results[row['network']][row['status']] += 1
    products = []
    for row in load(state / 'products.json', {'products': {}})['products'].values():
        products.append({'id': row['id'], 'sku': row['source_observation'].get('sku'),
            'title': row['source_observation'].get('title'), 'source_fingerprint': source_fingerprint(row['source_observation']),
            'hold': product_hold(row, workflow, now)})
    return {'date': now.astimezone(ZoneInfo('Asia/Baghdad')).date().isoformat(),
        'holds': holds, 'allowance_today': allowance(snapshot, ledger, now) if not readiness(workflow, snapshot, now) else 0,
        'products': products, 'results': dict(results),
        'sales': load(state / 'sales.json', {'status': 'unknown_until_owner_confirmed', 'enquiries': [], 'orders': []}),
        'weekly_review_due': load(state / 'weekly-review.json', {}).get('week') != now.astimezone(ZoneInfo('Asia/Baghdad')).strftime('%G-W%V')}


def prepare(state, now=None, collector=collect):
    workflow = load(state / 'workflow.json', {})
    try:
        source = collector(state, workflow.get('daily', {}).get('discovery_batch', 3))
    except (OSError, ValueError) as error:
        source = {'status': 'failed', 'error_type': type(error).__name__, 'detail': str(error)[:500]}
    report = {**plan(state, now or datetime.now(timezone.utc)), 'source_check': source}
    atomic_json(state / 'daily-report.json', report)
    return report


def reserve(state, package, now, pilot=False):
    with locked(state):
        workflow = load(state / 'workflow.json', {})
        snapshot = load(state / 'metricool.json', {})
        ledger = read_ledger(state)
        holds = readiness(workflow, snapshot, now)
        if holds:
            raise ValueError('; '.join(holds))
        row = load(state / 'products.json')['products'][package['product_id']]
        network = package['network']
        if network not in {'facebook', 'instagram'}:
            raise ValueError('Daily feed publishing currently accepts Facebook and Instagram; other networks need format acceptance')
        obs = row['source_observation']
        if any(r['network'] == network and r['status'] != 'held' and (r.get('product_id') == row['id'] or r.get('sku') == obs.get('sku')) for r in ledger['intents']):
            raise ValueError('Product already has a publication intent on this network; reconcile it, never retry automatically')
        hold = product_hold(row, workflow, now)
        if hold:
            raise ValueError(hold)
        if network not in snapshot.get('connections', []):
            raise ValueError(f'{network}: disconnected')
        accepted = workflow.get('daily', {}).get('channel_pilots', {}).get(network, {})
        if pilot:
            authorization = workflow.get('daily', {}).get('pilot_authorizations', {}).get(network, {})
            if authorization.get('owner_approved') is not True or any(r.get('pilot') and r['network'] == network for r in ledger['intents']):
                raise ValueError(f'{network}: no unused owner-authorized controlled pilot')
        elif accepted.get('passed') is not True or not accepted.get('native_url'):
            raise ValueError(f'{network}: native publication pilot has not passed')
        if allowance(snapshot, ledger, now) < 1:
            raise ValueError('No verified monthly quota available in today\'s allocation')
        paired = workflow.get('daily', {}).get('paired_networks', [])
        if not pilot and network in paired:
            today = now.astimezone(ZoneInfo('Asia/Baghdad')).date().isoformat()
            if any(r['network'] in paired and not r.get('pilot') and r['status'] in RESERVED
                    and r.get('scheduled_at', '')[:10] == today and r.get('product_id') != row['id'] for r in ledger['intents']):
                raise ValueError('A paired product is already reserved today; continue preparation without another send')
            for other in paired:
                accepted = workflow.get('daily', {}).get('channel_pilots', {}).get(other, {})
                if other not in snapshot.get('connections', []) or accepted.get('passed') is not True or not accepted.get('native_url'):
                    raise ValueError('A paired channel is disconnected or its native pilot has not passed')
            started = any(r.get('product_id') == row['id'] and r['network'] in paired and r['status'] in RESERVED for r in ledger['intents'])
            if not started and allowance(snapshot, ledger, now) < len(paired):
                raise ValueError('Wait for two publication slots before starting a paired product post')
        if package.get('source_fingerprint') != source_fingerprint(obs) or package.get('sale_price') != sale_price(obs, workflow):
            raise ValueError('Source or sale price changed; rebuild the package')
        path = Path(package['media_path']).resolve()
        if not path.is_relative_to(state.resolve()) or not path.is_file():
            raise ValueError('Use actual media in Saman\'s working folder')
        review = package.get('media_review') or {}
        if review.get('passed') is not True or review.get('sha256') != sha256(path):
            raise ValueError('The reviewed media changed or was not accepted')
        if not package.get('media_url', '').startswith('https://static.metricool.com/'):
            raise ValueError('A verified Metricool-hosted media upload is required')
        if package.get('format') != 'feed' or path.suffix.lower() not in {'.jpg', '.jpeg', '.png'}:
            raise ValueError('Daily publishing currently accepts reviewed image feeds only; reels retain audio clearance holds')
        if not package.get('caption', '').strip() or len(package['caption']) > 2200:
            raise ValueError('Missing or oversized platform caption')
        at = datetime.fromisoformat(package['scheduled_at'])
        if at.tzinfo is None or at <= now or at.astimezone(ZoneInfo('Asia/Baghdad')).date() != now.astimezone(ZoneInfo('Asia/Baghdad')).date():
            raise ValueError('Reserve only a future publication today after the fresh stock check')
        if not 120 <= (at - now).total_seconds() <= 900:
            raise ValueError('Schedule 2–15 minutes ahead so the stock/price check remains current')
        intent = {**package, 'id': str(uuid4()), 'sku': obs.get('sku'), 'status': 'uncertain', 'pilot': pilot, 'source_sha256': obs.get('source_sha256'),
            'scheduled_at': at.astimezone(ZoneInfo('Asia/Baghdad')).isoformat(),
            'created_at': now.isoformat(), 'history': [{'at': now.isoformat(), 'status': 'uncertain', 'detail': 'Intent saved before the single remote write'}]}
        ledger['intents'].append(intent)
        atomic_json(state / 'daily-ledger.json', ledger)
        return {**intent, 'metricool_request': metricool_request(intent, str(snapshot['brand_id']))}


def metricool_request(intent, brand_id):
    at = datetime.fromisoformat(intent['scheduled_at']).astimezone(ZoneInfo('Asia/Baghdad'))
    info = {'publicationDate': {'dateTime': at.strftime('%Y-%m-%dT%H:%M:%S'), 'timezone': 'Asia/Baghdad'},
        'text': intent['caption'], 'providers': [{'network': intent['network']}],
        'media': [intent['media_url']], 'autoPublish': True, 'saveExternalMediaFiles': False,
        'draft': False, 'shortener': False}
    if intent['network'] == 'instagram':
        info['instagramData'] = {'type': 'POST', 'autoPublish': True, 'isAiGenerated': True, 'isPaidPartnership': False}
    else:
        info['facebookData'] = {'type': 'POST'}
    return {'blogId': brand_id, 'date': at.isoformat(), 'info': json.dumps(info, ensure_ascii=False)}


def record_result(state, intent_id, receipt, now):
    with locked(state):
        ledger = read_ledger(state)
        row = next(r for r in ledger['intents'] if r['id'] == intent_id)
        if row['status'] == 'published':
            return row
        if receipt.get('status') == 'scheduled' and receipt.get('id'):
            row.update(status='scheduled', remote_id=str(receipt['id']), remote_uuid=receipt.get('uuid'))
        # Errors/timeouts may follow a successful remote write. Only a reconciled provider error resolves uncertainty.
        row['history'].append({'at': now.isoformat(), 'receipt': receipt})
        atomic_json(state / 'daily-ledger.json', ledger)
        return row


def reconcile(state, snapshot, now):
    with locked(state):
        ledger = read_ledger(state)
        for row in ledger['intents']:
            for post in snapshot.get('posts', []):
                matched = (row.get('remote_uuid') and str(row['remote_uuid']) == str(post.get('uuid'))) or (row.get('remote_id') and str(row['remote_id']) == str(post.get('id')))
                if not matched or row['network'] != post.get('network') or row['status'] == 'published':
                    continue
                status = post.get('status', '').upper()
                if status in {'PUBLISHED', 'SUCCESS'}:
                    row['status'] = 'published' if post.get('native_url') else 'awaiting_native_verification'
                elif status in {'ERROR', 'FAILED'}:
                    row['status'] = 'failed'
                elif status in {'PENDING', 'SCHEDULED'}:
                    row['status'] = 'scheduled'
                else:
                    continue
                event = {'at': now.isoformat(), 'provider': post}
                if not row['history'] or row['history'][-1].get('provider') != post:
                    row['history'].append(event)
        atomic_json(state / 'daily-ledger.json', ledger)
        return ledger


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'plan', 'reserve', 'result', 'reconcile'])
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--input', type=Path)
    parser.add_argument('--intent')
    parser.add_argument('--pilot', action='store_true', help='Consume a separately saved one-use owner pilot authorization')
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    value = load(args.input) if args.input else None
    if args.action == 'prepare':
        result = prepare(args.state)
    elif args.action == 'reserve':
        if value is None:
            parser.error('reserve requires --input package.json')
        row = load(args.state / 'products.json')['products'][value['product_id']]
        refreshed = collect(args.state, 1, refresh_url=row['source_observation']['url'])
        if refreshed['observed_products'] != 1:
            raise ValueError('The immediate source refresh failed; publication is held')
        result = reserve(args.state, value, datetime.now(timezone.utc), pilot=args.pilot)
    elif args.action == 'result':
        result = record_result(args.state, args.intent, value, now)
    elif args.action == 'reconcile':
        result = reconcile(args.state, value or load(args.state / 'metricool.json', {}), now)
    else:
        result = plan(args.state, now)
        atomic_json(args.state / 'daily-report.json', result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
