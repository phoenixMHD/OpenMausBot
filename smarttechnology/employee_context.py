import argparse
import json
from pathlib import Path
from daily_products import sale_price, sha256
from supplier_policy import supplier_id, supplier_hold, same_product, remaining_by_supplier
from datetime import datetime, timezone


def employee_context(state, role, candidate_limit=12):
    state = Path(state).resolve()
    workflow = json.loads((state / 'workflow.json').read_text())
    def saved(name, default):
        path = state / name
        return json.loads(path.read_text()) if path.exists() else default
    ledger = saved('daily-ledger.json', {'intents': []})
    products = saved('products.json', {'products': []})
    report = saved('daily-report.json', {})
    def feed_used(item, network=None):
        obs = item.get('source_observation', {})
        return any(r.get('format', 'feed') == 'feed' and r['status'] != 'held'
                   and (network is None or r.get('network') == network)
                   and same_product(obs, item.get('id'), r, products.get('products', {}))
                   for r in ledger.get('intents', []))

    items = products.get('products', []) if isinstance(products, dict) else products
    if isinstance(items, dict):
        items = list(items.values())
    result = {
        'role': role, 'state_folder': str(state),
        'workflow_path': str(state / 'workflow.json'),
        'daily_helper': workflow['daily']['script'],
        'publishing_helper': str(Path(workflow['daily']['script']).with_name('native_feeds.py')) if workflow['daily'].get('provider') == 'meta' else workflow['daily']['script'],
        'artwork_helper': str(Path(workflow['daily']['script']).with_name('prepare-artwork.mjs')),
        'message_time_script': str(Path(workflow['daily']['script']).with_name('message-time.mjs')),
        'caption_edit_script': str(Path(workflow['daily']['script']).with_name('caption-edit.mjs')),
        'helper_usage': 'python3 DAILY_HELPER plan --state STATE_FOLDER; quote requires --product SAVED_ID; snapshot requires --input INPUT.json and validates canonical fields before saving metricool.json',
        'snapshot_fields': ['brand_id', 'identity_verified', 'observed_at', 'connections', 'quota', 'posts'],
        'brand': workflow.get('metricool_brand'),
        'platforms': workflow.get('platforms'),
        'publication_provider': workflow['daily'].get('provider', 'metricool'),
        'daily_product_target': workflow.get('new_products_per_day'),
        'supplier_daily_targets': workflow.get('supplier_daily_targets', {}),
        'suppliers': workflow.get('suppliers', {}),
        'publishing_identity': workflow.get('inbox', {}).get('verified_identity') if workflow['daily'].get('provider') == 'meta' else None,
        'inbox': workflow.get('inbox'),
        'specialists': workflow.get('specialists'),
        'report': {key: report.get(key) for key in ['date', 'allowance_today', 'holds', 'source_check']},
        'products': [{'id': item.get('id'), 'title': item.get('source_observation', item).get('title'), 'sku': item.get('source_observation', item).get('sku'), 'hold': item.get('hold'), 'source_holds': item.get('source_observation', {}).get('holds', []), 'availability': item.get('source_observation', {}).get('availability')} for item in items],
        'intents': [{key: item.get(key) for key in ['id', 'product_id', 'network', 'status', 'native_url']} for item in ledger.get('intents', [])],
        'policy': 'Use existing helpers for every live gate/reservation. No uncertain or failed write retries. This summary is not fresh source, account or quota verification.'
    }
    by_id = {item.get('id'): item for item in items}
    prepared = saved('source-checks/prepared-feed-packages.json', {})
    result['prepared_packages'] = [{key: package.get(key) for key in
        ['product_id', 'network', 'media_path', 'source_fingerprint', 'sale_price', 'review_evidence']}
        for package in prepared.get('packages', [])
        if package.get('product_id') in by_id and package.get('media_review', {}).get('passed') is True
        and not feed_used(by_id[package['product_id']], package.get('network'))]
    if role == 'manager':
        result['pending_artwork'] = [{key: row[key] for key in ['product_id', 'bundle_path']} for row in prepared.get('pending_reviews', [])
            if row.get('product_id') in by_id and not feed_used(by_id[row['product_id']])
            and Path(row.get('bundle_path', '')).resolve().is_relative_to(state)
            and Path(row.get('bundle_path', '')).is_file()]
        candidates = []
        held = set()
        preparation_revision = sha256(Path(__file__).with_name('prepare-product.swift'))
        for hold in prepared.get('holds', []):
            if hold.get('code') == 'artwork_preparation_failed' and hold.get('preparation_revision') != preparation_revision:
                continue
            source = by_id.get(hold.get('product_id'), {}).get('source_observation', {})
            image = Path(source.get('local_image', ''))
            rejected_image = hold.get('source_image_sha256') or hold.get('hashes', {}).get('source')
            if ((hold.get('code') in {'artwork_preparation_failed', 'insufficient_source_resolution'} or hold.get('visual_review')) and rejected_image
                    and image.resolve().is_relative_to(state) and image.is_file()
                    and sha256(image) != rejected_image):
                continue
            held.add(hold.get('product_id'))
        for item in items:
            if item.get('id') in held:
                continue
            obs = item.get('source_observation', {})
            if supplier_hold(obs, workflow) or obs.get('holds') or obs.get('availability') != 'in_stock' or obs.get('condition') != 'new':
                continue
            used = feed_used(item)
            if used:
                continue
            try:
                price = sale_price(obs, workflow)
            except (ValueError, KeyError):
                continue
            candidates.append({'id': item['id'], 'supplier_id': supplier_id(obs), 'title': obs.get('title'),
                               'sale_price_requires_fresh_quote': price,
                               'specifications': obs.get('specifications', []),
                               'source_observed_at': obs.get('observed_at')})
        approved = []
        for receipt in workflow.get('daily', {}).get('reviewed_artwork_receipts', []):
            path = Path(receipt)
            if path.is_file() and path.resolve().is_relative_to(state):
                review = json.loads(path.read_text())
                if review.get('passed') is True:
                    approved.append(review.get('product_id'))
        candidates.sort(key=lambda c: c.get('source_observed_at') or '', reverse=True)
        candidates.sort(key=lambda c: c['id'] not in approved)
        supplier_left = {n: remaining_by_supplier(workflow, ledger, by_id, datetime.now(timezone.utc), n) for n in ['facebook', 'instagram']}
        if workflow.get('supplier_daily_targets'):
            candidates = [c for c in candidates if any(supplier_left[n].get(c['supplier_id'], 0) for n in supplier_left)]
            candidates.sort(key=lambda c: -max(supplier_left[n].get(c['supplier_id'], 0) for n in supplier_left))
        result['remaining_by_supplier'] = supplier_left
        available = {key: sum(c['supplier_id'] == key for c in candidates) for key in workflow.get('supplier_daily_targets', {})}
        result['discovery_needed_suppliers'] = [key for key in available if available[key] < max(supplier_left[n].get(key, 0) for n in supplier_left)]
        result['available_candidates_by_supplier'] = available
        result['preparation_candidates'] = candidates[:candidate_limit] if candidate_limit is not None else candidates
        result['candidate_policy'] = 'Saved eligible unposted candidates only; refresh their exact quote before artwork. Empty candidates require discovery, not a held/out-of-stock product.'
        if workflow.get('pricing', {}).get('mode') == 'negotiation_v1':
            from pricing import offer
            research = []
            for item in items:
                if workflow['daily'].get('enabled') is True and (feed_used(item) or item['id'] in held):
                    continue
                obs = item.get('source_observation', {})
                if obs.get('availability') != 'in_stock' or obs.get('condition') != 'new' or obs.get('holds'):
                    continue
                try:
                    offer(obs, workflow['pricing'])
                except (ValueError, KeyError) as error:
                    research.append({'product_id':item['id'],'title':obs.get('title'),'source_url':obs.get('url'),'reason':str(error)})
            result['pricing_research_candidates'] = research[:4]
            result['pricing_policy'] = {key:workflow['pricing'].get(key) for key in ['mode','individual_sale_minimum','batch_policy','tiers','default_costs','reference_authorization']}
    if role == 'publisher':
        result.pop('inbox')
    else:
        result['inbox_channel_contract'] = {
            'Messenger': {'message_channel': 'facebook', 'coverage_key': 'messenger'},
            'Instagram': {'message_channel': 'instagram', 'coverage_key': 'instagram'}}
        test = workflow.get('inbox', {}).get('controlled_test', {})
        row = next((item for item in saved('sales.json', {}).get('enquiries', [])
                    if item.get('channel') == test.get('channel')
                    and item.get('thread_id') == test.get('thread_id')), None)
        result['owner_test_conversation'] = ({key: row.get(key) for key in
            ['channel', 'thread_id', 'message_at', 'text', 'inbound_fingerprint', 'next_action']} if row else None)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--state', required=True, type=Path)
    parser.add_argument('--role', required=True, choices=['manager', 'publisher', 'customer_care'])
    parser.add_argument('--all-candidates', action='store_true', help='Return the qualified queue for local programmatic selection, not model context')
    args = parser.parse_args()
    print(json.dumps(employee_context(args.state, args.role, candidate_limit=None if args.all_candidates else 12), ensure_ascii=False, indent=2))
