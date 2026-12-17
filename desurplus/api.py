import asyncio,base64,csv,hashlib,hmac,io,json,os,secrets,time
from contextlib import asynccontextmanager
from datetime import date,datetime,timezone,timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
from fastapi import FastAPI,Request,Response,HTTPException,Depends,WebSocket,WebSocketDisconnect
from fastapi.responses import FileResponse,StreamingResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel,Field,ConfigDict,model_validator
from sqlalchemy import select,delete,func,text
from PIL import Image,UnidentifiedImageError
import qrcode
from .models import *
from .policy import screening,NOTICE
from .forecast import predict
from .optimize import allocate,fleet,compatible,intake_used,km,diet_matches,tags

class Input(BaseModel):model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
class Credentials(Input):email:str=Field(max_length=200);password:str=Field(min_length=12,max_length=128)
class Registration(Credentials):
 name:str=Field(min_length=2,max_length=120)
 role:Literal['donor','receiver','driver']
class Profile(Input):
 address:str=Field(max_length=300);lat:float=Field(ge=-90,le=90);lng:float=Field(ge=-180,le=180)
 capacity:int=Field(ge=1,le=10000);open:bool;cold:bool;hot:bool;immediate:bool
 vehicle:str=Field(max_length=100);closing_hour:int=Field(ge=0,le=23);timezone:str=Field(max_length=80)
class Historical(Input):
 day:date;prepared:int=Field(ge=0,le=100000);consumed:int=Field(ge=0,le=100000);footfall:int=Field(ge=0,le=100000)
 rain_mm:float=Field(ge=0,le=1000);event_scale:float=Field(ge=0,le=10);holiday:bool=False
 @model_validator(mode='after')
 def check(self):
  if self.consumed>self.prepared:raise ValueError('History must be past daily totals; consumption cannot exceed preparation.')
  return self
class PredictInput(Input):
 day:date;planned:int=Field(ge=1,le=100000);footfall:int=Field(ge=0,le=100000)
 rain_mm:float=Field(ge=0,le=1000);event_scale:float=Field(ge=0,le=10);holiday:bool=False
class FoodInput(Input):
 diet:Literal['veg','non-veg','mixed','unknown']='unknown'
 title:str=Field(min_length=2,max_length=120);category:Literal['cooked','raw','bakery','packaged']
 meals:int=Field(ge=1,le=10000);allergens:str=Field(max_length=300)
 prepared_at:float;declared_until:float
 storage:Literal['ambient','hot','chilled'];temperature:float=Field(ge=-30,le=120);ambient_c:float=Field(ge=-20,le=60);ambient_minutes:int=Field(ge=0,le=10000)
 packaged:bool;handling_known:bool;lat:float=Field(ge=-90,le=90);lng:float=Field(ge=-180,le=180)
 forecast_id:int|None=Field(default=None,ge=1)
class NeedInput(Input):
 accepted_diet:Literal['any','veg','non-veg','mixed']='any'
 meals:int=Field(ge=1,le=10000);category:Literal['any','cooked','raw','bakery','packaged'];excluded:str=Field(max_length=300)
 urgency:int=Field(ge=1,le=3);deadline:float
class Inspection(Input):approved:bool;findings:str=Field(min_length=10,max_length=1000)
class PlanInput(Input):roads:bool=False
class Position(Input):lat:float=Field(ge=-90,le=90);lng:float=Field(ge=-180,le=180)
class Handoff(Input):
 token:str=Field(min_length=20,max_length=300);temperature:float=Field(ge=-30,le=120);inspection:str=Field(min_length=10,max_length=1000);photo:str=Field(max_length=3000000)
class Receipt(Input):accepted:int=Field(ge=0,le=10000);inspection:str=Field(min_length=10,max_length=1000)
class Reason(Input):reason:str=Field(min_length=10,max_length=1000)
class IntakeRevision(Input):revision:int=Field(ge=0)
class IntakeMessage(IntakeRevision):message:str=Field(min_length=1,max_length=800)
class IntakeSave(IntakeRevision):replace_existing:bool=False

def password(raw,salt=None):
 salt=salt or secrets.token_hex(16)
 return salt+':'+hashlib.scrypt(raw.encode(),salt=salt.encode(),n=16384,r=8,p=1).hex()
def verify(raw,hashed):return hmac.compare_digest(password(raw,hashed.split(':')[0]),hashed)
def deny(code,detail):raise HTTPException(code,detail)
def current(req:Request):
 token=req.cookies.get('ds_session','');key=hashlib.sha256(token.encode()).hexdigest()
 with Session() as s:
  auth=s.get(Login,key)
  if not auth or auth.expires<time.time():deny(401,'Sign in required.')
  u=s.get(User,auth.user_id)
  if req.method not in ('GET','HEAD') and not hmac.compare_digest(req.headers.get('X-CSRF',''),auth.csrf):deny(403,'CSRF token missing or invalid.')
  return u

def role(u,*roles):
 if u.role not in roles:deny(403,'This role cannot perform that action.')
def active(u):
 if not u.verified:deny(403,'Administrator verification required.')
def visible(u,sh):return u.role=='admin' or u.id in (sh.donor_id,sh.receiver_id,sh.driver_id)
def shipment(s,u,sid):
 sh=s.get(Shipment,sid)
 if not sh:deny(404,'Shipment not found.')
 if not visible(u,sh):deny(403,'Not a participant in this shipment.')
 return sh

