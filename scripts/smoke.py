"""Exercise a running, explicitly seeded localhost demo through real HTTP requests.
Creates a clearly labeled test listing, demand and rescue; never handles real food.
"""
import argparse
import http.cookiejar
import json
from datetime import datetime,timedelta,timezone
from urllib.parse import urlsplit
from urllib.request import Request,build_opener,HTTPCookieProcessor

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--url',default='http://127.0.0.1:5056')
args=parser.parse_args();base=args.url.rstrip('/')
assert urlsplit(base).hostname in ('127.0.0.1','localhost'), 'Use an isolated localhost demo.'
class Client:
 def __init__(self):
  self.op=build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()));self.csrf=''
  self.csrf=self.call('/api/session')['csrf']
 def raw(self,path,body=None):
  req=Request(base+path,data=json.dumps(body).encode() if body is not None else None,
   headers={'Content-Type':'application/json','X-CSRF-Token':self.csrf})
  with self.op.open(req,timeout=60) as r:return r.status,r.read()
 def call(self,path,body=None):
  status,raw=self.raw(path,body);result=json.loads(raw)
  if 'csrf' in result:self.csrf=result['csrf']
  return result
 def login(self,role):self.call('/api/login',{'email':role+'@annapurna.local','password':'RescueDemo!2026'})
clients={r:Client() for r in ('donor','admin','ngo','driver')}
for r,c in clients.items():c.login(r)
donor,admin,ngo,driver=(clients[r] for r in ('donor','admin','ngo','driver'))
at=datetime.now(timezone.utc);stamp=lambda d:d.isoformat(timespec='seconds')
label='HTTP verification '+at.strftime('%Y%m%d-%H%M%S')
food=donor.call('/api/foods',dict(title=label,category='vegetarian',meals=20,weight=6,
 allergens=['wheat'],prepared_at=stamp(at-timedelta(minutes=20)),consume_by=stamp(at+timedelta(hours=3)),
 storage='hot',temperature=65,ambient_minutes=5,packaged=True,contaminated=False,
 address='DEMO kitchen, Koramangala',lat=12.9352,lng=77.6245,notes='Synthetic declarations; no actual food.'))['id']
admin.call(f'/api/foods/{food}/review',dict(action='approve',inspected=True,note='DEMO inspection for HTTP verification only.'))
ns=ngo.call('/api/state');initial=ns['analytics']['meals_received']
demand=ngo.call('/api/demands',dict(title=label,meals=20,category='vegetarian',exclude_allergens=[],deadline=stamp(at+timedelta(hours=3))))['id']
assert any(m['demand_id']==demand for m in ngo.call(f'/api/foods/{food}/matches')['matches'])
rescue=ngo.call('/api/allocate',dict(food_id=food,demand_id=demand))['id']
uid=driver.call('/api/state')['user']['id']
plan=admin.call(f'/api/deliveries/{rescue}/assign',dict(driver_id=uid))['route']
assert plan['feasible'] and plan['engine']=='OR-Tools'
assert b'<svg' in admin.raw(f'/api/deliveries/{rescue}/qr.svg')[1]
driver.call(f'/api/deliveries/{rescue}/location',dict(lat=12.934,lng=77.622))
for action in ('pickup','deliver'):driver.call(f'/api/deliveries/{rescue}/action',dict(action=action,inspected=True,note='DEMO handoff'))
ngo.call(f'/api/deliveries/{rescue}/action',dict(action='receive',received_meals=18,inspected=True,note='DEMO partial receipt: 18 accepted, 2 rejected.'))
s=ngo.call('/api/state');d=next(d for d in s['deliveries'] if d['id']==rescue);n=next(n for n in s['demands'] if n['id']==demand)
assert d['status']=='received' and d['received_meals']==18 and len(d['events'])==5
assert n['reserved']==0 and n['fulfilled']==18
assert s['analytics']['meals_received']==initial+18
trace=Client().raw('/trace/'+d['token'])[1]
assert label.encode() in trace and b'DEMO kitchen' not in trace and b'@annapurna.local' not in trace
assert b'DEMO partial receipt' not in trace and b'12.934' not in trace
print(json.dumps(dict(result='PASS',food_id=food,demand_id=demand,rescue_id=rescue,
 accepted_meals=18,reservation_released=True,trace_private=True,engine=plan['engine'])))
status=admin.call('/api/vision/status')
print('Vision configuration:',status['provider'],status['model'],'configured='+str(status['configured']),
 'Live image inference is a separate check requiring a configured provider.')
