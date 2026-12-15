import io,json
from PIL import Image
from fastapi.testclient import TestClient
from test_product import app

def test_public_install_assets_and_scope():
 c=TestClient(app)
 manifest=c.get('/static/manifest.webmanifest');assert manifest.status_code==200
 m=manifest.json();assert m['display']=='standalone' and m['scope']=='/' and m['start_url']=='/'
 assert {x['sizes'] for x in m['icons']}=={'192x192','512x512'}
 for size in (180,192,512):
  r=c.get(f'/app-icon-{size}.png');assert r.status_code==200
  assert Image.open(io.BytesIO(r.content)).size==(size,size)
 assert c.get('/app-icon-999.png').status_code==404
 r=c.get('/sw.js');assert r.status_code==200 and r.headers['service-worker-allowed']=='/'
 assert 'javascript' in r.headers['content-type']
 html=c.get('/').text;assert 'rel="manifest"' in html and 'apple-touch-icon' in html and 'install-dialog' in html
 assert c.get('/static/offline.html').status_code==200
 assert c.get('/static/offline.css').status_code==200
