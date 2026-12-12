from collections import Counter
from evidence import Archive, requests
from finance import analyze, measure
import os


def unresolved(m):
    return any(m[k]['status']=='needs_review' for k in ('primary','secondary'))


def main():
    a = Archive()
    model = os.getenv('CAMPAIGN_LOCAL_MODEL')
    counts = Counter()
    for q in requests():
        data = a.retrieve(q)
        for d in data['deliveries']:
            before = measure(data,d)
            if not unresolved(before):
                continue
            counts['initial'] += 1
            after = analyze(data,d,model)
            if unresolved(after):
                counts['remaining'] += 1
            else:
                assert after['finance']['source']
                counts['resolved'] += 1
    print('Mode:', model or 'offline validation')
    print('Initial:',counts['initial'])
    print('Resolved with signed terms:',counts['resolved'])
    print('Remaining for review:',counts['remaining'])


if __name__ == '__main__':
    main()
