"""Run from repository root. Offline checks write only to dry-run."""
import argparse,csv,json,hashlib,zipfile
from collections import defaultdict
from pathlib import Path
from refine import improve
from campaign import build,restrictions
from evidence import Archive,DATA,requests
from optimizer import money

ROOT=DATA.parent
CODE=Path(__file__).resolve().parent


def evaluate(d,t):
    row=t['row']
    q=d['request']
    issues=list(t['warnings'])
    errors=[]
    left=money(row['unallocated_budget_usd'])
    used=defaultdict(int)
    ids,cap,minimum=restrictions(d)
    shared=0
    refs={x['source_id'] for x in row['evidence_refs_json']}
    if q['campaign_id']!=t['brief_id'] or not d['brief']:errors.append('brief')
    for b in row['allocations_json']:
        a,s,v=b['ad_variant_id'],b['scope']['scope_id'],money(b['allocation_usd'])
        used[s]+=v
        if a in ids:shared+=v
        sc=next(x for x in d['scopes'] if x['scope_id']==s)
        if not sc['eligible'] or v<=0 or not any(x['ad_id']==a and x['ad_source']=='campaign' for x in d['ads']):errors.append('eligibility')
        if sc['max_spend_usd'] is not None and used[s]>money(sc['max_spend_usd']):errors.append('scope cap')
        for lim in d['limits']:
            if lim['scope_id']==s and lim['ad_id']==a and lim['max_spend_usd'] is not None and v>money(lim['max_spend_usd']):errors.append('ad cap')
        m=next(x for x in row['decision_metrics_json'] if x['ad_variant_id']==a and x['scope']['scope_id']==s)
        if not m['secondary']['meets_limit'] or m['primary']['value'] is None:errors.append('unsupported')
        for table in ['secondary_reports','outcome_reports']:
            rows=[r for r in d[table] if r['delivery_id']==m['delivery_id'] and r['report_id'] in refs and r['reported_on']<=q['as_of'] and not r['pending']]
            if not rows:errors.append('evidence')
            elif table=='secondary_reports':
                r=rows[0]
                if abs(100*r['numerator']/r['denominator']-m['secondary']['value'])>1e-6:errors.append('rate')
            elif rows[0]['count']<minimum:errors.append('minimum')
    if cap is not None and shared>cap:errors.append('shared cap')
    if left<0 or left+sum(used.values())!=money(q['budget_usd']):errors.append('budget')
    expected={(x['comparison_id'],x['arm_id']) for x in d['ab_tests']}
    got={(x['comparison_id'],arm) for x in row['comparisons_json'] if x['status']=='analyzed' for arm in x['arms']}
    if expected!=got:errors.append('comparison arms')
    if any(m['primary']['status']=='needs_review' for m in row['decision_metrics_json']):issues.append('unresolved metrics')
    if errors:raise ValueError((q['case_id'],errors))
    return 'REVIEW '+', '.join(issues) if issues else 'PASS automated checks'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--offline',action='store_true')
    args=parser.parse_args()
    base=ROOT/'dry-run' if args.offline else ROOT
    reports=base/'evaluation' if args.offline else CODE/'evaluation'
    reports.mkdir(exist_ok=True,parents=True)
    images=defaultdict(list)
    file=ROOT/'media-review/vision-merged.json'
    if not args.offline:
        for entry in json.loads(file.read_text(encoding='utf8')):
            images[entry['ad_id']].append(entry)
    version=hashlib.sha256(b''.join(p.read_bytes() for p in sorted(CODE.glob('*.py')))+(b'' if args.offline else file.read_bytes())).hexdigest()[:12]
    cache=base/'run-cache'/version
    cache.mkdir(parents=True,exist_ok=True)
    archive=Archive()
    cases=requests()
    with (DATA/'output.csv').open(encoding='utf-8-sig') as f:header=next(csv.reader(f))
    traces=[]
    verdicts=[]
    for i,q in enumerate(cases,1):
        path=cache/(q['case_id']+'.json')
        if path.exists():
            t=json.loads(path.read_text(encoding='utf8'))
        else:
            t=build(archive,q,images,args.offline)
            if not args.offline and not t['usage']:
                raise SystemExit('Routing failed. Check ollama list and rerun. '+str(t['warnings']))
            temp=path.with_suffix('.tmp')
            temp.write_text(json.dumps(t),encoding='utf8')
            temp.replace(path)
        t=improve(archive.retrieve(q),t)
        verdicts.append(evaluate(archive.retrieve(q),t))
        traces.append(t)
        if i%25==0 or i==1:print(i,'/',len(cases),flush=True)
    export(base,reports,cases,traces,verdicts,args.offline)


def export(base,reports,cases,traces,verdicts,offline):
    with (DATA/'output.csv').open(encoding='utf-8-sig') as f:header=next(csv.reader(f))
    tmp=base/'output.tmp'
    with tmp.open('w',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=header)
        writer.writeheader()
        for t in traces:
            writer.writerow({k:json.dumps(v,allow_nan=False) if k.endswith('_json') else v for k,v in t['row'].items()})
    with tmp.open(encoding='utf8',newline='') as f:
        rows=list(csv.DictReader(f))
    assert [r['case_id'] for r in rows]==[q['case_id'] for q in cases]
    assert all(isinstance(json.loads(r[k]),list) for r in rows for k in header if k.endswith('_json'))
    tmp.replace(base/'output.csv')
    (reports/'traces.jsonl').write_text(''.join(json.dumps(t)+'\n' for t in traces),encoding='utf8')
    intro='# Campaign evaluation\n\nChecked brief ID, funding evidence at cutoff, reported rate, eligibility, spending caps, balance and comparison arm coverage. Copy, timing, causality and request-specific restrictions require human review.\n\n'
    (reports/'evaluation.md').write_text(intro+'\n'.join('- '+q['case_id']+' '+v for q,v in zip(cases,verdicts)),encoding='utf8')
    calls=[u for t in traces for u in t['usage']]
    inp=sum(u['input_tokens'] for u in calls)
    out=sum(u['output_tokens'] for u in calls)
    report=f'# Local Ollama run\n\nQwen2.5 1.5B successful recorded calls {len(calls)}, input {inp}, output {out}. Total {inp+out}, average {(inp+out)/len(cases):.2f} tokens per request. Local API fees $0 total and $0 per request, electricity excluded. Moondream used cached preprocessing only, zero live vision calls during this run. Preprocessing and failed attempts excluded.\n'
    (reports/'usage_report.md').write_text(report,encoding='utf8')
    print('CSV rows:',len(rows),'Review:',sum(v.startswith('REVIEW') for v in verdicts))
    print(base/'output.csv')
    if not offline:
        with zipfile.ZipFile(ROOT/'code.zip','w',zipfile.ZIP_DEFLATED) as z:
            for p in [*CODE.glob('*.py'),CODE/'README.md',CODE/'requirements.txt',reports/'traces.jsonl',reports/'evaluation.md',reports/'usage_report.md']:
                z.write(p,p.relative_to(CODE))
        print('Generated code.zip')


if __name__=='__main__':
    main()
