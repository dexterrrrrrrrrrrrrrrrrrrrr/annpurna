"""Real persistence and routing constraints; packets/photos are synthetic test fixtures."""
import time
from test_product import clients,setup_flow,post,image,handoff
from desurplus.models import *
from desurplus.operations import safety_tick
from desurplus.policy import screening
from desurplus.delivery_chat import answer
from sqlalchemy import select


def hub(cs,**changes):
 return post(cs['admin'],'/hubs',dict(name='Local inspection hub',address='Hub check desk',lat=13.146,lng=77.620,capacity=300,open=True,hot=True,cold=True,**changes))

def packet(device,batch=1,**changes):
 return dict(deviceId=device,batchId=batch,tempC=65,humidity=60,gasIndex=10,timestamp=time.time(),**changes)

def send(cs,device,token,**changes):
 d=packet(device);d.update(changes)
 return cs['admin'].post('/api/telemetry',json=d,headers={'Authorization':'Bearer '+token})

def test_device_auth_binding_replay_scope_and_critical_cancel(clients):
 cs=clients;setup_flow(cs)
 assert cs['donor'].post('/api/devices',json=dict(name='Probe',batch_id=1)).status_code==403
 d=post(cs['admin'],'/devices',dict(name='Measured probe',batch_id=1));did=d['device']['id'];token=d['device_token']
 assert 'key_hash' not in str(d)
 with Session() as s:assert s.get(Batch,1).policy['telemetry_required'] and screening(s.get(Batch,1))['blocked']
 safety_tick()
 with Session() as s:assert s.get(Batch,1).status=='approved'  # provisioning grace, not permission to dispatch
 t=time.time()-90
 r=send(cs,did,token,timestamp=t);assert r.status_code==200,r.text
 assert send(cs,did,'wrong-secret').status_code==401
 assert send(cs,did,token,batchId=999).status_code==403
 assert send(cs,did,token,tempC=131).status_code==422
 assert send(cs,did,token,timestamp=time.time()+100).status_code==400
 assert send(cs,did,token,timestamp=t).json()['duplicate']
 assert send(cs,did,token,timestamp=t-1).status_code==409
 assert 'key_hash' not in cs['admin'].get('/api/devices').text
 assert cs['receiver'].get('/api/devices').status_code==403
 assert cs['receiver'].get('/api/batches/1/telemetry').status_code==200
 urgent=send(cs,did,token,timestamp=t+30,gasIndex=40);assert not urgent.json()['screening']['blocked'] and urgent.json()['screening']['urgency']=='USE_NOW'
 critical=send(cs,did,token,timestamp=t+60,gasIndex=70);assert critical.json()['screening']['blocked']
 with Session() as s:critical_reason=s.get(Batch,1).policy['operational_block']
 # A later good sample cannot erase a critical escalation or reheat accumulated exposure.
 assert send(cs,did,token,timestamp=t+70,tempC=82,gasIndex=5).json()['screening']['blocked']
 with Session() as s:
  assert s.get(Batch,1).status=='blocked'
  assert s.get(Batch,1).policy['operational_block']==critical_reason
  assert all(sh.status=='cancelled' for sh in s.scalars(select(Shipment)))
  assert all(d.remaining==100 for d in s.scalars(select(Demand)))
  assert s.scalars(select(Custody).where(Custody.action=='operational_block')).first()
 count=len(cs['admin'].get('/api/state').json()['alerts']);safety_tick();assert len(cs['admin'].get('/api/state').json()['alerts'])==count
 assert cs['donor'].get('/api/batches/999/telemetry').status_code==404


def test_danger_minutes_reheat_staleness_revocation_and_gap(clients,monkeypatch):
 cs=clients;d=post(cs['admin'],'/devices',dict(name='Probe for clock',batch_id=1));did=d['device']['id'];token=d['device_token'];t=time.time()-180
 assert send(cs,did,token,timestamp=t,tempC=40).status_code==200
 r=send(cs,did,token,timestamp=t+120,tempC=82).json();assert abs(r['reading']['danger_minutes']-12)<.01
 r=send(cs,did,token,timestamp=t+150,tempC=82).json();assert r['reading']['danger_minutes']==12
 with Session() as s:assert screening(s.get(Batch,1),t+500)['blocked']
 rotated=post(cs['admin'],f'/devices/{did}/rotate')['device_token']
 assert send(cs,did,token).status_code==401
 assert post(cs['admin'],f'/devices/{did}/disable')['disabled']
 assert send(cs,did,rotated).status_code==401
 with Session() as s:assert s.get(Batch,1).status=='blocked'


