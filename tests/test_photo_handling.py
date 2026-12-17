from test_product import clients,setup_flow,post,image
from desurplus.simulator import simulate
from desurplus.models import Session,Shipment,Batch
from desurplus.vision import normalize_photo
import pytest

def test_photo_permissions_and_missing_configuration(clients,monkeypatch):
 monkeypatch.delenv('NVIDIA_API_KEY',raising=False)
 d={'photo':'data:image/jpeg;base64,'+image(),'consent':True}
 assert clients['receiver'].post('/api/food-photo',json=d).status_code==403
 assert clients['donor'].post('/api/food-photo',json={**d,'consent':False}).status_code==400
 assert clients['donor'].post('/api/food-photo',json=d).status_code==503
 assert normalize_photo(d['photo']).startswith('data:image/jpeg;base64,')
 with pytest.raises(ValueError):normalize_photo('https://example.com/image.jpg')

def test_simulation_nonresetting_reheat_and_not_operational():
 r=simulate(start=55,reheats=[180]);assert len(r['rows'])==721
 assert r['rows'][180]['temp']==82
 assert r['rows'][180]['danger_minutes']>=r['rows'][179]['danger_minutes']
 assert 'Educational' in r['notice']
 assert r['rows'][-1]['state']=='DO_NOT_SERVE'

def test_physical_check_blocks_and_audits_delivery(clients):
 setup_flow(clients)
 r=post(clients['admin'],'/batches/1/physical-check',dict(temperature=65,appearance='concern',seal='intact',notes='Physical appearance concern found at inspection.'))
 assert r['blocked']
 with Session() as s:
  assert s.get(Batch,1).status=='blocked'
  assert all(x.status=='cancelled' for x in s.query(Shipment).all())
 assert clients['donor'].post('/batches/1/physical-check',json={}).status_code!=200

def test_vision_provider_schema_and_no_automatic_listing(clients,monkeypatch):
 from desurplus import vision
 monkeypatch.setenv('NVIDIA_API_KEY','test-only-not-a-real-key')
 class Reply:
  status_code=200
  def raise_for_status(self):pass
  def json(self):return {'choices':[{'message':{'content':'{"dishes":["rice"],"diet":"unknown","portions_low":null,"portions_high":null,"visible_observations":["tray visible"],"limitations":"No scale reference."}'}}]}
 class Client:
  def __init__(self,**kw):pass
  def __enter__(self):return self
  def __exit__(self,*args):pass
  def post(self,url,**kw):
   assert kw['json']['messages'][0]['content'][1]['image_url']['url'].startswith('data:image/jpeg;base64,')
   return Reply()
 monkeypatch.setattr(vision.httpx,'Client',Client)
 before=len(clients['donor'].get('/api/state').json()['batches'])
 r=clients['donor'].post('/api/food-photo',json={'photo':'data:image/jpeg;base64,'+image(),'consent':True})
 assert r.status_code==200 and r.json()['suggestions']['portions_low'] is None
 assert len(clients['donor'].get('/api/state').json()['batches'])==before
