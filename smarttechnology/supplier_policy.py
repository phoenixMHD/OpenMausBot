"""Supplier-scoped permissions and daily allocations on the existing ledger."""
from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo


def supplier_id(observation):
    return {'www.jibalzone.com': 'jibalzone', 'ecity-iq.com': 'ecity'}.get(urlsplit(observation.get('url', '')).hostname, observation.get('supplier_id'))


def supplier_hold(observation, workflow):
    key = supplier_id(observation)
    settings = workflow.get('suppliers', {}).get(key)
    if settings is not None and (settings.get('enabled') is not True or settings.get('asset_reuse_permission', {}).get('status') != 'owner_confirmed'):
        return 'Supplier is disabled or its asset reuse permission is unconfirmed'
    if key == 'ecity' and settings is None:
        return 'Ecity supplier permission is not configured'
    return None


def remaining_by_supplier(workflow, ledger, products, now, network, format='feed'):
    targets = workflow.get('supplier_daily_targets', {})
    today = now.astimezone(ZoneInfo('Asia/Baghdad')).date()
    used = {key: set() for key in targets}
    for row in ledger['intents']:
        if row.get('network') != network or row.get('format', 'feed') != format or row['status'] == 'held': continue
        if format == 'feed' and row['status'] in {'failed', 'withdrawn'}: continue
        stamp = (row.get('scheduled_at') if format == 'feed' else None) or row.get('created_at')
        if not stamp: continue
        date = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        if date.tzinfo is None: raise ValueError('Supplier history needs timezone-aware dates')
        if date.astimezone(ZoneInfo('Asia/Baghdad')).date() != today: continue
        key = supplier_id(products.get(row.get('product_id'), {}).get('source_observation', {'url': row.get('source_url', '')}))
        if key in used: used[key].add(row.get('product_id') or row['id'])
    if any(type(value) is not int or value < 1 for value in targets.values()): raise ValueError('Supplier daily targets must be positive integers')
    return {key: max(0, target - len(used[key])) for key, target in targets.items()}


def same_product(observation, product_id, intent, products):
    prior = products.get(intent.get('product_id'), {}).get('source_observation', {})
    prior_url = intent.get('source_url') or prior.get('url', '')
    prior_supplier = supplier_id({'url': prior_url}) or intent.get('supplier_id') or 'jibalzone'
    return (intent.get('product_id') == product_id or bool(observation.get('url')) and prior_url == observation['url']
            or bool(observation.get('sku')) and intent.get('sku') == observation['sku']
            and supplier_id(observation) == prior_supplier)
