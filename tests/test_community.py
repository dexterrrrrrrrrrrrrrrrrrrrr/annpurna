from datetime import timedelta
import json
import pytest
from annapurna import db
from annapurna.safety import stamp, now
from annapurna.community import normalize_places
from conftest import sign_in, post


def listing(client,token,**changes):
    return client.put('/api/community/profile',json=dict(listed=True,consent=True,description='Community food partner',address='Public meeting point',lat=12.9352,lng=77.6245,**changes),headers={'X-CSRF-Token':token})


def event_payload():
    return dict(title='Community meal collection',description='Collect declared surplus after the event.',address='Public community hall',lat=12.9352,lng=77.6245,expected_meals=50,starts_at=stamp(now()+timedelta(hours=1)),ends_at=stamp(now()+timedelta(hours=3)),consent=True)


def test_directory_opt_in_and_private_fields_never_exposed(app):
    donor=app.test_client();ngo=app.test_client();td=sign_in(donor,'donor');tn=sign_in(ngo,'ngo')
    assert ngo.get('/api/community').json['members']==[]
    assert listing(donor,td).status_code==200
    member=ngo.get('/api/community').json['members'][0]
    assert member['address']=='Public meeting point' and 'email' not in member and 'password' not in member
    assert set(member)=={'id','name','role','description','address','lat','lng'}
    assert donor.put('/api/community/profile',json={'listed':False},headers={'X-CSRF-Token':td}).status_code==200
    assert ngo.get('/api/community').json['members']==[]


def test_directory_requires_verified_and_explicit_consent(client,app):
    token=sign_in(client,'donor')
    payload=dict(listed=True,description='Partner',address='Public',lat=12,lng=77)
    assert client.put('/api/community/profile',json=payload,headers={'X-CSRF-Token':token}).status_code==400
    with app.app_context():db().execute("UPDATE users SET verified=0 WHERE role='donor'");db().commit()
    assert listing(client,token).status_code==403


def test_connections_recipient_only_and_private_history(app):
    donor=app.test_client();ngo=app.test_client();driver=app.test_client()
    td=sign_in(donor,'donor');tn=sign_in(ngo,'ngo');tv=sign_in(driver,'driver')
    listing(donor,td);listing(ngo,tn)
    member=next(m for m in donor.get('/api/community').json['members'] if m['role']=='ngo')
    r=post(donor,td,'/community/connections',{'member_id':member['id'],'note':'Coordinate weekly surplus'});assert r.status_code==201
    connection=ngo.get('/api/community').json['connections'][0];cid=connection['id']
    assert post(donor,td,f'/community/connections/{cid}',{'action':'accept'}).status_code==409
    assert post(driver,tv,f'/community/connections/{cid}',{'action':'accept'}).status_code==404
    assert driver.get('/api/community').json['connections']==[]
    assert post(ngo,tn,f'/community/connections/{cid}',{'action':'accept'}).status_code==200
    assert donor.get('/api/community').json['connections'][0]['status']=='accepted'
    assert post(ngo,tn,'/community/connections',{'member_id':connection['sender_id'],'note':'Duplicate reverse'}).status_code==409
    assert post(donor,td,f'/community/connections/{cid}',{'action':'withdraw'}).status_code==200


def test_events_real_persistence_interest_visibility_and_cancel(app):
    donor=app.test_client();ngo=app.test_client();driver=app.test_client()
    td=sign_in(donor,'donor');tn=sign_in(ngo,'ngo');tv=sign_in(driver,'driver')
    assert post(driver,tv,'/community/events',event_payload()).status_code==403
    r=post(donor,td,'/community/events',event_payload());assert r.status_code==201;eid=r.json['id']
    assert post(ngo,tn,f'/community/events/{eid}',{'action':'interest'}).status_code==200
    assert post(ngo,tn,f'/community/events/{eid}',{'action':'interest'}).status_code==200
    e=donor.get('/api/community').json['events'][0];assert e['interested_count']==1 and len(e['participants'])==1
    assert ngo.get('/api/community').json['events'][0]['participants']==[]
    assert post(ngo,tn,f'/community/events/{eid}',{'action':'cancel'}).status_code==403
    assert post(donor,td,f'/community/events/{eid}',{'action':'cancel'}).status_code==200
    assert ngo.get('/api/community').json['events']==[]
    assert post(ngo,tn,f'/community/events/{eid}',{'action':'interest'}).status_code==409
    with app.app_context():assert db().execute('SELECT count(*) FROM foods').fetchone()[0]==4


