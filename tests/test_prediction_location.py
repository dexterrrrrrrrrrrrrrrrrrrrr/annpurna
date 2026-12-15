from test_product import clients,post
from desurplus.models import Session,History,Forecast,User,transaction
from desurplus.forecast import predict,metrics
from desurplus.analysis import kitchen_analysis
from sqlalchemy import select,delete
from types import SimpleNamespace
from datetime import date,timedelta
import random,time,pytest

def controlled_history(n=180):
 rng=random.Random(925);rows=[]
 for i in range(n):
  day=date.today()-timedelta(days=n-i);foot=rng.randint(60,220);rain=rng.choice([0,2,10,20]);holiday=i%11==0;event=rng.choice([.8,1,1.2]);prepared=rng.randint(240,290)
  consumed=round(foot*.8-rain*.7+event*12-(12 if holiday else 0)+rng.uniform(-3,3))
  rows.append(SimpleNamespace(day=day.isoformat(),prepared=prepared,consumed=max(0,min(prepared,consumed)),footfall=foot,rain_mm=rain,event_scale=event,holiday=holiday,synthetic=True))
 return rows

def test_ml_has_measured_independent_error_and_input_response():
 hs=controlled_history();a=predict(hs,date.today().isoformat(),260,80,2,1,False);b=predict(hs,date.today().isoformat(),260,200,2,1,False)
 assert a['model']=='Gradient boosting';assert a['metrics']['mae']<15
 assert a['metrics']['mae']<a['baseline_metrics']['mae'];assert a['predicted_surplus']>b['predicted_surplus']+40
 assert sum(a['split'].values())==180;assert len(a['test_rows'])==a['split']['untouched_test']
 assert a['synthetic'];assert 'Synthetic' in a['quality'];assert len(a['data_fingerprint'])==64

def test_last_test_target_is_not_used_to_select_model_or_predict_it():
 hs=controlled_history();a=predict(hs,date.today().isoformat(),260,120,0,1,False)
 hs[-1].consumed=0;b=predict(hs,date.today().isoformat(),260,120,0,1,False)
 assert a['selection']==b['selection'];assert a['model']==b['model']
 assert a['test_rows'][-1]['predicted_consumed']==b['test_rows'][-1]['predicted_consumed']
 assert a['metrics']!=b['metrics']

def test_changed_training_data_changes_output_and_fingerprint():
 hs=controlled_history();a=predict(hs,date.today().isoformat(),260,120,0,1,False)
 for h in hs:h.consumed=max(0,h.consumed-25)
 b=predict(hs,date.today().isoformat(),260,120,0,1,False)
 assert b['predicted_surplus']>a['predicted_surplus']+15;assert b['data_fingerprint']!=a['data_fingerprint']

def test_cold_start_constant_data_ood_and_zero_metrics_are_honest():
 hs=controlled_history(13);assert not predict(hs,date.today().isoformat(),200,100,0,1,False)['available']
 hs=controlled_history(60)
 for h in hs:h.consumed=100
 r=predict(hs,date.today().isoformat(),260,10000,0,1,False)
 assert r['model']=='Same-weekday baseline';assert r['warnings'];assert r['predicted_surplus']==160
 assert metrics([0,0],[0,0])['wape_percent'] is None

def test_actual_history_import_forecast_and_analysis_are_live(clients):
 c=clients['donor']
 with transaction() as s:s.execute(delete(History));s.execute(delete(Forecast))
 rows=[{k:v for k,v in vars(h).items() if k!='synthetic'} for h in controlled_history()]
 post(c,'/history',rows)
 inp=dict(day=date.today().isoformat(),planned=260,footfall=80,rain_mm=2,event_scale=1,holiday=False)
 a=post(c,'/forecast',inp);b=post(c,'/forecast',{**inp,'footfall':200})
 assert a['report']['predicted_surplus']>b['report']['predicted_surplus']+40
 an=c.get('/api/analysis').json();assert an['records']==180;assert an['total_surplus']==sum(r['prepared']-r['consumed'] for r in rows)
 assert not an['synthetic'] # Provenance is user-entered, not independently verified.
 post(c,'/history',[{**rows[-1],'consumed':0}]);new=c.get('/api/analysis').json();assert new['total_surplus']>an['total_surplus']
 f=post(c,'/forecast',inp);assert f['report']['data_fingerprint']!=a['report']['data_fingerprint']
 assert clients['receiver'].get('/api/analysis').status_code==403

def test_saved_forecast_compares_first_matching_actual_not_best_scenario(clients):
 c=clients['donor'];hs=controlled_history(60)
 with transaction() as s:
  s.execute(delete(History));s.execute(delete(Forecast));h=hs[-1];s.add(History(donor_id=1,**vars(h)))
  s.add(Forecast(donor_id=1,day=h.day,planned=h.prepared,report=dict(available=True,predicted_surplus=0,synthetic=True),created=time.time()-30))
  s.add(Forecast(donor_id=1,day=h.day,planned=h.prepared,report=dict(available=True,predicted_surplus=h.prepared-h.consumed,synthetic=True),created=time.time()-10))
 r=c.get('/api/analysis').json()['feedback'];assert r['metrics']['n']==1;assert r['records'][0]['predicted']==0;assert r['metrics']['mae']>0

