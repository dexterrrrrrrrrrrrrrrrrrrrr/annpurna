import io
import json
from urllib.error import HTTPError
import pytest
from annapurna import db
from annapurna.vision import infer, process_queue, NVIDIA_MODEL, VisionServiceError
from conftest import sign_in, post
from test_vision import picture, observation


def configure(app):
    app.config.update(VISION_PROVIDER='nvidia',NVIDIA_API_KEY='test-secret-key',NVIDIA_FREE_TIER_ONLY=True)


def upload(c,t,provider='nvidia'):
    return c.post('/api/photos',data={'photo':(io.BytesIO(picture()),'photo.jpg'),
        'consent':'true','provider':provider},headers={'X-CSRF-Token':t})


class Reply:
    def __init__(self,body): self.body=body
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def read(self,limit): return json.dumps(self.body).encode()


def reply():
    return dict(model=NVIDIA_MODEL,choices=[dict(finish_reason='stop',message=dict(content=json.dumps(observation())))])


def test_real_rest_contract_and_no_paid_tools(app,monkeypatch):
    configure(app)
    def send(req,timeout):
        assert req.full_url=='https://integrate.api.nvidia.com/v1/chat/completions'
        assert 'test-secret-key' not in req.full_url
        assert req.get_header('Authorization')=='Bearer test-secret-key'
        body=json.loads(req.data)
        assert body['model']==NVIDIA_MODEL and body['stream'] is False
        assert body['messages'][1]['content'][1]['image_url']['url'].startswith('data:image/jpeg;base64,')
        assert 'response_format' not in body
        assert 'tools' not in body and 'service_tier' not in body
        return Reply(reply())
    monkeypatch.setattr('annapurna.vision.nvidia_open',send)
    with app.app_context():
        result=infer(picture());assert result['provider']=='NVIDIA Nemotron (cloud)'


def test_cloud_missing_key_or_free_confirmation_never_uploads(app,client):
    configure(app);app.config['NVIDIA_API_KEY']=''
    t=sign_in(client,'donor')
    r=client.get('/api/vision/status').json
    assert not r['ready'] and not r['live_verified']
    assert 'test-secret-key' not in json.dumps(r)
    assert upload(client,t).status_code==503
    app.config['NVIDIA_API_KEY']='test-secret-key';app.config['NVIDIA_FREE_TIER_ONLY']=False
    assert upload(client,t).status_code==503


def test_consent_binds_provider_and_persists_model(app,client):
    configure(app);t=sign_in(client,'donor')
    assert upload(client,t,'ollama').status_code==409
    r=upload(client,t);assert r.status_code==202
    with app.app_context():
        p=db().execute('SELECT provider,model FROM food_photos WHERE id=?',(r.json['id'],)).fetchone()
        assert p['provider']=='nvidia' and p['model']==NVIDIA_MODEL
    assert client.get('/api/vision/status').json['live_verified'] is False


@pytest.mark.parametrize('code',[401,403,429,503])
def test_cloud_http_errors_are_safe_no_fallback(app,client,monkeypatch,code):
    configure(app);t=sign_in(client,'donor');pid=upload(client,t).json['id']
    def send(req,timeout): raise HTTPError(req.full_url,code,'raw-provider-secret',{},None)
    monkeypatch.setattr('annapurna.vision.nvidia_open',send)
    process_queue(app)
    r=client.get('/api/photos/'+pid).json
    assert r['status']=='failed' and r['analysis'] is None
    assert 'raw-provider-secret' not in json.dumps(r) and 'test-secret-key' not in json.dumps(r)
    if code==429: assert 'quota' in r['error']


