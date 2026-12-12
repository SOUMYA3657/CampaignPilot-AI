"""Retry missing captions only. Leave previous gallery and cache intact."""
import json, hashlib, html, base64, time
from collections import Counter
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from vision import ROOT,MODEL,PROMPT,select

QUESTION='What is the main object visible in this image? Answer in a few words.'


def ask(raw):
    body=dict(model=MODEL,prompt=QUESTION,images=[base64.b64encode(raw).decode()],
              options=dict(num_ctx=2048,num_predict=96,temperature=0.1),stream=False)
    req=Request('http://127.0.0.1:11434/api/generate',json.dumps(body).encode(),
                {'Content-Type':'application/json'})
    start=time.monotonic()
    with urlopen(req,timeout=120) as f:
        r=json.load(f)
    text=(r.get('response') or '').strip()
    reason='empty' if not text.strip('!?. ') else 'truncated' if r.get('done_reason')=='length' else ''
    return dict(caption=text if not reason else '',error=reason,seconds=round(time.monotonic()-start,3),
                input_tokens=r.get('prompt_eval_count'),output_tokens=r.get('eval_count'),prompt=QUESTION)


def run():
    def read(name):
        return json.loads((ROOT/name).read_text(encoding='utf8'))
    failures=read('vision-all-failed.json')
    print('Previous errors:',dict(Counter(x['error'] for x in failures)),flush=True)
    original=read('vision-all.json')
    known={x['cache_key'] for x in original}
    missing={x['preview'] for x in failures}
    folder=ROOT/'recovery'
    folder.mkdir(exist_ok=True)
    groups={}
    for item in select(True):
        path=(ROOT/item['preview']).resolve()
        if path.parent!=ROOT.resolve() or path.suffix!='.jpg':
            raise ValueError(path)
        raw=path.read_bytes()
        key=hashlib.sha256((MODEL+PROMPT).encode()+raw).hexdigest()
        if key not in known:
            groups.setdefault(key,[]).append(item)
    pending={k:v for k,v in groups.items() if any(x['preview'] in missing for x in v)}
    print('Unique previously saved:',len(known),'Retry candidates:',len(pending),flush=True)
    added=[]
    errors={}
    calls=0
    stopped=False
    for key,items in pending.items():
        first=items[0]
        raw=(ROOT/first['preview']).read_bytes()
        newkey=hashlib.sha256((MODEL+QUESTION).encode()+raw).hexdigest()
        cache=folder/(newkey+'.json')
        if cache.exists():
            result=json.loads(cache.read_text(encoding='utf8'))
        elif stopped:
            errors[key]='skipped after connection failure or five unsuccessful calls'
            continue
        else:
            calls+=1
            try:
                result=ask(raw)
            except (OSError,ValueError,KeyError) as e:
                result=dict(error=str(e) or 'invalid response')
                stopped=isinstance(e,OSError)
            with (folder/'attempts.jsonl').open('a',encoding='utf8') as out:
                out.write(json.dumps(dict(model=MODEL,preview=first['preview'],**result))+'\n')
            if result['error']:
                errors[key]=result['error']
                if calls>=5 and len(errors)==calls:
                    stopped=True
                continue
            tmp=cache.with_suffix('.tmp')
            tmp.write_text(json.dumps(result),encoding='utf8')
            tmp.replace(cache)
        added.extend(dict(**item,**result,cache_key=newkey,model=MODEL,verified=False) for item in items)
        print('Recovered',first['preview'],flush=True)
    combined=original+added
    page=['<meta charset="utf-8"><h1>Unverified captions</h1>']
    for x in combined:
        page.append('<p>'+html.escape(str(x['ad_id'])+' | '+str(x['timestamp_ms'])+' ms')+'</p><img loading="lazy" height="200" src="'+html.escape(x['preview'])+'"><p>'+html.escape(x['caption'])+'</p>')
    (ROOT/'vision-merged.html').write_text('\n'.join(page),encoding='utf8')
    (ROOT/'vision-merged.json').write_text(json.dumps(combined,indent=2),encoding='utf8')
    (ROOT/'vision-remaining.json').write_text(json.dumps([dict(**items[0],error=errors.get(k,'unmatched preview')) for k,items in groups.items() if k in errors or k not in pending],indent=2),encoding='utf8')
    print('New calls:',calls,'Recovered unique:',len(pending)-len(errors),'Remaining:',len(groups)-len(pending)+len(errors))
    print('Merged records:',len(combined),'Retry errors:',dict(Counter(errors.values())))


if __name__=='__main__':
    run()
