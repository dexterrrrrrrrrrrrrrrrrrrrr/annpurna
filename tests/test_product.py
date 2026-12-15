import os,tempfile,time,base64,io,json
os.environ['ALLOWED_HOSTS']='localhost,127.0.0.1,testserver'
os.environ['DATA_DIR']=tempfile.mkdtemp(prefix='desurplus-test-')
from datetime import date,timedelta,datetime
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from desurplus.api import app,worker_tick
from desurplus.models import *
from desurplus.cli import seed
from desurplus.forecast import predict
from desurplus.optimize import fleet
@pytest.fixture
def clients():
 Base.metadata.drop_all(engine);seed();clients={}
 for role in ['donor','receiver','receiver2','driver','driver2','admin']:
  c=TestClient(app);r=c.post('/api/login',json=dict(email=role+'@annapurna.local',password='DemoRescue!2026'));assert r.status_code==200,r.text
  c.headers['X-CSRF']=r.json()['csrf'];clients[role]=c
 yield clients
 for c in clients.values():c.close()
def post(c,path,data={}):
 r=c.post('/api'+path,json=data);assert r.status_code==200,r.text;return r.json()
def setup_flow(cs):
 post(cs['admin'],'/batches/1/review',dict(approved=True,findings='Physical demo inspection completed.'))
 a=post(cs['admin'],'/allocate');assert sum(x['meals'] for x in a['allocations'])==200
 p=post(cs['admin'],'/routes',dict(roads=False));assert p['feasible'] and not p['dropped'];return a,p
def image():
 b=io.BytesIO();Image.new('RGB',(10,10),'orange').save(b,'JPEG');return base64.b64encode(b.getvalue()).decode()
def handoff(cs,sh,action):
 kind='donor' if action=='pickup' else ('receiver' if sh['receiver_id']==2 else 'receiver2')
 token=cs[kind].get(f"/api/shipments/{sh['id']}/handoff-code/{action}").json()['token']
 driver='driver' if sh['driver_id']==4 else 'driver2'
 return post(cs[driver],f"/shipments/{sh['id']}/handoff/{action}",dict(token=token,temperature=65,inspection='Physical packaging inspection complete.',photo=image()))
def test_end_to_end_split_qr_actual_receipt_and_chain(clients):
 cs=clients;a,p=setup_flow(cs);assert len(a['allocations'])==2
 ships=cs['admin'].get('/api/state').json()['shipments'];sh=ships[0]
 assert cs['driver'].get(f"/api/shipments/{sh['id']}/qr/pickup").status_code==403
 assert cs['donor'].get(f"/api/shipments/{sh['id']}/qr/pickup").headers['content-type']=='image/png'
 handoff(cs,sh,'pickup');handoff(cs,sh,'dropoff')
 receiver='receiver' if sh['receiver_id']==2 else 'receiver2'
 post(cs[receiver],f"/shipments/{sh['id']}/receipt",dict(accepted=80,inspection='80 accepted after actual physical review.'))
 state=cs['admin'].get('/api/state').json();assert state['analytics']['accepted_meals']==80
 assert cs[receiver].get('/api/state').json()['demands'][0]['remaining']==20
 audit=cs[receiver].get(f"/api/shipments/{sh['id']}/custody").json();assert audit['hash_chain_valid'];assert [e['action'] for e in audit['events']]==['allocated','pickup','dropoff','receipt']
 assert cs['donor'].post('/api/batches/1/review',json=dict(approved=True,findings='Unauthorized approval')).status_code==403
 assert len(p['routes'])==2

def test_csrf_session_logout_and_no_admin_registration(clients):
 c=clients['donor'];csrf=c.headers.pop('X-CSRF');assert c.post('/api/allocate',json={}).status_code==403;c.headers['X-CSRF']=csrf
 raw=c.cookies.get('ds_session');post(c,'/logout');assert c.get('/api/state').status_code==401;c.cookies.set('ds_session',raw);assert c.get('/api/state').status_code==401
 assert TestClient(app).post('/api/register',json=dict(email='x@y.z',name='Bad admin',password='123456789012',role='admin')).status_code==422

def test_atomic_allocation_cannot_over_reserve_and_cancel_does_not_relist(clients):
 a,p=setup_flow(clients);assert post(clients['admin'],'/allocate')['allocations']==[]
 sid=a['allocations'][0]['shipment_id'];post(clients['admin'],f'/shipments/{sid}/cancel',dict(reason='Receiver unavailable, close allocated food.'))
 with Session() as s:assert s.get(Batch,1).remaining==0;assert s.get(Demand,a['allocations'][0]['demand_id']).remaining==100
 assert post(clients['admin'],'/allocate')['allocations']==[]

