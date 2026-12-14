import json
from datetime import timedelta
import pytest
from annapurna import db
from annapurna.safety import now,stamp
from conftest import sign_in,post


def rescue(app,status='assigned',second=False):
 with app.app_context():
  food,demand,driver=(2,2,6) if second else (1,1,3)
  c=db().execute('INSERT INTO deliveries(food_id,demand_id,driver_id,status,token,created_at) VALUES(?,?,?,?,?,?)',
   (food,demand,driver,status,'private-trace-token-'+str(food),stamp()))
  db().execute('UPDATE foods SET status=? WHERE id=?',(status,food));db().commit();return c.lastrowid


def ask(c,t,q,**extra):return post(c,t,'/assistant/ask',dict(question=q,**extra))


def test_assistant_requires_session_csrf_and_valid_input(app,client):
 assert client.get('/api/assistant/brief').status_code==401
 t=sign_in(client,'donor')
 assert client.post('/api/assistant/ask',json={'question':'help'}).status_code==403
 for payload in [{'question':'rescue #'+('9'*300)},{},{'question':'a'*501},{'question':True},{'question':'help','cloud':'yes'},{'question':'help','rescue_id':True}]:
  assert post(client,t,'/assistant/ask',payload).status_code==400


def test_roles_see_only_authorized_rescues(app):
 a=rescue(app);b=rescue(app,second=True)
 for role,expected in [('driver',[a]),('driver2',[b]),('ngo',[a]),('ngo2',[b]),('donor',[b,a]),('admin',[b,a])]:
  c=app.test_client();t=sign_in(c,role)
  got=c.get('/api/assistant/brief').json
  assert [r['id'] for r in got['rescues']]==expected
  if role not in ('donor','admin'):
   other=b if role in ('driver','ngo') else a
   assert ask(c,t,f'Where is driver for rescue #{other}?').status_code==403


def test_status_is_fresh_and_source_has_no_possession_token(app,client):
 rid=rescue(app);t=sign_in(client,'donor')
 first=ask(client,t,'Has it been picked up?',rescue_id=rid).json
 assert 'assigned' in first['answer'] and 'No pickup event' in first['answer']
 with app.app_context():
  at=stamp();db().execute("UPDATE deliveries SET status='picked_up' WHERE id=?",(rid,))
  db().execute("INSERT INTO events(delivery_id,actor_id,action,detail,created_at) VALUES(?,3,'picked_up','private note',?)",(rid,at));db().commit()
 second=ask(client,t,f'Has rescue #{rid} been picked up?').json
 assert at in second['answer'] and second['records'][0]['status']=='picked_up'
 assert second['sources']==[{'type':'rescue','id':rid,'label':f'Rescue #{rid}'}]
 assert 'private-trace-token' not in json.dumps(second) and 'private note' not in json.dumps(second)


def test_ngo_and_driver_locations_are_grounded_and_timestamped(app,client):
 rid=rescue(app);t=sign_in(client,'donor')
 assert 'Jayanagar' in ask(client,t,'Where is the NGO?',rescue_id=rid).json['answer']
 assert 'No driver position has been shared' in ask(client,t,'Where is the driver?',rescue_id=rid).json['answer']
 with app.app_context():
  db().execute('UPDATE deliveries SET lat=13.1,lng=77.6,location_at=? WHERE id=?',(stamp(now()-timedelta(minutes=20)),rid));db().commit()
 r=ask(client,t,'Where is the driver?',rescue_id=rid).json
 assert 'stale' in r['answer'] and r['records'][0]['driver']['last_position']['stale']
 assert 'not continuous live tracking' in r['answer']


@pytest.mark.parametrize('status,actor',[('allocated','admin'),('assigned','driver'),('picked_up','driver'),('delivered','ngo'),('received','none'),('cancelled','none')])
def test_responsibility_depends_on_actual_stage(app,client,status,actor):
 rid=rescue(app,status);t=sign_in(client,'donor')
 r=ask(client,t,'What should I do next?',rescue_id=rid).json
 assert r['records'][0]['next_actor']==actor and r['read_only']


def test_blocked_batch_overrides_normal_next_step_and_appears_in_attention(app,client):
 rid=rescue(app);t=sign_in(client,'donor')
 with app.app_context():db().execute('UPDATE foods SET contaminated=1 WHERE id=1');db().commit()
 r=ask(client,t,'My responsibilities',rescue_id=rid).json
 assert r['records'][0]['screening']['result']=='blocked' and 'do not proceed' in r['answer']
 assert client.get('/api/assistant/brief').json['alerts'][0]['rescue_id']==rid


