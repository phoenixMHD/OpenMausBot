"""Reserve in-place commercial corrections without creating publication intents."""
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from daily_products import load, locked, read_ledger, sha256, verify_reply_price, recent, validate_background_removal
from collect_products import atomic_json
from native_repurpose import native_url
from pricing import offer, money
from supplier_policy import supplier_hold


def same_url(a, b):
    return str(a).replace('https://www.', 'https://').rstrip('/') == str(b).replace('https://www.', 'https://').rstrip('/')


def discount_caption(original, previous, price):
    if (previous.get('currency') != 'IQD' or price.get('currency') != 'IQD'
            or not 0 < money(price.get('amount')) < money(previous.get('amount'))):
        raise ValueError('A positive verified IQD reduction is required')
    verify_reply_price(original, previous)
    amount = f"{money(price['amount']):,}"
    pattern = re.compile(r'(?:(?:IQD|USD|\$)\s*(?P<before>\d(?:[\d,٬،.]*\d)?)|(?P<after>\d(?:[\d,٬،.]*\d)?)\s*(?:IQD|USD|دینار|دينار|دولار|\$))', re.I)
    def replace(match):
        start, end = match.span('before' if match.group('before') is not None else 'after')
        return match.group(0)[:start-match.start()] + amount + match.group(0)[end-match.start():]
    body, count = pattern.subn(replace, original)
    body = re.sub(r'\n{3,}', '\n\n', body.strip())
    if count:
        caption = body + '\n\nداشکاندن؛ وێنەکە نرخی پێش داشکاندن پیشان دەدات.'
    else:
        delivery = 'گەیاندن لەخۆدەگرێت.' if price.get('delivery_included') else 'نرخی گەیاندن بە جیا دیاری دەکرێت.'
        caption = body + '\n\nداشکاندن: ' + amount + ' دینار — ' + delivery + '\nنرخی ناو وێنەکە پێش داشکاندنە.'
    verify_reply_price(caption, price)
    return caption


def desired(obs, workflow, now):
    try:
        quoted = offer(obs, workflow['pricing'], now)
        if quoted['sale_price'].get('mode') == 'manual_quote':
            return {'mode': 'manual_quote', 'batch_only': quoted['sale_price']['batch_only'], 'reason': quoted['reason']}
        return {'mode': 'priced', 'sale_price': quoted['sale_price']}
    except (ValueError, KeyError) as error:
        return {'mode': 'manual_quote', 'reason': str(error),
                'batch_only': (obs.get('selected_source_price', {}).get('currency') == 'IQD'
                    and money(obs.get('selected_source_price', {}).get('amount', 0)) < money(workflow['pricing']['individual_sale_minimum']))}


def discount_blocker(row, target):
    if target['mode'] == 'manual_quote' and not target.get('batch_only'):
        return 'A verified lower price is required; preserve the original copy instead of adding a quote notice'
    if target['mode'] == 'priced' and money(target['sale_price']['amount']) >= money(row['sale_price']['amount']):
        return 'A verified lower price is required for a discount correction'
    return None


def revision_key(intent_id, target):
    return hashlib.sha256(json.dumps([intent_id, target], sort_keys=True).encode()).hexdigest()


def plan(state, now):
    workflow, products = load(state/'workflow.json'), load(state/'products.json')['products']
    revisions = load(state/'price-revisions.json', {'revisions': []})['revisions']
    jobs, holds = [], []
    for row in read_ledger(state)['intents']:
        if row['status'] != 'published' or row.get('format', 'feed') not in {'feed', 'marketplace'}:
            continue
        if row.get('product_id') not in products:
            continue
        target = desired(products[row['product_id']]['source_observation'], workflow, now)
        key = revision_key(row['id'], target)
        previous = next((r for r in revisions if r['key'] == key or r['intent_id'] == row['id'] and r['status'] == 'uncertain'), None)
        if previous:
            holds.append({'intent_id': row['id'], 'revision_id': previous['id'], 'status': previous['status']})
            continue
        if reason := discount_blocker(row, target):
            holds.append({'intent_id': row['id'], 'status': 'awaiting_discount_price', 'reason': reason})
            continue
        jobs.append({'intent_id': row['id'], 'product_id': row['product_id'], 'network': row['network'],
                     'format': row.get('format', 'feed'), 'native_url': row.get('native_url'),
                     'previous_sale_price': row.get('sale_price'), **target,
                     'image_path': row.get('media_path'), 'action': 'edit_existing_only'})
    jobs.sort(key=lambda r: money((r.get('previous_sale_price') or {}).get('amount', 0)), reverse=True)
    return {'jobs': jobs, 'holds': holds, 'creates_posts': False, 'pending_count': len(jobs)}


