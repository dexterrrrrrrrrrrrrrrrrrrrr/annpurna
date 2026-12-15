from playwright.sync_api import sync_playwright
from pathlib import Path
import os
root=Path('output/evidence');root.mkdir(parents=True,exist_ok=True)
errors=[]
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=os.environ['CHROME_EXECUTABLE'],headless=True,args=['--disable-background-networking','--disable-component-update','--no-first-run'])
 page=browser.new_page(viewport={'width':1440,'height':1000})
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:5055');page.get_by_role('button',name='Donor',exact=True).click();page.get_by_role('heading',name='A little foresight. A lot less waste.').wait_for();page.screenshot(path=str(root/'desurplus-overview.png'),full_page=True)
 page.get_by_role('button',name='Forecast',exact=True).click();page.get_by_role('button',name='Run local forecast').click();page.get_by_text('meals surplus',exact=False).first.wait_for();page.screenshot(path=str(root/'desurplus-forecast.png'),full_page=True)
 # Check form survives live websocket ticks while typing.
 page.locator('input[name=footfall]').fill('172');page.wait_for_timeout(3300);assert page.locator('input[name=footfall]').input_value()=='172'
 page.get_by_role('button',name='Sign out',exact=True).first.click();page.get_by_role('button',name='Admin',exact=True).click();page.get_by_role('heading',name='A little foresight. A lot less waste.').wait_for()
 page.get_by_role('button',name='Food batches',exact=True).click();page.on('dialog',lambda d:d.accept('Physically inspected seeded demo packaging and handling.') if d.type=='prompt' else d.accept());page.get_by_role('button',name='Record inspection').first.click();page.get_by_text('approved',exact=True).wait_for()
 page.get_by_role('button',name='Rescues',exact=True).click();page.get_by_role('button',name='Allocate confirmed surplus').click();page.get_by_role('button',name='Open rescue').first.wait_for();assert page.get_by_role('button',name='Open rescue').count()==2
 page.get_by_role('button',name='Routes',exact=True).click();page.get_by_role('button',name='Optimize fleet',exact=True).click();page.get_by_text('Plan available',exact=True).wait_for();page.screenshot(path=str(root/'desurplus-routes.png'),full_page=True)
 page.get_by_role('button',name='Rescues',exact=True).click();page.get_by_role('button',name='Open rescue').first.click();page.get_by_role('heading',name='Chain of custody',exact=True).wait_for();page.get_by_role('button',name='Close',exact=True).click()
 page.set_viewport_size({'width':390,'height':844});page.get_by_role('button',name='Overview',exact=True).click();page.screenshot(path=str(root/'desurplus-mobile.png'),full_page=True)
 assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'Mobile horizontal overflow'
 assert not errors,errors
 print({'browser':'installed Chrome, isolated headless context','checks':['donor sign-in','local ML forecast','draft survives websocket tick','admin review','200-meal split into two rescues','fleet routes','custody dialog','390px layout without overflow'],'errors':errors})
 browser.close()