def closer_reassignments(s,report):
 """Try at most three untouched dropped jobs; commit only a feasible improvement."""
 changes=[]
 for sid in report.get('dropped',[])[:3]:
  sh=s.get(Shipment,sid)
  if sh.status not in ('allocated','assigned'):continue
  if (transfer:=s.get(HubTransfer,sh.id)) and transfer.mode=='hub':continue
  b=s.get(Batch,sh.batch_id);original=s.get(Demand,sh.demand_id);old_receiver=s.get(User,sh.receiver_id)
  candidates=[]
  for d in s.scalars(select(Demand).where(Demand.id!=original.id,Demand.remaining>=sh.meals,Demand.deadline>time.time())):
   r=s.get(User,d.receiver_id)
   if compatible(b,d,r,time.time(),s) and km(b,r)<km(b,old_receiver) and intake_used(s,r.id)+sh.meals<=r.capacity:candidates.append((km(b,r),d,r))
  for _,d,r in sorted(candidates,key=lambda row:row[0])[:2]:
   save=s.begin_nested();old_did=sh.demand_id;old_rid=sh.receiver_id
   original.remaining+=sh.meals;d.remaining-=sh.meals;sh.demand_id=d.id;sh.receiver_id=r.id;sh.driver_id=None;sh.status='allocated';s.flush()
   retry=fleet(s,False)
   if retry['feasible'] and sid not in retry['dropped'] and len(retry['dropped'])<len(report['dropped']):
    sh.pickup_token=secrets.token_urlsafe(32);sh.drop_token=secrets.token_urlsafe(32)
    # System actor is the donor whose reservation is being rerouted; event identifies automation.
    custody(s,sh,sh.donor_id,'automatic_reassignment',dict(system=True,previous_demand_id=old_did,previous_receiver_id=old_rid,new_demand_id=d.id,new_receiver_id=r.id))
    for uid in {old_rid,r.id,sh.donor_id}:notify(s,uid,f'reassign:{sid}:{d.id}:{uid}',f'Shipment #{sid} automatically reassigned to a closer compatible receiver before pickup; review updated QR and route.')
    save.commit();changes.append(dict(shipment_id=sid,receiver_id=r.id));report=retry;break
   save.rollback()
 report['automatic_reassignments']=changes
 return report

def apply_plan(s,roads=False):
 report=fleet(s,roads)
 if report.get('feasible') and report.get('dropped'):report=closer_reassignments(s,report)
 if report['feasible']:
  for sh in s.scalars(select(Shipment).where(Shipment.status.in_(['allocated','assigned']))):sh.driver_id=None;sh.status='allocated'
  for route in report['routes']:
   for stop in route['stops']:
    sh=s.get(Shipment,stop['shipment_id']);old=sh.driver_id;sh.driver_id=route['driver_id']
    if sh.status=='allocated':sh.status='assigned'
    if old!=sh.driver_id:notify(s,sh.driver_id,f"assign:{sh.id}:{sh.driver_id}",f"Shipment #{sh.id}: {sh.meals} meals assigned. Review route before pickup.")
  for sid in report['dropped']:
   for admin in s.scalars(select(User).where(User.role=='admin')):notify(s,admin.id,f'dropped:{sid}',f'Shipment #{sid} cannot currently meet route constraints. Replan with a closer receiver or cancel/reallocate.')
 else:
  for admin in s.scalars(select(User).where(User.role=='admin')):notify(s,admin.id,'route-failure:'+str(int(time.time()/300)),report['reason'])
 s.add(Plan(report=report));s.flush()
 # Bounded retention; plans are transient recommendations, custody records persist.
 ids=list(s.scalars(select(Plan.id).order_by(Plan.id.desc()).offset(50)))
 if ids:s.execute(delete(Plan).where(Plan.id.in_(ids)))
 return report

def snapshot(s,u):
 sh=[x for x in s.scalars(select(Shipment).order_by(Shipment.id.desc())) if visible(u,x)]
 batches=list(s.scalars(select(Batch).where(Batch.donor_id==u.id))) if u.role=='donor' else list(s.scalars(select(Batch))) if u.role=='admin' else [s.get(Batch,i) for i in sorted({x.batch_id for x in sh})]
 demands=list(s.scalars(select(Demand).where(Demand.receiver_id==u.id))) if u.role=='receiver' else list(s.scalars(select(Demand))) if u.role=='admin' else []
 results=[]
 for x in sh:
  b=s.get(Batch,x.batch_id);r=s.get(User,x.receiver_id);d=s.get(User,x.driver_id) if x.driver_id else None
  results.append({**public(x,('pickup_token','drop_token')), 'title':b.title,'receiver':r.name,'address':r.address,'driver':d.name if d else None,'deadline':min(screening(b)['deadline'],s.get(Demand,x.demand_id).deadline),'hub_transfer':({**public(t),'inspection':{k:v for k,v in t.inspection.items() if k!='arrival_token'}} if (t:=s.get(HubTransfer,x.id)) else None),'position':dict(lat=d.lat,lng=d.lng,at=d.location_at) if d and d.location_at else None})
 plan=s.scalars(select(Plan).order_by(Plan.id.desc())).first();report=plan.report.copy() if plan else None
 if report:
  report['routes']=[r for r in report['routes'] if u.role=='admin' or r['driver_id']==u.id or any(st['shipment_id'] in {x.id for x in sh} for st in r['stops'])]
  # Non-admins only see their own stops, not unrelated locations on the same van.
  if u.role not in ('admin','driver'):report['routes']=[{**r,'start':None,'stops':[st for st in r['stops'] if st['shipment_id'] in {x.id for x in sh}]} for r in report['routes']]
  report['dropped']=[sid for sid in report.get('dropped',[]) if sid in {x.id for x in sh}]
  report['automatic_reassignments']=[a for a in report.get('automatic_reassignments',[]) if a['shipment_id'] in {x.id for x in sh}]
 people=[public(p,('password','email')) for p in s.scalars(select(User))] if u.role=='admin' else []
 return dict(user=public(u,('password',)),batches=[{**public(b),'screening':screening(b)} for b in batches],demands=[{**public(d),'accepted_diet':p.diet if (p:=s.get(DemandPreference,d.id)) else 'any'} for d in demands],shipments=results,plan=report,people=people,alerts=[public(a) for a in s.scalars(select(Alert).where(Alert.user_id==u.id).order_by(Alert.id.desc()).limit(50))],forecasts=[public(f) for f in s.scalars(select(Forecast).where(Forecast.donor_id==u.id).order_by(Forecast.id.desc()).limit(10))] if u.role=='donor' else [],analytics=dict(accepted_meals=sum(x.accepted or 0 for x in sh if x.status=='received'),active=sum(x.status not in ('received','cancelled') for x in sh),rescues=len(sh)),at=time.time(),notice=NOTICE)

