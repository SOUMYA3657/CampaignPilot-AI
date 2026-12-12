"""Decode each asset once and build a local, timestamped inspection gallery."""
from pathlib import Path
import json
import html
from collections import defaultdict, Counter
import cv2
from evidence import Archive, requests, DATA

OUT = DATA.parent / 'media-review'


def inspect(path, windows):
    if path.suffix.lower()=='.jpg':
        yield None, cv2.imread(str(path))
        return
    video=cv2.VideoCapture(str(path))
    try:
        fps=video.get(cv2.CAP_PROP_FPS)
        count=int(video.get(cv2.CAP_PROP_FRAME_COUNT))
        if fps<=0 or count<=0:
            raise ValueError(path)
        frames={0,count//2,count-1}
        for start,end in windows:
            mid=round((start+end)*fps/2000)
            if 0<=mid<count:
                frames.add(mid)
        for index in sorted(frames):
            video.set(cv2.CAP_PROP_POS_FRAMES,index)
            ok,img=video.read()
            if not ok:
                raise ValueError((path,index))
            yield round(video.get(cv2.CAP_PROP_POS_MSEC)),img
    finally:
        video.release()


def main():
    OUT.mkdir(exist_ok=True)
    archive=Archive()
    assets=defaultdict(set)
    windows=defaultdict(set)
    results={}
    for q in requests(True)+requests():
        data=archive.retrieve(q)
        ads={a['ad_id']:(a['media_path'] or '').splitlines() for a in data['ads']}
        for ad,names in ads.items():
            for name in names:
                assets[name].add(ad)
        by_id={d['delivery_id']:d['ad_id'] for d in data['deliveries']}
        segments=[]
        for r in data['video_segment_metrics']:
            ad=by_id[r['delivery_id']]
            n=r['playbacks_at_start']
            clicks=r['cta_clicks']
            rate=100*clicks/n if n and clicks is not None else None
            segments.append(dict(r,ad_id=ad,cta_per_100_starts=rate))
            for name in ads[ad]:
                windows[name].add((r['segment_start_ms'],r['segment_end_ms']))
        results[q['case_id']]=segments
    page=['<meta charset="utf-8"><title>Creative review</title><style>body{font:16px system-ui;background:#112033;color:white}figure{display:inline-block;margin:8px}img{max-height:320px;max-width:300px}</style><h1>Creative review</h1>']
    index={}
    counts=Counter()
    for i,name in enumerate(sorted(assets)):
        path=archive.media(name)
        page.append('<h3>'+html.escape(', '.join(sorted(assets[name]))+' | '+name)+'</h3>')
        index[name]=[]
        for j,(ms,img) in enumerate(inspect(path,windows[name])):
            if img is None:
                raise ValueError(name)
            scale=min(1,640/max(img.shape[:2]))
            preview=cv2.resize(img,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
            file=f'asset{i}_{j}.jpg'
            if not cv2.imwrite(str(OUT/file),preview):
                raise IOError(file)
            label='Still image' if ms is None else f'{ms/1000:.3f} s'
            page.append(f'<figure><a href="{file}"><img loading="lazy" src="{file}"></a><figcaption>{label}</figcaption></figure>')
            index[name].append(dict(timestamp_ms=ms,preview=file))
        counts[path.suffix]+=1
    (OUT/'index.html').write_text('\n'.join(page),encoding='utf8')
    (OUT/'evidence.json').write_text(json.dumps(dict(assets=index,segments=results),indent=2),encoding='utf8')
    print('Images:',counts['.jpg'],'Videos:',counts['.mp4'])
    print('Previews:',sum(map(len,index.values())))
    print('Gallery: media-review/index.html')


if __name__=='__main__':
    main()