def evidence(state, path, expected):
    path = Path(path or '').resolve()
    if not path.is_relative_to(state.resolve()) or not path.is_file() or path.stat().st_size > 2 * 1024 * 1024 or sha256(path) != expected:
        raise ValueError('Unchanged private native evidence is required')


def locate(state, intent_id, receipt, now):
    with locked(state):
        ledger = read_ledger(state)
        row = next(r for r in ledger['intents'] if r['id'] == intent_id)
        if (row['status'] != 'published' or receipt.get('intent_id') != intent_id
                or receipt.get('product_id') != row['product_id'] or receipt.get('verified') is not True
                or not native_url(receipt.get('native_url'), row['network'], row.get('format'))
                or not all(receipt.get(k) is True for k in ['matched_account', 'matched_product', 'matched_media', 'matched_price'])):
            raise ValueError('An actual account/product/media/price match to this published item is required')
        evidence(state, receipt.get('evidence_path'), receipt.get('evidence_sha256'))
        if row.get('native_url') and not same_url(row['native_url'], receipt['native_url']):
            raise ValueError('An existing different native binding cannot be replaced')
        row['native_url'] = receipt['native_url']
        row.setdefault('history', []).append({'at': now.isoformat(), 'price_correction_location': receipt})
        atomic_json(state/'daily-ledger.json', ledger)
        return {'intent_id': intent_id, 'native_url': row['native_url'], 'creates_posts': False}