def worker_tick():
 with transaction() as s:
  at=datetime.now(timezone.utc)
  for u in s.scalars(select(User).where(User.role=='donor',User.open==True)):
   local=at.astimezone(ZoneInfo(u.timezone));closing=local.replace(hour=u.closing_hour,minute=0,second=0,microsecond=0)
   if closing<=local:closing+=timedelta(days=1)
   remaining=(closing-local).total_seconds()
   if not 0<remaining<=3*3600:continue
   day=local.date().isoformat();prior=list(s.scalars(select(History).where(History.donor_id==u.id).order_by(History.day)))
   if not prior:continue
   key=f'forecast:{u.id}:{day}'
   if s.scalar(select(Alert).where(Alert.key==key)):continue
   recent=prior[-7:];planned=round(sum(h.prepared for h in recent)/len(recent));footfall=round(sum(h.footfall for h in recent)/len(recent))
   report=predict(prior,day,planned,footfall,0,1,False)
   key=f'forecast:{u.id}:{day}'
   if report['available'] and not s.scalar(select(Alert).where(Alert.key==key)):
    report['automatic_assumptions']='Recent preparation/footfall averages, no rain/event/holiday assumptions. Review before confirmation.'
    s.add(Forecast(donor_id=u.id,day=day,planned=planned,report=report))
    notify(s,u.id,key,f"Closing within 3 hours: estimated surplus {report['low']}-{report['high']} meals. Confirm actual quantity; nothing is donated automatically.")
  for sh in s.scalars(select(Shipment).where(Shipment.status.notin_(['received','cancelled']))):
   b=s.get(Batch,sh.batch_id);d=s.get(Demand,sh.demand_id)
   if b.policy.get('telemetry_required') and not b.policy.get('telemetry') and time.time()-b.policy.get('telemetry_started_at',0)<60:continue
   if screening(b)['blocked']:
    b.status='blocked';b.remaining=0;sh.status='cancelled';d.remaining+=sh.meals
    transfer=s.get(HubTransfer,sh.id)
    if transfer:transfer.stage='blocked'
    custody(s,sh,sh.donor_id,'automatic_handling_block',dict(system=True,reasons=screening(b)['reasons']))
    for uid in ({sh.donor_id,sh.receiver_id,sh.driver_id}|set(s.scalars(select(User.id).where(User.role=='admin'))))-{None}:notify(s,uid,f'handling-block:{sh.id}',f'Critical: shipment #{sh.id} cancelled because handling screening blocks this batch. Do not serve or dispatch.')
    continue
   mins=int((min(screening(b)['deadline'],d.deadline)-time.time())/60)
   if mins<=30:
    for uid in {sh.donor_id,sh.receiver_id,sh.driver_id}-{None}:notify(s,uid,f'expiry:{sh.id}',f'Shipment #{sh.id}: {mins} minutes to handling deadline. Inspect/replan; reject unsuitable food.')
async def background():
 while True:
  try:await asyncio.to_thread(worker_tick)
  except Exception:
   import logging;logging.exception('Scheduled forecast worker failed')
  await asyncio.sleep(60)
async def safety_background():
 while True:
  try:
   from .operations import safety_tick
   await asyncio.to_thread(safety_tick)
  except Exception:
   import logging;logging.exception('Handling watchdog failed')
  await asyncio.sleep(1.5)
@asynccontextmanager
async def lifespan(app):
 init();safety_task=asyncio.create_task(safety_background());task=asyncio.create_task(background())
 yield
 task.cancel();safety_task.cancel()
 try:await safety_task
 except asyncio.CancelledError:pass
 try:await task
 except asyncio.CancelledError:pass
app=FastAPI(title='ANNAPURNA',version='2.0.0',lifespan=lifespan,docs_url=None,redoc_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=os.getenv('ALLOWED_HOSTS','localhost,127.0.0.1').split(','))
@app.middleware('http')
async def limits(req,call_next):
 if req.method in ('POST','PUT','PATCH'):
  # Enforce a real streamed limit, not only a client-supplied Content-Length.
  size=0;parts=[]
  async for chunk in req.stream():
   size+=len(chunk)
   if size>3500000:return JSONResponse({'detail':'Request too large.'},413)
   parts.append(chunk)
  req._body=b''.join(parts)
 resp=await call_next(req)
 resp.headers['X-Content-Type-Options']='nosniff';resp.headers['Referrer-Policy']='strict-origin-when-cross-origin'
 resp.headers['Cache-Control']='private, max-age=604800' if req.url.path.startswith('/api/map-tiles/') and resp.status_code==200 else 'no-store'
 resp.headers['Content-Security-Policy']="default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; style-src 'self'; script-src 'self'; connect-src 'self' https://api.open-meteo.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
 return resp
@app.post('/api/register')
def register(d:Registration):
 with transaction() as s:
  email=d.email.strip().lower()
  if '@' not in email:deny(400,'Enter an email address.')
  if s.scalar(select(User).where(User.email==email)):deny(409,'Email already registered.')
  s.add(User(email=email,name=d.name,password=password(d.password),role=d.role,verified=d.role=='donor'))
 return {'ok':True}
@app.post('/api/login')
def login(d:Credentials,req:Request,response:Response):
 key=hashlib.sha256(((req.client.host if req.client else '')+d.email.lower()).encode()).hexdigest()
 with transaction() as s:
  attempt=s.get(Attempt,key);at=time.time()
  if attempt and attempt.at>at-600 and attempt.count>=10:deny(429,'Too many attempts. Wait ten minutes.')
  if not attempt:attempt=Attempt(key=key,at=at,count=0);s.add(attempt)
  if attempt.at<at-600:attempt.at=at;attempt.count=0
  attempt.count+=1
  u=s.scalar(select(User).where(User.email==d.email.strip().lower()))
  if not u and d.email.lower().endswith('@annapurna.local'):u=s.scalar(select(User).where(User.email==d.email.strip().lower().replace('@annapurna.local','@desurplus.local')))
  ok=bool(u and verify(d.password,u.password))
  if ok:
   attempt.count=0;token=secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(32)
   s.execute(delete(Login).where(Login.expires<at));s.add(Login(token=hashlib.sha256(token.encode()).hexdigest(),user_id=u.id,csrf=csrf,expires=at+8*3600))
   response.set_cookie('ds_session',token,httponly=True,samesite='strict',secure=os.getenv('COOKIE_SECURE')=='1',max_age=8*3600)
 if not ok:deny(401,'Invalid email or password.')
 return dict(user=public(u,('password',)),csrf=csrf)
