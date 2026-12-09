from datetime import timedelta
import pytest
from annapurna.safety import now,stamp,screen
from annapurna.optimizer import route

def batch(**extra):
    d=dict(prepared_at=stamp(now()-timedelta(minutes=30)),consume_by=stamp(now()+timedelta(hours=3)),storage='hot',temperature=65,ambient_minutes=10,packaged=1,contaminated=0)
    return dict(d,**extra)

@pytest.mark.parametrize('extra',[{'temperature':59},{'storage':'chilled','temperature':6},{'storage':'unknown'},{'ambient_minutes':120},{'packaged':0},{'contaminated':1},{'prepared_at':stamp(now()+timedelta(minutes=5))},{'prepared_at':stamp(now()-timedelta(hours=24))}])
def test_screen_blocks_risky_or_uncertain(extra):
    assert screen(batch(**extra))['result']=='blocked'

def test_elapsed_ambient_exposure():
    at=now();f=batch(storage='ambient',prepared_at=stamp(at-timedelta(minutes=100)),ambient_minutes=1)
    assert screen(f,at)['remaining_minutes']<=20
    assert screen(f,at+timedelta(minutes=21))['result']=='blocked'
    assert screen(batch())['result']=='review_required'

def jobs():
    return [dict(id=i,status='assigned',meals=40,title='Batch '+str(i),ngo_name='NGO',deadline=stamp(now()+timedelta(hours=3)),pickup_lat=12.93+i*.002,pickup_lng=77.62,drop_lat=12.925,drop_lng=77.59+i*.002,pickup_address='Kitchen',drop_address='Shelter') for i in (1,2)]

@pytest.mark.parametrize('fallback',[False,True])
def test_route_precedence_capacity_deadline(fallback):
    r=route(dict(lat=12.93,lng=77.63,capacity=40),jobs(),force_fallback=fallback)
    assert r['feasible'],r
    if not fallback: assert r['engine']=='OR-Tools'
    load=0;picked=set()
    for s in r['stops']:
        if s['kind']=='pickup':picked.add(s['delivery_id'])
        else:assert s['delivery_id'] in picked
        load+=s['load'];assert 0<=load<=40
        assert s['eta_minutes']<180
    assert load==0 and len(r['stops'])==4

def test_impossible_and_onboard_route():
    j=jobs();assert not route(dict(lat=12.93,lng=77.63,capacity=20),j)['feasible']
    j[0]['status']='picked_up';r=route(dict(lat=12.93,lng=77.63,capacity=40),j)
    assert r['feasible'] and sum(s['kind']=='pickup' for s in r['stops'])==1
    j[0]['deadline']=stamp(now()-timedelta(minutes=1))
    assert not route(dict(lat=12.93,lng=77.63,capacity=100),j)['feasible']