def reserve(state, package, now):
    with locked(state):
        row = next(r for r in read_ledger(state)['intents'] if r['id'] == package['intent_id'])
        copy_only = package.get('operation') == 'restore_original_copy'
        if (package.get('operation') not in {'edit_existing', 'restore_original_copy'} or row['status'] != 'published'
                or copy_only and row.get('format', 'feed') != 'feed'
                or not native_url(row.get('native_url'), row['network'], row.get('format'))
                or not same_url(package.get('native_url'), row['native_url'])):
            raise ValueError('Edit only this exact verified published native item; never create or repost')
        evidence(state, package.get('prior_evidence_path'), package.get('prior_evidence_sha256'))
        obs = load(state/'products.json')['products'][row['product_id']]['source_observation']
        workflow = load(state/'workflow.json')
        data = load(state/'price-revisions.json', {'revisions': []})
        if copy_only:
            evidence(state, package.get('copy_review_path'), package.get('copy_review_sha256'))
            review = load(Path(package['copy_review_path']))
            current = row.get('current_advertised_offer', {})
            previous = next((r for r in data['revisions'] if r['id'] == current.get('revision_id')), None)
            source = obs.get('selected_source_price', {})
            source_holds = obs.get('holds', [])
            if 'missing_image' in source_holds:
                media_review = row.get('media_review') or {}
                evidence(state, row.get('media_path'), media_review.get('sha256'))
                if media_review.get('passed') is not True:
                    raise ValueError('The unchanged original image needs its verified review')
                validate_background_removal(state, Path(row['media_path']), media_review)
                source_holds = [hold for hold in source_holds if hold != 'missing_image']
            if (not isinstance(review, dict) or review.get('approved') is not True or review.get('intent_id') != row['id']
                    or review.get('previous_revision_id') != current.get('revision_id') or current.get('mode') != 'manual_quote'
                    or not previous or previous['intent_id'] != row['id'] or previous['status'] != 'edited'
                    or previous.get('mode') != 'manual_quote' or previous.get('batch_only') is not False
                    or review.get('original_caption') != row['caption'] or review.get('sale_price') != row['sale_price']
                    or not obs.get('sku') or review.get('source_sku') != obs['sku'] or row.get('sku') != obs['sku']
                    or review.get('source_url') != obs.get('url') or supplier_hold(obs, workflow)
                    or source_holds or obs.get('availability') != 'in_stock' or obs.get('condition') != 'new'
                    or not recent(obs.get('observed_at'), now, 15) or source.get('currency') != row['sale_price']['currency']
                    or not money(workflow['pricing']['individual_sale_minimum']) <= money(source.get('amount')) <= money(row['sale_price']['amount'])):
                raise ValueError('Restore only owner-approved original non-batch feed copy at its unchanged price with fresh exact stock evidence')
            target = {'mode': 'priced', 'sale_price': row['sale_price'], 'copy_only': True, 'profit_verified': False}
        else:
            target = desired(obs, workflow, now)
        if not copy_only and (reason := discount_blocker(row, target)):
            raise ValueError(reason)
        caption = package.get('caption')
        if not isinstance(caption, str) or not 20 <= len(caption) <= 2200:
            raise ValueError('Supply the reviewed complete corrected caption')
        if copy_only:
            if (package.get('discount_claim') is not False or package.get('image_status') != 'unchanged'
                    or [s for s in caption.splitlines() if s.strip()] != [s for s in row['caption'].splitlines() if s.strip()]):
                raise ValueError('Original-copy restoration cannot change any nonempty line, price, image or claim a discount')
            verify_reply_price(caption, row['sale_price'])
        elif target['mode'] == 'priced':
            verify_reply_price(caption, target['sale_price'])
            if package.get('discount_claim') is True and money(target['sale_price']['amount']) >= money(row['sale_price']['amount']):
                raise ValueError('A discount must be a real reduction from the previous advertised price')
            if package.get('image_status') not in {'corrected', 'unchanged_with_explicit_notice'}:
                raise ValueError('Correct the image or explicitly disclose its old pre-discount price')
        elif (package.get('manual_quote_notice_reviewed') is not True
              or re.search(r'(?:\d[\d,٬،.]*\s*(?:IQD|USD|دینار|دينار|دولار|\$)|(?:IQD|USD|\$)\s*\d)', caption, re.I)):
            raise ValueError('Manual/batch quote notices cannot offer a numerical unit price')
        if package.get('image_status') == 'corrected':
            media = Path(package.get('media_path', '')).resolve()
            review = package.get('media_review', {})
            evidence(state, media, review.get('sha256'))
            validate_background_removal(state, media, review)
            if review.get('passed') is not True:
                raise ValueError('Review the corrected artwork before editing')
            if target['mode'] == 'priced' and review.get('render_receipt', {}).get('price') != target['sale_price']:
                raise ValueError('Corrected image must display the newly verified price')
        key = revision_key(row['id'], target)
        if retry := package.get('retry_failed_draft_id'):
            previous = next((r for r in data['revisions'] if r['id'] == retry), None)
            evidence(state, package.get('retry_evidence_path'), package.get('retry_evidence_sha256'))
            review = load(Path(package['retry_evidence_path']))
            if (row.get('format', 'feed') != 'feed' or package.get('supersedes_revision_id')
                    or not previous or previous['intent_id'] != row['id'] or previous['status'] != 'failed'
                    or previous['key'] != key or previous.get('retry_failed_draft_id')
                    or any(h.get('receipt', {}).get('save_attempted') is True for h in previous.get('history', []))
                    or any(r.get('retry_failed_draft_id') == retry for r in data['revisions'])
                    or not isinstance(review, dict) or review.get('approved') is not True
                    or review.get('revision_id') != retry or review.get('stage') != 'draft_validation'
                    or review.get('save_attempted') is not False or review.get('original_caption_unchanged') is not True
                    or not same_url(review.get('native_url'), row['native_url'])
                    or [s for s in caption.splitlines() if s.strip()]
                       != [s for s in previous['caption'].splitlines() if s.strip()]):
                raise ValueError('Retry once only after a reviewed unsaved feed draft failure; preserve its exact content and price')
            key = revision_key(row['id'], {**target, 'retry_failed_draft_id': retry, 'caption': caption})
        if supersedes := package.get('supersedes_revision_id'):
            previous = next((r for r in data['revisions'] if r['id'] == supersedes), None)
            if (row.get('format', 'feed') != 'feed' or not target.get('batch_only')
                    or not previous or previous['intent_id'] != row['id'] or previous['status'] != 'edited'
                    or previous['key'] != key or previous['caption'] == caption
                    or row.get('current_advertised_offer', {}).get('revision_id') != supersedes):
                raise ValueError('Supersede only the current verified batch feed caption')
            key = revision_key(row['id'], {**target, 'supersedes_revision_id': supersedes, 'caption': caption})
        if any(r['key'] == key or r['intent_id'] == row['id'] and r['status'] == 'uncertain' for r in data['revisions']):
            raise ValueError('A correction already exists or is uncertain; reconcile without retrying')
        revision = {**package, **target, 'key': key, 'id': str(uuid4()), 'status': 'uncertain',
                    'product_id': row['product_id'], 'created_at': now.isoformat(),
                    'previous_sale_price': row.get('sale_price'), 'history': []}
        data['revisions'].append(revision)
        atomic_json(state/'price-revisions.json', data)
        return revision


