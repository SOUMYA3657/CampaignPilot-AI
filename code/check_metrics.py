import csv
import json
from collections import defaultdict
from evidence import Archive, DATA, requests
from metrics import measure


def matches(actual, expected):
    for field in ('primary', 'secondary'):
        for key, val in expected[field].items():
            got = actual[field].get(key)
            if key == 'value' and val is not None and got is not None:
                if round(got, 2) != round(val, 2):
                    return False
            elif got != val:
                return False
    return True


def main():
    archive = Archive()
    with (DATA / 'sample_output.csv').open(encoding='utf8', newline='') as f:
        refs = {r['case_id']: json.loads(r['decision_metrics_json']) for r in csv.DictReader(f)}
    passed = total = count = review = 0
    for sample in (True, False):
        for q in requests(sample):
            data = archive.retrieve(q)
            rows = defaultdict(list)
            for d in data['deliveries']:
                m = measure(data, d)
                rows[d['scope_id'], d['ad_id']].append(m)
                if not sample:
                    count += 1
                    review += any(m[k]['status']=='needs_review' for k in ('primary','secondary'))
            if sample:
                for ref in refs[q['case_id']]:
                    total += 1
                    candidates = rows[ref['scope']['scope_id'], ref['ad_variant_id']]
                    if len(candidates)==1 and matches(candidates[0], ref):
                        passed += 1
                    else:
                        print('Review', q['case_id'], ref['ad_variant_id'])
    print('Sample metric matches:', passed, '/', total)
    print('Scored deliveries:', count, 'Unresolved numeric inputs:', review)


if __name__ == '__main__':
    main()
