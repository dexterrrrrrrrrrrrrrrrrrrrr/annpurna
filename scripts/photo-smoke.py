"""Exercise photo-only quantity estimates on real, explicitly supplied local images.

Requires an isolated, seeded localhost demo and explicit cloud-upload consent. This is
an integration/repeatability check, not a mass-accuracy benchmark without weighed truth.
No dimensions, densities, item weights or serving sizes are sent. No listing is created.
"""
import argparse
import hashlib
import http.cookiejar
import json
import math
from pathlib import Path
import secrets
import time
from datetime import datetime,timezone
from urllib.parse import urlsplit
from urllib.request import Request,build_opener,HTTPCookieProcessor,ProxyHandler,getproxies_environment
from urllib.error import HTTPError


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('photos',nargs='+',type=Path)
    p.add_argument('--url',default='http://127.0.0.1:5056')
    p.add_argument('--repeat',type=int,choices=(1,2),default=1)
    p.add_argument('--consent-cloud-upload',action='store_true',required=True)
    p.add_argument('--report',type=Path,required=True)
    args=p.parse_args();base=args.url.rstrip('/')
    parsed=urlsplit(base)
    if parsed.scheme!='http' or parsed.hostname not in ('127.0.0.1','localhost') or parsed.username or parsed.password:
        p.error('Use an isolated, seeded localhost HTTP demo.')
    if len(args.photos)*args.repeat>10:p.error('At most 10 live analyses per invocation; cloud and donor limits still apply.')
    images=[]
    for path in args.photos:
        raw=path.read_bytes()
        if not 0<len(raw)<=8*1024*1024:p.error('Each photo must be nonempty and at most 8 MB.')
        images.append((path,raw))
    op=build_opener(ProxyHandler(getproxies_environment()),HTTPCookieProcessor(http.cookiejar.CookieJar()))
    csrf=''
    def call(path,body=None,content_type='application/json'):
        nonlocal csrf
        if body is not None and not isinstance(body,bytes):body=json.dumps(body).encode()
        req=Request(base+path,data=body,headers={'Content-Type':content_type,'X-CSRF-Token':csrf})
        try:
            with op.open(req,timeout=45) as r:status=r.status;data=json.loads(r.read(2*1024*1024))
        except HTTPError as e:
            status=e.code;data=json.loads(e.read(10000))
        if 'csrf' in data:csrf=data['csrf']
        return status,data
    assert call('/api/session')[0]==200
    assert call('/api/login',{'email':'donor@annapurna.local','password':'RescueDemo!2026'})[0]==200,'Seed the localhost demo first.'
    status,service=call('/api/vision/status')
    assert status==200 and service['configured'],'Vision provider is not configured.'
    report=dict(started_at=datetime.now(timezone.utc).isoformat(),base=base,provider=service['provider'],
        model=service['model'],request={'mode':'photo'},measurements_supplied=False,
        caveat='No weighed ground truth: inference, consistency and arithmetic only; accuracy is unverified.',runs=[])
    args.report.parent.mkdir(parents=True,exist_ok=True)
    def save():args.report.write_text(json.dumps(report,indent=2))
    for path,raw in images:
        for repetition in range(1,args.repeat+1):
            row=dict(file=path.name,repetition=repetition,input_sha256=hashlib.sha256(raw).hexdigest())
            report['runs'].append(row);save();started=time.monotonic()
            boundary='annapurna-'+secrets.token_hex(12)
            fields={'consent':'true','provider':service['provider_id']}
            parts=[]
            for key,value in fields.items():parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
            # Use a fixed inert upload filename, not the user's local path.
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="batch.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode()+raw+b'\r\n')
            parts.append(f'--{boundary}--\r\n'.encode())
            code,photo=call('/api/photos',b''.join(parts),'multipart/form-data; boundary='+boundary)
            if code!=202:
                row.update(status='upload_failed',http_status=code,error=photo.get('error','Upload failed'));save();print(json.dumps(row),flush=True);continue
            row['photo_id']=photo['id']
            while photo['status'] in ('pending','running') and time.monotonic()-started<180:
                time.sleep(2)
                code,photo=call('/api/photos/'+row['photo_id'])
                if code!=200:break
            row.update(status=photo.get('status','poll_failed'),elapsed_seconds=round(time.monotonic()-started,2),normalized_sha256=photo.get('sha256'),analysis=photo.get('analysis'),error=photo.get('error',''))
            if row['status']=='complete':
                code,q=call('/api/photos/'+row['photo_id']+'/estimate',{'mode':'photo'})
                row['estimate_http_status']=code;row['estimate']=q
                if code==201:
                    o=photo['analysis']['observations']['photo_quantity'];a,b=q['weight_kg_range']
                    row['arithmetic_matches']=q['portions_range']==(o.get('servings_range') or [math.floor(o['weight_low_kg']*1000/o['portion_g']),math.floor(o['weight_high_kg']*1000/o['portion_g'])])
                    row['photo_only_provenance']=q['method'] in ('photo-only-prior-v1','visual-components-v1') and q['mode']=='photo'
                    assert row['arithmetic_matches'] and row['photo_only_provenance'] and a<=b
            save()
            print(json.dumps({k:v for k,v in row.items() if k not in ('analysis','estimate')} | {'weight_kg_range':row.get('estimate',{}).get('weight_kg_range'),'portions_range':row.get('estimate',{}).get('portions_range')}),flush=True)
    report['finished_at']=datetime.now(timezone.utc).isoformat();save()
    print('Saved',args.report,flush=True)


if __name__=='__main__':main()
