import argparse
import json
from pathlib import Path


def employee_context(state, role):
    state = Path(state).resolve()
    workflow = json.loads((state / 'workflow.json').read_text())
    def saved(name, default):
        path = state / name
        return json.loads(path.read_text()) if path.exists() else default
    ledger = saved('daily-ledger.json', {'intents': []})
    products = saved('products.json', {'products': []})
    report = saved('daily-report.json', {})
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
        'helper_usage': 'python3 DAILY_HELPER plan --state STATE_FOLDER; quote requires --product SAVED_ID; snapshot requires --input INPUT.json and validates canonical fields before saving metricool.json',
        'snapshot_fields': ['brand_id', 'identity_verified', 'observed_at', 'connections', 'quota', 'posts'],
        'brand': workflow.get('metricool_brand'),
        'platforms': workflow.get('platforms'),
        'publication_provider': workflow['daily'].get('provider', 'metricool'),
        'daily_product_target': workflow.get('new_products_per_day'),
        'publishing_identity': workflow.get('inbox', {}).get('verified_identity') if workflow['daily'].get('provider') == 'meta' else None,
        'inbox': workflow.get('inbox'),
        'specialists': workflow.get('specialists'),
        'report': {key: report.get(key) for key in ['date', 'allowance_today', 'holds', 'source_check']},
        'products': [{'id': item.get('id'), 'title': item.get('source_observation', item).get('title'), 'sku': item.get('source_observation', item).get('sku'), 'hold': item.get('hold')} for item in items],
        'intents': [{key: item.get(key) for key in ['id', 'product_id', 'network', 'status', 'native_url']} for item in ledger.get('intents', [])],
        'policy': 'Use existing helpers for every live gate/reservation. No uncertain or failed write retries. This summary is not fresh source, account or quota verification.'
    }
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
    args = parser.parse_args()
    print(json.dumps(employee_context(args.state, args.role), ensure_ascii=False, indent=2))