def test_telemetry_gap_and_initial_missing_sample_timeout(clients,monkeypatch):
 cs=clients;d=post(cs['admin'],'/devices',dict(name='Gap probe',batch_id=1));did=d['device']['id'];token=d['device_token'];now=time.time()
 with transaction() as s:
  b=s.get(Batch,1);b.policy={**b.policy,'telemetry':dict(at=now-400,tempC=65,gasIndex=1,humidity=60,danger_minutes=0,deviceId=did)}
  s.add(SensorReading(device_id=did,batch_id=1,at=now-400,temperature=65,humidity=60,gas_index=1,danger_minutes=0))
 assert send(cs,did,token).json()['screening']['blocked']
 with Session() as s:assert s.get(Batch,1).policy['telemetry_gap']


def scheduled(cs):
 setup_flow(cs);h=hub(cs);sh=cs['admin'].get('/api/state').json()['shipments'][0]
 result=post(cs['admin'],f"/shipments/{sh['id']}/hub-route",{'hub_id':h['id']})
 assert result['transfer']['mode']=='hub',result
 assert result['plan']['feasible'] and sh['id'] not in result['plan']['dropped']
 stops=[st for r in result['plan']['routes'] for st in r['stops'] if st['shipment_id']==sh['id']]
 assert [st['kind'] for st in stops]==['pickup','hub_check','dropoff']
 assert stops[2]['eta_minutes']-stops[1]['eta_minutes']>=12
 return cs['admin'].get('/api/state').json()['shipments'][0],h


def arrival(cs,sh):
 sid=sh['id'];handoff(cs,sh,'pickup')
 driver='driver' if sh['driver_id']==4 else 'driver2'
 receiver='receiver' if sh['receiver_id']==2 else 'receiver2'
 drop=cs[receiver].get(f'/api/shipments/{sid}/handoff-code/dropoff').json()['token']
 assert cs[driver].post(f'/api/shipments/{sid}/handoff/dropoff',json=dict(token=drop,temperature=65,inspection='Cannot bypass physical hub check.',photo=image())).status_code==409
 assert cs['donor'].get(f'/api/shipments/{sid}/hub-arrival-code').status_code==403
 code=cs['admin'].get(f'/api/shipments/{sid}/hub-arrival-code').json()['token']
 assert cs['admin'].get(f'/api/shipments/{sid}/hub-arrival-qr').headers['content-type']=='image/png'
 post(cs[driver],f'/shipments/{sid}/hub-arrival',dict(token=code,temperature=65,inspection='Arrival packaging check completed.',photo=image()))
 assert cs[driver].post(f'/api/shipments/{sid}/hub-arrival',json=dict(token=code,temperature=65,inspection='Cannot replay hub arrival.',photo=image())).status_code in (403,409)
 with Session() as s:
  assert s.get(Shipment,sid).status=='at_hub';assert s.get(Shipment,sid).driver_id is None
  for language in ('en','hi','kn'):
   response=answer(s,sh['receiver_id'],language,sid,'status');assert response['location'] is None and response['text']
 return driver,receiver


def test_hub_two_leg_full_custody_second_qr_and_receipt(clients,monkeypatch):
 cs=clients;sh,h=scheduled(cs);sid=sh['id'];old=cs['donor'].get(f'/api/shipments/{sid}/handoff-code/pickup').json()['token'];driver,receiver=arrival(cs,sh)
 data=dict(temperature=65,appearance='fresh',seal='intact',notes='Actual measured packaging and aroma check recorded.')
 assert cs['admin'].post(f'/api/shipments/{sid}/hub-inspection',json=data).status_code==409
 with Session() as s:at=s.get(HubTransfer,sid).inspection['arrived_at']
 monkeypatch.setattr('desurplus.operations.time.time',lambda:at+721)
 r=post(cs['admin'],f'/shipments/{sid}/hub-inspection',data);assert not r['blocked'] and r['status']=='assigned'
 assert cs['donor'].get(f'/api/shipments/{sid}/handoff-code/pickup').status_code==403
 assert cs['donor'].get(f'/api/shipments/{sid}/qr/pickup').status_code==403
 state=cs['admin'].get('/api/state').json();sh=next(x for x in state['shipments'] if x['id']==sid);driver='driver' if sh['driver_id']==4 else 'driver2'
 assert 'arrival_token' not in str(state)
 for route in state['plan']['routes']:
  for stop in route['stops']:
   if stop['shipment_id']==sid and stop['kind']=='pickup':assert stop['lat']==h['lat']
 code=cs['admin'].get(f'/api/shipments/{sid}/handoff-code/pickup').json()['token'];assert code!=old
 assert cs[driver].post(f'/api/shipments/{sid}/handoff/pickup',json=dict(token=old,temperature=65,inspection='Old donor code must fail.',photo=image())).status_code==403
 post(cs[driver],f'/shipments/{sid}/handoff/pickup',dict(token=code,temperature=65,inspection='Second leg actual pickup recorded.',photo=image()))
 handoff(cs,sh,'dropoff');post(cs[receiver],f'/shipments/{sid}/receipt',dict(accepted=100,inspection='Actual receipt at the receiving organization.'))
 audit=cs['admin'].get(f'/api/shipments/{sid}/custody').json();assert audit['hash_chain_valid']
 assert [x['action'] for x in audit['events']]==['allocated','hub_route_selected','pickup','hub_arrival','hub_inspection','pickup','dropoff','receipt']


