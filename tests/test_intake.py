import csv,io
from datetime import date,timedelta
import pytest
from sqlalchemy import select
from test_product import clients,post
from desurplus.models import Session,History,IntakeConversation,DATA,User
from desurplus.intake import parse,COLUMNS
TODAY=date(2026,12,15)
FULL='2026-09-01 prepared 250, consumed 210, footfall 220, no rain, normal day, holiday no'

def test_english_and_hinglish_full_message_and_unicode():
 for text in [FULL,'01/09/2026, 250 meals prepared, 210 meals consumed, footfall 220, rain 0, event scale 1, holiday no','2026-09-01, २५० meals बनाए, २१० meals खाए, footfall २२०, बारिश नहीं, सामान्य, छुट्टी नहीं']:
  d,e=parse(text,{},TODAY);assert not e,(text,e);assert d==dict(day='2026-09-01',prepared=250,consumed=210,footfall=220,rain_mm=0,event_scale=1,holiday=False)
 d,e=parse('kal 250 meals banaye, 210 meals khaye, log aaye 220, barish nahi, normal day, holiday nahi',{},TODAY);assert not e;assert d['day']=='2026-12-14';assert len(d)==7

def test_guided_answers_zero_values_and_corrections():
 d={}
 for answer in ['yesterday','250 meals','210','220 people','0 mm','1.2','nahi']:
  u,e=parse(answer,d,TODAY);assert not e,(answer,e);d.update(u)
 assert len(d)==7 and d['holiday'] is False
 u,e=parse('consumed 205',d,TODAY);assert u=={'consumed':205} and not e
 d,e=parse('prepared 0 consumed 0 footfall 0 no rain normal day holiday no yesterday',{},TODAY);assert not e;assert d['consumed']==0

@pytest.mark.parametrize('text',['prepared 2.5','prepared -4','prepared 100001','rain 1001','event 11','prepared 200, consumed 210','today','tomorrow','2026-99-03','5 kg rice','banana','prepared 200, prepared 300','holiday yes holiday no','prepared 200-250','prepared around 250',"didn't prepare 250"])
def test_uncertain_invalid_data_is_not_applied(text):
 d,e=parse(text,{},TODAY);assert not d and e

def msg(c,text):return post(c,'/intake/messages',dict(revision=c.get('/api/intake').json()['revision'],message=text))
def complete(c,day=None):return msg(c,FULL if not day else FULL.replace('2026-09-01',day))

def test_chat_confirm_csv_analysis_forecast_and_reload(clients):
 c=clients['donor'];before=c.get('/api/analysis').json()['records'];r=complete(c)
 assert r['complete'] and not r['existing_day'];assert c.get('/api/analysis').json()['records']==before
 # A fresh request resumes the durable draft; no client-only state is needed.
 assert c.get('/api/intake').json()['draft']['consumed']==210
 r=msg(c,'consumed 205');saved=post(c,'/intake/save',dict(revision=r['revision'],replace_existing=False));assert saved['saved']['consumed']==205;assert saved['csv_ready'];assert not saved['draft']
 downloaded=c.get('/api/history.csv');assert downloaded.status_code==200
 rows=list(csv.DictReader(io.StringIO(downloaded.text)));row=next(r for r in rows if r['day']=='2026-09-01');assert row['consumed']=='205';assert row['holiday']=='0'
 assert (DATA/'exports/kitchen-1.csv').read_bytes()==downloaded.content
 assert c.get('/api/analysis').json()['records']==before+1
 f=post(c,'/forecast',dict(day=date.today().isoformat(),planned=260,footfall=160,rain_mm=0,event_scale=1,holiday=False));assert f['report']['available'];assert f['report']['records']==before+1
 assert c.post('/api/intake/save',json=dict(revision=r['revision'])).status_code==409
 with Session() as s:assert len(list(s.scalars(select(History).where(History.day=='2026-09-01'))))==1

def test_partial_duplicate_and_revision_guards(clients):
 c=clients['donor'];r=msg(c,'yesterday');assert not r['complete']
 assert c.post('/api/intake/save',json={'revision':r['revision']}).status_code==400
 assert c.post('/api/intake/messages',json={'revision':0,'message':'250'}).status_code==409
 r=complete(c,(date.today()-timedelta(days=1)).isoformat());assert r['existing_day']
 assert c.post('/api/intake/save',json={'revision':r['revision']}).status_code==409
 post(c,'/intake/save',{'revision':r['revision'],'replace_existing':True})
 assert c.get('/api/analysis').json()['records']==70
 r=msg(c,'yesterday');post(c,'/intake/reset',{'revision':r['revision']});assert not c.get('/api/intake').json()['draft']
 assert c.get('/api/analysis').json()['records']==70

def test_other_donors_roles_csrf_and_private_export(clients):
 c=clients['donor'];complete(c)
 for name in ['receiver','driver','admin']:
  assert clients[name].get('/api/intake').status_code==403
  assert clients[name].get('/api/history.csv').status_code==403
 assert c.post('/api/intake/messages',json={'revision':1,'message':'prepared 250'},headers={'X-CSRF':'bad'}).status_code==403
 from fastapi.testclient import TestClient
 from desurplus.api import app
 with TestClient(app) as other:
  assert other.post('/api/register',json={'email':'another@example.org','password':'AnotherPassword123!','name':'Another Kitchen','role':'donor'}).status_code==200
  login=other.post('/api/login',json={'email':'another@example.org','password':'AnotherPassword123!'}).json();other.headers['X-CSRF']=login['csrf']
  assert not other.get('/api/intake').json()['draft'];assert len(list(csv.DictReader(io.StringIO(other.get('/api/history.csv').text))))==0
 assert c.get('/exports/kitchen-1.csv').status_code==404

def test_csv_failure_keeps_record_and_export_recovers(clients,monkeypatch):
 import desurplus.intake as intake
 c=clients['donor'];r=complete(c);real=intake.sync_csv
 def broken(uid):raise OSError('disk full')
 monkeypatch.setattr(intake,'sync_csv',broken);r=post(c,'/intake/save',{'revision':r['revision']});assert r['saved'];assert not r['csv_ready'];assert 'Record saved' in r['csv_warning']
 assert c.get('/api/history.csv').status_code==503
 monkeypatch.setattr(intake,'sync_csv',real);assert '2026-09-01' in c.get('/api/history.csv').text

def test_csv_import_updates_persistent_file(clients):
 c=clients['donor'];day=(date.today()-timedelta(days=90)).isoformat();r=post(c,'/history',[dict(day=day,prepared=10,consumed=5,footfall=6,rain_mm=0,event_scale=1,holiday=False)]);assert r['csv_ready'];assert day in (DATA/'exports/kitchen-1.csv').read_text()
