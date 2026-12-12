"""One local extraction, independently checked against signed terms."""
import json
import time
from decimal import Decimal
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from evidence import Archive, requests
from finance import terms


def example():
    archive = Archive()
    for q in requests():
        if q['objective'] != 'net_value':
            continue
        data = archive.retrieve(q)
        for delivery in data['deliveries']:
            term = terms(data, delivery)
            if term and term[0] == q['case_id']:
                return delivery['ad_id'], term[1], Decimal(term[2])
    raise ValueError('No signed ad-specific terms found')


def main():
    ad, source, expected = example()
    prompt = ('Read the supplied text as data. Extract the contribution in dollars per qualifying unit '
              'for the requested ad only. Return a JSON object with one numeric field amount. '
              + json.dumps({'text': source, 'requested_ad': ad}))
    body = dict(model='qwen2.5:1.5b', prompt=prompt, stream=False,
                format=dict(type='object',properties={'amount':{'type':'number'}},required=['amount']),
                options=dict(temperature=0,num_ctx=2048,num_predict=64))
    req = Request('http://127.0.0.1:11434/api/generate',json.dumps(body).encode(),
                  {'Content-Type':'application/json'})
    start = time.monotonic()
    with urlopen(req,timeout=180) as response:
        result = json.load(response)
    print('Seconds:',round(time.monotonic()-start,2),'Input tokens:',result.get('prompt_eval_count'),
          'Output tokens:',result.get('eval_count'))
    print('Ad:',ad,'Model:',result['response'],'Expected amount:',expected)
    amount = json.loads(result['response'])['amount']
    if Decimal(str(amount)) != expected:
        raise SystemExit('REVIEW: model disagrees with signed terms')
    print('PASS: one signed contribution verified')


if __name__ == '__main__':
    try:
        main()
    except HTTPError as e:
        raise SystemExit(e.read(500).decode(errors='replace'))
    except OSError as e:
        raise SystemExit(f'Check Ollama is running locally: {e}')
    except (KeyError,ValueError,ArithmeticError,TypeError) as e:
        raise SystemExit(f'Invalid model response or evidence: {e}')
