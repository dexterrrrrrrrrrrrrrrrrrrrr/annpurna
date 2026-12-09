from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import pytest
from annapurna import db
from annapurna.safety import now,stamp
from conftest import sign_in,post

def payload():
    return dict(title='Test dal',category='vegetarian',meals=20,weight=6,allergens=['wheat'],prepared_at=stamp(now()-timedelta(minutes=30)),consume_by=stamp(now()+timedelta(hours=4)),storage='hot',temperature=65,ambient_minutes=10,packaged=True,contaminated=False,address='Test kitchen',lat=12.9352,lng=77.6245,notes='')

def allocate(c,t,food=1,demand=1):
    r=post(c,t,'/allocate',dict(food_id=food,demand_id=demand))
    assert r.status_code==201,r.json
    return r.json['id']

def change(app,sql,args=()):
    with app.app_context(): db().execute(sql,args);db().commit()

def assigned(c):
    t=sign_in(c,'admin');i=allocate(c,t)
    r=post(c,t,f'/deliveries/{i}/assign',dict(driver_id=3))
    assert r.status_code==200,r.json
    return i

def test_complete_workflow_trace_and_analytics(client):
    t=sign_in(client,'donor');r=post(client,t,'/foods',payload())
    assert r.status_code==201
    food=r.json['id'];assert r.json['screening']['result']=='review_required'
    t=sign_in(client,'admin')
    assert post(client,t,f'/foods/{food}/review',dict(action='approve',inspected=True,note='Packaging and storage inspected.')).status_code==200
    assert client.get(f'/api/foods/{food}/matches').json['matches']
    t=sign_in(client,'ngo');i=allocate(client,t,food)
    t=sign_in(client,'admin');r=post(client,t,f'/deliveries/{i}/assign',dict(driver_id=3))
    assert r.status_code==200,r.json
    assert r.json['route']['engine']=='OR-Tools'
    assert b'<svg' in client.get(f'/api/deliveries/{i}/qr.svg').data
    t=sign_in(client,'driver')
    assert post(client,t,f'/deliveries/{i}/location',dict(lat=12.93,lng=77.62)).status_code==200
    for action in ('pickup','deliver'): assert post(client,t,f'/deliveries/{i}/action',dict(action=action,inspected=True)).status_code==200
    t=sign_in(client,'ngo')
    r=post(client,t,f'/deliveries/{i}/action',dict(action='receive',received_meals=18,inspected=True,note='18 accepted; 2 damaged portions rejected.'))
    assert r.status_code==200,r.json
    s=client.get('/api/state').json;d=s['deliveries'][0]
    assert d['status']=='received' and d['received_meals']==18 and len(d['events'])==5
    assert s['analytics']['meals_received']==18
    n=next(n for n in s['demands'] if n['id']==1)
    assert n['reserved']==0 and n['fulfilled']==18
    post(client,t,'/logout',{})
    trace=client.get('/trace/'+d['token'])
    assert trace.status_code==200 and b'Test dal' in trace.data
    assert b'Test kitchen' not in trace.data and b'@annapurna.local' not in trace.data
    assert client.get(f'/api/deliveries/{i}/qr.svg').status_code==401

def test_csrf_roles_and_headers(client):
    assert client.get('/api/state').status_code==401
    assert client.post('/api/login',json={}).status_code==403
    r=client.get('/api/session')
    assert 'HttpOnly' in r.headers['Set-Cookie'] and 'SameSite=Lax' in r.headers['Set-Cookie']
    assert "default-src 'self'" in r.headers['Content-Security-Policy']
    t=sign_in(client,'driver')
    assert post(client,t,'/foods',payload()).status_code==403
    assert post(client,t,'/allocate',dict(food_id=1,demand_id=1)).status_code==403
    assert client.get('/api/routes/6').status_code==403
    assert client.get('/api/health').json['status']=='ok'
    assert client.get('/').status_code==200