@app.get('/api/session')
def session(req:Request,u=Depends(current)):
 with Session() as s:a=s.get(Login,hashlib.sha256(req.cookies['ds_session'].encode()).hexdigest());return dict(user=public(u,('password',)),csrf=a.csrf)
@app.post('/api/logout')
def logout(req:Request,response:Response,u=Depends(current)):
 with transaction() as s:s.execute(delete(Login).where(Login.token==hashlib.sha256(req.cookies['ds_session'].encode()).hexdigest()))
 response.delete_cookie('ds_session');return {'ok':True}
@app.get('/api/state')
def state(u=Depends(current)):
 with Session() as s:return snapshot(s,u)
@app.put('/api/profile')
def profile(d:Profile,u=Depends(current)):
 try:ZoneInfo(d.timezone)
 except ZoneInfoNotFoundError:deny(400,'Unknown IANA timezone.')
 with transaction() as s:
  p=s.get(User,u.id)
  # Capacity cannot be lowered below outstanding commitments.
  if u.role=='driver':used=sum(x.meals for x in s.scalars(select(Shipment).where(Shipment.driver_id==u.id,Shipment.status=='picked_up')))
  elif u.role=='receiver':used=intake_used(s,u.id)
  else:used=0
  if d.capacity<used:deny(409,'Capacity is below current commitments.')
  if not d.open and u.role=='driver' and used:deny(409,'Cannot go offline with onboard shipments.')
  for k,v in d.model_dump().items():setattr(p,k,v)
 return {'ok':True}
@app.post('/api/people/{uid}/verify')
def verify_user(uid:int,u=Depends(current)):
 role(u,'admin')
 with transaction() as s:
  p=s.get(User,uid)
  if not p:deny(404,'User not found.')
  p.verified=True
 return {'ok':True}
@app.post('/api/history')
def history(rows:list[Historical],u=Depends(current)):
 role(u,'donor')
 if not 1<=len(rows)<=730:deny(400,'Import between 1 and 730 daily rows.')
 days=[r.day.isoformat() for r in rows]
 if len(days)!=len(set(days)):deny(400,'Duplicate days in import.')
 if any(r.day>=datetime.now(ZoneInfo(u.timezone)).date() for r in rows):deny(400,'Only completed past days can be recorded, using your kitchen timezone.')
 with transaction() as s:
  for d in rows:
   old=s.scalar(select(History).where(History.donor_id==u.id,History.day==d.day.isoformat()))
   if old:s.delete(old)
   s.add(History(donor_id=u.id,**{**d.model_dump(),'day':d.day.isoformat()}))
 return {'imported':len(rows),'notice':'Use one daily aggregate per kitchen; duplicates replace that day.',**csv_status(u.id)}
@app.get('/api/history.csv')
def export_history(u=Depends(current)):
 role(u,'donor')
 from .intake import sync_csv
 try:content=sync_csv(u.id)
 except OSError:deny(503,'Kitchen history is retained, but CSV storage is unavailable. Retry after checking disk space.')
 return Response(content,media_type='text/csv',headers={'Content-Disposition':'attachment; filename=kitchen-history.csv'})

def csv_status(uid):
 from .intake import sync_csv
 try:sync_csv(uid);return dict(csv_ready=True)
 except OSError:return dict(csv_ready=False,csv_warning='Record saved to history, but CSV could not be written. Check disk space, then retry Download CSV; no re-entry is needed.')

def intake_state(s,u):
 from .intake import WELCOME,next_field
 c=s.get(IntakeConversation,u.id);draft=c.draft if c else {};existing=s.scalar(select(History).where(History.donor_id==u.id,History.day==draft.get('day')))
 return dict(draft=draft,messages=c.messages if c and c.messages else [dict(role='assistant',text=WELCOME)],revision=c.revision if c else 0,next_field=next_field(draft),complete=next_field(draft) is None,existing_day=existing is not None,timezone=u.timezone)
def intake_locked(s,u,revision):
 c=s.get(IntakeConversation,u.id)
 if not c:c=IntakeConversation(donor_id=u.id,draft={},messages=[],revision=0);s.add(c)
 if c.revision!=revision:deny(409,'This conversation changed in another tab. Refresh the conversation before continuing.')
 return c
def intake_append(c,entries):
 from .intake import WELCOME
 c.messages=((c.messages or [dict(role='assistant',text=WELCOME)])+entries)[-80:];c.revision+=1;c.updated=time.time()
@app.get('/api/intake')
def get_intake(u=Depends(current)):
 role(u,'donor')
 with Session() as s:return intake_state(s,u)
@app.post('/api/intake/messages')
def intake_message(d:IntakeMessage,u=Depends(current)):
 role(u,'donor')
 from .intake import parse,reply
 if not d.message.strip():deny(400,'Please type a message.')
 with transaction() as s:
  c=intake_locked(s,u,d.revision);updates,errors=parse(d.message,c.draft,datetime.now(ZoneInfo(u.timezone)).date());c.draft={**c.draft,**updates}
  intake_append(c,[dict(role='user',text=d.message.strip()),dict(role='assistant',text=reply(c.draft,updates,errors))]);s.flush();result=intake_state(s,u)
 return {**result,'validation_errors':errors}
@app.post('/api/intake/reset')
def reset_intake(d:IntakeRevision,u=Depends(current)):
 role(u,'donor')
 from .intake import WELCOME
 with transaction() as s:
  c=intake_locked(s,u,d.revision);c.draft={};c.messages=[dict(role='assistant',text=WELCOME)];c.revision+=1;c.updated=time.time();s.flush();return intake_state(s,u)
