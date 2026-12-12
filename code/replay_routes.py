"""Replay saved decisions without sending labels to the controller."""
import json
from pathlib import Path
from evidence import Archive
from controller import run, FLAGS


def main():
    archive=Archive()
    rows=[json.loads(line) for line in Path('routing-samples.jsonl').read_text(encoding='utf8').splitlines() if line.strip()]
    hits=0
    for item in rows:
        old=item['trace']
        rec=run(archive,old['request'],lambda _: (old['model_flags'],old['usage']))
        diff=[k for k in FLAGS if rec['active'][k]!=item['expected'][k]]
        hits+=not diff
        if diff:
            print('Review',rec['case_id'],','.join(diff))
    print('Replay matches:',hits,'/',len(rows))


if __name__=='__main__':
    main()
