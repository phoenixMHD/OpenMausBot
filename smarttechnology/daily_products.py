"""Saman's private daily queue. Network writes happen only through Metricool's tools."""
import argparse
import calendar
import fcntl
import hashlib
import json
import re
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from uuid import uuid4
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

from collect_products import atomic_json, collect
from supplier_policy import supplier_id, supplier_hold, same_product


RESERVED = {'uncertain', 'scheduled', 'published', 'awaiting_native_verification'}


def load(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate_background_removal(state, media, review):
    proof = review.get('render_receipt') or {}
    cutout = Path(proof.get('cutout_path', '')).resolve()
    fraction = proof.get('transparent_fraction')
    if (proof.get('background_removed') is not True
            or type(fraction) not in (int, float) or not 0.02 <= fraction < 1
            or proof.get('media_sha256') != sha256(media)
            or not cutout.is_relative_to(state.resolve()) or not cutout.is_file()
            or cutout == media.resolve() or cutout.suffix.lower() != '.png'
            or cutout.stat().st_size > 20 * 1024 * 1024
            or proof.get('cutout_sha256') != sha256(cutout)):
        raise ValueError('Verified background removal and unchanged cut-out/render receipt are required; old opaque artwork is held')


def source_fingerprint(observation):
    fields = ['url', 'sku', 'title', 'specifications', 'condition', 'availability', 'selected_source_price', 'image_url', 'local_image']
    stable = {key: observation.get(key) for key in fields}
    for key in ['public_title', 'supplier_variant_id']:
        if observation.get(key): stable[key] = observation[key]
    return hashlib.sha256(json.dumps(stable, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def recent(stamp, now, minutes):
    try:
        age = (now - datetime.fromisoformat(stamp.replace('Z', '+00:00'))).total_seconds()
        return 0 <= age <= minutes * 60
    except (ValueError, TypeError, AttributeError):
        return False


def inbound_fingerprint(message, canonical=True):
    incoming = {key: message[key] for key in ['channel', 'thread_id', 'message_at', 'text']}
    if canonical:
        try:
            stamp = datetime.fromisoformat(incoming['message_at'].replace('Z', '+00:00'))
            if stamp.tzinfo is None:
                raise ValueError('Missing timezone')
            incoming['message_at'] = stamp.astimezone(timezone.utc).isoformat()
        except (AttributeError, TypeError, ValueError) as error:
            raise ValueError('An incoming message needs an exact timezone-aware timestamp') from error
    return hashlib.sha256(json.dumps(incoming, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def verify_inbox_source(message, inbox):
    source = urlparse(message.get('source_url', ''))
    query = parse_qs(source.query)
    if (inbox.get('enabled') is not True or not inbox.get('asset_id')
            or source.scheme != 'https' or source.netloc != 'business.facebook.com'
            or not source.path.startswith('/latest/inbox/') or source.fragment
            or query.get('asset_id') != [str(inbox['asset_id'])]
            or ('business_id' in query and query['business_id'] != [str(inbox.get('business_id'))])):
        raise ValueError('Use a verified native inbox source for the configured business')
    route = source.path.rstrip('/')
    if route in {'/latest/inbox/messenger', '/latest/inbox/instagram_direct'}:
        expected = '/latest/inbox/' + ('messenger' if message.get('channel') == 'facebook' else 'instagram_direct')
        if route != expected or query.get('selected_item_id') != [message.get('thread_id')]:
            raise ValueError('Native inbox channel and selected thread must match the saved recipient')


def verify_reply_price(text, price):
    if price.get('delivery_included') is False:
        compact = re.sub(r'\s+', '', text.casefold())
        if any(claim in compact for claim in ['گەیاندنلەخۆدەگرێت', 'گەیاندنلەخۆیدەگرێت', 'گەیاندنبەخۆڕایی', 'التوصيلمجاني', 'التوصيلمجاناً', 'freedelivery', 'freeshipping', 'deliveryincluded', 'shippingincluded']):
            raise ValueError('Delivery is quoted separately for this product; do not promise included/free delivery')
    number = r'\d+(?:[,٬،]\d+)*(?:\.\d+)?'
    currency = r'IQD|USD|دینار|دينار|دولار|\$'
    names = {'IQD': 'IQD', 'دینار': 'IQD', 'دينار': 'IQD', 'USD': 'USD', 'دولار': 'USD', '$': 'USD'}
    for pattern in [rf'(?P<amount>{number})\s*(?P<currency>{currency})(?:ە|ی|اً|ا)?(?!\w)',
                    rf'(?<!\w)(?P<currency>{currency})\s*(?P<amount>{number})']:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            if price.get('mode') == 'manual_quote':
                raise ValueError('Batch/manual quotes cannot advertise an automatic unit or batch price')
            amount = Decimal(match['amount'].translate(str.maketrans('', '', ',٬،')))
            if amount != Decimal(price['amount']) or names[match['currency'].upper()] != price['currency']:
                raise ValueError('Reply price must use the verified selling amount and currency')


def incoming_time(state, capture, now):
    if not isinstance(capture, dict):
        raise ValueError('Incoming time requires the observed message capture JSON')
    inbox = load(state / 'workflow.json', {}).get('inbox', {})
    verify_inbox_source(capture, inbox)
    if (capture.get('method') != 'message_hover' or not recent(capture.get('observed_at'), now, 15)
            or capture.get('url_before') != capture.get('source_url')
            or capture.get('url_after') != capture.get('source_url')):
        raise ValueError('Capture the exact message hover in one unchanged, freshly observed thread')
    expected = '/latest/inbox/' + ('messenger' if capture['channel'] == 'facebook' else 'instagram_direct')
    if urlparse(capture['source_url']).path.rstrip('/') != expected or not isinstance(capture.get('text'), str) or not capture['text'].strip():
        raise ValueError('Incoming time requires the observed direct-message text and route')
    label = capture.get('tooltip_text')
    if not isinstance(label, str) or not 0 < len(label.strip()) <= 160:
        raise ValueError('Read the visible message tooltip, not a read/seen marker')
    label = label.strip()
    zone = ZoneInfo(inbox.get('timestamp_timezone', 'Asia/Baghdad'))
    local = now.astimezone(zone)
    anchor = None
    try:
        stamp = datetime.fromisoformat(label.replace('Z', '+00:00'))
    except ValueError:
        stamp = None
    if stamp is not None and stamp.tzinfo is None:
        raise ValueError('An ISO message time needs its observed timezone')
    if stamp is None:
        for pattern in ['%d %B %Y, %H:%M', '%A, %d %B %Y %H:%M', '%B %d, %Y at %I:%M %p']:
            try:
                stamp = datetime.strptime(label, pattern).replace(tzinfo=zone)
                break
            except ValueError:
                continue
    relative = re.fullmatch(r'(Today|Yesterday|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) (\d{1,2}):(\d{2})', label, re.IGNORECASE)
    if stamp is None and relative:
        day, hour, minute = relative.groups()
        if int(hour) > 23 or int(minute) > 59:
            raise ValueError('Invalid message tooltip clock time')
        day = day.casefold()
        if day in {'today', 'yesterday'}:
            date = local.date() - timedelta(days=int(day == 'yesterday'))
            stamp = datetime(date.year, date.month, date.day, int(hour), int(minute), tzinfo=zone)
        else:
            saved = next((r for r in load(state / 'sales.json', {}).get('enquiries', [])
                if r.get('channel') == capture['channel'] and r.get('thread_id') == capture['thread_id']), {})
            if not saved.get('message_at'):
                raise ValueError('A weekday-only tooltip is ambiguous without a same-thread date anchor')
            anchor = datetime.fromisoformat(saved['message_at'].replace('Z', '+00:00')).astimezone(zone)
            weekday = [d.casefold() for d in calendar.day_name].index(day)
            date = anchor.date() + timedelta(days=(weekday - anchor.weekday()) % 7)
            stamp = datetime(date.year, date.month, date.day, int(hour), int(minute), tzinfo=zone)
            if stamp < anchor:
                stamp += timedelta(days=7)
            if stamp > now or stamp + timedelta(days=7) <= now:
                raise ValueError('Message weekday is ambiguous within the saved thread history; read its full date')
    if stamp is None or stamp > now:
        raise ValueError('No unambiguous incoming message date; do not use seen, activity or future timestamps')
    result = {key: capture[key] for key in ['channel', 'thread_id', 'source_url', 'text',
        'url_before', 'url_after', 'tooltip_text', 'method', 'observed_at']}
    result.update(message_at=stamp.astimezone(timezone.utc).isoformat(),
        timestamp_timezone=str(zone), anchor_at=anchor.isoformat() if anchor else None,
        within_reply_window=recent(stamp.isoformat(), now, 24 * 60))
    evidence = state / 'source-checks' / ('incoming-time-' + str(uuid4()) + '.json')
    evidence.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    atomic_json(evidence, result)
    return {**result, 'incoming_time_evidence_path': str(evidence), 'incoming_time_evidence_sha256': sha256(evidence)}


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


def sale_price(observation, workflow, now=None):
    if workflow.get('pricing', {}).get('mode') == 'negotiation_v1':
        from pricing import offer
        return offer(observation, workflow['pricing'], now)['sale_price']
    price = observation.get('selected_source_price') or {}
    amount = Decimal(price.get('amount', '0'))
    for rule in workflow.get('pricing', {}).get('automation_rules', []):
        scoped = rule.get('supplier_id') == supplier_id(observation) if rule.get('supplier_id') else supplier_id(observation) != 'ecity'
        if (rule.get('owner_approved') is True and scoped and rule.get('currency') == price.get('currency')
                and amount >= Decimal(str(rule['min_source_price']))
                and (rule.get('max_source_price') is None or amount < Decimal(str(rule['max_source_price'])))):
            markup = Decimal(str(rule['markup_percent']))
            if not 20 <= markup <= 30 or amount <= 0 or price['currency'] != 'IQD' or type(rule.get('delivery_included')) is not bool:
                raise ValueError('Pricing needs an explicit supported IQD rule with a delivery policy')
            total = (amount * (1 + markup / 100)).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
            return {'amount': str(total), 'currency': price['currency'], 'delivery_included': rule['delivery_included']}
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


def save_snapshot(state, snapshot, now):
    if not isinstance(snapshot, dict):
        raise ValueError('Snapshot must be a JSON object')
    brand = load(state / 'workflow.json', {}).get('metricool_brand') or {}
    expected = str(brand.get('id') or brand.get('brandId') or '') if isinstance(brand, dict) else str(brand)
    if not expected or str(snapshot.get('brand_id')) != expected:
        raise ValueError('Snapshot brand does not match the configured business')
    if not recent(snapshot.get('observed_at'), now, 30):
        raise ValueError('Snapshot observed_at must be fresh (30 minutes)')
    if type(snapshot.get('identity_verified')) is not bool:
        raise ValueError('Snapshot requires identity_verified boolean')
    if not isinstance(snapshot.get('connections'), list) or not all(isinstance(value, str) for value in snapshot['connections']):
        raise ValueError('Snapshot requires connections list, not connected_networks')
    if not isinstance(snapshot.get('posts'), list) or not all(isinstance(value, dict) for value in snapshot['posts']):
        raise ValueError('Snapshot requires posts list, not observed_posts')
    quota = snapshot.get('quota')
    if quota is not None and (not isinstance(quota, dict) or quota.get('month') != now.astimezone(ZoneInfo('Asia/Baghdad')).strftime('%Y-%m')
            or not quota.get('evidence') or any(type(quota.get(key)) is not int or quota[key] < 0 for key in ['limit', 'published'])):
        raise ValueError('Snapshot quota requires current month, integer limit/published and evidence; use null when unverified')
    saved = {key: snapshot[key] for key in ['brand_id', 'identity_verified', 'observed_at', 'connections', 'posts']}
    saved['posts'] = [{key: row[key] for key in ['id', 'uuid', 'network', 'status', 'detail', 'native_url'] if key in row} for row in saved['posts']]
    saved['quota'] = {key: quota[key] for key in ['month', 'limit', 'published', 'evidence']} if quota is not None else None
    if isinstance(snapshot.get('blocker'), str):
        saved['blocker'] = snapshot['blocker']
    with locked(state):
        atomic_json(state / 'metricool.json', saved)
    return saved


def save_inbox_report(state, report, now):
    if not isinstance(report, dict) or not recent(report.get('observed_at'), now, 30):
        raise ValueError('Inbox report requires a current observation')
    coverage = report.get('coverage', {})
    inbox = load(state / 'workflow.json', {}).get('inbox', {})
    sales = load(state / 'sales.json', {'enquiries': []})
    test = inbox.get('controlled_test', {})
    unclassified = False
    relevant = 0
    for channel in ['messenger', 'instagram']:
        row = coverage.get(channel, {})
        if row.get('status') not in {'checked', 'blocked', 'unattempted'}:
            raise ValueError(f'{channel}: record actual channel coverage')
        if not isinstance(row.get('visible_rows'), list) or not row.get('evidence'):
            raise ValueError(f'{channel}: visible rows and evidence are required')
        route = urlparse(row.get('route_url', ''))
        expected = 'messenger' if channel == 'messenger' else 'instagram_direct'
        if row['status'] == 'checked' and (route.hostname != 'business.facebook.com' or route.path.rstrip('/') != f'/latest/inbox/{expected}'):
            raise ValueError(f'{channel}: checked coverage requires its actual channel route, not All messages')
        list_text = row.get('list_text', '')
        if row['status'] == 'checked' and (not isinstance(list_text, str) or not list_text.strip()):
            raise ValueError(f'{channel}: checked coverage requires the observed list_text')
        if 'Assign this conversation' in list_text:
            raise ValueError(f'{channel}: exclude selected conversation history from list_text')
        for entry in row['visible_rows']:
            if not isinstance(entry, dict) or not all(key in entry for key in ['participant', 'preview', 'latest', 'classification']):
                raise ValueError(f'{channel}: each row needs participant, preview, latest and classification')
            if row['status'] == 'checked' and (not isinstance(entry['participant'], str) or not entry['participant'].strip() or entry['participant'] not in list_text):
                raise ValueError(f'{channel}: participant is outside the observed list')
            classification = entry['classification']
            if not isinstance(classification, str) or not classification.strip():
                raise ValueError(f'{channel}: record an actual classification or unknown')
            classification = classification.split(';', 1)[0].strip().casefold()
            excluded_test = False
            if (row['status'] == 'checked' and test.get('owner_display_name') == entry['participant']
                    and test.get('channel') == ('facebook' if channel == 'messenger' else 'instagram')):
                preview = ' '.join(str(entry['preview']).split()).rstrip('…').strip()
                saved = next((e for e in sales.get('enquiries', []) if e.get('channel') == test['channel']
                              and e.get('thread_id') == test.get('thread_id')), {})
                excluded_test = (test.get('owner_approved') is True and saved.get('is_test') is True
                                 and classification == 'owner test')
                if preview and not preview.startswith(('You:', 'You sent ')):
                    inspected = next((item for item in report.get('inspected_threads', [])
                        if item.get('channel') == test['channel'] and item.get('thread_id') == test.get('thread_id')), {})
                    text = inspected.get('latest_inbound_text', '')
                    if not isinstance(text, str) or not ' '.join(text.split()).startswith(preview):
                        raise ValueError(f'{channel}: inspect the owner-test latest inbound instead of skipping its identity')
                    if inspected.get('latest_inbound_at') is None:
                        unclassified |= not excluded_test
                    elif (not saved or inbound_fingerprint({**saved, 'text': text,
                            'message_at': inspected['latest_inbound_at']}) != inbound_fingerprint(saved)):
                        raise ValueError(f'{channel}: record the inspected owner-test inbound before reporting completion')
            unclassified |= (classification not in {'owner test', 'old/off-topic', 'non_enquiry', 'fresh potential enquiry'}
                             or classification == 'owner test' and not excluded_test)
            relevant += classification == 'fresh potential enquiry'
    counts = report.get('counts', {})
    for key in ['relevant_enquiries', 'drafts', 'sent']:
        if key not in counts or (counts[key] is not None and (type(counts[key]) is not int or counts[key] < 0)):
            raise ValueError(f'{key}: use a nonnegative count or null when unknown')
    if any(coverage[channel]['status'] != 'checked' for channel in ['messenger', 'instagram']) and counts['relevant_enquiries'] is not None:
        raise ValueError('Incomplete coverage requires unknown relevant enquiries')
    if unclassified and counts['relevant_enquiries'] is not None:
        raise ValueError('Unclassified inbox rows require unknown relevant enquiries, not a definite count')
    if not unclassified and counts['relevant_enquiries'] is not None and counts['relevant_enquiries'] != relevant:
        raise ValueError('Enquiry count must match the classified customer rows, excluding verified owner tests')
    with locked(state):
        atomic_json(state / 'inbox-check.json', report)
    return load(state / 'inbox-check.json')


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
    source_hold = supplier_hold(obs, workflow)
    if source_hold:
        return source_hold
    if not recent(obs.get('observed_at'), now, 15):
        return 'Source stock and price need a fresh check (15 minutes)'
    if obs.get('holds') or obs.get('availability') != 'in_stock' or not obs.get('condition'):
        return 'Source has unresolved stock, variant, condition or evidence holds'
    try:
        sale_price(obs, workflow, now)
    except (ValueError, KeyError) as error:
        return str(error)
    return None


def quote(state, product_id, now=None, collector=collect):
    products = load(state / 'products.json', {'products': {}})['products']
    if product_id not in products:
        raise ValueError('Choose a known product ID from the daily plan')
    refreshed = collector(state, 1, refresh_url=products[product_id]['source_observation']['url'])
    if refreshed.get('observed_products') != 1:
        raise ValueError('The source refresh failed; do not quote the saved price')
    row = load(state / 'products.json')['products'][product_id]
    workflow = load(state / 'workflow.json', {})
    hold = product_hold(row, workflow, now or datetime.now(timezone.utc))
    if hold:
        raise ValueError(hold)
    obs = row['source_observation']
    result = {'observed_at': (now or datetime.now(timezone.utc)).isoformat(),
        'product_id': product_id, 'title': obs.get('title'), 'source_url': obs['url'],
        'source_observed_at': obs['observed_at'], 'source_fingerprint': source_fingerprint(obs),
        'condition': obs['condition'], 'availability': obs['availability'],
        'specifications': obs.get('specifications', {}), 'sale_price': sale_price(obs, workflow, now)}
    if workflow.get('pricing', {}).get('mode') == 'negotiation_v1':
        from pricing import offer
        result.update(offer(obs, workflow['pricing'], now))
    evidence = state / 'source-checks' / ('quote-' + str(uuid4()) + '.json')
    evidence.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    atomic_json(evidence, result)
    return {**result, 'quote_evidence_path': str(evidence), 'quote_evidence_sha256': sha256(evidence)}


def record_sale(state, kind, event, now):
    if kind not in {'enquiry', 'order'} or not isinstance(event, dict):
        raise ValueError('Use an enquiry or owner-confirmed order event')
    if not recent(event.get('observed_at'), now, 30):
        raise ValueError('Sales evidence must have been observed within 30 minutes')
    evidence = Path(event.get('evidence_path', '')).resolve()
    if (not evidence.is_relative_to(state.resolve()) or not evidence.is_file()
            or evidence.stat().st_size > 1024 * 1024 or event.get('evidence_sha256') != sha256(evidence)):
        raise ValueError('Unchanged local inbox or owner-confirmation evidence is required')
    with locked(state):
        workflow = load(state / 'workflow.json', {})
        products = load(state / 'products.json', {'products': {}})['products']
        sales = load(state / 'sales.json', {'enquiries': [], 'orders': []})
        if any(not isinstance(sales.get(key, []), list) for key in ['enquiries', 'orders']):
            raise ValueError('Unsupported sales records; existing data was preserved')
        product_id = event.get('product_id')
        if product_id is not None and product_id not in products:
            raise ValueError('Unknown product; leave an unverified match empty')
        if kind == 'enquiry':
            inbox = workflow.get('inbox', {})
            verify_inbox_source(event, inbox)
            if event.get('direction') != 'inbound':
                raise ValueError('Only observed incoming customer messages can become enquiries')
            if event.get('channel') not in {'facebook', 'instagram'}:
                raise ValueError('Unsupported enquiry channel')
            for field in ['thread_id', 'message_at', 'text', 'next_action']:
                if not isinstance(event.get(field), str) or not 0 < len(event[field].strip()) <= 4000:
                    raise ValueError('An enquiry needs thread, dated message, text and next action')
            fingerprint = inbound_fingerprint(event)
            stage = event.get('stage')
            if stage not in {'new', 'qualified', 'quoted', 'closed', 'historical', 'out_of_scope', 'non_enquiry', 'unclear'}:
                raise ValueError('Unsupported enquiry stage')
            draft = event.get('draft')
            if draft is not None and (not isinstance(draft, str) or len(draft) > 2200
                    or draft.count('?') + draft.count('؟') > 1):
                raise ValueError('A draft must be short and ask at most one question')
            if draft and stage in {'historical', 'out_of_scope', 'non_enquiry', 'closed'}:
                raise ValueError('Do not draft replies to historical, unrelated or closed conversations')
            attribution = event.get('publication_intent_id')
            if attribution and not any(r['id'] == attribution and r['network'] == event['channel']
                    and r.get('product_id') == product_id for r in read_ledger(state)['intents']):
                raise ValueError('Publication attribution must match the real product and channel')
            rows = sales.setdefault('enquiries', [])
            row = next((r for r in rows if r.get('channel') == event['channel']
                        and r.get('thread_id') == event['thread_id']), None)
            if row is None:
                row = {'id': str(uuid4()), 'channel': event['channel'], 'thread_id': event['thread_id'],
                       'created_at': now.isoformat(), 'history': []}
                rows.append(row)
            row['is_test'] = row.get('is_test', False) or event['text'].strip().upper().startswith('SAMAN TEST')
            details = {key: event.get(key) for key in ['direction', 'message_at', 'text', 'source_url', 'product_id',
                'stage', 'next_action', 'draft', 'publication_intent_id']}
        else:
            if (event.get('confirmed_by') != 'owner' or not isinstance(event.get('confirmation_reference'), str)
                    or not event['confirmation_reference'].strip()):
                raise ValueError('An order requires an explicit owner confirmation reference')
            if (not product_id or event.get('currency') != 'IQD' or not isinstance(event.get('order_id'), str)
                    or not 0 < len(event['order_id'].strip()) <= 256):
                raise ValueError('A confirmed order needs a known product, order ID and supported IQD amounts')
            enquiry = next((r for r in sales.get('enquiries', []) if r['id'] == event.get('enquiry_id')), None)
            if enquiry is None:
                raise ValueError('Link the order to its recorded enquiry')
            if event.get('status') not in {'confirmed', 'paid', 'fulfilled', 'cancelled'}:
                raise ValueError('Unsupported confirmed order status')
            details = {key: event.get(key) for key in ['order_id', 'enquiry_id', 'product_id', 'status',
                'currency', 'confirmed_by', 'confirmation_reference']}
            details['is_test'] = enquiry.get('is_test', False)
            amounts = {}
            for key in ['sale_total', 'supplier_total', 'delivery_total', 'other_costs_total']:
                value = event.get(key)
                try:
                    amount = Decimal(str(value)) if value is not None else None
                except InvalidOperation as error:
                    raise ValueError('Invalid order amount') from error
                if amount is not None and (not amount.is_finite() or amount < 0):
                    raise ValueError('Order amounts must be finite and nonnegative')
                amounts[key] = amount
                details[key] = str(amount) if amount is not None else None
            if amounts['sale_total'] is None:
                raise ValueError('A confirmed order needs its actual sale total')
            details['net_profit'] = (str(amounts['sale_total'] - amounts['supplier_total']
                - amounts['delivery_total'] - amounts['other_costs_total'])
                if event['status'] in {'paid', 'fulfilled'} and all(x is not None for x in amounts.values()) else None)
            rows = sales.setdefault('orders', [])
            row = next((r for r in rows if r.get('order_id') == event['order_id']), None)
            if row is None:
                row = {'id': str(uuid4()), 'created_at': now.isoformat(), 'history': []}
                rows.append(row)
        if any(h.get('details') == details for h in row.get('history', [])):
            if (kind != 'enquiry' or inbound_fingerprint(row) != fingerprint
                    or all(row.get(key) == value for key, value in details.items())):
                return row
        row.update(details, updated_at=now.isoformat())
        if kind == 'enquiry':
            row['inbound_fingerprint'] = fingerprint
        row.setdefault('history', []).append({'at': now.isoformat(), 'details': details,
            'evidence_path': str(evidence), 'evidence_sha256': event['evidence_sha256']})
        sales['status'] = 'recorded_evidence_orders_require_owner_confirmation'
        atomic_json(state / 'sales.json', sales)
        return row


def reserve_reply(state, package, now, pilot=False):
    with locked(state):
        workflow = load(state / 'workflow.json', {})
        inbox = workflow.get('inbox', {})
        sales = load(state / 'sales.json', {'enquiries': []})
        row = next(r for r in sales['enquiries'] if r['id'] == package['enquiry_id'])
        replies = row.setdefault('reply_intents', [])
        canonical = inbound_fingerprint(row)
        fingerprints = {row['inbound_fingerprint'], canonical, inbound_fingerprint(row, canonical=False)}
        for event in row.get('history', []):
            old = {**row, **event.get('details', {})}
            if inbound_fingerprint(old) == canonical:
                fingerprints.add(inbound_fingerprint(old, canonical=False))
        if any(r.get('inbound_fingerprint') in fingerprints or r['status'] == 'uncertain' for r in replies):
            raise ValueError('A reply already exists or is uncertain; reconcile it, never send again')
        prior = [r for e in sales['enquiries'] for r in e.get('reply_intents', [])]
        authorization_basis = 'controlled_owner_pilot' if pilot else 'passed_channel_pilot'
        if pilot:
            test = inbox.get('controlled_test', {})
            if (test.get('owner_approved') is not True or test.get('channel') != row['channel']
                    or test.get('thread_id') != row['thread_id'] or not row['text'].strip().upper().startswith('SAMAN TEST')
                    or any(r.get('pilot') and r['channel'] == row['channel'] for r in prior)):
                raise ValueError('No unused owner-account reply pilot for this exact test thread')
        else:
            accepted = inbox.get('reply_pilots', {}).get(row['channel'], {})
            passed = accepted.get('passed') is True and any(r['id'] == accepted.get('reply_intent_id') and r.get('pilot')
                and r['channel'] == row['channel'] and r['status'] == 'sent' for r in prior)
            authorization = inbox.get('reply_authorizations', {}).get(row['channel'], {})
            owner_authorized = (authorization.get('owner_approved') is True
                and authorization.get('status') == 'owner_authorized_untested'
                and bool(authorization.get('authorization')) and bool(authorization.get('authorized_at')))
            if inbox.get('mode') not in {'reply_verified', 'owner_test_only'} or not (passed or owner_authorized):
                raise ValueError('Automatic replies require a passed channel pilot or explicit owner authorization')
            if not passed and owner_authorized:
                channel_replies = [r for r in prior if r['channel'] == row['channel'] and not r.get('pilot')]
                if not any(r['status'] == 'sent' for r in channel_replies) and channel_replies:
                    raise ValueError('The first owner-authorized reply is uncertain or failed; review it before another send')
                authorization_basis = 'owner_authorized_untested'
            if inbox.get('mode') == 'owner_test_only':
                test = inbox.get('controlled_test', {})
                if test.get('owner_approved') is not True or test.get('channel') != row['channel'] or test.get('thread_id') != row['thread_id']:
                    raise ValueError('Only the approved owner test thread may receive this staged reply')
        if (inbox.get('enabled') is not True or row['stage'] not in {'new', 'qualified', 'quoted', 'unclear'}
                or not recent(row.get('updated_at'), now, 15) or not recent(row.get('message_at'), now, 24 * 60)):
            raise ValueError('A fresh open incoming enquiry within the 24-hour reply window is required')
        expected_path = '/latest/inbox/' + ('messenger' if row['channel'] == 'facebook' else 'instagram_direct')
        if urlparse(row['source_url']).path.rstrip('/') != expected_path:
            raise ValueError('Reply sending currently supports direct messages; comments stay draft-only')
        verify_inbox_source(row, inbox)
        if (not row.get('draft') or package.get('text') != row['draft']
                or package.get('inbound_fingerprint') != row['inbound_fingerprint']):
            raise ValueError('Use the unchanged saved draft for this exact incoming message')
        time_path = Path(package.get('incoming_time_evidence_path', '')).resolve()
        if (not time_path.is_relative_to(state.resolve()) or not time_path.is_file()
                or time_path.stat().st_size > 64 * 1024 or package.get('incoming_time_evidence_sha256') != sha256(time_path)):
            raise ValueError('A fresh unchanged incoming-time evidence file is required before replying')
        timed = load(time_path, {})
        if (not isinstance(timed, dict) or not recent(timed.get('observed_at'), now, 15)
                or timed.get('source_url') != row['source_url'] or timed.get('method') != 'message_hover'
                or timed.get('url_before') != row['source_url'] or timed.get('url_after') != row['source_url']
                or inbound_fingerprint(timed) != canonical):
            raise ValueError('Incoming-time evidence must match this exact message, thread and observed timestamp')
        if row.get('product_id'):
            product = load(state / 'products.json', {'products': {}})['products'].get(row['product_id'])
            hold = product_hold(product, workflow, now) if product else 'Unknown product'
            if hold:
                raise ValueError('Reply quote held: ' + hold)
            evidence = Path(package.get('quote_evidence_path', '')).resolve()
            if (not evidence.is_relative_to(state.resolve()) or not evidence.is_file()
                    or evidence.stat().st_size > 64 * 1024 or package.get('quote_evidence_sha256') != sha256(evidence)):
                raise ValueError('A matched-product reply requires unchanged local quote evidence')
            quoted = load(evidence, {})
            observation = product['source_observation']
            if (not isinstance(quoted, dict) or not recent(quoted.get('observed_at'), now, 15) or quoted.get('product_id') != row['product_id']
                    or quoted.get('source_fingerprint') != source_fingerprint(observation)
                    or quoted.get('sale_price') != sale_price(observation, workflow, now)):
                raise ValueError('Reply quote must be fresh and match the exact product and current sale price')
            effective_price = quoted['sale_price']
            if package.get('offered_amount') is not None:
                from pricing import offer, negotiated
                if workflow.get('pricing', {}).get('mode') != 'negotiation_v1':
                    raise ValueError('Negotiation is not configured')
                current = offer(observation, workflow['pricing'], now)
                if quoted.get('negotiation') != current['negotiation']:
                    raise ValueError('Negotiation bounds changed; obtain a new quote')
                effective_price = negotiated(current, package['offered_amount'], package.get('negotiation_reason'))
            verify_reply_price(row['draft'], effective_price)
        reply = {'id': str(uuid4()), 'channel': row['channel'], 'thread_id': row['thread_id'],
            'source_url': row['source_url'], 'inbound_fingerprint': row['inbound_fingerprint'],
            'text': row['draft'], 'pilot': pilot, 'status': 'uncertain', 'created_at': now.isoformat(),
            'authorization_basis': authorization_basis, 'incoming_time_evidence_path': str(time_path),
            'incoming_time_evidence_sha256': package['incoming_time_evidence_sha256'],
            'history': [{'at': now.isoformat(), 'detail': 'Saved before one native Send action'}]}
        if row.get('product_id'):
            reply.update(quote_evidence_path=str(evidence), quote_evidence_sha256=package['quote_evidence_sha256'])
            reply.update(offered_price=effective_price, negotiation_reason=package.get('negotiation_reason'))
        replies.append(reply)
        atomic_json(state / 'sales.json', sales)
        return reply


def reply_result(state, intent_id, receipt, now):
    with locked(state):
        sales = load(state / 'sales.json', {'enquiries': []})
        reply = next(r for e in sales['enquiries'] for r in e.get('reply_intents', []) if r['id'] == intent_id)
        if reply['status'] in {'sent', 'failed'}:
            return reply
        status = receipt.get('status')
        if status not in {'sent', 'failed', 'uncertain'}:
            raise ValueError('Reply status must be sent, failed or uncertain')
        if status != 'uncertain':
            evidence = Path(receipt.get('evidence_path', '')).resolve()
            if (receipt.get('verified') is not True or not recent(receipt.get('observed_at'), now, 30)
                    or not evidence.is_relative_to(state.resolve()) or not evidence.is_file()
                    or evidence.stat().st_size > 1024 * 1024 or receipt.get('evidence_sha256') != sha256(evidence)):
                raise ValueError('A fresh unchanged native reply evidence file is required')
            if any(receipt.get(key) != reply[key] for key in ['channel', 'thread_id', 'source_url', 'text']):
                raise ValueError('Native read-back must match the exact recipient and reply')
            if status == 'failed' and not receipt.get('detail'):
                raise ValueError('Explicit native failure proof is required; a timeout stays uncertain')
            reply['status'] = status
        reply['history'].append({'at': now.isoformat(), 'receipt': receipt})
        atomic_json(state / 'sales.json', sales)
        return reply


def sales_summary(sales):
    enquiries = [r for r in sales.get('enquiries', []) if not r.get('is_test')]
    orders = [r for r in sales.get('orders', []) if not r.get('is_test')]
    stages = Counter(row.get('stage', 'legacy_unverified') for row in enquiries)
    active = {'new', 'qualified', 'quoted'}
    return {'product_enquiries': sum(r.get('stage') in active or (r.get('stage') == 'closed'
        and (r.get('product_id') is not None or any(h.get('details', {}).get('stage') in active
             for h in r.get('history', [])))) for r in enquiries),
        'qualified': stages['qualified'], 'quoted': stages['quoted'], 'stages': dict(stages),
        'confirmed_orders': sum(row.get('confirmed_by') == 'owner' and row.get('status') != 'cancelled' for row in orders),
        'paid_orders': sum(row.get('confirmed_by') == 'owner' and row.get('status') in {'paid', 'fulfilled'} for row in orders),
        'orders_with_unknown_profit': sum(row.get('net_profit') is None for row in orders),
        'replies': dict(Counter(r['status'] for e in enquiries for r in e.get('reply_intents', []) if not r.get('pilot'))),
        'test_enquiries': sum(bool(r.get('is_test')) for r in sales.get('enquiries', []))}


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
    sales = load(state / 'sales.json', {'status': 'unknown_until_owner_confirmed', 'enquiries': [], 'orders': []})
    products = []
    catalog = load(state / 'products.json', {'products': {}})['products']
    for row in catalog.values():
        obs = row['source_observation']
        used = {r['network'] for r in ledger['intents'] if r.get('format', 'feed') == 'feed'
            and r['status'] != 'held' and same_product(obs, row['id'], r, catalog)}
        unposted = [n for n in networks if isinstance(n, str) and n not in used]
        commercials = {'sale_price': None, 'markup_amount': None, 'net_profit': None,
                       'profit_status': 'delivery_and_actual_costs_unconfirmed'}
        try:
            price = sale_price(obs, workflow, now)
            commercials['sale_price'] = price
            if price.get('mode') == 'manual_quote':
                commercials['profit_status'] = 'batch_manual_quote_required'
            else:
                commercials['markup_amount'] = str(Decimal(price['amount']) - Decimal(obs['selected_source_price']['amount']))
        except (ValueError, KeyError):
            pass
        demand = sum(r.get('product_id') == row['id'] and r.get('stage') in {'new', 'qualified', 'quoted'}
                     for r in sales.get('enquiries', []) if not r.get('is_test'))
        products.append({'id': row['id'], 'sku': obs.get('sku'), 'title': obs.get('title'),
            'source_fingerprint': source_fingerprint(obs), 'hold': product_hold(row, workflow, now),
            'unposted_networks': unposted, 'active_product_enquiries': demand, 'commercials': commercials})
    products.sort(key=lambda row: (row['hold'] is not None, not row['unposted_networks'],
        -row['active_product_enquiries'], Decimal((row['commercials']['sale_price'] or {}).get('amount', 'Infinity')), row['id']))
    return {'date': now.astimezone(ZoneInfo('Asia/Baghdad')).date().isoformat(),
        'holds': holds, 'allowance_today': allowance(snapshot, ledger, now) if not readiness(workflow, snapshot, now) else 0,
        'products': products, 'results': dict(results),
        'sales': sales, 'sales_summary': sales_summary(sales),
        'inbox': {'enabled': workflow.get('inbox', {}).get('enabled') is True,
                  'mode': workflow.get('inbox', {}).get('mode', 'capture_and_draft'),
                  'auto_reply': workflow.get('inbox', {}).get('mode') == 'reply_verified'},
        'weekly_review_due': load(state / 'weekly-review.json', {}).get('week') != now.astimezone(ZoneInfo('Asia/Baghdad')).strftime('%G-W%V')}


def prepare(state, now=None, collector=collect):
    workflow = load(state / 'workflow.json', {})
    try:
        source = collector(state, workflow.get('daily', {}).get('discovery_batch', 3))
    except (OSError, ValueError) as error:
        source = {'status': 'failed', 'error_type': type(error).__name__, 'detail': str(error)[:500]}
    planner = plan
    if workflow.get('daily', {}).get('provider') == 'meta':
        from native_feeds import plan as planner
    report = {**planner(state, now or datetime.now(timezone.utc)), 'source_check': source}
    atomic_json(state / 'daily-report.json', report)
    return report


def reserve(state, package, now, pilot=False):
    with locked(state):
        workflow = load(state / 'workflow.json', {})
        if workflow.get('daily', {}).get('provider') == 'meta':
            raise ValueError('Use the native Meta publishing helper for this configured route')
        snapshot = load(state / 'metricool.json', {})
        ledger = read_ledger(state)
        holds = readiness(workflow, snapshot, now)
        if holds:
            raise ValueError('; '.join(holds))
        catalog = load(state / 'products.json')['products']
        row = catalog[package['product_id']]
        network = package['network']
        if network not in {'facebook', 'instagram'}:
            raise ValueError('Daily feed publishing currently accepts Facebook and Instagram; other networks need format acceptance')
        obs = row['source_observation']
        if any(r['network'] == network and r['status'] != 'held' and same_product(obs, row['id'], r, catalog) for r in ledger['intents']):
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
        if package.get('source_fingerprint') != source_fingerprint(obs) or package.get('sale_price') != sale_price(obs, workflow, now):
            raise ValueError('Source or sale price changed; rebuild the package')
        path = Path(package['media_path']).resolve()
        if not path.is_relative_to(state.resolve()) or not path.is_file():
            raise ValueError('Use actual media in Saman\'s working folder')
        review = package.get('media_review') or {}
        if review.get('passed') is not True or review.get('sha256') != sha256(path):
            raise ValueError('The reviewed media changed or was not accepted')
        validate_background_removal(state, path, review)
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
    parser.add_argument('action', choices=['prepare', 'plan', 'reserve', 'result', 'reconcile', 'record-enquiry', 'record-order', 'reserve-reply', 'reply-result', 'quote', 'snapshot', 'inbox-report', 'incoming-time'])
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--input', type=Path)
    parser.add_argument('--intent')
    parser.add_argument('--product', help='Known product ID to refresh and quote')
    parser.add_argument('--pilot', action='store_true', help='Consume a separately saved one-use owner pilot authorization')
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    value = load(args.input) if args.input else None
    if args.action == 'incoming-time':
        result = incoming_time(args.state, value, now)
    elif args.action == 'inbox-report':
        result = save_inbox_report(args.state, value, now)
    elif args.action == 'snapshot':
        result = save_snapshot(args.state, value, now)
    elif args.action == 'quote':
        result = quote(args.state, args.product)
    elif args.action in {'reserve-reply', 'reply-result'}:
        if value is None:
            parser.error('Reply operations require --input and native evidence')
        result = (reserve_reply(args.state, value, now, pilot=args.pilot) if args.action == 'reserve-reply'
                  else reply_result(args.state, args.intent, value, now))
    elif args.action in {'record-enquiry', 'record-order'}:
        if value is None:
            parser.error('Sales recording requires --input with dated evidence')
        result = record_sale(args.state, args.action.removeprefix('record-'), value, now)
    elif args.action == 'prepare':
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
        planner = plan
        if load(args.state / 'workflow.json', {}).get('daily', {}).get('provider') == 'meta':
            from native_feeds import plan as planner
        result = planner(args.state, now)
        atomic_json(args.state / 'daily-report.json', result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