@pytest.mark.parametrize('change',[{'consent':False},{'ends_at':stamp(now()-timedelta(hours=1))},{'lat':float('inf')},{'expected_meals':-1}])
def test_invalid_events_cannot_be_posted(client,change):
    t=sign_in(client,'donor');d=event_payload();d.update(change)
    assert post(client,t,'/community/events',d).status_code==400


def test_overpass_real_contract_cache_save_and_safe_links(app,client,monkeypatch):
    t=sign_in(client,'ngo');calls=[]
    class Reply:
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def read(self,n):return json.dumps({'elements':[
            {'type':'node','id':12,'lat':12.935,'lon':77.625,'tags':{'name':'Local restaurant','amenity':'restaurant','website':'javascript:alert(1)','phone':'+91 1234567890'}},
            {'type':'way','id':13,'center':{'lat':12.936,'lon':77.625},'tags':{'name':'Shelter','social_facility':'shelter'}},
            {'type':'node','id':14,'lat':12.934,'lon':77.624,'tags':{'name':'Bus stop shelter','amenity':'shelter'}},
            {'type':'node','id':15,'lat':19,'lon':77,'tags':{'name':'Too far','amenity':'restaurant'}}]}).encode()
    def send(req,timeout):
        calls.append(req);assert timeout==30 and req.get_method()=='POST'
        assert req.full_url=='https://ovp.dresel.systems/api-as/interpreter'
        assert '12.935' in req.data.decode() and 'out' in req.data.decode()
        return Reply()
    monkeypatch.setattr('annapurna.community.urlopen',send)
    payload=dict(lat=12.9352,lng=77.6245,radius_km=3,consent=True)
    assert post(client,t,'/community/discover',dict(payload,consent=False)).status_code==400
    r=post(client,t,'/community/discover',payload);assert r.status_code==200
    assert len(r.json['places'])==2 and len(calls)==1
    assert next(p for p in r.json['places'] if p['kind']=='restaurant')['website']==''
    assert post(client,t,'/community/discover',payload).status_code==200 and len(calls)==1
    assert post(client,t,'/community/saved',{'place_id':'node/12','saved':True}).status_code==200
    assert client.get('/api/community').json['saved'][0]['name']=='Local restaurant'
    other=app.test_client();sign_in(other,'donor');assert other.get('/api/community').json['saved']==[]
    assert post(client,t,'/community/saved',{'place_id':'node/999','saved':True}).status_code==404
    assert post(client,t,'/community/discover',dict(payload,lat=13)).status_code==503


def test_overpass_failure_keeps_member_directory_usable(client,monkeypatch):
    t=sign_in(client,'donor')
    def fail(*a,**k):raise OSError('private-provider-detail')
    monkeypatch.setattr('annapurna.community.urlopen',fail)
    r=post(client,t,'/community/discover',dict(lat=12,lng=77,radius_km=3,consent=True))
    assert r.status_code==503 and 'private-provider-detail' not in str(r.json)
    assert client.get('/api/community').status_code==200


def test_bad_overpass_response_rejected():
    from annapurna.maps import MapUnavailable
    with pytest.raises(MapUnavailable):normalize_places({'elements':[],'remark':'timeout'},{'lat':12,'lng':77},3)


def test_restaurant_density_does_not_hide_shelter_results():
    center={'lat':12.935,'lng':77.625}
    elements=[dict(type='node',id=i,lat=12.935,lon=77.625,tags={'amenity':'restaurant','name':f'Kitchen {i}'}) for i in range(200)]
    elements.append(dict(type='node',id=999,lat=12.94,lon=77.625,tags={'social_facility':'shelter','name':'Community shelter'}))
    result=normalize_places({'elements':elements},center,3)
    assert len(result)==150 and any(p['kind']=='shelter' for p in result)