@app.post('/api/intake/save')
def save_intake(d:IntakeSave,u=Depends(current)):
 role(u,'donor')
 from .intake import next_field,QUESTIONS
 with transaction() as s:
  c=intake_locked(s,u,d.revision)
  if next_field(c.draft) is not None:deny(400,'Complete all seven fields before saving.')
  row=Historical.model_validate(c.draft)
  if row.day>=datetime.now(ZoneInfo(u.timezone)).date():deny(400,'Only completed past days can be saved.')
  old=s.scalar(select(History).where(History.donor_id==u.id,History.day==row.day.isoformat()))
  if old and not d.replace_existing:deny(409,'A record already exists for this date. Explicitly confirm replacement, or correct the date in chat.')
  values={**row.model_dump(),'day':row.day.isoformat()}
  if old:
   for k,v in values.items():setattr(old,k,v)
   old.synthetic=False
  else:s.add(History(donor_id=u.id,**values))
  c.draft={};intake_append(c,[dict(role='assistant',text=f"Saved kitchen actuals for {row.day.isoformat()}. These values are now available to forecasting and analysis. "+QUESTIONS['day'])]);s.flush();result=intake_state(s,u)
 return {**result,'saved':values,**csv_status(u.id)}
@app.post('/api/forecast')
def forecast(d:PredictInput,u=Depends(current)):
 role(u,'donor')
 if d.day<datetime.now(ZoneInfo(u.timezone)).date():deny(400,'Forecast today or a future day.')
 with transaction() as s:
  report=predict(list(s.scalars(select(History).where(History.donor_id==u.id))),d.day.isoformat(),d.planned,d.footfall,d.rain_mm,d.event_scale,d.holiday)
  f=Forecast(donor_id=u.id,day=d.day.isoformat(),planned=d.planned,report=report);s.add(f);s.flush()
  return public(f)
@app.get('/api/weather')
def weather(lat:float,lng:float,u=Depends(current)):
 if not(-90<=lat<=90 and -180<=lng<=180):deny(400,'Invalid coordinates.')
 if os.getenv('ALLOW_PUBLIC_WEATHER')!='1':deny(409,'Public weather disabled. Enter forecast rain manually, or enable the non-commercial Open-Meteo adapter.')
 from urllib.request import urlopen
 try:
  import httpx
  r=httpx.get('https://api.open-meteo.com/v1/forecast',params=dict(latitude=lat,longitude=lng,daily='precipitation_sum',forecast_days=1,timezone='UTC'),timeout=20,follow_redirects=True)
  r.raise_for_status();data=r.json()
  return dict(rain_mm=data['daily']['precipitation_sum'][0],day=data['daily']['time'][0],source='Open-Meteo, CC BY 4.0; non-commercial free endpoint. UTC day.')
 except Exception:deny(503,'Weather service unavailable. Enter rain manually.')
@app.post('/api/batches')
def food(d:FoodInput,u=Depends(current)):
 role(u,'donor')
 if d.declared_until<=d.prepared_at:deny(400,'Deadline must follow preparation.')
 with transaction() as s:
  if d.forecast_id:
   f=s.get(Forecast,d.forecast_id)
   if not f or f.donor_id!=u.id:deny(403,'Not your forecast.')
   if f.confirmed:deny(409,'Forecast already confirmed.')
   if not f.report.get('available') or f.day!=datetime.now(ZoneInfo(u.timezone)).date().isoformat():deny(409,'Only an available forecast for today can be confirmed.')
   f.confirmed=True
  b=Batch(donor_id=u.id,remaining=d.meals,deadline=d.declared_until,policy={'diet':d.diet},**d.model_dump(exclude={'diet'}));check=screening(b)
  if check['blocked']:deny(409,'Listing blocked: '+' '.join(check['reasons']))
  b.deadline=check['deadline'];b.policy={**check,'diet':d.diet};b.status='pending';s.add(b);s.flush();return public(b)
@app.post('/api/batches/{bid}/review')
def review(bid:int,d:Inspection,u=Depends(current)):
 role(u,'admin')
 with transaction() as s:
  b=s.get(Batch,bid)
  if not b:deny(404,'Batch not found.')
  if b.status not in ('pending','blocked'):deny(409,'Batch already reviewed.')
  if d.approved and screening(b)['blocked']:deny(409,'Current screening blocks approval.')
  b.status='approved' if d.approved else 'rejected';b.policy={**b.policy,**screening(b),'reviewer':u.id,'reviewed_at':time.time(),'findings':d.findings}
 return {'ok':True}
@app.post('/api/demands')
def need(d:NeedInput,u=Depends(current)):
 role(u,'receiver');active(u)
 if d.deadline<=time.time() or d.deadline>time.time()+7*86400:deny(400,'Receiving deadline must be within the next seven days.')
 with transaction() as s:
  n=Demand(receiver_id=u.id,remaining=d.meals,**d.model_dump(exclude={'accepted_diet'}));s.add(n);s.flush();s.add(DemandPreference(demand_id=n.id,diet=d.accepted_diet));return {**public(n),'accepted_diet':d.accepted_diet}
@app.post('/api/allocate')
def allocations(u=Depends(current)):
 role(u,'admin')
 with transaction() as s:
  report=allocate(s)
  for a in report['allocations']:
   b=s.get(Batch,a['batch_id']);d=s.get(Demand,a['demand_id']);b.remaining-=a['meals'];d.remaining-=a['meals']
   sh=Shipment(**a,donor_id=b.donor_id,receiver_id=d.receiver_id,pickup_token=secrets.token_urlsafe(32),drop_token=secrets.token_urlsafe(32));s.add(sh);s.flush();custody(s,sh,u.id,'allocated',dict(meals=sh.meals))
   for uid in (sh.donor_id,sh.receiver_id):notify(s,uid,f'allocation:{sh.id}:{uid}',f'Shipment #{sh.id}: {sh.meals} meals reserved.')
   a['shipment_id']=sh.id
  return report
@app.post('/api/routes')
def routes(d:PlanInput,u=Depends(current)):
 role(u,'admin')
 with transaction() as s:return apply_plan(s,d.roads)
