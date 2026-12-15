"""Mutates a fresh seeded localhost demo only; uses synthetic test inputs."""
import os,json,csv,io,random,time
from datetime import date,timedelta
from pathlib import Path
from playwright.sync_api import sync_playwright
BASE=os.getenv('TEST_URL','http://127.0.0.1:5056')
if not BASE.startswith(('http://127.0.0.1:','http://localhost:')):raise SystemExit('Localhost demo only.')
OUT=Path('output/verification');OUT.mkdir(parents=True,exist_ok=True)
checks=[];errors=[];metrics={}
def mark(s):checks.append(s);print(s,flush=True)
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=os.environ['CHROME_EXECUTABLE'],headless=True,args=['--disable-background-networking','--disable-component-update'])
 ctx=browser.new_context(viewport={'width':1440,'height':1000},permissions=['geolocation'],geolocation={'latitude':13.1440103,'longitude':77.6191241,'accuracy':15})
 p=ctx.new_page();p.on('pageerror',lambda e:errors.append(str(e)));p.goto(BASE)
 assert 'ANNAPURNA' in p.title();assert 'DeSurplus' not in p.locator('body').inner_text();mark('ANNAPURNA branding and login')
 p.locator('#auth [name=email]').fill('donor@annapurna.local');p.locator('#auth [name=password]').fill('DemoRescue!2026');p.get_by_role('button',name='Sign in',exact=True).click();p.get_by_role('heading',name='Every meal matters. Every connection counts.').wait_for();p.screenshot(path=str(OUT/'annapurna-overview.png'),full_page=True)
 p.get_by_role('button',name='Forecast',exact=True).click()
 # Controlled historical observations, freshly entered through the actual CSV UI.
 rng=random.Random(925);buf=io.StringIO();writer=csv.writer(buf);writer.writerow(['day','prepared','consumed','footfall','rain_mm','event_scale','holiday'])
 for i in range(180):
  day=date.today()-timedelta(days=180-i);foot=rng.randint(60,220);rain=rng.choice([0,2,10,20]);holiday=i%11==0;event=rng.choice([.8,1,1.2]);prepared=rng.randint(240,290);consumed=round(foot*.8-rain*.7+event*12-(12 if holiday else 0)+rng.uniform(-3,3));writer.writerow([day.isoformat(),prepared,max(0,min(prepared,consumed)),foot,rain,event,int(holiday)])
 p.locator('#history input[type=file]').set_input_files({'name':'synthetic-kitchen-validation.csv','mimeType':'text/csv','buffer':buf.getvalue().encode()});p.get_by_role('button',name='Import daily totals',exact=True).click();p.get_by_text('180 daily records imported',exact=False).wait_for();mark('CSV import through real UI')
 def forecast(foot):
  p.locator('#forecast [name=planned]').fill('260');p.locator('#forecast [name=footfall]').fill(str(foot));p.locator('#forecast [name=rain_mm]').fill('2')
  with p.expect_response(lambda r:r.url.endswith('/api/forecast') and r.request.method=='POST') as response:p.get_by_role('button',name='Run local forecast',exact=True).click()
  payload=response.value.json();p.get_by_text('Untouched-test MAE',exact=True).first.wait_for();return payload
 a=forecast(80);b=forecast(200);assert a['report']['predicted_surplus']>b['report']['predicted_surplus']+40
 metrics={'source':'Controlled synthetic 180-day history entered through CSV UI, not real kitchen evidence','low_footfall':a['report'],'high_footfall':b['report']};mark('Local ML predicts and responds to changed footfall; measured test metrics')
 p.locator('details').filter(has=p.locator('summary',has_text='Inspect actual')).first.locator('summary').click();p.screenshot(path=str(OUT/'annapurna-prediction.png'),full_page=True)
 p.locator('#forecast [name=footfall]').fill('172');p.wait_for_timeout(3200);assert p.locator('#forecast [name=footfall]').input_value()=='172';mark('WebSocket tick preserves forecast draft')
 p.get_by_role('button',name='Analysis',exact=True).click();p.get_by_role('heading',name='Kitchen production & consumption').wait_for();assert p.get_by_role('img',name='prepared versus consumed across recorded dates').count()==1;p.screenshot(path=str(OUT/'annapurna-analysis.png'),full_page=True);mark('Database-backed analysis chart and actuals table')
 p.get_by_role('button',name='Nearby network',exact=True).click();p.get_by_role('button',name='Use my current location',exact=True).click();p.get_by_text('Browser position',exact=False).wait_for();assert p.locator('#nearby [name=lat]').input_value()=='13.1440103';mark('Browser location control with supplied test position, not physical GPS')
 # Permission denial must clear old coordinates rather than silently reuse them.
 p.evaluate("window.originalGeo=navigator.geolocation;Object.defineProperty(navigator,'geolocation',{configurable:true,value:{getCurrentPosition:(ok,fail)=>fail({code:1})}})");p.get_by_role('button',name='Use my current location',exact=True).click();p.get_by_text('Location permission denied.',exact=False).first.wait_for();assert p.locator('#nearby [name=lat]').input_value()=='';mark('Controlled denial callback clears stale coordinates')
 p.evaluate("Object.defineProperty(navigator,'geolocation',{configurable:true,value:window.originalGeo})");p.get_by_role('button',name='Use my current location',exact=True).click();p.get_by_text('Browser position',exact=False).wait_for()
 p.locator('#nearby [name=consent]').check();p.locator('#place-search [name=q]').fill('Hunusmaranahalli');p.get_by_role('button',name='Find area',exact=True).click();p.locator('.area-option').first.wait_for(timeout=30000);p.locator('.area-option').first.click();mark('Live geocoder spelling normalization and explicit result selection')
 with p.expect_response(lambda r:'/api/places/nearby?' in r.url,timeout=35000) as nearby_response:p.get_by_role('button',name='Find nearby places',exact=True).click()
 assert nearby_response.value.status==200,nearby_response.value.text()
 p.locator('#nearby-results .item').first.wait_for(timeout=5000);assert p.locator('#nearby-results .item').count()>0;mark('Live nearby restaurant query and distance cards')
 p.get_by_role('button',name='Load OpenStreetMap tiles',exact=True).click();p.locator('.leaflet-container').wait_for();deadline=time.monotonic()+25
 while time.monotonic()<deadline:
  images=p.locator('img.leaflet-tile').evaluate_all('(nodes)=>nodes.map(i=>({complete:i.complete,width:i.naturalWidth}))')
  if images and all(i['complete'] and i['width']>0 for i in images):break
  p.wait_for_timeout(250)
 else:raise AssertionError('Map tile images did not all load')
 p.wait_for_timeout(300);p.screenshot(path=str(OUT/'annapurna-nearby.png'),full_page=True);mark('Leaflet map and actual tile images load after explicit consent')
 # Cover existing business actions on the fresh demo.
 p.get_by_role('button',name='Sign out',exact=True).first.click();p.locator('#auth [name=email]').fill('admin@annapurna.local');p.locator('#auth [name=password]').fill('DemoRescue!2026');p.get_by_role('button',name='Sign in',exact=True).click();p.get_by_role('button',name='Food batches',exact=True).wait_for();p.get_by_role('button',name='Food batches',exact=True).click()
 p.on('dialog',lambda d:d.accept('Physical review of the synthetic test batch completed.') if d.type=='prompt' else d.accept());p.get_by_role('button',name='Record inspection',exact=True).click();p.get_by_text('approved',exact=True).wait_for()
 p.get_by_role('button',name='Rescues',exact=True).click();p.get_by_role('button',name='Allocate confirmed surplus',exact=True).click();p.get_by_role('button',name='Open rescue').first.wait_for();assert p.get_by_role('button',name='Open rescue').count()==2
 p.get_by_role('button',name='Routes',exact=True).click();p.get_by_role('button',name='Optimize fleet',exact=True).click();p.get_by_text('Plan available',exact=True).wait_for();mark('Admin review, 200-meal split and real fleet optimization')
 p.get_by_role('button',name='Rescues',exact=True).click();p.get_by_role('button',name='Open rescue').first.click();p.get_by_role('heading',name='Chain of custody',exact=True).wait_for();p.get_by_role('button',name='Close',exact=True).click();mark('Rescue details and hash-chain dialog')
 for tab in ['People','Inbox','Profile']:p.get_by_role('button',name=tab,exact=True).click();assert p.locator('#content h1').inner_text();mark(tab+' screen renders')
 p.set_viewport_size({'width':390,'height':844});p.get_by_role('button',name='Overview',exact=True).click();p.screenshot(path=str(OUT/'annapurna-mobile.png'),full_page=True);assert p.evaluate('document.documentElement.scrollWidth <= innerWidth');mark('390px mobile layout without horizontal overflow')
 assert not errors,errors
 browser.close()
OUT.joinpath('browser-results.json').write_text(json.dumps(dict(checks=checks,errors=errors,ml=metrics),indent=2));print(json.dumps(dict(checks=len(checks),errors=errors,ml_mae=metrics['low_footfall']['metrics']['mae'],baseline_mae=metrics['low_footfall']['baseline_metrics']['mae'],low_footfall_surplus=metrics['low_footfall']['predicted_surplus'],high_footfall_surplus=metrics['high_footfall']['predicted_surplus'])))