def test_map_consent_validation_cache_and_provider_errors(clients,monkeypatch):
 import desurplus.network as net
 net.CACHE.clear();net.LAST=0;calls=[]
 def fake(url,body=None):
  calls.append((url,body))
  if 'nominatim' in url:return [dict(lat='13.145',lon='77.619',display_name='Hunusmaranahalli, Bengaluru')]
  return dict(elements=[dict(type='node',id=123,lat=13.146,lon=77.619,tags={'name':'Test-only Restaurant','amenity':'restaurant'})])
 monkeypatch.setattr(net,'fetch',fake);c=clients['donor']
 assert c.get('/api/places/search?q=Hunusmaranahalli').status_code==400
 assert c.get('/api/places/nearby?lat=999&lng=1&consent=true').status_code==400
 r=c.get('/api/places/search?q=Hunusmaranahalli&consent=true');assert r.status_code==200 and r.json()['results'][0]['lat']==13.145
 assert c.get('/api/places/search?q=Hunusmaranahalli&consent=true').json()['cached'];assert len(calls)==1
 net.LAST=0;r=c.get('/api/places/nearby?lat=13.145&lng=77.619&radius_km=3&category=restaurants&consent=true').json();assert r['results'][0]['name']=='Test-only Restaurant';assert not r['cached']
 assert c.get('/api/places/nearby?lat=13.145&lng=77.619&radius_km=3&category=restaurants&consent=true').json()['cached']
 net.CACHE.clear();net.LAST=0
 monkeypatch.setattr(net,'fetch',lambda *a,**k:(_ for _ in ()).throw(net.Unavailable('Provider offline')))
 assert c.get('/api/places/search?q=Unknown&consent=true').status_code==503

def test_location_update_replans_and_authorization(clients):
 from test_product import setup_flow
 setup_flow(clients);r=post(clients['driver'],'/location',dict(lat=13.15,lng=77.625));assert r['plan']['feasible']
 assert clients['driver'].post('/api/location',json=dict(lat=13.16,lng=77.626)).status_code==429
 assert clients['donor'].post('/api/location',json=dict(lat=13.15,lng=77.625)).status_code==403
 with Session() as s:assert s.get(User,4).location_at>0 and s.get(User,4).lat==13.15
 assert clients['driver2'].post('/api/location',json=dict(lat=999,lng=1)).status_code==422

def test_free_nearby_fallback_is_real_provider_response_not_sample_data(clients,monkeypatch):
 import desurplus.network as net
 net.CACHE.clear();net.LAST=0;called=[]
 def response(url,body=None):
  called.append(url)
  if len(called)==1:raise net.Unavailable('Primary service timeout')
  return {'elements':[{'type':'node','id':2,'lat':13.145,'lon':77.619,'tags':{'name':'Fallback test-only place','amenity':'restaurant'}}]}
 monkeypatch.setattr(net,'fetch',response)
 r=clients['donor'].get('/api/places/nearby?lat=13.145&lng=77.619&radius_km=3&category=restaurants&consent=true')
 assert r.status_code==200;assert len(called)==2;assert r.json()['provider']==called[-1];assert not r.json()['cached']

def test_history_future_date_and_model_provenance(clients):
 row=dict(day=(date.today()+timedelta(days=2)).isoformat(),prepared=100,consumed=80,footfall=90,rain_mm=0,event_scale=1,holiday=False)
 assert clients['donor'].post('/api/history',json=[row]).status_code==400
 assert clients['receiver'].get('/api/history').status_code==403

def test_tile_relay_requires_consent_validates_bounds_and_caches(clients,monkeypatch,tmp_path):
 import desurplus.network as net
 import io
 from PIL import Image
 buf=io.BytesIO();Image.new('RGB',(4,4),'green').save(buf,'PNG');raw=buf.getvalue();calls=[]
 class Reply:
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def read(self,n):return raw
 def open_request(req,timeout):calls.append(req);return Reply()
 monkeypatch.setattr(net,'urlopen',open_request)
 assert net.tile(3,2,2,tmp_path,'http://localhost/')==raw
 assert net.tile(3,2,2,tmp_path,'http://localhost/')==raw and len(calls)==1
 assert calls[0].get_header('Referer')=='http://localhost/'
 with pytest.raises(net.Unavailable):net.tile(3,999,2,tmp_path,'http://localhost/')
 assert clients['donor'].get('/api/map-tiles/3/2/2.png').status_code==400
 assert clients['donor'].get('/api/map-tiles/3/999/2.png?consent=true').status_code==503

def test_profile_save_and_confirmation_work_for_real_records(clients):
 c=clients['donor'];u=c.get('/api/state').json()['user']
 fields=['address','lat','lng','capacity','open','cold','hot','immediate','vehicle','closing_hour','timezone']
 profile={k:u[k] for k in fields};profile['address']='Updated test kitchen address'
 assert c.put('/api/profile',json=profile).status_code==200
 assert c.get('/api/state').json()['user']['address']==profile['address']
 f=post(c,'/forecast',dict(day=date.today().isoformat(),planned=200,footfall=150,rain_mm=0,event_scale=1,holiday=False))
 b=dict(title='Confirmed test rice',category='cooked',meals=40,allergens='',prepared_at=time.time()-300,declared_until=time.time()+3600,storage='hot',temperature=65,ambient_c=28,ambient_minutes=5,packaged=True,handling_known=True,lat=13.145,lng=77.619,forecast_id=f['id'])
 saved=post(c,'/batches',b);assert saved['meals']==40 and saved['forecast_id']==f['id']
 assert c.post('/api/batches',json=b).status_code==409
