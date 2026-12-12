import csv
import json
from evidence import Archive,DATA,requests
from comparisons import compare,segment_rates

def main():
    archive=Archive()
    with (DATA/'sample_output.csv').open(encoding='utf8',newline='') as f:
        refs={r['case_id']:{c['comparison_id']:sorted(c['arms']) for c in json.loads(r['comparisons_json'])
                           if c['status']=='analyzed'} for r in csv.DictReader(f)}
    with (DATA.parent/'comparison-review.jsonl').open('w',encoding='utf8') as out:
        for sample in (True,False):
            total=multiple=segments=0
            for q in requests(sample):
                data=archive.retrieve(q)
                tests=list(compare(data))
                rates=list(segment_rates(data))
                if sample:
                    assert {t['comparison_id']:sorted(t['arms']) for t in tests}==refs[q['case_id']]
                for t in tests:
                    total+=1
                    multiple+=any(len(v)>1 for v in t['details'].values())
                    if sample:
                        print(q['case_id'],t['finding'])
                    assert sum(map(len,t['details'].values()))==sum(r['comparison_id']==t['comparison_id'] for r in data['ab_tests'])
                segments+=len(rates)
                out.write(json.dumps(dict(case_id=q['case_id'],tests=tests,segments=rates))+'\n')
            print('Sample' if sample else 'Scored','tests:',total,'multi-delivery arms in tests:',multiple,'segments:',segments)

if __name__=='__main__':
    main()
