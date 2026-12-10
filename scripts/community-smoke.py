"""Verify local demo directory, connection consent and event interest using real HTTP.
No external organizations are contacted. Creates clearly labeled local demo records.
"""
import argparse,json,http.cookiejar
from datetime import datetime,timedelta,timezone
from urllib.parse import urlsplit
from urllib.request import Request,build_opener,HTTPCookieProcessor
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--url',default='http://127.0.0.1:5056');args=p.parse_args()
base=args.url.rstrip('/');assert urlsplit(base).hostname in ('127.0.0.1','localhost'),'Local seeded demo only'
class Client:
 def __init__(self,role):
  self.op=build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()));self.token=''
  self.token=self.call('/session')['csrf']
  self.call('/login',{'email':role+'@annapurna.local','password':'RescueDemo!2026'})
 def call(self,path,body=None,method=None):
  req=Request(base+'/api'+path,data=json.dumps(body).encode() if body is not None else None,
   headers={'Content-Type':'application/json','X-CSRF-Token':self.token},method=method)
  with self.op.open(req,timeout=45) as response:r=json.load(response)
  if 'csrf' in r:self.token=r['csrf']
  return r
kitchen,shelter,driver=(Client(r) for r in ('donor','ngo','driver'))
for c,description in [(kitchen,'DEMO ONLY: fictional kitchen; no food offered.'),(shelter,'DEMO ONLY: fictional receiving organization; no actual shelter or recipients.')]:
 c.call('/community/profile',dict(listed=True,consent=True,description=description,address='DEMO public meeting point — Koramangala',lat=12.9352,lng=77.6245),'PUT')
uid=kitchen.call('/state')['user']['id'];nid=shelter.call('/state')['user']['id']
connections=kitchen.call('/community')['connections']
connection=next((c for c in connections if {c['sender_id'],c['receiver_id']}=={uid,nid}),None)
if not connection:
 kitchen.call('/community/connections',dict(member_id=nid,note='DEMO ONLY: verify local food rescue partnership.'))
 connection=kitchen.call('/community')['connections'][0]
if connection['status']=='pending':
 recipient=shelter if connection['receiver_id']==nid else kitchen
 recipient.call('/community/connections/'+str(connection['id']),{'action':'accept'})
assert next(c for c in kitchen.call('/community')['connections'] if c['id']==connection['id'])['status']=='accepted'
assert not driver.call('/community')['connections']
at=datetime.now(timezone.utc)
event=kitchen.call('/community/events',dict(title='DEMO HTTP community collection',description='Synthetic event for local workflow verification; no actual gathering.',address='DEMO public landmark — Koramangala',lat=12.9352,lng=77.6245,starts_at=(at+timedelta(hours=1)).isoformat(),ends_at=(at+timedelta(hours=2)).isoformat(),expected_meals=40,consent=True))['id']
shelter.call('/community/events/'+str(event),{'action':'interest'})
e=next(e for e in kitchen.call('/community')['events'] if e['id']==event)
assert e['interested_count']==1 and len(e['participants'])==1
assert next(e for e in driver.call('/community')['events'] if e['id']==event)['participants']==[]
print(json.dumps(dict(result='PASS',connection_id=connection['id'],connection_status='accepted',event_id=event,interested=1,participants_private=True)))
