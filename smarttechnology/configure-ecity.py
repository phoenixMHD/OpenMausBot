"""Apply the owner's Ecity addition without resetting schedules, history or other suppliers."""
import argparse
import json
import shutil
from pathlib import Path
from datetime import datetime, timezone

from collect_products import atomic_json
from daily_products import locked


def configure(state):
    root = Path(__file__).resolve().parent
    profile = json.loads((root / 'ecity-supplier.json').read_text())
    state = Path(state).resolve()
    with locked(state), (state / 'collector.lock').open('a') as collector_lock:
        import fcntl
        fcntl.flock(collector_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        workflow = json.loads((state / 'workflow.json').read_text())
        if workflow.get('daily', {}).get('provider') != 'meta': raise ValueError('Existing native Meta workflow is required')
        backup = state / 'source-checks/ecity-before-workflow.json'
        backup.parent.mkdir(exist_ok=True, mode=0o700)
        if not backup.exists(): atomic_json(backup, workflow)
        key = profile['id']
        background = state / 'backgrounds' / Path(profile['artwork']['background_asset']).name
        background.parent.mkdir(exist_ok=True, mode=0o700)
        shutil.copyfile(root / profile['artwork']['background_asset'], background)
        background.chmod(0o600)
        artwork = {**profile['artwork'], 'background_path': str(background)}
        suppliers = workflow.setdefault('suppliers', {})
        suppliers.setdefault('jibalzone', {'enabled': True, 'asset_reuse_permission': workflow.get('asset_reuse_permission', {}),
            'artwork': {'presentation': 'catalogue', 'background_path': workflow['daily']['approved_backgrounds'][-1]}})
        workflow['suppliers'][key] = {'name': profile['name'], 'enabled': True,
            'asset_reuse_permission': profile['asset_reuse_permission'], 'artwork': artwork}
        for url in profile['collection_urls']:
            if not any(s['url'] == url for s in workflow['supplier_sources']):
                workflow['supplier_sources'].append({'name': profile['name'], 'supplier_id': key,
                    'url': url, 'type': 'public_collection', 'asset_reuse_permission': profile['asset_reuse_permission']})
        workflow['daily']['discovery_batch'] = max(workflow['daily'].get('discovery_batch', 3), profile['discovery_batch'])
        targets = workflow.setdefault('supplier_daily_targets', {'jibalzone': workflow['new_products_per_day']})
        targets[key] = profile['daily_target']
        workflow['new_products_per_day'] = sum(targets.values())
        workflow['publication_policy']['daily_product_count'] = sum(targets.values())
        workflow['publication_policy']['volume_instruction'] = 'Use supplier_daily_targets: distinct new products per account through native Meta; Marketplace counts separately; all source, stock, price, visual and duplicate gates apply.'
        route = workflow['repurpose']['routes']['facebook_marketplace']
        route['daily_limit'] = sum(targets.values())
        if workflow['pricing'].get('mode') != 'negotiation_v1':
            rules = workflow['pricing'].setdefault('automation_rules', [])
            rules[:] = [r for r in rules if r.get('supplier_id') != key]
            rules.insert(0, profile['pricing_rule'])
        backgrounds = workflow['daily'].setdefault('approved_backgrounds', [])
        if str(background) not in backgrounds: backgrounds.append(str(background))
        workflow.setdefault('configuration_events', []).append({'at': datetime.now(timezone.utc).isoformat(),
            'action': 'configure_ecity', 'supplier_daily_targets': targets.copy(), 'pricing_rule': ({'mode':'negotiation_v1','legacy_rule_skipped':True} if workflow['pricing'].get('mode')=='negotiation_v1' else profile['pricing_rule'])})
        atomic_json(state / 'workflow.json', workflow)
        return {'supplier_daily_targets': targets, 'feed_target_per_account': sum(targets.values()),
                'marketplace_target': route['daily_limit'], 'background': str(background), 'publishes': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, required=True)
    print(json.dumps(configure(parser.parse_args().state), ensure_ascii=False))