def test_daily_budget_caps_actual_calls_including_retries(app,client,monkeypatch):
    configure(app);app.config['CLOUD_VISION_DAILY_LIMIT']=1
    t=sign_in(client,'donor');first=upload(client,t).json['id'];second=upload(client,t).json['id']
    calls=[]
    monkeypatch.setattr('annapurna.vision.nvidia_open',lambda req,timeout:(calls.append(1) or Reply(reply())))
    process_queue(app)
    assert len(calls)==1
    results=[client.get('/api/photos/'+pid).json for pid in (first,second)]
    assert sorted(r['status'] for r in results)==['complete','failed']
    failed=next(r for r in results if r['status']=='failed')
    assert 'daily cloud limit' in failed['error']
    assert post(client,t,f"/photos/{failed['id']}/retry",{}).status_code==202
    process_queue(app);assert len(calls)==1


def test_incomplete_and_malformed_cloud_results_never_succeed(app,monkeypatch):
    configure(app)
    with app.app_context():
        monkeypatch.setattr('annapurna.vision.nvidia_open',lambda *a,**k:Reply(dict(status='incomplete')))
        with pytest.raises(VisionServiceError): infer(picture())
        monkeypatch.setattr('annapurna.vision.nvidia_open',lambda *a,**k:Reply(dict(choices=[dict(finish_reason='stop',message=dict(content='bad JSON'))])))
        with pytest.raises(ValueError): infer(picture())


def test_paid_model_is_not_allowed(app):
    configure(app)
    with app.app_context():
        with pytest.raises(VisionServiceError): infer(picture(),model='nvidia-pro-latest')


def test_old_local_photo_is_never_silently_sent_to_cloud(app,client,monkeypatch):
    t=sign_in(client,'donor');r=upload(client,t,'ollama');assert r.status_code==202
    configure(app);destinations=[]
    def inference(image,provider=None,model=None):
        destinations.append(provider);return {'provider':'test','observations':observation()}
    monkeypatch.setattr('annapurna.vision.infer',inference)
    process_queue(app);assert destinations==['ollama']


def test_pending_nvidia_request_is_polled_without_resubmitting(app,monkeypatch):
    configure(app);calls=[]
    pending=Reply({});pending.status=202
    pending.headers={'NVCF-REQID':'12345678-1234-1234-1234-123456789abc'}
    def send(req,timeout):
        calls.append((req.get_method(),req.full_url))
        assert req.get_header('Authorization')=='Bearer test-secret-key'
        return pending if len(calls)==1 else Reply(reply())
    monkeypatch.setattr('annapurna.vision.nvidia_open',send)
    monkeypatch.setattr('annapurna.vision.time.sleep',lambda n:None)
    with app.app_context(): assert infer(picture())['observations']['food_present']=='yes'
    assert [m for m,u in calls]==['POST','GET']
    assert calls[1][1]=='https://integrate.api.nvidia.com/v1/status/12345678-1234-1234-1234-123456789abc'


def test_pending_request_cannot_redirect_credentials(app,monkeypatch):
    configure(app);calls=[]
    pending=Reply({});pending.status=202;pending.headers={'NVCF-REQID':'https://attacker.example/key'}
    monkeypatch.setattr('annapurna.vision.nvidia_open',lambda *a,**k:(calls.append(1) or pending))
    with app.app_context(),pytest.raises(VisionServiceError): infer(picture())
    assert len(calls)==1


@pytest.mark.parametrize('suffix',['identical','conflicting','prose'])
def test_live_model_repeated_json_is_unambiguous_only(app,monkeypatch,suffix):
    configure(app)
    first=observation();second=dict(first,summary='Conflicting answer')
    content=json.dumps(first)+'\n\n'+(json.dumps(first) if suffix=='identical' else json.dumps(second) if suffix=='conflicting' else 'Extra commentary')
    result=reply();result['choices'][0]['message']['content']=content
    monkeypatch.setattr('annapurna.vision.nvidia_open',lambda *a,**k:Reply(result))
    with app.app_context():
        if suffix=='identical': assert infer(picture())['observations']==first
        else:
            with pytest.raises(ValueError): infer(picture())
