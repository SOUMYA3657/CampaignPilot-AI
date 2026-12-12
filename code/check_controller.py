"""Benchmark routing on worked examples only. No reference answers enter the router."""
import argparse
import csv
import json
from pathlib import Path
from controller import FLAGS, run
from evidence import DATA, Archive, requests


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--all',action='store_true',help='Run every worked example')
    args = parser.parse_args()
    archive = Archive()
    sample = requests(True)
    chosen = sample if args.all else sample[:3]+sample[-2:]
    with (DATA/'sample_output.csv').open(encoding='utf8',newline='') as f:
        refs = {r['case_id']:r for r in csv.DictReader(f)}
    path = Path('routing-samples.jsonl')
    hits = tokens = 0
    elapsed = 0.0
    with path.open('w',encoding='utf8') as out:
        for q in chosen:
            rec = run(archive,q)
            ref = refs[q['case_id']]
            statuses = {r['status'] for r in json.loads(ref['comparisons_json'])}
            expected = dict(comparison='analyzed' in statuses,
                            creative=bool(json.loads(ref['creative_recommendations_json'])),
                            experiment='proposed' in statuses)
            diff = [k for k in FLAGS if rec['active'][k]!=expected[k]]
            hits += not diff
            u = rec['usage']
            tokens += u['input_tokens']+u['output_tokens']
            elapsed += u['seconds']
            print(q['case_id'], 'Review '+','.join(diff) if diff else 'Match', u['seconds'],'s',flush=True)
            out.write(json.dumps(dict(trace=rec,expected=expected,differences=diff))+'\n')
            out.flush()
    print('Exact routing matches:',hits,'/',len(chosen))
    print('Tokens:',tokens,'Model seconds:',round(elapsed,2))
    print('Trace:',path)


if __name__=='__main__':
    try:
        main()
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(f'Check Ollama and response: {exc}')
