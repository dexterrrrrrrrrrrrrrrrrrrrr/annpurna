"""Exercise donor chat -> confirmed history/CSV -> ML in a fresh local test account."""
import csv,io,json,os,time
from pathlib import Path
from datetime import date,timedelta
from playwright.sync_api import sync_playwright
BASE=os.getenv('TEST_URL','http://127.0.0.1:5056')
if not BASE.startswith(('http://127.0.0.1:','http://localhost:')):raise SystemExit('Local test instance required.')
OUT=Path('output/verification');OUT.mkdir(exist_ok=True,parents=True);checks=[];errors=[]
def mark(text):checks.append(text);print(text,flush=True)
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=os.environ['CHROME_EXECUTABLE'],headless=True)
 page=browser.new_page(viewport={'width':1440,'height':1100});page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE)
 assert page.get_by_role('heading',name='Welcome back').count()==1
 assert page.locator('.auth-visual .food-float').count()==5
 assert page.locator('.journey-auth .journey-step').count()==3
 assert 'demo' not in page.locator('body').inner_text().lower();page.screenshot(path=str(OUT/'annapurna-login-chat.png'),full_page=True);mark('Food illustration, journey cards and ordinary account login')
 # Create a separate real-shaped donor account; no seeded operational data is overwritten.
 page.get_by_role('button',name='Create an account',exact=True).click();page.locator('#auth [name=name]').fill('Tomorrow Kitchen');page.locator('#auth [name=email]').fill('presentation-kitchen@example.org');page.locator('#auth [name=password]').fill('PresentationKitchen!2026');page.get_by_role('button',name='Create account',exact=True).click();page.get_by_role('heading',name='Welcome back').wait_for()
 page.locator('#auth [name=email]').fill('presentation-kitchen@example.org');page.locator('#auth [name=password]').fill('PresentationKitchen!2026');page.get_by_role('button',name='Sign in',exact=True).click();page.get_by_role('heading',name='Every meal matters. Every connection counts.').wait_for();page.screenshot(path=str(OUT/'annapurna-overview-chat.png'),full_page=True)
 page.locator('.journey-workspace button').first.click();page.get_by_role('heading',name="Predict today's surplus").wait_for();mark('Working overview journey navigation')
 page.get_by_role('button',name='Collect daily data in chat →',exact=True).click();page.get_by_role('heading',name='Your kitchen, in a conversation').wait_for()
 def say(text):
  page.locator('#intake-text').fill(text)
  with page.expect_response(lambda r:r.url.endswith('/api/intake/messages') and r.request.method=='POST') as response:page.get_by_role('button',name='Send message',exact=False).click()
  r=response.value.json();assert response.value.status==200,r
  page.locator('#intake-text').wait_for();return r
 day=(date.today()-timedelta(days=120)).isoformat();say(day);assert page.locator('#intake-save').is_disabled();say('250 meals');say('consumed 210, footfall 220, no rain, normal day, holiday no');assert page.locator('#intake-save').is_enabled();mark('Guided date and counts, multi-field extraction and completion gating')
 r=say('consumed 300');assert r['validation_errors'] and r['draft']['consumed']==210;mark('Invalid consumption rejected without losing the valid draft')
 say('consumed 205');page.reload();page.get_by_role('button',name='Kitchen assistant',exact=True).click();page.get_by_role('heading',name='Your kitchen, in a conversation').wait_for();assert '205' in page.locator('.intake-fields').inner_text();assert page.locator('#intake-save').is_enabled();mark('Correction and saved draft survive browser reload')
 page.screenshot(path=str(OUT/'annapurna-kitchen-assistant.png'),full_page=True)
 with page.expect_response(lambda r:r.url.endswith('/api/intake/save')) as response:page.locator('#intake-save').click()
 saved=response.value.json();assert saved['csv_ready'] and saved['saved']['consumed']==205;page.get_by_text('Saved '+day+' to kitchen history and CSV.',exact=True).wait_for()
 with page.expect_download() as download:page.get_by_role('link',name='Download kitchen CSV',exact=False).click()
 path=download.value.path();rows=list(csv.DictReader(io.StringIO(Path(path).read_text())));assert len(rows)==1 and rows[0]['consumed']=='205';mark('Confirmed chat record writes and downloads a real CSV')
 # Repeated date replacement requires an explicit checkbox.
 say(day+' prepared 260, consumed 215, footfall 220, rain 0, event 1, holiday no');page.locator('#intake-save').click();page.get_by_text('This date already has a record.',exact=False).wait_for();page.locator('#intake-replace').check();page.locator('#intake-save').click();page.get_by_text('Saved '+day+' to kitchen history and CSV.',exact=True).wait_for();mark('Existing day replacement requires explicit confirmation')
 page.get_by_role('button',name='Forecast',exact=True).click();page.locator('#history input[type=file]').set_input_files('examples/kitchen-history.csv');page.get_by_role('button',name='Import daily totals',exact=True).click();page.get_by_text('90 daily records imported',exact=False).wait_for();mark('Presentation CSV imports 90 valid daily records')
 def forecast(footfall):
  page.locator('#forecast [name=planned]').fill('280');page.locator('#forecast [name=footfall]').fill(str(footfall))
  with page.expect_response(lambda r:r.url.endswith('/api/forecast') and r.request.method=='POST') as response:page.get_by_role('button',name='Run local forecast',exact=True).click()
  data=response.value.json();assert response.value.status==200;page.get_by_text('Untouched-test MAE',exact=True).first.wait_for();return data['report']
 a=forecast(140);b=forecast(210);assert a['available'] and b['available'];assert a['records']==91;assert a['predicted_surplus']!=b['predicted_surplus'];mark('Chat plus CSV history reaches actual ML; changed input changes prediction')
 page.get_by_role('button',name='Analysis',exact=True).click();page.get_by_role('heading',name='Kitchen production & consumption').wait_for();assert day in page.locator('body').inner_text() or page.locator('svg[role=img]').count();mark('Saved kitchen records render in database analysis')
 page.get_by_role('button',name='Kitchen assistant',exact=True).click();page.get_by_role('heading',name='Your kitchen, in a conversation').wait_for();page.locator('#intake-text').fill('<img src=x onerror=alert(1)>');page.get_by_role('button',name='Send message',exact=False).click();page.get_by_text('<img src=x onerror=alert(1)>',exact=True).wait_for();assert page.locator('#intake-transcript img').count()==0;mark('Chat renders input as text, not HTML')
 page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.screenshot(path=str(OUT/'annapurna-chat-mobile.png'),full_page=True);mark('Chat at 390px has no horizontal overflow')
 assert not errors,errors
 OUT.joinpath('intake-browser-results.json').write_text(json.dumps(dict(checks=checks,errors=errors,history_records=b['records'],low_footfall_surplus=a['predicted_surplus'],high_footfall_surplus=b['predicted_surplus'],metrics=b['metrics'],source='Generated presentation history plus one controlled chat entry; not field accuracy evidence'),indent=2));browser.close()
print(json.dumps({'checks':len(checks),'errors':errors,'surplus_changed':[a['predicted_surplus'],b['predicted_surplus']]}))
