"""Boundary and workflow tests. Model responses here are mocks, not live inference evidence."""
import io
import json
from urllib.error import URLError
import pytest
from PIL import Image
from annapurna import db
from annapurna.vision import process_queue, validate_analysis, infer
from conftest import sign_in, post
from test_workflows import payload


def picture(size=(320,240),color='orange'):
    output=io.BytesIO();image=Image.new('RGB',size,color)
    exif=Image.Exif();exif[270]='private metadata'
    image.save(output,'JPEG',exif=exif);return output.getvalue()


def upload(c,t,raw=None,consent='true'):
    return c.post('/api/photos',data={'photo':(io.BytesIO(raw or picture()),'test.jpg'),'consent':consent,'provider':'ollama'},
                  headers={'X-CSRF-Token':t})


def observation():
    return dict(food_present='yes',image_suitability='usable',summary='Rice in an open tray.',
        food_items=[dict(name='Rice',visible_units=None,unit_type='bulk tray',evidence='White grains in tray.')],
        packaging='open',visual_concerns=[dict(issue='Open tray',evidence='No lid visible.')],
        reviewer_checks=['Check cover and handling records in person.'])


def complete(app,monkeypatch):
    monkeypatch.setattr('annapurna.vision.infer',lambda image,**kwargs:dict(observations=observation(),
        model='test-model',provider='test-only',notice='Not a safety test',prompt_version='test',inference_ms=1))
    process_queue(app)


def test_photo_end_to_end_attach_and_human_review(client,app,monkeypatch):
    t=sign_in(client,'donor');r=upload(client,t);assert r.status_code==202
    pid=r.json['id'];assert r.json['status']=='pending'
    assert post(client,t,'/foods',{**payload(),'photo_id':pid}).status_code==409
    complete(app,monkeypatch)
    result=client.get('/api/photos/'+pid).json
    assert result['status']=='complete' and result['attempts']==1
    assert result['analysis']['observations']['food_items'][0]['visible_units'] is None
    img=client.get('/api/photos/'+pid+'/image')
    assert img.status_code==200 and img.mimetype=='image/jpeg'
    assert not Image.open(io.BytesIO(img.data)).getexif()
    assert b'private metadata' not in img.data
    r=post(client,t,'/foods',{**payload(),'photo_id':pid});assert r.status_code==201
    food=r.json['id']
    assert post(client,t,'/foods',{**payload(),'photo_id':pid}).status_code==409
    assert post(client,t,f'/photos/{pid}/retry',{}).status_code==409
    t=sign_in(client,'admin')
    review=dict(action='approve',inspected=True,note='Open tray covered and handling records inspected.')
    assert post(client,t,f'/foods/{food}/review',review).status_code==400
    assert post(client,t,f'/foods/{food}/review',{**review,'photo_reviewed':True}).status_code==200
    t=sign_in(client,'ngo')
    assert client.get('/api/photos/'+pid+'/image').status_code==200
    assert any(f.get('photo',{}).get('id')==pid for f in client.get('/api/state').json['foods'] if f.get('photo'))
    post(client,t,'/logout',{})
    assert client.get('/api/photos/'+pid+'/image').status_code==401


def test_photo_access_and_ownership(client,app,monkeypatch):
    t=sign_in(client,'donor');pid=upload(client,t).json['id'];complete(app,monkeypatch)
    t=sign_in(client,'driver')
    assert client.get('/api/photos/'+pid).status_code==403
    assert upload(client,t).status_code==403
    t=sign_in(client,'ngo')
    assert client.get('/api/photos/'+pid+'/image').status_code==403
    t=sign_in(client,'admin');assert client.get('/api/photos/'+pid).status_code==200


@pytest.mark.parametrize('raw',[b'not an image',b'<svg/>',picture((100,100))])
def test_photo_rejects_invalid_uploads(client,raw):
    t=sign_in(client,'donor');assert upload(client,t,raw).status_code==400


def test_photo_consent_csrf_limits(client):
    t=sign_in(client,'donor')
    assert upload(client,t,consent='false').status_code==400
    assert upload(client,'wrong').status_code==403
    assert upload(client,t).status_code==202
    assert upload(client,t).status_code==202
    assert upload(client,t).status_code==429


def test_provider_unavailable_is_failed_not_fake_success(client,app,monkeypatch):
    t=sign_in(client,'donor');pid=upload(client,t).json['id']
    def unavailable(image,**kwargs): raise URLError('offline')
    monkeypatch.setattr('annapurna.vision.infer',unavailable)
    process_queue(app)
    r=client.get('/api/photos/'+pid).json
    assert r['status']=='failed' and r['analysis'] is None and r['error']
    for attempt in range(2):
        assert post(client,t,f'/photos/{pid}/retry',{}).status_code==202
        process_queue(app)
    assert post(client,t,f'/photos/{pid}/retry',{}).status_code==409


def test_provider_adapter_sends_image_and_schema(app,monkeypatch):
    def response(path,payload,timeout):
        assert path=='/api/generate' and payload['images'] and payload['format']['type']=='object'
        assert payload['stream'] is False
        return dict(done=True,done_reason='stop',response=json.dumps(observation()),model='actual-model',total_duration=1000000)
    monkeypatch.setattr('annapurna.vision.ollama_json',response)
    with app.app_context():
        result=infer(picture());assert result['model']=='actual-model' and result['inference_ms']==1


def test_malformed_model_response_is_rejected(app,client,monkeypatch):
    with pytest.raises(ValueError): validate_analysis({'safe':True})
    bad=observation();bad['food_items'][0]['visible_units']=True
    with pytest.raises(ValueError): validate_analysis(bad)
    t=sign_in(client,'donor');pid=upload(client,t).json['id']
    monkeypatch.setattr('annapurna.vision.ollama_json',lambda *a,**k:dict(done=True,response='not json'))
    process_queue(app)
    assert client.get('/api/photos/'+pid).json['status']=='failed'


def test_queue_survives_worker_restart_and_claims_once(app,client,monkeypatch):
    t=sign_in(client,'donor');pid=upload(client,t).json['id'];complete(app,monkeypatch)
    process_queue(app)
    assert client.get('/api/photos/'+pid).json['attempts']==1


def test_non_food_photo_never_auto_approves(client,app,monkeypatch):
    t=sign_in(client,'donor');pid=upload(client,t).json['id']
    result=observation();result.update(food_present='no',food_items=[],image_suitability='retake')
    monkeypatch.setattr('annapurna.vision.infer',lambda image,**kwargs:dict(observations=result))
    process_queue(app)
    r=post(client,t,'/foods',{**payload(),'photo_id':pid});assert r.status_code==201
    f=next(f for f in client.get('/api/state').json['foods'] if f['id']==r.json['id'])
    assert f['status']=='pending' and f['meals']==20 and f['weight']==6
