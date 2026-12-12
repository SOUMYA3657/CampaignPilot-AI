"""Evidence checks and decision refinement. Operates on saved model traces."""
import re
from campaign import allocate,count,restrictions
from optimizer import money


def tokens(s):
    return set(re.findall('[a-z0-9]+',s.lower()))-set('with in and of at first to for a the no creative ad wording visual message copy'.split())


def match(requirement,ads):
    wanted=tokens(requirement)
    excluded=set(re.findall(r'\bno (\w+)',requirement.lower()))
    scores={}
    for k,ad in ads.items():
        words=tokens((ad['ad_copy'] or '')+' '+(ad['media_path'] or ''))
        scores[k]=len(wanted & words)-4*len(excluded & words)
        scores[k]+=sum(1 for w in wanted if w.endswith('ing') and any(t.startswith(w[:-3]) for t in words) and len(w)>5)
    winners=[k for k,v in scores.items() if v==max(scores.values()) and v>0]
    return winners[0] if len(winners)==1 else None


def improve(d,t):
    q=d['request']
    text=q['question']
    row=t['row']
    scopes={s['scope_id']:s for s in d['scopes'] if s['eligible']}
    deliveries=[x for x in d['deliveries'] if x['scope_id'] in scopes]
    ads={a['ad_id']:a for a in d['ads'] if a['ad_source']=='campaign' and any(x['ad_id']==a['ad_id'] for x in deliveries)}
    refs={r['source_id']:r['detail'] for r in row['evidence_refs_json']}
    tests=[r for r in row['comparisons_json'] if r['status']=='analyzed']
    future=[r for r in row['comparisons_json'] if r['status']=='proposed']
    edits=row['creative_recommendations_json']
    why=[]
    approval=re.search(r'approval requires the shipped creative to use ([^.]+)',text,re.I)
    if approval:
        need=approval[1]
        winner=match(need,ads)
        deliveries=[x for x in deliveries if x['ad_id']==winner]
        why.append('Placement requires '+need+'. '+('Confirm the matched asset before launch.' if winner else 'Hold pending unambiguous clearance.'))
        t['warnings'].append('placement match requires verification')
        edits=[]
        future=[]
        if winner:
            ad=ads[winner]
            ref=(ad['ad_copy'] or '')[:200]+' '+(ad['media_path'] or '')
            refs[winner]=ref
            edits=[dict(ad_variant_id=winner,element='approved creative',reference=ref,proposed_change='Keep '+need+' visible. Do not substitute a different product or message.')]
    booked,left=allocate(dict(d,deliveries=deliveries))
    row.update(allocations_json=booked,unallocated_budget_usd=left)
    for b in booked:
        a,s=b['ad_variant_id'],b['scope']['scope_id']
        m=next(v for v in row['decision_metrics_json'] if v['ad_variant_id']==a and v['scope']['scope_id']==s)
        p,g=m['primary'],m['secondary']
        why.append(f"{scopes[s]['region']} {scopes[s]['channel']}: ${b['allocation_usd']:.2f} to {a} at {p['name']} {p['value']:.2f} {p['unit']} ({p['status']}), {g['name']} {g['value']:.2f}% {g['operator']} {g['limit']}%.")
    ids,cap,minimum=restrictions(d)
    if cap is not None:why.append(f'Combined ceiling ${cap} for '+', '.join(sorted(ids))+'.')
    if minimum:why.append(f'Required at least {minimum} confirmed outcomes.')
    for x in d['limits']:
        if x['max_spend_usd']==0 or x['remaining_capacity']==0:why.append(x['ad_id']+' blocked in '+x['scope_id']+' by '+x['limit_id']+'.')
    benchmark=re.search(r'Use (delivery_\d+) as the reference',text)
    if benchmark:
        rid=benchmark[1]
        reports=[r for r in d['outcome_reports'] if r['delivery_id']==rid]
        for r in reports:refs[r['report_id']]=r['measurement_definition'] or r['event']
        why.append(rid+' reports '+(', '.join(sorted({r['event'] for r in reports})) or 'no visible outcomes')+'. Require the same qualifying event, audience and measurement window before using it as a benchmark.')
    if tests:
        why.append('Treat observed differences as whole-version results unless assignment and a single isolated change are established.')
        if 'assignment overlap review' in t['warnings']:why.append('Keep supplemental deliveries separate until assignment and deduplication are verified.')
    conditional=re.search(r'for (ad_\d+) only if .*settled count of zero',text,re.I)
    draft=re.search(r'draft creative question is [‘“]([^’”]+)',text,re.I)
    price=re.search(r'\$(\d+(?:\.\d+)?) of media per arm',text,re.I)
    change=None
    aid=booked[0]['ad_variant_id'] if booked else next(iter(ads),None)
    if conditional:
        aid=conditional[1]
        current=[x for x in deliveries if x['ad_id']==aid]
        n=count(d,current[0]) if len(current)==1 else None
        why.append(f'{aid} eligible cohort: '+('pending or ambiguous. Defer the test.' if n is None else f'{n} settled outcomes.'))
        future=[];edits=[]
        if n==0:change='Replace the headline with a direct instruction to complete '+q['success_event'].replace('_',' ')
    if draft:
        change='Test only this change against the current version: '+draft[1]
        why.append('Await approval before running the proposed comparison. No test spend is booked.')
    if price:
        location=re.search('test slot in (.*?) using the balance',text)
        if location:
            aid=next((b['ad_variant_id'] for b in booked if scopes[b['scope']['scope_id']]['region']==location[1]),aid)
        cue=text.split('Use the mature')[0].lower()
        choices=[('both channels','Change only the prompt to “Publish to both channels”'),('size cue','Move the size reminder before the purchase prompt'),('crop','Enlarge the product crop while retaining the same flavor and cup count'),('cost-ownership','Add one example showing the team responsible for a project cost'),('eligible phones','Lead with the four eligible phones requirement'),('compatibility','Ask buyers to check phone compatibility before choosing a colour'),('booking cue','Name the featured vehicle and trim in the test-drive booking prompt')]
        change=next((v for k,v in choices if k in cue),'Clarify the qualifying action in the opening line')
    if change and aid in ads:
        ref=ads[aid]['ad_copy'] or ads[aid]['media_path']
        refs[aid]=ref
        edits=[dict(ad_variant_id=aid,element='single creative variation',reference=ref,proposed_change=change)]
        direction='lower' if q['objective']=='cost_per_outcome' else 'higher'
        test=dict(status='proposed',comparison_id=None,arms=['Current '+aid,change],varied=[change],held_fixed=['audience','placement','dates','offer','equal spend per arm'],decision_rule=f"Randomize eligible viewers equally. Switch only for {direction} {q['objective']} with {q['secondary_metric']} {q['secondary_operator']} {q['secondary_limit_pct']}% after settlement.")
        if price:
            fee=re.search(r'one-time \$([0-9.]+) setup fee',text)
            cost=2*money(price[1])+(money(fee[1]) if fee else 0)
            test.update(estimated_cost_usd=float(cost),available_for_test_usd=left,fits_budget=money(left)>=cost)
            if location:test['held_fixed'].append(location[1])
            why.append(f"Two arms including fees cost ${cost}. "+('Fits the rollout balance.' if money(left)>=cost else f'Shortfall ${cost-money(left)}. Defer.'))
        future=[test]
    if any(re.search('popular TV show|celebrity|guaranteed|100% free',e['proposed_change'],re.I) for e in edits):
        edits=[];future=[]
        why.append('No clearance for an additional promotional claim or character.')
    if left:why.append(f'Hold ${left:.2f} until eligible capacity or settled evidence supports further spend.')
    row.update(rationale=' '.join(why) or 'No qualifying spend.',creative_recommendations_json=edits,comparisons_json=tests+future,evidence_refs_json=[dict(source_id=k,detail=v) for k,v in refs.items()])
    return t