def test_hub_failed_inspection_cancels_batch_and_restores_demands(clients):
 cs=clients;sh,h=scheduled(cs);arrival(cs,sh)
 assert post(cs['admin'],f"/shipments/{sh['id']}/hub-inspection",dict(temperature=65,appearance='concern',seal='intact',notes='Aroma concern at actual inspection.'))['blocked']
 with Session() as s:
  assert s.get(HubTransfer,sh['id']).stage=='blocked'
  assert all(x.status=='cancelled' for x in s.scalars(select(Shipment)))


def test_hub_capacity_storage_direct_express_and_hard_block(clients):
 cs=clients;setup_flow(cs);h=hub(cs);ships=cs['admin'].get('/api/state').json()['shipments'];sid=ships[0]['id']
 with transaction() as s:s.get(Hub,h['id']).capacity=50
 assert cs['admin'].post(f'/api/shipments/{sid}/hub-route',json={'hub_id':h['id']}).status_code==409
 with transaction() as s:s.get(Hub,h['id']).capacity=100;s.get(Hub,h['id']).hot=False
 assert cs['admin'].post(f'/api/shipments/{sid}/hub-route',json={'hub_id':h['id']}).status_code==409
 with transaction() as s:s.get(Hub,h['id']).hot=True;s.get(Batch,1).declared_until=time.time()+70*60
 r=post(cs['admin'],f'/shipments/{sid}/hub-route',dict(hub_id=h['id']));assert r['transfer']['mode']=='direct' and 'Direct Express' in r['transfer']['reason']
 with transaction() as s:s.get(Batch,1).declared_until=time.time()+5*60
 assert cs['admin'].post(f'/api/shipments/{sid}/hub-route',json={'hub_id':h['id']}).status_code==409


def test_pool_horizon_reservations_privacy_and_area_scope(clients):
 cs=clients;post(cs['admin'],'/batches/1/review',dict(approved=True,findings='Physical inspection completed for pool.'))
 r=cs['admin'].get('/api/pool?lat=13.145&lng=77.619&radius=10').json()
 assert r['horizon'][0]['servings']==200 and len(r['horizon'])==5
 assert all(r['horizon'][i]['servings']>=r['horizon'][i+1]['servings'] for i in range(4))
 assert cs['receiver'].get('/api/pool').json()['batches']==[]
 assert cs['driver'].get('/api/pool').status_code==403
 assert cs['admin'].get('/api/pool?lat=91').status_code==400
 assert cs['admin'].get('/api/pool?lat=0&lng=0').json()['horizon'][0]['servings']==0
 post(cs['admin'],'/allocate');post(cs['admin'],'/routes',dict(roads=False));h=hub(cs);sh=cs['admin'].get('/api/state').json()['shipments'][0]
 post(cs['admin'],f"/shipments/{sh['id']}/hub-route",dict(hub_id=h['id']));sh=next(x for x in cs['admin'].get('/api/state').json()['shipments'] if x['id']==sh['id']);arrival(cs,sh)
 r=cs['admin'].get('/api/pool').json();assert r['horizon'][0]['servings']==0 and r['hub_reserved_servings']==100
 assert cs['admin'].get('/api/pool?lat=0&lng=0').json()['hub_reserved_servings']==0

def test_preview_and_submission_share_hard_gate_and_diet_matching(clients):
 cs=clients;now=time.time()
 data=dict(title='Confirmed cooked rice',category='cooked',diet='veg',meals=40,allergens='dairy',prepared_at=now-600,declared_until=now+7200,storage='hot',temperature=65,ambient_c=28,ambient_minutes=10,packaged=True,handling_known=True,lat=13.145,lng=77.619)
 assert not post(cs['donor'],'/batches/preview',data)['blocked']
 unsafe={**data,'prepared_at':now-3*3600,'storage':'ambient'}
 assert post(cs['donor'],'/batches/preview',unsafe)['blocked']
 before=len(cs['donor'].get('/api/state').json()['batches'])
 assert cs['donor'].post('/api/batches',json=unsafe).status_code==409
 assert len(cs['donor'].get('/api/state').json()['batches'])==before
 saved=post(cs['donor'],'/batches',data);assert saved['policy']['diet']=='veg'
 # Explicit vegetarian requests reject unknown diet; food-photo guesses are never adopted automatically.
 with transaction() as s:
  s.add(DemandPreference(demand_id=1,diet='veg'));s.add(DemandPreference(demand_id=2,diet='veg'))
 post(cs['admin'],'/batches/1/review',dict(approved=True,findings='Physically checked but diet has not been confirmed.'))
 assert post(cs['admin'],'/allocate')['allocations']==[]
