import pytest
from annapurna import create_app
from annapurna.seed import seed

@pytest.fixture
def app(tmp_path):
    app=create_app({'TESTING':True,'DATABASE':str(tmp_path/'test.sqlite'),'SECRET_KEY':'test-only-key','VISION_WORKER':False,'VISION_PROVIDER':'ollama'})
    with app.app_context(): seed()
    return app

@pytest.fixture
def client(app): return app.test_client()

def sign_in(client,role):
    token=client.get('/api/session').json['csrf']
    r=client.post('/api/login',json={'email':role+'@annapurna.local','password':'RescueDemo!2026'},headers={'X-CSRF-Token':token})
    assert r.status_code==200,r.json
    return r.json['csrf']

def post(client,token,url,payload):
    return client.post('/api'+url,json=payload,headers={'X-CSRF-Token':token})