def test_no_screening_override_and_human_review(client):
    t=sign_in(client,'donor');p=payload();p['temperature']=30
    r=post(client,t,'/foods',p);assert r.json['screening']['result']=='blocked'
    t=sign_in(client,'admin')
    assert post(client,t,f"/foods/{r.json['id']}/review",dict(action='approve',inspected=True,note='Override')).status_code==409
    assert post(client,t,'/foods/3/review',dict(action='approve',inspected=False,note='No inspection')).status_code==400
    assert post(client,t,'/foods/3/review',dict(action='approve',inspected=True,note='Inspected')).status_code==200

def test_duplicate_claim_cancel_and_reservation_release(client):
    t=sign_in(client,'admin');i=allocate(client,t)
    assert post(client,t,'/allocate',dict(food_id=1,demand_id=1)).status_code==409
    assert post(client,t,f'/deliveries/{i}/action',dict(action='cancel',note='Damaged packaging')).status_code==200
    assert post(client,t,f'/deliveries/{i}/action',dict(action='cancel',note='Again')).status_code==409
    s=client.get('/api/state').json
    assert next(n for n in s['demands'] if n['id']==1)['reserved']==0
    assert post(client,t,'/allocate',dict(food_id=1,demand_id=1)).status_code==409

def test_simultaneous_claims_are_atomic(app):
    def claim(_):
        with app.test_client() as c: return post(c,sign_in(c,'admin'),'/allocate',dict(food_id=1,demand_id=1)).status_code
    with ThreadPoolExecutor(max_workers=2) as pool: assert sorted(pool.map(claim,range(2)))==[201,409]
    with app.app_context():
        assert db().execute('SELECT reserved FROM demands WHERE id=1').fetchone()[0]==60
        assert db().execute('SELECT count(*) FROM deliveries').fetchone()[0]==1

def test_matching_constraints(client,app):
    sign_in(client,'admin');assert client.get('/api/foods/1/matches').json['matches']
    change(app,'UPDATE users SET capacity=10 WHERE role="ngo"')
    assert not client.get('/api/foods/1/matches').json['matches']
    change(app,'UPDATE users SET capacity=200 WHERE role="ngo"')
    change(app,"UPDATE demands SET exclude_allergens='wheat',category='any'")
    assert not client.get('/api/foods/2/matches').json['matches']
    change(app,"UPDATE demands SET category='vegan',exclude_allergens=''")
    assert not client.get('/api/foods/1/matches').json['matches']
    change(app,"UPDATE demands SET category='any',deadline=?",(stamp(now()+timedelta(minutes=1)),))
    assert not client.get('/api/foods/1/matches').json['matches']

def test_capacity_wrong_driver_and_order(client,app):
    t=sign_in(client,'admin');i=allocate(client,t)
    change(app,'UPDATE users SET capacity=20 WHERE id=3')
    assert post(client,t,f'/deliveries/{i}/assign',dict(driver_id=3)).status_code==409
    change(app,'UPDATE users SET capacity=120 WHERE id=3')
    assert post(client,t,f'/deliveries/{i}/assign',dict(driver_id=3)).status_code==200
    t=sign_in(client,'driver2')
    assert post(client,t,f'/deliveries/{i}/action',dict(action='pickup',inspected=True)).status_code==403
    t=sign_in(client,'driver')
    assert post(client,t,f'/deliveries/{i}/action',dict(action='deliver',inspected=True)).status_code==409
    t=sign_in(client,'ngo2')
    assert post(client,t,f'/deliveries/{i}/action',dict(action='receive',received_meals=60,inspected=True,note='Wrong NGO')).status_code==403

def test_expired_pickup(client,app):
    i=assigned(client)
    change(app,'UPDATE foods SET consume_by=? WHERE id=1',(stamp(now()-timedelta(minutes=1)),))
    t=sign_in(client,'driver')
    assert post(client,t,f'/deliveries/{i}/action',dict(action='pickup',inspected=True)).status_code==409

