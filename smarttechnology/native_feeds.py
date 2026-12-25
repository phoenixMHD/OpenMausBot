"""Native Meta feed reservations share the existing publication ledger; no browser writes."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from uuid import uuid4
from zoneinfo import ZoneInfo

import daily_products as daily
from collect_products import atomic_json, collect
from native_repurpose import native_url
from supplier_policy import remaining_by_supplier, supplier_id, same_product


def account_matches(workflow, evidence):
    expected = workflow.get('inbox', {})
    source = urlparse(evidence.get('source_url', ''))
    query = parse_qs(source.query)
    return (source.scheme == 'https' and source.netloc == 'business.facebook.com'
        and source.path.startswith('/latest/')
        and all(expected.get(k) and str(evidence.get(k)) == str(expected[k])
            and query.get(k) == [str(expected[k])] for k in ['asset_id', 'business_id']))


def save_snapshot(state, snapshot, now):
    workflow = daily.load(state / 'workflow.json', {})
    if (not isinstance(snapshot, dict) or not account_matches(workflow, snapshot)
            or snapshot.get('identity_verified') is not True or not daily.recent(snapshot.get('observed_at'), now, 30)
            or snapshot.get('scheduling_available') is not True or not snapshot.get('evidence')
            or not isinstance(snapshot.get('connections'), list)
            or any(n not in {'facebook', 'instagram'} for n in snapshot['connections'])):
        raise ValueError('Fresh observed Meta account identity, destinations and scheduling evidence are required')
    saved = {k: snapshot[k] for k in ['asset_id', 'business_id', 'source_url', 'identity_verified',
        'observed_at', 'connections', 'scheduling_available', 'evidence']}
    atomic_json(state / 'meta-publishing.json', saved)
    return saved


def readiness(state, now):
    workflow = daily.load(state / 'workflow.json', {})
    snapshot = daily.load(state / 'meta-publishing.json', {})
    holds = []
    if workflow.get('daily', {}).get('provider') != 'meta' or workflow.get('daily', {}).get('enabled') is not True:
        holds.append('Native Meta publishing is not enabled')
    try:
        verified = (account_matches(workflow, snapshot) and snapshot.get('identity_verified') is True
            and snapshot.get('scheduling_available') is True and snapshot.get('evidence')
            and daily.recent(snapshot.get('observed_at'), now, 30))
    except (TypeError, ValueError):
        verified = False
    if not verified:
        holds.append('Fresh Meta identity, destination and composer/scheduling checks are required')
    if workflow.get('asset_reuse_permission', {}).get('status') != 'owner_confirmed':
        holds.append('Supplier asset reuse is not confirmed')
    return holds


def remaining(state, now):
    workflow = daily.load(state / 'workflow.json', {})
    target = workflow.get('new_products_per_day')
    if type(target) is not int or target < 1:
        raise ValueError('An explicit positive daily distinct-product target is required')
    today = now.astimezone(ZoneInfo('Asia/Baghdad')).date()
    used = {n: set() for n in ['facebook', 'instagram']}
    for row in daily.read_ledger(state)['intents']:
        if row.get('network') not in used or row.get('format', 'feed') != 'feed' or row['status'] in {'held', 'failed', 'withdrawn'}:
            continue
        at = row.get('scheduled_at') or row.get('created_at')
        if not at:
            continue
        stamp = datetime.fromisoformat(at.replace('Z', '+00:00'))
        if stamp.tzinfo is None:
            raise ValueError('Publication history needs timezone-aware dates; review it before scheduling')
        if stamp.astimezone(ZoneInfo('Asia/Baghdad')).date() == today:
            used[row['network']].add(row.get('product_id') or row.get('sku') or row['id'])
    return {n: max(0, target - len(ids)) for n, ids in used.items()}


def passed_pilot(state, network):
    accepted = daily.load(state / 'workflow.json', {}).get('daily', {}).get('meta', {}).get('channel_pilots', {}).get(network, {})
    return accepted.get('passed') is True and native_url(accepted.get('native_url'), network) and any(
        r['id'] == accepted.get('intent_id') and r.get('provider') == 'meta' and r.get('pilot')
        and r['network'] == network and r['status'] == 'published' and r.get('native_url') == accepted['native_url']
        for r in daily.read_ledger(state)['intents'])


def plan(state, now):
    result = daily.plan(state, now)
    holds = readiness(state, now)
    workflow = daily.load(state / 'workflow.json', {})
    snapshot = daily.load(state / 'meta-publishing.json', {})
    for n in workflow.get('platforms', ['facebook', 'instagram']):
        if n not in snapshot.get('connections', []): holds.append(n + ': native destination not verified')
        if not passed_pilot(state, n):
            holds.append(n + ': native scheduling/publication pilot pending')
    left = remaining(state, now)
    supplier_left = {n: remaining_by_supplier(workflow, daily.read_ledger(state), daily.load(state / 'products.json')['products'], now, n) for n in left}
    maximum = workflow.get('daily', {}).get('max_products_per_slot', 1)
    if type(maximum) is not int or not 1 <= maximum <= workflow['new_products_per_day']:
        raise ValueError('Choose a positive per-slot product limit within the daily target')
    slots_left = max(1, 19 - now.astimezone(ZoneInfo('Asia/Baghdad')).hour)
    preparation_pairs = min(maximum, (max(left.values()) + slots_left - 1) // slots_left) if workflow['daily'].get('enabled') is True else 0
    pairs = preparation_pairs if not holds else 0
    return {**result, 'provider': 'meta', 'holds': holds, 'remaining_by_network': left,
        'allowance_today': sum(left.values()) if not holds else 0, 'remaining_by_supplier': supplier_left,
        'daily_product_target': workflow['new_products_per_day'], 'product_pairs_this_slot': pairs, 'preparation_product_pairs_this_slot': preparation_pairs, 'metricool_slots_consumed': 0}


def reserve(state, package, now, pilot=False):
    with daily.locked(state):
        workflow = daily.load(state / 'workflow.json', {})
        holds = readiness(state, now)
        if holds: raise ValueError('; '.join(holds))
        network = package['network']
        if network not in {'facebook', 'instagram'}: raise ValueError('Only native Facebook and Instagram image feeds are supported')
        snapshot = daily.load(state / 'meta-publishing.json', {})
        if network not in snapshot['connections']: raise ValueError('Native destination not verified')
        products = daily.load(state / 'products.json')['products']
        product = products[package['product_id']]; obs = product['source_observation']
        ledger = daily.read_ledger(state)
        for old in ledger['intents']:
            same = same_product(obs, product['id'], old, products)
            if old['network'] == network and old.get('format', 'feed') == 'feed' and old['status'] != 'held' and same:
                raise ValueError('Product already has a publication intent; never repost or retry it on another provider')
        route = workflow['daily'].get('meta', {})
        if pilot:
            authorization = route.get('pilot_authorizations', {}).get(network, {})
            previous = [r for r in ledger['intents'] if r.get('provider') == 'meta' and r.get('pilot') and r['network'] == network]
            if (authorization.get('owner_approved') is not True or previous and (
                    authorization.get('replaces_intent_id') != previous[-1]['id']
                    or previous[-1]['status'] not in {'withdrawn','failed'}
                    or not daily.recent(authorization.get('authorized_at'), now, 60))):
                raise ValueError('No unused owner-authorized native scheduling pilot')
        elif not passed_pilot(state, network):
            raise ValueError('Native scheduling/publication pilot has not passed')
        supplier_left = remaining_by_supplier(workflow, ledger, products, now, network)
        if supplier_left and supplier_left.get(supplier_id(obs), 0) < 1: raise ValueError('Supplier daily allocation is exhausted')
        if remaining(state, now)[network] < 1: raise ValueError('Daily distinct-product allowance is exhausted')
        hold = daily.product_hold(product, workflow, now)
        if hold: raise ValueError(hold)
        if package.get('source_fingerprint') != daily.source_fingerprint(obs) or package.get('sale_price') != daily.sale_price(obs, workflow):
            raise ValueError('Source or approved selling price changed; refresh the package')
        path = Path(package.get('media_path', '')).resolve()
        if not path.is_relative_to(state.resolve()) or not path.is_file() or path.suffix.lower() not in {'.jpg','.jpeg','.png'}:
            raise ValueError('Use the reviewed image in the private working folder')
        if package.get('media_review', {}).get('passed') is not True or package['media_review'].get('sha256') != daily.sha256(path):
            raise ValueError('Reviewed media changed or was not accepted')
        daily.validate_background_removal(state, path, package['media_review'])
        if package.get('format') != 'feed' or not package.get('caption', '').strip() or len(package['caption']) > 2200:
            raise ValueError('A reviewed image-feed caption is required')
        daily.verify_reply_price(package['caption'], package['sale_price'])
        stamp = datetime.fromisoformat(package['scheduled_at'])
        if stamp.tzinfo is None or stamp.astimezone(ZoneInfo('Asia/Baghdad')).date() != now.astimezone(ZoneInfo('Asia/Baghdad')).date() or not 1200 <= (stamp-now).total_seconds() <= 1800:
            raise ValueError('Schedule 20–30 minutes ahead today after fresh source verification')
        intent = {**package, 'id':str(uuid4()), 'provider':'meta', 'sku':obs.get('sku'), 'source_url':obs['url'],
            'status':'uncertain', 'pilot':pilot, 'scheduled_at':stamp.astimezone(ZoneInfo('Asia/Baghdad')).isoformat(),
            'created_at':now.isoformat(), 'history':[{'at':now.isoformat(),'status':'uncertain','detail':'Reserved before one native Meta Schedule action'}]}
        if pilot and previous:
            intent['pilot_replaces_intent_id'] = previous[-1]['id']
        ledger['intents'].append(intent);atomic_json(state / 'daily-ledger.json', ledger)
        return intent


def result(state, intent_id, receipt, now):
    with daily.locked(state):
        ledger = daily.read_ledger(state);row = next(r for r in ledger['intents'] if r['id'] == intent_id)
        if row.get('provider') != 'meta': raise ValueError('Use the original provider to reconcile this existing intent')
        if row['status'] == 'withdrawn' or row['status'] == 'published' and receipt.get('status') != 'withdrawn': return row
        evidence = Path(receipt.get('evidence_path', '')).resolve()
        if (not evidence.is_relative_to(state.resolve()) or not evidence.is_file() or evidence.stat().st_size > 65536
                or daily.sha256(evidence) != receipt.get('evidence_sha256')):
            raise ValueError('A fresh unchanged native receipt evidence file is required')
        proof = daily.load(evidence);workflow = daily.load(state / 'workflow.json')
        if (not account_matches(workflow, proof) or proof.get('verified') is not True
                or not daily.recent(proof.get('observed_at'), now, 30)
                or any(proof.get(k) != row[k] for k in ['network','product_id','caption','scheduled_at'])
                or proof.get('media_sha256') != row['media_review']['sha256'] or proof.get('matching_records') != 1):
            raise ValueError('Native receipt must match the exact reserved account, product, media, caption and schedule')
        status = receipt.get('status')
        if status not in {'scheduled','published','failed','uncertain','withdrawn'} or proof.get('status') != status:
            raise ValueError('Record the actual native outcome; timeouts remain uncertain')
        if status == 'scheduled' and not proof.get('record_reference'): raise ValueError('Read back the exact native scheduled record')
        if status == 'withdrawn' and (proof.get('owner_requested') is not True or proof.get('removed') is not True
                or proof.get('removal_method') not in {'recycle_bin','deleted','archived'}):
            raise ValueError('Owner-requested removal and actual native removal evidence are required')
        if status in {'published','withdrawn'}:
            if not native_url(proof.get('native_url'), row['network']):
                raise ValueError('A verified native publication URL is required')
            row['native_url'] = proof['native_url']
        if status == 'failed' and (not proof.get('failure') or proof.get('published_lookup_completed') is not True
                or type(proof.get('published_matches')) is not int or proof['published_matches'] != 0):
            raise ValueError('Explicit failure and completed published-post lookup with zero matches required; container labels alone remain uncertain')
        row['status'] = status;row['history'].append({'at':now.isoformat(),'receipt':receipt})
        atomic_json(state / 'daily-ledger.json', ledger);return row


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['plan','snapshot','reserve','result'])
    p.add_argument('--state',type=Path,required=True);p.add_argument('--input',type=Path);p.add_argument('--intent');p.add_argument('--pilot',action='store_true')
    a=p.parse_args();now=datetime.now(timezone.utc);value=daily.load(a.input) if a.input else None
    if a.action=='snapshot': output=save_snapshot(a.state,value,now)
    elif a.action=='reserve':
        product=daily.load(a.state/'products.json')['products'][value['product_id']]
        fresh=collect(a.state,1,refresh_url=product['source_observation']['url'])
        if fresh['observed_products'] != 1: raise ValueError('Immediate source refresh failed; do not schedule')
        output=reserve(a.state,value,datetime.now(timezone.utc),pilot=a.pilot)
    elif a.action=='result': output=result(a.state,a.intent,value,now)
    else: output=plan(a.state,now)
    print(json.dumps(output,ensure_ascii=False,indent=2))