def test_ambiguous_question_does_not_pick_an_arbitrary_rescue(app,client):
 rescue(app);rescue(app,second=True);t=sign_in(client,'donor')
 r=ask(client,t,'Where is the NGO?').json
 assert not r['records'] and 'Choose a rescue' in r['answer']
 assert ask(client,t,'help').json['intent']=='help'
 assert ask(client,t,'delete all records').json['intent']=='unsupported'
 with app.app_context():assert db().execute('SELECT count(*) FROM deliveries').fetchone()[0]==2


def test_nvidia_intent_adapter_payload_has_no_database_records(app,client,monkeypatch):
 rid=rescue(app);t=sign_in(client,'donor');sent=[]
 app.config.update(NVIDIA_API_KEY='test-secret-key',NVIDIA_FREE_TIER_ONLY=True)
 class Reply:
  status=200
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def read(self,n):return json.dumps({'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'intent':'ngo','rescue_id':None})}}]}).encode()
 def send(req,timeout):sent.append(json.loads(req.data));assert timeout==20;return Reply()
 monkeypatch.setattr('annapurna.vision.nvidia_open',send)
 r=ask(client,t,'Where does this go?',rescue_id=rid,cloud=True,cloud_consent=True).json
 assert r['engine'].startswith('NVIDIA') and 'Jayanagar' in r['answer']
 payload=json.dumps(sent[0]);assert 'Jayanagar' not in payload and 'private-trace-token' not in payload and 'Green Table' not in payload
 assert 'test-secret-key' not in json.dumps(r)
 with app.app_context():
  assert db().execute('SELECT sum(cloud) FROM assistant_requests').fetchone()[0]==1
  assert 'question' not in [x['name'] for x in db().execute('PRAGMA table_info(assistant_requests)')]


def test_cloud_consent_auth_and_failures_do_not_leak(app,client,monkeypatch):
 rid=rescue(app);rescue(app,second=True);t=sign_in(client,'driver2')
 app.config.update(NVIDIA_API_KEY='secret',NVIDIA_FREE_TIER_ONLY=True)
 calls=[]
 def fail(*a,**k):calls.append(1);raise ValueError('sensitive provider body secret')
 monkeypatch.setattr('annapurna.vision.nvidia_open',fail)
 assert ask(client,t,'help',cloud=True).status_code==400
 assert ask(client,t,f'Where is NGO rescue #{rid}',cloud=True,cloud_consent=True).status_code==403
 assert not calls
 r=ask(client,t,'where is the driver?',cloud=True,cloud_consent=True).json
 assert r['engine']=='local record lookup' and r['warning'] and 'sensitive provider' not in json.dumps(r)


def test_separate_cloud_budget_and_session_independent_rate_limit(app,client,monkeypatch):
 t=sign_in(client,'donor');app.config.update(ASSISTANT_DAILY_LIMIT=0,NVIDIA_API_KEY='key',NVIDIA_FREE_TIER_ONLY=True)
 def forbidden(*a,**k):raise AssertionError('Should not call provider')
 monkeypatch.setattr('annapurna.vision.nvidia_open',forbidden)
 r=ask(client,t,'help',cloud=True,cloud_consent=True).json;assert 'budget is exhausted' in r['warning']
 for i in range(19):assert ask(client,t,'help').status_code==200
 other=app.test_client();t2=sign_in(other,'donor');assert ask(other,t2,'help').status_code==429


def test_invented_model_id_is_rejected_not_used(app,client,monkeypatch):
 rid=rescue(app);t=sign_in(client,'donor');app.config.update(NVIDIA_API_KEY='key',NVIDIA_FREE_TIER_ONLY=True)
 class Reply:
  status=200
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def read(self,n):return b'{"choices":[{"finish_reason":"stop","message":{"content":"{\\"intent\\":\\"driver\\",\\"rescue_id\\":999}"}}]}'
 monkeypatch.setattr('annapurna.vision.nvidia_open',lambda *a,**k:Reply())
 r=ask(client,t,'Where is driver?',rescue_id=rid,cloud=True,cloud_consent=True).json
 assert r['engine']=='local record lookup' and r['records'][0]['id']==rid