@app.post('/api/location')
def location(d:Position,u=Depends(current)):
 role(u,'driver');active(u)
 with transaction() as s:
  p=s.get(User,u.id)
  if p.location_at>time.time()-15:deny(429,'Share location at most once every 15 seconds.')
  p.lat=d.lat;p.lng=d.lng;p.location_at=time.time();s.flush();report=apply_plan(s,False)
 return dict(ok=True,plan=report)

def save_photo(raw,s):
 try:
  if raw.startswith('data:'):raw=raw.split(',',1)[1]
  data=base64.b64decode(raw,validate=True)
  if len(data)>2000000:raise ValueError()
  Image.MAX_IMAGE_PIXELS=12000000
  with Image.open(io.BytesIO(data)) as im:
   if im.width*im.height>12000000:raise ValueError()
   im.load();im.thumbnail((1600,1600));out=io.BytesIO();im.convert('RGB').save(out,'JPEG',quality=82)
  data=out.getvalue();name=hashlib.sha256(data).hexdigest()+'.jpg'
  if not s.get(Evidence,name):
   used=s.scalar(select(func.coalesce(func.sum(func.length(Evidence.data)),0)))
   if used+len(data)>64*1024*1024:raise ValueError('Evidence storage limit reached; contact administrator.')
   s.add(Evidence(name=name,data=data))
  return name
 except Exception:deny(400,'Upload a valid food inspection photo, at most 2 MB and 12 megapixels.')
@app.get('/api/shipments/{sid}/qr/{kind}')
def qr(sid:int,kind:Literal['pickup','dropoff'],u=Depends(current)):
 with Session() as s:
  sh=shipment(s,u,sid)
  transfer=s.get(HubTransfer,sid)
  allowed=(-1 if transfer and transfer.mode=='hub' and transfer.stage in ('cleared','departed') else sh.donor_id) if kind=='pickup' else sh.receiver_id
  if u.id!=allowed and u.role!='admin':deny(403,'Only the handoff organization can display this QR.')
  token=sh.pickup_token if kind=='pickup' else sh.drop_token
  out=io.BytesIO();qrcode.make(json.dumps(dict(shipment_id=sid,kind=kind,token=token))).save(out,format='PNG');return Response(out.getvalue(),media_type='image/png')
@app.get('/api/shipments/{sid}/handoff-code/{kind}')
def code(sid:int,kind:Literal['pickup','dropoff'],u=Depends(current)):
 with Session() as s:
  sh=shipment(s,u,sid)
  transfer=s.get(HubTransfer,sid)
  allowed=(-1 if transfer and transfer.mode=='hub' and transfer.stage in ('cleared','departed') else sh.donor_id) if kind=='pickup' else sh.receiver_id
  if u.role!='admin' and u.id!=allowed:deny(403,'Only the handoff organization can share this code.')
  return dict(shipment_id=sid,kind=kind,token=sh.pickup_token if kind=='pickup' else sh.drop_token)
@app.post('/api/shipments/{sid}/handoff/{action}')
def handoff(sid:int,action:Literal['pickup','dropoff'],d:Handoff,u=Depends(current)):
 role(u,'driver');active(u)
 with transaction() as s:
  sh=shipment(s,u,sid)
  if sh.driver_id!=u.id:deny(403,'Not the assigned driver.')
  expected='assigned' if action=='pickup' else 'picked_up'
  if sh.status!=expected:deny(409,'Invalid or replayed handoff transition.')
  if not hmac.compare_digest(d.token,sh.pickup_token if action=='pickup' else sh.drop_token):deny(403,'Wrong handoff QR/code.')
  b=s.get(Batch,sh.batch_id)
  transfer=s.get(HubTransfer,sh.id)
  if action=='dropoff' and transfer and transfer.mode=='hub' and transfer.stage!='departed':deny(409,'Hub arrival, physical inspection and second-leg pickup must be completed first.')
  if action=='pickup' and transfer and transfer.mode=='hub' and transfer.stage=='cleared':transfer.stage='departed'
  if screening(b)['blocked']:deny(409,'Batch blocked. Do not continue handoff; contact coordinator.')
  receiving=s.get(User,sh.receiver_id);need=s.get(Demand,sh.demand_id)
  if not receiving.open or not receiving.verified or not diet_matches(s,b,need) or bool(tags(b.allergens)&tags(need.excluded)):deny(409,'Receiving organization is unavailable or dietary/allergen requirements no longer match.')
  if action=='pickup':
   onboard=sum(x.meals for x in s.scalars(select(Shipment).where(Shipment.driver_id==u.id,Shipment.status=='picked_up')))
   if onboard+sh.meals>u.capacity:deny(409,'Actual onboard vehicle capacity exceeded.')
  if (b.storage=='hot' and d.temperature<60) or (b.storage=='chilled' and d.temperature>5):deny(409,'Declared handoff temperature fails screening. Report/cancel; do not continue positive handoff.')
  photo=save_photo(d.photo,s);sh.status='picked_up' if action=='pickup' else 'delivered'
  custody(s,sh,u.id,action,dict(inspection=d.inspection,temperature=d.temperature,photo=photo,screening=screening(b)));s.flush();apply_plan(s)
 return {'ok':True}
@app.post('/api/shipments/{sid}/receipt')
def receipt(sid:int,d:Receipt,u=Depends(current)):
 role(u,'receiver')
 with transaction() as s:
  sh=shipment(s,u,sid)
  if sh.receiver_id!=u.id or sh.status!='delivered':deny(409,'Only the receiving organization can acknowledge a delivered shipment.')
  if d.accepted>sh.meals:deny(400,'Accepted meals exceed shipment.')
  if d.accepted and (screening(s.get(Batch,sh.batch_id))['blocked'] or s.get(Demand,sh.demand_id).deadline<=time.time()):deny(409,'Expired/blocked food requires zero acceptance.')
  sh.accepted=d.accepted;sh.status='received';s.get(Demand,sh.demand_id).remaining+=sh.meals-d.accepted;custody(s,sh,u.id,'receipt',d.model_dump())
 return {'ok':True}
