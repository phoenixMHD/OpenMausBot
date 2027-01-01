"""Private commercial evidence and approved offer calculation for the existing catalogue."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path
from urllib.parse import urlsplit


def money(value):
    try:
        result = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError('An explicit nonnegative IQD amount is required') from error
    if not result.is_finite() or result < 0:
        raise ValueError('An explicit nonnegative IQD amount is required')
    return result


def identity(obs):
    return {key: obs.get(key) for key in ['url', 'sku', 'title', 'supplier_variant_id', 'condition', 'specifications']}


def proof(value):
    path = Path(value.get('path', ''))
    if (not path.is_absolute() or not path.is_file() or path.stat().st_size > 2 * 1024 * 1024
            or hashlib.sha256(path.read_bytes()).hexdigest() != value.get('sha256')):
        raise ValueError('Unchanged local commercial evidence is required')


def offer(obs, policy, now=None):
    now = now or datetime.now(timezone.utc)
    source = obs.get('selected_source_price', {})
    cost = money(source.get('amount'))
    if policy.get('owner_approved') is not True or source.get('currency') != 'IQD' or policy.get('currency') != 'IQD':
        raise ValueError('An approved IQD negotiation policy is required')
    if cost < money(policy['individual_sale_minimum']):
        return {'sale_price': {'mode': 'manual_quote', 'batch_only': True, 'currency': 'IQD', 'delivery_included': False},
                'negotiation': None, 'reason': 'Batch-only product: manual buyer negotiation required; no automatic unit price'}
    tier = next((r for r in policy['tiers'] if cost >= money(r['min_cost'])
                 and (not r.get('max_cost') or cost < money(r['max_cost']))), None)
    if not tier:
        raise ValueError('No approved profit tier')
    reference = policy.get('reference_evidence', {}).get(obs.get('url'))
    if reference is not None:
        if (reference.get('owner_approved') is not True
                or reference.get('basis') != 'supplier_reference_plus_configured_addition'
                or reference.get('identity') != identity(obs) or reference.get('source_price') != source
                or type(reference.get('delivery_included')) is not bool
                or not obs.get('sku') or obs.get('condition') != 'new'
                or obs.get('availability') != 'in_stock' or obs.get('holds')):
            raise ValueError('Owner approval and an exact available supplier reference are required')
        for stamp in [reference.get('observed_at'), obs.get('observed_at')]:
            try:
                age = (now - datetime.fromisoformat(stamp.replace('Z', '+00:00'))).total_seconds()
            except (AttributeError, TypeError, ValueError) as error:
                raise ValueError('Dated supplier reference evidence is required') from error
            if not 0 <= age <= policy['evidence_max_age_hours'] * 3600:
                raise ValueError('Supplier reference expired; refresh the exact product')
        proof(reference.get('source_evidence', {}))
        proof(reference.get('owner_evidence', {}))
        step = money(policy['rounding_iqd'])
        if step <= 0:
            raise ValueError('Positive IQD rounding is required')
        total = ((cost + money(tier['advertised_profit'])) / step).to_integral_value(rounding=ROUND_CEILING) * step
        return {'sale_price': {'amount': str(total), 'currency': 'IQD', 'delivery_included': reference['delivery_included']},
                'negotiation': None, 'pricing_basis': 'owner_supplier_reference', 'profit_verified': False,
                'evidence_observed_at': reference['observed_at']}
    evidence = policy.get('evidence', {}).get(obs.get('url'), {})
    if (evidence.get('identity') != identity(obs) or evidence.get('source_price') != source
            or evidence.get('costs_confirmed') is not True):
        raise ValueError('Fresh exact-product cost and market evidence is required')
    try:
        age = (now - datetime.fromisoformat(evidence['observed_at'].replace('Z', '+00:00'))).total_seconds()
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError('Dated commercial evidence is required') from error
    if not 0 <= age <= policy['evidence_max_age_hours'] * 3600:
        raise ValueError('Commercial evidence expired; recheck costs and market')
    proof(evidence.get('cost_evidence', {}))
    landed = cost + money(evidence.get('additional_costs_iqd'))
    step = money(policy['rounding_iqd'])
    if step <= 0:
        raise ValueError('Positive IQD rounding is required')
    minimum, target, advertised = [landed + money(tier[k]) for k in ['minimum_profit', 'target_profit', 'advertised_profit']]
    if not landed < minimum <= target <= advertised:
        raise ValueError('Approved profit levels must be ordered')
    floor = (minimum / step).to_integral_value(rounding=ROUND_CEILING) * step
    target = (target / step).to_integral_value(rounding=ROUND_CEILING) * step
    comparisons, hosts, sellers = [], set(), set()
    for row in evidence.get('comparisons', []):
        parts = urlsplit(row.get('url', ''))
        if (parts.scheme != 'https' or not parts.hostname or parts.username or parts.password
                or parts.hostname.removeprefix('www.') == (urlsplit(obs['url']).hostname or '').removeprefix('www.') or parts.port not in (None, 443)
                or row.get('available') is not True or row.get('exact_match') is not True
                or row.get('currency') != 'IQD' or not isinstance(row.get('seller_name'), str) or len(row['seller_name'].strip()) < 3):
            raise ValueError('Comparisons need available exact variants from independent public HTTPS sellers')
        proof(row.get('evidence', {}))
        hosts.add(parts.hostname.removeprefix('www.'))
        sellers.add(''.join(c for c in row['seller_name'].casefold() if c.isalnum()))
        price = money(row['amount'])
        if type(row.get('delivery_included')) is not bool:
            raise ValueError('Comparison delivery terms must be explicit')
        if row['delivery_included']:
            price -= money(row.get('delivery_component_iqd'))
        if price <= 0:
            raise ValueError('A positive comparable item price is required')
        comparisons.append(price)
    if len(hosts) < 2 or len(sellers) < 2:
        raise ValueError('At least two independent current exact-product market comparisons are required')
    ceiling = (min(comparisons) / step).to_integral_value(rounding=ROUND_FLOOR) * step
    total = min((advertised / step).to_integral_value(rounding=ROUND_CEILING) * step, ceiling)
    if total < target:
        raise ValueError('The market cannot support the approved target profit; negotiate supplier cost or hold')
    return {'sale_price': {'amount': str(total), 'currency': 'IQD', 'delivery_included': policy['delivery_included']},
            'negotiation': {'minimum_amount': str(floor), 'target_amount': str(target), 'advertised_amount': str(total)},
            'evidence_observed_at': evidence['observed_at'], 'market_ceiling_iqd': str(ceiling)}


def negotiated(quoted, amount, reason):
    value = money(amount)
    bounds = quoted.get('negotiation', {})
    if (not isinstance(reason, str) or len(reason.strip()) < 15 or not bounds
            or not money(bounds['minimum_amount']) <= value <= money(bounds['advertised_amount'])):
        raise ValueError('Negotiated offer needs an actual buyer request and must stay above the approved minimum')
    return {**quoted['sale_price'], 'amount': str(value)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['record', 'record-reference', 'inspect'])
    parser.add_argument('--state', required=True, type=Path)
    parser.add_argument('--product', required=True)
    parser.add_argument('--input', type=Path)
    args = parser.parse_args()
    from daily_products import load, locked
    from collect_products import atomic_json
    state = args.state.resolve()
    with locked(state):
        workflow = load(state/'workflow.json')
        obs = load(state/'products.json')['products'][args.product]['source_observation']
        if args.action in ('record', 'record-reference'):
            if not args.input or args.input.stat().st_size > 65536:
                raise ValueError('Supply bounded commercial evidence JSON')
            evidence = load(args.input)
            defaults = workflow['pricing'].get('default_costs', {})
            if (args.action == 'record' and 'additional_costs_iqd' not in evidence and defaults.get('owner_confirmed') is True
                    and evidence.get('fulfilment') == 'direct_supplier'):
                evidence.update(additional_costs_iqd=defaults['additional_costs_iqd'], costs_confirmed=True,
                                cost_evidence=defaults.get('evidence', {}))
            proofs = ([evidence.get('source_evidence', {}), evidence.get('owner_evidence', {})]
                      if args.action == 'record-reference' else
                      [evidence.get('cost_evidence', {}), *[r.get('evidence', {}) for r in evidence.get('comparisons', [])]])
            for item in proofs:
                if not Path(item.get('path', '')).resolve().is_relative_to(state):
                    raise ValueError('Keep commercial evidence inside this private working folder')
            policy = workflow['pricing']
            policy.setdefault('reference_evidence' if args.action == 'record-reference' else 'evidence', {})[obs['url']] = evidence
            result = offer(obs, policy)
            prior = state/'source-checks'/'pricing-history'
            prior.mkdir(parents=True, exist_ok=True, mode=0o700)
            atomic_json(prior/(datetime.now(timezone.utc).isoformat().replace(':', '-')+'.json'),
                        {'product_id': args.product, 'previous_pricing': load(state/'workflow.json')['pricing'], 'new_evidence': evidence})
            atomic_json(state/'workflow.json', workflow)
        else:
            result = offer(obs, workflow['pricing'])
    print(json.dumps(result, ensure_ascii=False))
