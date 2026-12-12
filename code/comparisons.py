"""Describe recorded tests without pooling potentially overlapping deliveries."""
from collections import defaultdict
from finance import analyze
from metrics import latest


def compare(data):
    q=data['request']
    deliveries={d['delivery_id']:d for d in data['deliveries']}
    groups=defaultdict(list)
    for row in data['ab_tests']:
        if row['reported_on']<=q['as_of']:
            groups[row['comparison_id']].append(row)
    for cid, rows in groups.items():
        arms=defaultdict(list)
        facts=[]
        for r in sorted(rows,key=lambda x:x['arm_id']):
            d=deliveries[r['delivery_id']]
            m=analyze(data,d)
            p,g=m['primary'],m['secondary']
            outcome=latest(data['outcome_reports'],d['delivery_id'],'event',q['success_event'])
            count=outcome['count'] if outcome and outcome['stage']=='outcome' and not outcome['pending'] else None
            arms[r['arm_id']].append(dict(delivery=d,metrics=m,count=count,assignment=r['assignment_method']))
            verdict={True:'meets limit',False:'fails limit',None:'unresolved'}[g['meets_limit']]
            primary=f"{p['value']:.2f} {p['unit']}" if p['value'] is not None else p['status']
            secondary=f"{g['value']:.2f}%" if g['value'] is not None else g['status']
            facts.append(f"{r['arm_id']} {d['ad_id']} ({d['delivery_id']}) spent ${d['spend_usd']:.2f}, "
                         f"qualifying outcomes {count if count is not None else 'unknown'}, "
                         f"{p['name']} {primary}, {g['name']} {secondary} ({verdict}).")
        if any(len(v)>1 for v in arms.values()):
            facts.append('Multiple deliveries share an arm. Check assignment and deduplication before pooling.')
        elif len(arms)==2:
            a,b=[v[0] for v in arms.values()]
            if a['delivery']['spend_usd']==b['delivery']['spend_usd'] and a['count'] and b['count'] is not None:
                facts.append(f"At equal spend the second arm recorded {(b['count']/a['count']-1)*100:+.2f}% outcomes relative to the first.")
        facts.append('Observed differences apply to the tested versions. Individual elements require an isolated comparison.')
        yield dict(comparison_id=cid,arms=list(arms),details=dict(arms),finding=' '.join(facts),
                   varied=list(dict.fromkeys(r['changed_element'] for r in rows)),
                   held_fixed=list(dict.fromkeys(r['held_fixed'] for r in rows)))


def segment_rates(data):
    for r in data['video_segment_metrics']:
        if r['reported_on']>data['request']['as_of']:
            continue
        n=r['playbacks_at_start']
        rate=100*r['cta_clicks']/n if n and r['cta_clicks'] is not None else None
        yield dict(r,cta_per_100_starts=rate)
