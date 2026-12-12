"""Divisible rollout baseline with shared scope caps and per-ad caps."""
from collections import Counter
from decimal import Decimal, ROUND_DOWN
from finance import analyze


def money(x):
    return Decimal(str(x)).quantize(Decimal('0.01'),rounding=ROUND_DOWN)


def plan(data):
    q = data['request']
    budget = left = money(q['budget_usd'])
    caps = {s['scope_id']: money(s['max_spend_usd'] if s['max_spend_usd'] is not None else budget)
            for s in data['scopes'] if s['eligible']}
    client = {a['ad_id'] for a in data['ads'] if a['ad_source']=='campaign'}
    pairs = Counter((d['scope_id'],d['ad_id']) for d in data['deliveries'])
    options, allocations, review = [], [], []
    for d in data['deliveries']:
        s,a = d['scope_id'], d['ad_id']
        if s not in caps or a not in client:
            continue
        m = analyze(data,d)
        p,g = m['primary'],m['secondary']
        if pairs[s,a]!=1 or p['status'] not in ('confirmed','forecast') or g['status']!='confirmed':
            review.append(d['delivery_id'])
            continue
        if not g['meets_limit'] or d['spend_usd']<=0:
            continue
        value = p['value']
        if value<=0:
            continue
        fixed = 'forecast' in m
        price = money(m['forecast']['price']) if fixed else budget
        if price<=0:
            continue
        score = 1/value if q['objective']=='cost_per_outcome' else value/(float(price) if fixed else d['spend_usd'])
        for limit in data['limits']:
            if (limit['scope_id'],limit['ad_id'])!=(s,a):
                continue
            if limit['max_spend_usd'] is not None:
                price=min(price,money(limit['max_spend_usd']))
            if limit['remaining_capacity'] is not None:
                if q['objective']=='cost_per_outcome':
                    price=min(price,money(Decimal(str(value))*limit['remaining_capacity']))
                else:
                    review.append(d['delivery_id'])
                    price=0
        options.append((-score,s,a,price,fixed,m))
    for _,s,a,price,fixed,m in sorted(options):
        amount=min(left,caps[s],price)
        if amount<=0 or (fixed and amount!=money(m['forecast']['price'])):
            continue
        allocations.append(dict(ad_variant_id=a,scope=dict(scope_id=s),allocation_usd=float(amount)))
        caps[s]-=amount
        left-=amount
        if fixed:
            break
    return dict(allocations=allocations,unallocated_budget_usd=float(left),review=review)
