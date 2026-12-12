import csv
import json
from evidence import Archive, DATA, requests
from optimizer import plan, money


def canonical(rows):
    return sorted((r['scope']['scope_id'],r['ad_variant_id'],money(r['allocation_usd'])) for r in rows)


def main():
    archive=Archive()
    with (DATA/'sample_output.csv').open(encoding='utf8',newline='') as f:
        refs={r['case_id']:r for r in csv.DictReader(f)}
    for sample in (True,False):
        matched=0
        cases=requests(sample)
        for q in cases:
            data=archive.retrieve(q)
            result=plan(data)
            rows=canonical(result['allocations'])
            left=money(result['unallocated_budget_usd'])
            assert left>=0 and sum(v for s,a,v in rows)+left==money(q['budget_usd'])
            for s,a,v in rows:
                assert v>0 and any(r['ad_id']==a and r['ad_source']=='campaign' for r in data['ads'])
                scope=next(r for r in data['scopes'] if r['scope_id']==s)
                assert scope['eligible']
                if scope['max_spend_usd'] is not None:
                    assert sum(x for sid,_,x in rows if sid==s)<=money(scope['max_spend_usd'])
                for r in data['limits']:
                    if (s,a)==(r['scope_id'],r['ad_id']) and r['max_spend_usd'] is not None:
                        assert v<=money(r['max_spend_usd'])
            if sample:
                ref=refs[q['case_id']]
                expected=canonical(json.loads(ref['allocations_json']))
                if rows==expected and left==money(ref['unallocated_budget_usd']):
                    matched+=1
                else:
                    print('Review',q['case_id'],rows,expected)
        if sample:
            print('Exact sample allocations and remainders:',matched,'/',len(cases))
        else:
            print('Scored budget and eligibility checks:',len(cases))


if __name__=='__main__':
    main()