def test_storage_allergen_and_receiving_off_filters(clients):
 post(clients['admin'],'/batches/1/review',dict(approved=True,findings='Actual physical inspection recorded.'))
 with transaction() as s:s.get(User,2).open=False;s.get(Demand,2).excluded='mustard'
 assert post(clients['admin'],'/allocate')['allocations']==[]

def test_expiry_blocks_review_and_positive_receipt(clients):
 with transaction() as s:s.get(Batch,1).declared_until=time.time()-1
 r=clients['admin'].post('/api/batches/1/review',json=dict(approved=True,findings='Try expired approval'));assert r.status_code==409
 assert post(clients['admin'],'/allocate')['allocations']==[]

def test_route_drops_unreachable_pair_and_never_hides_expired_onboard(clients):
 a,p=setup_flow(clients)
 with transaction() as s:
  sh=s.get(Shipment,1);sh.status='allocated';sh.driver_id=None;s.get(Demand,sh.demand_id).deadline=time.time()+60
  r=fleet(s);assert 1 in r['dropped']
  sh.status='picked_up';sh.driver_id=4;r=fleet(s);assert not r['feasible'];assert 'onboard' in r['reason']

def test_authorization_redacts_other_receiver_stops_and_tokens(clients):
 a,p=setup_flow(clients);s1=clients['receiver'].get('/api/state').json();s2=clients['receiver2'].get('/api/state').json();ids={sh['id'] for sh in s1['shipments']}
 assert not ids&{sh['id'] for sh in s2['shipments']}
 assert all(st['shipment_id'] in ids for r in s1['plan']['routes'] for st in r['stops'])
 sid=s2['shipments'][0]['id'];assert clients['receiver'].get(f'/api/shipments/{sid}/custody').status_code==403
 assert 'pickup_token' not in json.dumps(s1)

def test_forecast_is_historical_backtest_and_future_records_do_not_leak(clients):
 with Session() as s:
  hs=list(s.scalars(select(History)));f=predict(hs,date.today().isoformat(),220,170,0,1,False)
  assert f['available'] and f['synthetic'] and f['holdout_records']>0 and f['low']<=f['predicted_surplus']<=f['high']
  future=History(day=(date.today()+timedelta(days=1)).isoformat(),prepared=1000,consumed=0,footfall=0,rain_mm=0,event_scale=1,holiday=False,synthetic=False)
  assert predict(hs+[future],date.today().isoformat(),220,170,0,1,False)==f
  assert not predict([],date.today().isoformat(),200,100,0,1,False)['available']

def test_history_replacement_and_validation(clients):
 row=dict(day=(date.today()-timedelta(days=1)).isoformat(),prepared=100,consumed=80,footfall=100,rain_mm=0,event_scale=1,holiday=False)
 post(clients['donor'],'/history',[row]);post(clients['donor'],'/history',[{**row,'consumed':90}])
 with Session() as s:assert len(list(s.scalars(select(History).where(History.day==row['day']))))==1
 assert clients['donor'].post('/api/history',json=[{**row,'consumed':200}]).status_code==422
 assert clients['donor'].post('/api/history',json=[row,row]).status_code==400

def test_worker_closing_alert_is_persistent_deduplicated(clients):
 from zoneinfo import ZoneInfo
 with transaction() as s:
  u=s.get(User,1);u.timezone=next(z for z in ['UTC','Etc/GMT+12','Asia/Kolkata'] if datetime.now(ZoneInfo(z)).hour<20);u.closing_hour=datetime.now(ZoneInfo(u.timezone)).hour+2
 worker_tick();worker_tick()
 with Session() as s:
  alerts=list(s.scalars(select(Alert).where(Alert.user_id==1)));assert len(alerts)==1
  assert 'Nothing' not in alerts[0].message

def test_actual_load_token_replay_and_private_evidence(clients):
 a,p=setup_flow(clients);sh=clients['admin'].get('/api/state').json()['shipments'][0];handoff(clients,sh,'pickup')
 with Session() as s:photo=s.scalars(select(Custody).where(Custody.action=='pickup')).first().details['photo']
 with Session() as s:assert s.get(Evidence,photo).data.startswith(b'\xff\xd8')
 assert not (DATA/'evidence'/photo).exists()
 response=clients['donor'].get('/api/evidence/'+photo)
 assert response.status_code==200 and response.headers['content-type']=='image/jpeg'
 outsider='receiver2' if sh['receiver_id']==2 else 'receiver';assert clients[outsider].get('/api/evidence/'+photo).status_code==403
 driver='driver' if sh['driver_id']==4 else 'driver2'
 code=clients['donor'].get(f"/api/shipments/{sh['id']}/handoff-code/pickup").json()['token']
 assert clients[driver].post(f"/api/shipments/{sh['id']}/handoff/pickup",json=dict(token=code,temperature=65,inspection='Replay must be rejected.',photo=image())).status_code==409

