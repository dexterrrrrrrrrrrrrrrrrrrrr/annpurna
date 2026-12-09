import json
import pytest
from annapurna import db
from annapurna.maps import fetch, MapUnavailable
from annapurna.optimizer import route
from conftest import sign_in, post
from test_safety_routing import jobs

class Reply:
    def __init__(self,body): self.body=body
    def __enter__(self): return self
    def __exit__(self,*a): pass
    def read(self,limit): return json.dumps(self.body).encode()


def test_search_auth_consent_cached_and_globally_throttled(app,client,monkeypatch):
    assert client.post('/api/maps/search',json={'query':'Bengaluru','consent':True}).status_code==403
    token=sign_in(client,'donor');calls=[]
    def send(req,timeout):
        calls.append(req.full_url)
        assert req.get_header('User-agent').startswith('ANNAPURNA/') and timeout==8
        assert 'format=jsonv2' in req.full_url
        return Reply([dict(lat='12.93',lon='77.62',display_name='<b>Public landmark</b>')])
    monkeypatch.setattr('annapurna.maps.urlopen',send)
    assert post(client,token,'/maps/search',{'query':'Bengaluru'}).status_code==400
    payload={'query':'Bengaluru','consent':True}
    a=post(client,token,'/maps/search',payload);assert a.status_code==200
    assert a.json['places'][0]['lat']==12.93 and len(calls)==1
    assert post(client,token,'/maps/search',payload).json==a.json and len(calls)==1
    assert post(client,token,'/maps/search',dict(payload,query='Another place')).status_code==503
    assert len(calls)==1


def test_disabled_provider_and_upstream_error_are_safe(app,monkeypatch):
    with app.app_context():
        app.config['NOMINATIM_URL']=''
        with pytest.raises(MapUnavailable): fetch('geocode','/search',{'q':'Bengaluru'},60)
        app.config['NOMINATIM_URL']='https://nominatim.openstreetmap.org'
        def fail(*a,**k): raise OSError('raw-provider-detail')
        monkeypatch.setattr('annapurna.maps.urlopen',fail)
        with pytest.raises(MapUnavailable) as e: fetch('geocode','/search',{'q':'Bengaluru'},60)
        assert 'raw-provider-detail' not in str(e.value)


def test_road_matrix_changes_solver_feasibility_and_etas(app,monkeypatch):
    def matrix(nodes):
        n=len(nodes)
        return dict(durations=[[0 if i==j else 60 for j in range(n)] for i in range(n)],
                    distances=[[0 if i==j else 1000 for j in range(n)] for i in range(n)])
    geometry=dict(type='LineString',coordinates=[[77.62,12.93],[77.63,12.94]])
    monkeypatch.setattr('annapurna.maps.road_matrix',matrix)
    monkeypatch.setattr('annapurna.maps.road_geometry',lambda n:geometry)
    with app.app_context():
        r=route(dict(lat=12.93,lng=77.63,capacity=40),jobs(),roads=True)
        assert r['feasible'] and r['road_routed'] and r['engine']=='OR-Tools'
        assert r['distance_km']==4 and r['duration_minutes']==19 and r['geometry']==geometry
        def slow(nodes):
            m=matrix(nodes);m['durations']=[[v*1000 for v in row] for row in m['durations']];return m
        monkeypatch.setattr('annapurna.maps.road_matrix',slow)
        assert not route(dict(lat=12.93,lng=77.63,capacity=40),jobs(),roads=True)['feasible']


def test_road_failure_returns_explicit_estimate(app,monkeypatch):
    def fail(nodes): raise MapUnavailable('Road provider offline')
    monkeypatch.setattr('annapurna.maps.road_matrix',fail)
    with app.app_context():
        r=route(dict(lat=12.93,lng=77.63,capacity=40),jobs(),roads=True)
        assert r['feasible'] and not r['road_routed'] and r['geometry'] is None
        assert r['road_warning']=='Road provider offline' and 'Estimated' in r['assumptions']


def test_driver_cannot_request_another_vehicle_route(client):
    sign_in(client,'driver')
    assert client.get('/api/routes/999?roads=1').status_code==403


@pytest.mark.parametrize('body',[None,[],{'code':'Ok','durations':None},{'code':'Ok','durations':[None,None]}])
def test_malformed_road_matrix_is_recoverable(app,monkeypatch,body):
    from annapurna.maps import road_matrix
    monkeypatch.setattr('annapurna.maps.fetch',lambda *a:body)
    with app.app_context(),pytest.raises(MapUnavailable):road_matrix([{'lat':12.9,'lng':77.6}]*2)


@pytest.mark.parametrize('geometry',[None,{}, {'type':'LineString','coordinates':[[77,12],[999,12]]}, {'type':'LineString','coordinates':[['77',12],[77,12]]}])
def test_malformed_geometry_is_recoverable(app,monkeypatch,geometry):
    from annapurna.maps import road_geometry
    monkeypatch.setattr('annapurna.maps.fetch',lambda *a:{'code':'Ok','routes':[{'geometry':geometry}]})
    with app.app_context(),pytest.raises(MapUnavailable):road_geometry([{'lat':12.9,'lng':77.6}]*2)
