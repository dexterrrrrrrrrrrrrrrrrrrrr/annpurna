"""Read-only localhost assistant checks using an existing seeded/completed demo rescue.
Run scripts/smoke.py first to create a labeled complete rescue. No cloud call is made.
"""
import argparse,json,http.cookiejar
from urllib.request import Request,build_opener,HTTPCookieProcessor,ProxyHandler,getproxies_environment
from urllib.error import HTTPError
from urllib.parse import urlsplit
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--url',default='http://127.0.0.1:5056');args=p.parse_args();base=args.url.rstrip('/')
assert urlsplit(base).hostname in ('127.0.0.1','localhost'),'Seeded localhost demo only'
class Client:
 def __init__(self,role):
  self.op=build_opener(ProxyHandler(getproxies_environment()),HTTPCookieProcessor(http.cookiejar.CookieJar()));self.csrf=''
  self.call('/session');self.call('/login',{'email':role+'@annapurna.local','password':'RescueDemo!2026'})
 def call(self,path,body=None):
  req=Request(base+'/api'+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json','X-CSRF-Token':self.csrf})
  try:
   with self.op.open(req,timeout=30) as r:code=r.status;out=json.load(r)
  except HTTPError as e:code=e.code;out=json.load(e)
  if 'csrf' in out:self.csrf=out['csrf']
  return code,out
c=Client('donor');code,b=c.call('/assistant/brief');assert code==200 and b['rescues'],'Run scripts/smoke.py first.'
r=b['rescues'][0];answers=[]
for q in ['Has it been picked up?','Where is the receiving NGO?','Where is the driver?','What should I do next?']:
 code,a=c.call('/assistant/ask',dict(question=q,rescue_id=r['id']));assert code==200 and a['read_only'] and a['records'][0]['id']==r['id']
 assert a['sources'][0]['id']==r['id'];answers.append(dict(question=q,answer=a['answer'],engine=a['engine']))
other=Client('driver2');assert other.call('/assistant/ask',dict(question='status',rescue_id=r['id']))[0]==403
code,after=c.call('/assistant/brief');assert next(x['status'] for x in after['rescues'] if x['id']==r['id'])==r['status']
print(json.dumps(dict(result='PASS',rescue_id=r['id'],status=r['status'],read_only=True,other_driver_denied=True,answers=answers)))
