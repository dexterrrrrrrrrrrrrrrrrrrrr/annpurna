import json
import pytest
from flask import abort
from annapurna import db
from annapurna.quantity import calculate
from annapurna.vision import validate_analysis
from test_vision import observation, upload, complete
from test_workflows import payload
from conftest import sign_in, post


def bulk(**kw):
    d=dict(mode='container',shape='rectangular',length_cm=30,width_cm=20,height_cm=10,
        fill_low_percent=50,fill_high_percent=70,density_preset='cooked_rice',portion_g=200,confirm_single_container=True)
    d.update(kw);return d


def counted():
    o=observation();o['food_items']=[dict(name='banana',visible_units=5,unit_type='whole',evidence='Five visible fruits')];return o


def test_bulk_range_geometry_density_and_portion_math(app):
    with app.test_request_context():
        q=calculate(observation(),bulk())
        assert q['volume_l_range']==[2.55,4.83]
        assert q['weight_kg_range']==[1.403,4.106]
        assert q['portions_range']==[7,20]
        assert q['fill_source']=='user observed fill range' and 'not measured' in q['notice']
        cylinder=calculate(observation(),bulk(shape='cylindrical',diameter_cm=20))
        assert cylinder['volume_l_range'][0]==1.34


def test_model_fill_requires_visible_evidence_and_validated_schema(app):
    o=observation();o['quantity_hint']=dict(kind='bulk',fill_fraction_low=0.4,fill_fraction_high=0.6,evidence='Straight rim and side walls visible')
    assert validate_analysis(o)==o
    with app.test_request_context():
        q=calculate(o,bulk(use_model_fill=True))
        assert q['fill_source']=='model visual suggestion'
        o['quantity_hint']['fill_fraction_low']=None;o['quantity_hint']['fill_fraction_high']=None
        with pytest.raises(Exception) as e:calculate(o,bulk(use_model_fill=True))
        assert e.value.code==409
    for bad in [True,float('nan'),1.5]:
        o['quantity_hint'].update(fill_fraction_low=bad,fill_fraction_high=1)
        with pytest.raises(ValueError):validate_analysis(o)


def test_count_portions_without_inventing_weight(app):
    with app.test_request_context():
        d=dict(mode='count',item_index=0,units_per_portion=2,confirm_individual_food_units=True)
        q=calculate(counted(),d)
        assert q['visible_units']==5 and q['portions_range']==[2,3] and q['weight_kg_range'] is None
        q=calculate(counted(),dict(d,unit_weight_low_g=100,unit_weight_high_g=150))
        assert q['weight_kg_range']==[0.4,0.9]


@pytest.mark.parametrize('changes',[{'length_cm':float('inf')},{'fill_low_percent':90,'fill_high_percent':50},{'portion_g':0},{'confirm_single_container':False},{'density_preset':'magic'}])
def test_bad_calibration_is_rejected(app,changes):
    with app.test_request_context(),pytest.raises(Exception) as e:calculate(observation(),bulk(**changes))
    assert e.value.code==400


def test_estimate_private_completed_photo_and_acknowledged_attachment(app,monkeypatch):
    donor=app.test_client();ngo=app.test_client();t=sign_in(donor,'donor');n=sign_in(ngo,'ngo')
    pid=upload(donor,t).json['id']
    assert post(donor,t,f'/photos/{pid}/estimate',bulk()).status_code==409
    complete(app,monkeypatch)
    r=post(donor,t,f'/photos/{pid}/estimate',bulk());assert r.status_code==201
    assert post(ngo,n,f'/photos/{pid}/estimate',bulk()).status_code==403
    d=dict(payload(),photo_id=pid,estimate_id=r.json['id'])
    assert post(donor,t,'/foods',d).status_code==400
    d['estimate_acknowledged']=True
    result=post(donor,t,'/foods',d);assert result.status_code==201
    f=next(f for f in donor.get('/api/state').json['foods'] if f['id']==result.json['id'])
    assert f['quantity_estimate']['method']=='photo-calibration-v1' and f['status']=='pending'
    assert post(donor,t,f'/photos/{pid}/estimate',bulk()).status_code==409


def test_wrong_photo_or_other_donor_estimate_cannot_attach(app,monkeypatch):
    c=app.test_client();t=sign_in(c,'donor');p1=upload(c,t).json['id'];p2=upload(c,t).json['id'];complete(app,monkeypatch)
    eid=post(c,t,f'/photos/{p1}/estimate',bulk()).json['id']
    d=dict(payload(),photo_id=p2,estimate_id=eid,estimate_acknowledged=True)
    assert post(c,t,'/foods',d).status_code==409


def test_retakes_or_non_food_cannot_produce_portion_estimates(app):
    o=observation();o['image_suitability']='retake'
    with app.test_request_context(),pytest.raises(Exception) as e:calculate(o,bulk())
    assert e.value.code==409