@app.post('/api/shipments/{sid}/cancel')
def cancel(sid:int,d:Reason,u=Depends(current)):
 with transaction() as s:
  sh=shipment(s,u,sid)
  if sh.status in ('received','cancelled'):deny(409,'Shipment already closed.')
  sh.status='cancelled';s.get(Demand,sh.demand_id).remaining+=sh.meals
  # Allocated food never re-enters supply after a cancelled handoff.
  custody(s,sh,u.id,'cancel',d.model_dump());s.flush();apply_plan(s)
 return {'ok':True}
@app.get('/api/shipments/{sid}/custody')
def audit(sid:int,u=Depends(current)):
 with Session() as s:
  shipment(s,u,sid);events=list(s.scalars(select(Custody).where(Custody.shipment_id==sid).order_by(Custody.id)));prev='0'*64;valid=True
  for e in events:
   valid=valid and e.previous==prev and e.digest==chain_digest(e.shipment_id,e.actor_id,e.action,e.at,e.details,e.previous);prev=e.digest
  return dict(events=[public(e) for e in events],hash_chain_valid=valid,notice='Append-only application flow with tamper-evident hashes; database administrators can rewrite data. Not immutable storage.')
@app.get('/api/evidence/{name}')
def evidence(name:str,u=Depends(current)):
 if not __import__('re').fullmatch(r'[a-f0-9]{64}\.jpg',name):deny(404,'Not found.')
 with Session() as s:
  matches=list(s.scalars(select(Custody)))
  if not any(e.details.get('photo')==name and visible(u,s.get(Shipment,e.shipment_id)) for e in matches):deny(403,'Evidence unavailable to this account.')
  stored=s.get(Evidence,name)
  if stored:return Response(content=stored.data,media_type='image/jpeg',headers={'Cache-Control':'private, no-store'})
 path=DATA/'evidence'/name
 if not path.is_file():deny(404,'Evidence missing.')
 return FileResponse(path)
@app.websocket('/ws')
async def ws(sock:WebSocket):
 # Cookie-authenticated, same-origin read-only stream; session rechecked every tick.
 host=sock.headers.get('host','');origin=sock.headers.get('origin','')
 if origin not in ('http://'+host,'https://'+host):await sock.close(code=1008);return
 await sock.accept()
 try:
  while True:
   with Session() as s:
    auth=s.get(Login,hashlib.sha256(sock.cookies.get('ds_session','').encode()).hexdigest())
    if not auth or auth.expires<time.time():await sock.close(code=1008);return
    u=s.get(User,auth.user_id);payload=snapshot(s,u)
   await sock.send_json(payload);await asyncio.sleep(3)
 except (WebSocketDisconnect,RuntimeError):pass
@app.get('/health')
def health():
 with Session() as s:s.execute(text('SELECT 1'))
 return {'status':'ok','product':'ANNAPURNA'}
app.mount('/static',StaticFiles(directory=Path(__file__).parent/'static'),name='static')
@app.get('/')
def index():return FileResponse(Path(__file__).parent/'static'/'index.html')

@app.get('/api/receivers/nearby')
def nearby(lat:float,lng:float,radius_km:float=10,u=Depends(current)):
 role(u,'donor','admin')
 if not(-90<=lat<=90 and -180<=lng<=180 and 0<radius_km<=50):deny(400,'Invalid search coordinates or radius (max 50 km).')
 from sqlalchemy import text
 with Session() as s:
  if engine.dialect.name=='postgresql':
   ids=list(s.scalars(text("SELECT id FROM users WHERE role='receiver' AND verified=true AND open=true AND ST_DWithin(ST_SetSRID(ST_MakePoint(lng,lat),4326)::geography, ST_SetSRID(ST_MakePoint(:lng,:lat),4326)::geography,:meters)"),dict(lat=lat,lng=lng,meters=radius_km*1000)))
   people=list(s.scalars(select(User).where(User.id.in_(ids))));backend='PostGIS ST_DWithin'
  else:people=list(s.scalars(select(User).where(User.role=='receiver',User.verified==True,User.open==True)));backend='Local haversine'
  origin=type('Point',(),dict(lat=lat,lng=lng))
  found=[dict(id=r.id,name=r.name,address=r.address,lat=r.lat,lng=r.lng,distance_km=round(km(origin,r),2),remaining_daily_capacity=max(0,r.capacity-intake_used(s,r.id)),cold=r.cold,hot=r.hot,immediate=r.immediate) for r in people if km(origin,r)<=radius_km]
  return dict(results=sorted(found,key=lambda r:r['distance_km'])[:100],backend=backend)

@app.get('/api/analysis')
def analysis(u=Depends(current)):
 role(u,'donor')
 from .analysis import kitchen_analysis
 with Session() as s:return kitchen_analysis(s,u.id)

@app.get('/api/history')
def history_rows(u=Depends(current)):
 role(u,'donor')
 with Session() as s:return dict(rows=[public(h,('donor_id','id')) for h in s.scalars(select(History).where(History.donor_id==u.id).order_by(History.day).limit(730))])

@app.get('/api/places/search')
def search_place(q:str,consent:bool=False,u=Depends(current)):
 if not consent:deny(400,'Confirm sending this place search to the public map provider.')
 if not 2<=len(q.strip())<=150:deny(400,'Enter 2-150 characters. Select a result explicitly.')
 from .network import geocode,Unavailable
 try:return geocode(q.strip())
 except Unavailable as e:deny(503,str(e))

@app.get('/api/places/nearby')
def nearby_places(lat:float,lng:float,radius_km:float=3,category:Literal['restaurants','shelters']='restaurants',consent:bool=False,u=Depends(current)):
 if not consent:deny(400,'Confirm sending the chosen coordinates to the public map provider.')
 if not(-90<=lat<=90 and -180<=lng<=180 and 1<=radius_km<=10):deny(400,'Use valid coordinates and a 1-10 km radius.')
 from .network import nearby,Unavailable
 try:return nearby(lat,lng,radius_km,category)
 except Unavailable as e:deny(503,str(e))

@app.get('/api/map-tiles/{z}/{x}/{y}.png')
def map_tile(z:int,x:int,y:int,request:Request,consent:bool=False,u=Depends(current)):
 if not consent:deny(400,'Map tile loading requires explicit consent.')
 from .network import tile,Unavailable
 try:return Response(tile(z,x,y,DATA/'map-tiles',str(request.base_url)),media_type='image/png')
 except Unavailable as e:deny(503,str(e))

