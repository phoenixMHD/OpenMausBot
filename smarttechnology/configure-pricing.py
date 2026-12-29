"""Apply the owner-approved pricing release without enabling publications or changing history."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from collect_products import atomic_json
from daily_products import locked, sha256


def configure(state):
    state=Path(state).resolve()
    with locked(state):
        path=state/'workflow.json';workflow=json.loads(path.read_text())
        if workflow.get('pricing',{}).get('mode')=='negotiation_v1':
            return {'configured':True,'unchanged':True,'publishes':False}
        folder=state/'source-checks'/'pricing-release-20261229';folder.mkdir(parents=True,exist_ok=True,mode=0o700)
        atomic_json(folder/'prior-pricing.json',workflow.get('pricing',{}))
        policy=json.loads(Path(__file__).with_name('pricing-policy.json').read_text())
        approval={'approved_at':datetime.now(timezone.utc).isoformat(),'authority':'owner instructions in current conversation',
            'additional_variable_costs_iqd':'0','fulfilment':'direct supplier fulfilled','delivery':'buyer pays the full separately quoted charge',
            'cheap_items':'batch/manual negotiation only; no invented quantities or batch totals',
            'terms':'Do not change confirmed customer orders or accepted quotes retrospectively.'}
        proof=folder/'owner-cost-confirmation.json';atomic_json(proof,approval)
        policy['default_costs']['evidence']={'path':str(proof),'sha256':sha256(proof)}
        policy['approval']=approval;workflow['pricing']=policy
        workflow.setdefault('configuration_events',[]).append({'at':approval['approved_at'],'action':'apply_owner_approved_negotiation_pricing',
            'previous_pricing':str(folder/'prior-pricing.json'),'new_policy':'negotiation_v1','publishing_enabled_unchanged':workflow['daily']['enabled']})
        atomic_json(path,workflow)
        return {'configured':True,'publishes':False,'pricing_mode':policy['mode'],'publication_enabled':workflow['daily']['enabled']}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--state',type=Path,required=True)
    print(json.dumps(configure(parser.parse_args().state)))