def result(state, revision_id, receipt, now):
    with locked(state):
        data = load(state/'price-revisions.json')
        row = next(r for r in data['revisions'] if r['id'] == revision_id)
        if row['status'] in {'edited', 'failed'}:
            return row
        if receipt.get('status') not in {'edited', 'uncertain', 'failed'}:
            raise ValueError('Record edited, uncertain or failed')
        if receipt['status'] != 'uncertain':
            evidence(state, receipt.get('evidence_path'), receipt.get('evidence_sha256'))
            if receipt.get('verified') is not True or not same_url(receipt.get('native_url'), row['native_url']):
                raise ValueError('Independently verify the same native item')
            original = next(r for r in read_ledger(state)['intents'] if r['id'] == row['intent_id'])
            if receipt['status'] == 'edited':
                if receipt.get('caption') != row['caption']:
                    evidence(state, receipt.get('formatting_review_path'), receipt.get('formatting_review_sha256'))
                    review = load(Path(receipt['formatting_review_path']))
                    if (original.get('format', 'feed') != 'feed'
                            or receipt.get('caption') != re.sub(r'\n{4,}', '\n\n\n', row['caption'])
                            or not isinstance(review, dict) or review.get('approved') is not True
                            or review.get('normalization') != 'meta_empty_paragraph_collapse'
                            or review.get('revision_id') != row['id'] or review.get('reserved_caption') != row['caption']
                            or review.get('observed_caption') != receipt['caption']):
                        raise ValueError('Only reviewed Meta empty-paragraph collapse can reconcile a different feed readback')
                image_states = ({'unchanged'} if row.get('operation') == 'restore_original_copy' and row.get('copy_only') is True
                                else {'corrected', 'unchanged_with_explicit_notice'})
                if receipt.get('image_status') not in image_states:
                    raise ValueError('Read back the actual image state')
            if (receipt['status'] == 'edited' and original.get('format') == 'marketplace'
                    and row['mode'] == 'manual_quote' and receipt.get('native_offer_status') != 'individual_offer_disabled'):
                raise ValueError('A batch/manual-only listing cannot retain an active old numerical individual offer')
        row['status'] = receipt['status']
        row['history'].append({'at': now.isoformat(), 'receipt': receipt})
        if receipt['status'] == 'edited':
            ledger = read_ledger(state)
            original = next(r for r in ledger['intents'] if r['id'] == row['intent_id'])
            history = original.setdefault('price_revision_history', [])
            if not any(r['revision_id'] == row['id'] for r in history):
                history.append({'revision_id': row['id'], 'at': now.isoformat(),
                    'previous_current_offer': original.get('current_advertised_offer'), 'receipt': receipt})
            original['current_advertised_offer'] = {key: row.get(key) for key in ['mode', 'sale_price', 'caption', 'media_path', 'media_review']}
            original['current_advertised_offer']['caption'] = receipt['caption']
            original['current_advertised_offer'].update(image_status=receipt['image_status'], revision_id=row['id'])
            atomic_json(state/'daily-ledger.json', ledger)
        atomic_json(state/'price-revisions.json', data)
        return row


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'locate', 'reserve', 'result'])
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--input', type=Path)
    parser.add_argument('--revision')
    parser.add_argument('--intent')
    args = parser.parse_args()
    value = load(args.input) if args.input and args.input.stat().st_size <= 65536 else None
    now = datetime.now(timezone.utc)
    if args.action == 'plan':
        output = plan(args.state, now)
    elif args.action == 'locate' and value and args.intent:
        output = locate(args.state, args.intent, value, now)
    elif args.action == 'reserve' and value:
        output = reserve(args.state, value, now)
    elif args.action == 'result' and value and args.revision:
        output = result(args.state, args.revision, value, now)
    else:
        parser.error('reserve requires --input; result also requires --revision')
    print(json.dumps(output, ensure_ascii=False, indent=2))