def test_websocket_auth_origin_and_scoped_updates(clients):
 c=clients['receiver']
 with c.websocket_connect('/ws',headers={'origin':'http://testserver'}) as ws:
  data=ws.receive_json();assert data['user']['role']=='receiver';assert data['people']==[]
 with pytest.raises(Exception):
  with c.websocket_connect('/ws',headers={'origin':'https://evil.example'}) as ws:ws.receive_json()

def test_parallel_allocation_reserves_once(clients):
 from concurrent.futures import ThreadPoolExecutor
 post(clients['admin'],'/batches/1/review',dict(approved=True,findings='Physical review before concurrent allocation.'))
 with ThreadPoolExecutor(2) as pool:
  results=list(pool.map(lambda _:post(clients['admin'],'/allocate'),range(2)))
 assert sum(sum(a['meals'] for a in r['allocations']) for r in results)==200
 with Session() as s:assert sum(x.meals for x in s.scalars(select(Shipment)))==200

def test_dropped_job_reassigns_only_before_pickup_to_feasible_closer_receiver(clients):
 from desurplus.api import apply_plan
 setup_flow(clients)
 with transaction() as s:
  # Make old receiver impossible to reach; add a closer compatible alternative.
  sh=s.get(Shipment,1);old=s.get(User,sh.receiver_id);old.lat=14.5
  r=User(email='closer@example.test',name='Closer Shelter',password='not-a-real-login',role='receiver',verified=True,capacity=100,lat=13.146,lng=77.619,hot=True,immediate=True)
  s.add(r);s.flush();d=Demand(receiver_id=r.id,meals=100,remaining=100,category='any',excluded='',urgency=3,deadline=time.time()+3600);s.add(d);s.flush()
  plan=apply_plan(s);assert plan['feasible'];assert any(x['shipment_id']==1 for x in plan['automatic_reassignments'])
  assert sh.receiver_id==r.id and sh.status=='assigned'
  assert s.get(Demand,1).remaining==100
  ev=s.scalars(select(Custody).where(Custody.action=='automatic_reassignment')).first();assert ev.details['system']

def test_temperatures_ambient_limit_and_open_capacity(clients):
 from desurplus.policy import screening
 with transaction() as s:
  b=s.get(Batch,1);b.storage='ambient';b.ambient_c=35;b.prepared_at=time.time()-61*60;assert screening(b)['blocked']
  b.storage='chilled';b.temperature=10;assert screening(b)['blocked']
 assert clients['donor'].get('/api/receivers/nearby?lat=13.145&lng=77.619').json()['results']
 assert clients['driver'].get('/api/receivers/nearby?lat=13.145&lng=77.619').status_code==403

def test_bad_token_oversized_body_and_no_paid_network_default(clients):
 a,p=setup_flow(clients);sh=clients['admin'].get('/api/state').json()['shipments'][0];driver='driver' if sh['driver_id']==4 else 'driver2'
 assert clients[driver].post(f"/api/shipments/{sh['id']}/handoff/pickup",json=dict(token='wrong-token-at-least-twenty-chars',temperature=65,inspection='Actual inspection completed.',photo=image())).status_code==403
 assert clients['donor'].post('/api/history',content=b'x'*3500001).status_code==413
 assert clients['donor'].get('/api/weather?lat=13&lng=77').status_code==409

@pytest.fixture(scope='session',autouse=True)
def remove_test_runtime():
 yield
 import shutil
 engine.dispose();shutil.rmtree(os.environ['DATA_DIR'])


def test_custody_timestamp_survives_postgres_float_text_roundtrip(clients,monkeypatch):
 import desurplus.models as models
 monkeypatch.setattr(models.time,'time',lambda:1797354389.1823618)
 with transaction() as s:
  sh=Shipment(batch_id=1,demand_id=1,donor_id=1,receiver_id=2,meals=1,pickup_token='pickup',drop_token='dropoff')
  s.add(sh);s.flush();custody(s,sh,1,'allocated',{'meals':1});sid=sh.id
 with Session() as s:
  e=s.scalar(select(Custody).where(Custody.shipment_id==sid))
  wire=float(format(e.at,'.15g'))
  assert e.digest==chain_digest(e.shipment_id,e.actor_id,e.action,wire,e.details,e.previous)