def test_overdue_receipt_can_only_record_zero(client,app):
    i=assigned(client);t=sign_in(client,'driver')
    assert post(client,t,f'/deliveries/{i}/action',dict(action='pickup',inspected=True)).status_code==200
    change(app,'UPDATE foods SET consume_by=? WHERE id=1',(stamp(now()-timedelta(minutes=1)),))
    assert post(client,t,f'/deliveries/{i}/action',dict(action='deliver',inspected=True)).status_code==200
    t=sign_in(client,'ngo')
    for count in (-1,61,60): assert post(client,t,f'/deliveries/{i}/action',dict(action='receive',received_meals=count,inspected=True,note='Overdue')).status_code in (400,409)
    assert post(client,t,f'/deliveries/{i}/action',dict(action='receive',received_meals=0,inspected=False,note='Rejected: overdue')).status_code==200
    assert client.get('/api/state').json['analytics']['meals_received']==0

def test_registration_verification_and_no_admin_escalation(client):
    t=client.get('/api/session').json['csrf'];p=dict(email='new@example.com',password='TwelveChars!2026',name='New NGO',role='admin',address='Address',lat=12.9,lng=77.6)
    assert post(client,t,'/register',p).status_code==400
    p['role']='ngo';r=post(client,t,'/register',p)
    assert r.status_code==201 and r.json['user']['verified']==0
    uid=r.json['user']['id'];t=r.json['csrf'];d=dict(title='Meals',meals=10,category='any',exclude_allergens=[],deadline=stamp(now()+timedelta(hours=3)))
    assert post(client,t,'/demands',d).status_code==403
    t=sign_in(client,'admin')
    assert post(client,t,f'/users/{uid}/verify',dict(verified=True,note='Organization checked')).status_code==200
    r=post(client,t,'/login',{'email':p['email'],'password':p['password']})
    assert post(client,r.json['csrf'],'/demands',d).status_code==201

@pytest.mark.parametrize('key,value',[('meals',0),('weight',-1),('lat',91),('lng',181),('temperature','NaN'),('prepared_at','2030-01-01'),('allergens',['invented']),('packaged','yes')])
def test_validation(client,key,value):
    t=sign_in(client,'donor');p=payload();p[key]=value
    assert post(client,t,'/foods',p).status_code==400

def test_profile_cannot_reduce_ngo_capacity_below_reserved(client):
    t=sign_in(client,'admin');allocate(client,t)
    t=sign_in(client,'ngo');u=client.get('/api/state').json['user']
    p={k:u[k] for k in ('name','address','lat','lng','capacity','vehicle')};p.update(capacity=1,available=True,vehicle='Unspecified')
    r=client.put('/api/profile',json=p,headers={'X-CSRF-Token':t})
    assert r.status_code==409

def test_actual_pickups_cannot_exceed_vehicle_capacity(client,app):
    t=sign_in(client,'admin');a=allocate(client,t,1);b=allocate(client,t,2)
    change(app,'UPDATE users SET capacity=60 WHERE id=3')
    for i in (a,b):assert post(client,t,f'/deliveries/{i}/assign',dict(driver_id=3)).status_code==200
    t=sign_in(client,'driver')
    assert post(client,t,f'/deliveries/{a}/action',dict(action='pickup',inspected=True)).status_code==200
    assert post(client,t,f'/deliveries/{b}/action',dict(action='pickup',inspected=True)).status_code==409
    assert post(client,t,f'/deliveries/{a}/action',dict(action='deliver',inspected=True)).status_code==200
    assert post(client,t,f'/deliveries/{b}/action',dict(action='pickup',inspected=True)).status_code==200

def test_seed_is_idempotent_and_password_hashes_private(client,app):
    from annapurna.seed import seed
    with app.app_context():
        seed();assert db().execute('SELECT count(*) FROM users').fetchone()[0]==6
        assert db().execute('SELECT count(*) FROM foods').fetchone()[0]==4
    sign_in(client,'admin')
    assert all('password' not in u for u in client.get('/api/state').json['users'])

def test_receiving_organization_cannot_close_reserved_demand(client):
    t=sign_in(client,'admin');allocate(client,t)
    t=sign_in(client,'ngo')
    assert post(client,t,'/demands/1/close',{}).status_code==409