class DeliveryQuestion(Input):
 language:Literal['en','hi','kn']='en'
 shipment_id:int|None=Field(default=None,ge=1)
 message:str=Field(default='status',min_length=1,max_length=500)

@app.post('/api/delivery-assistant')
def delivery_assistant(d:DeliveryQuestion,u=Depends(current)):
 role(u,'receiver')
 if not u.verified:
  message={
   'en':'Your receiver account is awaiting administrator verification. An administrator must open People and verify your organization. You can then publish a need; delivery tracking becomes available after food is allocated to you.',
   'hi':'आपके प्राप्तकर्ता खाते का व्यवस्थापक सत्यापन बाकी है। व्यवस्थापक People में जाकर आपके संगठन को सत्यापित करें। उसके बाद आप ज़रूरत दर्ज कर सकते हैं; भोजन आवंटित होने पर डिलीवरी की जानकारी मिलेगी।',
   'kn':'ನಿಮ್ಮ ಸ್ವೀಕರಿಸುವ ಖಾತೆಯ ನಿರ್ವಾಹಕರ ಪರಿಶೀಲನೆ ಬಾಕಿಯಿದೆ. ನಿರ್ವಾಹಕರು People ವಿಭಾಗದಲ್ಲಿ ನಿಮ್ಮ ಸಂಸ್ಥೆಯನ್ನು ಪರಿಶೀಲಿಸಬೇಕು. ನಂತರ ಬೇಡಿಕೆ ಸಲ್ಲಿಸಬಹುದು; ಆಹಾರ ಹಂಚಿಕೆಯಾದ ಬಳಿಕ ವಿತರಣೆಯ ಮಾಹಿತಿ ಲಭ್ಯವಾಗುತ್ತದೆ.'
  }[d.language]
  return dict(at=time.time(),language=d.language,choices=[],shipment_id=None,location=None,text=message,account_status='pending_verification')
 from .delivery_chat import answer
 with Session() as s:
  result=answer(s,u.id,d.language,d.shipment_id,d.message)
  if result is None:deny(404,'Delivery not found.')
  return result

@app.get('/sw.js')
def service_worker():
 return FileResponse(Path(__file__).parent/'static'/'sw.js',media_type='application/javascript',headers={'Service-Worker-Allowed':'/'})

@app.get('/app-icon-{size}.png')
def app_icon(size:int):
 if size not in (180,192,512):deny(404,'Icon not found.')
 from .pwa import icon
 return Response(icon(size),media_type='image/png')

class FoodPhoto(Input):
 photo:str=Field(min_length=20,max_length=3000000)
 consent:bool
@app.post('/api/food-photo')
def food_photo(d:FoodPhoto,u=Depends(current)):
 role(u,'donor')
 if not d.consent:deny(400,'Confirm permission to send this photo to NVIDIA for analysis.')
 from .vision import analyse
 try:return analyse(d.photo)
 except LookupError as e:deny(503,str(e))
 except (ValueError,UnidentifiedImageError,Image.DecompressionBombError):deny(400,'Photo or analysis response could not be validated. Use a clear JPEG/PNG/WebP under 2 MB and 12 megapixels, or enter details manually.')
 except Exception:deny(503,'Photo provider could not complete analysis. Retry later or enter details manually.')

class Scenario(Input):
 start:float=Field(default=85,ge=55,le=95)
 ambient:float=Field(default=28,ge=16,le=40)
 humidity:float=Field(default=60,ge=25,le=95)
 covered:bool=True
 category:Literal['Dry Sabzi & Chapati','South Indian Thali','Rice & Sambar','Biryani / Pulav','Curd Rice & Sides','Non-Veg Curry & Rice']='South Indian Thali'
 reheats:list[int]=Field(default_factory=list,max_length=12)
@app.post('/api/handling-simulation')
def handling_simulation(d:Scenario,u=Depends(current)):
 role(u,'donor','admin')
 if any(m<0 or m>720 for m in d.reheats):deny(400,'Reheat minutes must be between 0 and 720.')
 from .simulator import simulate
 return simulate(**d.model_dump())

class PhysicalCheck(Input):
 temperature:float=Field(ge=-10,le=130)
 appearance:Literal['fresh','concern']
 seal:Literal['intact','damaged']
 notes:str=Field(min_length=10,max_length=1000)
@app.post('/api/batches/{bid}/physical-check')
def physical_check(bid:int,d:PhysicalCheck,u=Depends(current)):
 role(u,'admin')
 with transaction() as s:
  b=s.get(Batch,bid)
  if not b:deny(404,'Batch not found.')
  failed=d.appearance=='concern' or d.seal=='damaged' or (b.storage=='hot' and d.temperature<60) or (b.storage=='chilled' and d.temperature>5) or screening(b)['blocked']
  b.policy={**b.policy,'physical_check':{**d.model_dump(),'at':time.time(),'inspector_id':u.id},'inspection_failed':failed}
  if failed:
   b.status='blocked';b.remaining=0
   for sh in s.scalars(select(Shipment).where(Shipment.batch_id==bid,Shipment.status.notin_(['received','cancelled']))):
    sh.status='cancelled';s.get(Demand,sh.demand_id).remaining+=sh.meals;custody(s,sh,u.id,'inspection_block',d.model_dump())
    transfer=s.get(HubTransfer,sh.id)
    if transfer:transfer.stage='blocked'
   notify(s,u.id,f'inspection:{bid}:{int(time.time())}','Critical: batch #'+str(bid)+' blocked after physical inspection. Do not dispatch.')
  return dict(blocked=failed,screening=screening(b))
@app.post('/api/alerts/{aid}/acknowledge')
def acknowledge_alert(aid:int,u=Depends(current)):
 with transaction() as s:
  a=s.get(Alert,aid)
  if not a or a.user_id!=u.id:deny(404,'Alert not found.')
  a.read=True
 return {'ok':True}

from .operations import router as operations_router
app.include_router(operations_router)
