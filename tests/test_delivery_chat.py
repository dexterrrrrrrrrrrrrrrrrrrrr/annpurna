from test_product import clients,setup_flow,post,handoff
from desurplus.models import Session,transaction,User,Shipment
import time
import pytest

def ask(c,lang='en',sid=None):return c.post('/api/delivery-assistant',json=dict(language=lang,shipment_id=sid,message='Has food been dispatched?'))

def test_private_and_validated(clients):
 for role in ('donor','driver','admin'):assert ask(clients[role]).status_code==403
 assert ask(clients['receiver'],'xx').status_code==422
 assert ask(clients['receiver']).status_code==200
 setup_flow(clients)
 own=clients['receiver'].get('/api/state').json()['shipments'][0]
 assert ask(clients['receiver2'],sid=own['id']).status_code==404
 result=ask(clients['receiver'],sid=own['id']).json()
 assert 'NOT been dispatched' in result['text']
 assert 'token' not in str(result) and 'password' not in str(result)
 with transaction() as s:s.get(User,2).verified=False
 assert ask(clients['receiver']).status_code==200
 for lang in ('en','hi','kn'):
  result=ask(clients['receiver'],lang).json()
  assert result['account_status']=='pending_verification' and result['choices']==[] and result['location'] is None
  assert result['text']

@pytest.mark.parametrize('lang,dispatch',[('en','Dispatched:'),('hi','भोजन रवाना हो गया'),('kn','ಆಹಾರ ರವಾನೆಯಾಗಿದೆ')])
def test_dispatch_location_and_receipt(clients,lang,dispatch):
 setup_flow(clients);sh=clients['receiver'].get('/api/state').json()['shipments'][0];sid=sh['id']
 assert ask(clients['receiver'],lang,sid).json()['location'] is None
 with transaction() as s:
  d=s.get(User,sh['driver_id']);d.location_at=time.time()-600;d.lat=13.1;d.lng=77.6
 r=ask(clients['receiver'],lang,sid).json();assert r['location']['stale']
 with transaction() as s:s.get(User,sh['driver_id']).location_at=time.time()
 assert not ask(clients['receiver'],lang,sid).json()['location']['stale']
 handoff(clients,sh,'pickup');r=ask(clients['receiver'],lang,sid).json();assert dispatch in r['text']
 handoff(clients,sh,'dropoff');assert ask(clients['receiver'],lang,sid).json()['location'] is None
 post(clients['receiver'],f'/shipments/{sid}/receipt',dict(accepted=80,inspection='Physical receipt inspection completed.'))
 assert '80' in ask(clients['receiver'],lang,sid).json()['text']

def test_selection_and_cancelled_location(clients):
 setup_flow(clients)
 with transaction() as s:
  own=s.query(Shipment).filter_by(receiver_id=2).first()
  s.add(Shipment(batch_id=own.batch_id,demand_id=own.demand_id,donor_id=own.donor_id,receiver_id=2,driver_id=own.driver_id,meals=1,status='cancelled',pickup_token='secret',drop_token='secret'))
 r=ask(clients['receiver']).json();assert r['shipment_id'] is None and len(r['choices'])==2
 sid=r['choices'][0]['id'];r=ask(clients['receiver'],sid=sid).json();assert 'Cancelled' in r['text'] and r['location'] is None
 c=clients['receiver'];token=c.headers.pop('X-CSRF');assert ask(c).status_code==403;c.headers['X-CSRF']=token
