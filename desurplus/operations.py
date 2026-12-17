"""Authenticated device ingestion, area pools and auditable two-leg hub transfers."""
import hashlib,hmac,secrets,time,math
from typing import Literal
from fastapi import APIRouter,Depends,Request
from pydantic import Field
from sqlalchemy import select,delete
from .models import *
from .policy import screening
from .optimize import minutes,km,compatible,tags,diet_matches
from .api import Input,current,role,active,deny,visible,shipment,apply_plan,PhysicalCheck,Handoff,save_photo,FoodInput
router=APIRouter()

def stop_batch(s,b,actor,reason):
 if b.status=='blocked' and b.policy.get('operational_block'):return
 b.status='blocked';b.remaining=0
 b.policy={**b.policy,'operational_block':reason}
 for sh in s.scalars(select(Shipment).where(Shipment.batch_id==b.id,Shipment.status.notin_(['cancelled','received']))):
  sh.status='cancelled';s.get(Demand,sh.demand_id).remaining+=sh.meals
  custody(s,sh,actor,'operational_block',dict(reason=reason))
  transfer=s.get(HubTransfer,sh.id)
  if transfer:transfer.stage='blocked'
  for uid in {sh.donor_id,sh.receiver_id,sh.driver_id}-{None}:notify(s,uid,f'operational:{sh.id}',f'Critical: batch #{b.id} blocked. {reason}')
 for admin in s.scalars(select(User).where(User.role=='admin')):notify(s,admin.id,f'batch-block:{b.id}',f'Critical batch #{b.id}: {reason}')

class DeviceInput(Input):
 name:str=Field(min_length=2,max_length=100)
 batch_id:int=Field(ge=1)
@router.post('/api/devices')
def create_device(d:DeviceInput,u=Depends(current)):
 role(u,'admin');token=secrets.token_urlsafe(32)
 with transaction() as s:
  b=s.get(Batch,d.batch_id)
  if not b or b.status in ('blocked','rejected'):deny(409,'Choose an eligible existing batch.')
  if s.scalar(select(SensorDevice).where(SensorDevice.batch_id==b.id,SensorDevice.enabled==True)):deny(409,'This batch already has an enabled device.')
  device=SensorDevice(**d.model_dump(),key_hash=hashlib.sha256(token.encode()).hexdigest());s.add(device);s.flush()
  b.policy={**b.policy,'telemetry_required':True,'telemetry_started_at':time.time()}
  return dict(device=public(device,('key_hash',)),device_token=token,notice='Copy this device secret now. It will not be shown again. Submit a fresh reading before dispatch.')
@router.post('/api/devices/{device_id}/rotate')
def rotate_device(device_id:int,u=Depends(current)):
 role(u,'admin');token=secrets.token_urlsafe(32)
 with transaction() as s:
  d=s.get(SensorDevice,device_id)
  if not d:deny(404,'Device not found.')
  d.key_hash=hashlib.sha256(token.encode()).hexdigest()
 return dict(device_token=token)
@router.post('/api/devices/{device_id}/disable')
def disable_device(device_id:int,u=Depends(current)):
 role(u,'admin')
 with transaction() as s:
  device=s.get(SensorDevice,device_id)
  if not device:deny(404,'Device not found.')
  device.enabled=False;device.key_hash=hashlib.sha256(secrets.token_bytes(32)).hexdigest()
  b=s.get(Batch,device.batch_id)
  if b.status not in ('blocked','rejected'):stop_batch(s,b,u.id,'Bound device revoked; handling continuity requires human intervention.')
 return dict(disabled=True)
class Telemetry(Input):
 device_id:int=Field(alias='deviceId',ge=1)
 batch_id:int=Field(alias='batchId',ge=1)
 temperature:float=Field(alias='tempC',ge=-10,le=130)
 humidity:float=Field(ge=0,le=100)
 gas_index:float=Field(alias='gasIndex',ge=0,le=100)
 timestamp:float
@router.post('/api/telemetry')
def ingest(d:Telemetry,request:Request):
 raw=request.headers.get('authorization','')
 if not raw.startswith('Bearer '):deny(401,'Device bearer token required.')
 at=time.time()
 if d.timestamp>at+30 or d.timestamp<at-300:deny(400,'Reading must be within five minutes of server time and not in the future.')
 with transaction() as s:
  device=s.get(SensorDevice,d.device_id)
  if not device or not device.enabled or not hmac.compare_digest(device.key_hash,hashlib.sha256(raw[7:].encode()).hexdigest()):deny(401,'Invalid device credentials.')
  if device.batch_id!=d.batch_id:deny(403,'Device is bound to another batch.')
  b=s.get(Batch,d.batch_id)
  last=s.scalars(select(SensorReading).where(SensorReading.batch_id==b.id).order_by(SensorReading.at.desc()).limit(1)).first()
  if last and d.timestamp<=last.at:
   if d.timestamp==last.at and (d.temperature,d.humidity,d.gas_index)==(last.temperature,last.humidity,last.gas_index):return dict(duplicate=True,reading=public(last),screening=screening(b))
   deny(409,'Out-of-order or conflicting telemetry is rejected.')
  if last and d.timestamp-last.at<1:deny(429,'Send at most one reading per second.')
  danger=max(float(b.ambient_minutes),last.danger_minutes if last else 0)
  missing=bool(b.policy.get('telemetry_gap'))
  if last:
   elapsed=(d.timestamp-last.at)/60
   if 5<last.temperature<60:danger+=elapsed
   if elapsed>5:missing=True
  reading=SensorReading(device_id=device.id,batch_id=b.id,at=d.timestamp,temperature=d.temperature,humidity=d.humidity,gas_index=d.gas_index,danger_minutes=danger)
  s.add(reading);s.flush()
  b.policy={**b.policy,'telemetry_required':True,'telemetry_gap':missing,'telemetry':dict(at=d.timestamp,tempC=d.temperature,humidity=d.humidity,gasIndex=d.gas_index,danger_minutes=danger,deviceId=device.id),'telemetry_critical':bool(b.policy.get('telemetry_critical')) or danger>=240 or d.gas_index>=65}
  check=screening(b)
  if check['blocked']:stop_batch(s,b,b.donor_id,'Device handling check: '+' '.join(check['reasons']))
  elif d.gas_index>=38 or danger>=120:
   for admin in s.scalars(select(User).where(User.role=='admin')):notify(s,admin.id,f'urgent-device:{b.id}',f'Batch #{b.id}: device escalation requires urgent human review.')
  # Bounded device history; latest ledger still retained on the batch.
  ids=list(s.scalars(select(SensorReading.id).where(SensorReading.batch_id==b.id).order_by(SensorReading.at.desc()).offset(2000)))
  if ids:s.execute(delete(SensorReading).where(SensorReading.id.in_(ids)))
  return dict(duplicate=False,reading=public(reading),screening=screening(b))
@router.get('/api/devices')
def devices(u=Depends(current)):
 role(u,'admin','donor')
 with Session() as s:
  ds=[d for d in s.scalars(select(SensorDevice)) if u.role=='admin' or s.get(Batch,d.batch_id).donor_id==u.id]
  return [dict(**public(d,('key_hash',)),last=public(r) if (r:=s.scalars(select(SensorReading).where(SensorReading.device_id==d.id).order_by(SensorReading.at.desc()).limit(1)).first()) else None) for d in ds]
@router.get('/api/batches/{bid}/telemetry')
def readings(bid:int,u=Depends(current)):
 with Session() as s:
  b=s.get(Batch,bid)
  if not b:deny(404,'Batch not found.')
  allowed=u.role=='admin' or b.donor_id==u.id or any(visible(u,sh) for sh in s.scalars(select(Shipment).where(Shipment.batch_id==bid)))
  if not allowed:deny(403,'Not a batch participant.')
  return dict(readings=[public(r) for r in s.scalars(select(SensorReading).where(SensorReading.batch_id==bid).order_by(SensorReading.at.desc()).limit(120))],screening=screening(b),notice='Reported sensor readings, not calibrated safety certification. First reading does not reconstruct earlier temperature history.')

class HubInput(Input):
 name:str=Field(min_length=2,max_length=100);address:str=Field(min_length=3,max_length=300)
 lat:float=Field(ge=-90,le=90);lng:float=Field(ge=-180,le=180)
 capacity:int=Field(ge=1,le=10000);open:bool=True;cold:bool=False;hot:bool=False
@router.post('/api/hubs')
def create_hub(d:HubInput,u=Depends(current)):
 role(u,'admin')
 with transaction() as s:
  h=Hub(**d.model_dump());s.add(h);s.flush();return public(h)
@router.put('/api/hubs/{hid}')
def update_hub(hid:int,d:HubInput,u=Depends(current)):
 role(u,'admin')
 with transaction() as s:
  h=s.get(Hub,hid)
  if not h:deny(404,'Hub not found.')
  used=sum(s.get(Shipment,t.shipment_id).meals for t in s.scalars(select(HubTransfer).where(HubTransfer.hub_id==hid,HubTransfer.stage.in_(['scheduled','at_hub','cleared']))) if s.get(Shipment,t.shipment_id).status!='cancelled')
  if d.capacity<used:deny(409,'Capacity is below existing hub reservations.')
  for k,v in d.model_dump().items():setattr(h,k,v)
  return public(h)
@router.get('/api/hubs')
def hubs(u=Depends(current)):
 role(u,'admin','driver','donor','receiver')
 with Session() as s:
  transfers=[]
  for t in s.scalars(select(HubTransfer)):
   sh=s.get(Shipment,t.shipment_id)
   if visible(u,sh):transfers.append({**public(t),'inspection':{k:v for k,v in t.inspection.items() if k!='arrival_token'}})
  return dict(hubs=[public(h) for h in s.scalars(select(Hub))],transfers=transfers)
class RouteChoice(Input):hub_id:int|None=Field(default=None,ge=1)
@router.post('/api/shipments/{sid}/hub-route')
def choose_hub(sid:int,d:RouteChoice,u=Depends(current)):
 role(u,'admin')
 with transaction() as s:
  sh=shipment(s,u,sid)
  if sh.status not in ('allocated','assigned'):deny(409,'Select a route before pickup.')
  b=s.get(Batch,sh.batch_id);need=s.get(Demand,sh.demand_id);receiver=s.get(User,sh.receiver_id)
  if not compatible(b,need,receiver,time.time(),s):deny(409,'Direct route fails handling, diet, allergen, deadline or receiving constraints.')
  ttl=(min(screening(b)['deadline'],need.deadline)-time.time())/60
  h=s.get(Hub,d.hub_id) if d.hub_id else None
  if d.hub_id and not h:deny(404,'Hub not found.')
  reason='Direct delivery selected.';mode='direct';stage='direct';hid=None
  if ttl<85 or screening(b)['urgency']=='USE_NOW':reason='Direct Express: remaining handling window or device escalation requires direct priority.';h=None
  if h:
   used=sum(s.get(Shipment,t.shipment_id).meals for t in s.scalars(select(HubTransfer).where(HubTransfer.hub_id==h.id,HubTransfer.shipment_id!=sid,HubTransfer.stage.in_(['scheduled','at_hub','cleared']))) if s.get(Shipment,t.shipment_id).status!='cancelled')
   if not h.open or used+sh.meals>h.capacity or (b.storage=='hot' and not h.hot) or (b.storage=='chilled' and not h.cold):deny(409,'Hub is closed, lacks storage or has insufficient capacity.')
   total=minutes(b,h)+12+minutes(h,receiver)+15
   if ttl<85 or total>=ttl:reason='Direct Express: hub travel/check buffer or remaining handling window rules out hub routing.'
   else:mode='hub';stage='scheduled';hid=h.id;reason='Two-leg route includes a mandatory 12-minute hub inspection buffer.'
  transfer=s.get(HubTransfer,sid)
  if not transfer:transfer=HubTransfer(shipment_id=sid,mode=mode,stage=stage,hub_id=hid,reason=reason,inspection={});s.add(transfer)
  transfer.mode=mode;transfer.stage=stage;transfer.hub_id=hid;transfer.reason=reason;transfer.inspection={'arrival_token':secrets.token_urlsafe(32)} if hid else {}
  custody(s,sh,u.id,'hub_route_selected',dict(mode=mode,hub_id=hid,reason=reason));s.flush();report=apply_plan(s)
  return dict(transfer={**public(transfer),'inspection':{}},plan=report)
@router.get('/api/shipments/{sid}/hub-arrival-code')
def hub_code(sid:int,u=Depends(current)):
 role(u,'admin')
 with Session() as s:
  t=s.get(HubTransfer,sid)
  if not t or t.stage!='scheduled':deny(409,'No pending hub arrival.')
  return dict(token=t.inspection['arrival_token'])
@router.post('/api/shipments/{sid}/hub-arrival')
def arrive(sid:int,d:Handoff,u=Depends(current)):
 role(u,'driver');active(u)
 with transaction() as s:
  sh=shipment(s,u,sid);t=s.get(HubTransfer,sid)
  if not t or t.stage!='scheduled' or sh.status!='picked_up' or sh.driver_id!=u.id:deny(409,'No eligible first-leg arrival.')
  if not hmac.compare_digest(d.token,t.inspection.get('arrival_token','')):deny(403,'Wrong hub arrival code.')
  b=s.get(Batch,sh.batch_id);h=s.get(Hub,t.hub_id)
  if not h.open or screening(b)['blocked']:deny(409,'Hub closed or batch blocked; contact coordinator.')
  if (b.storage=='hot' and d.temperature<60) or (b.storage=='chilled' and d.temperature>5):deny(409,'Measured arrival temperature fails handling limits.')
  photo=save_photo(d.photo,s);t.stage='at_hub';t.inspection={**t.inspection,'arrived_at':time.time()};sh.status='at_hub';sh.driver_id=None
  custody(s,sh,u.id,'hub_arrival',dict(temperature=d.temperature,inspection=d.inspection,photo=photo,hub_id=h.id));s.flush();apply_plan(s)
  return dict(status='at_hub',notice='Food is held pending an administrator physical inspection. It cannot depart.')
@router.post('/api/shipments/{sid}/hub-inspection')
def inspect_hub(sid:int,d:PhysicalCheck,u=Depends(current)):
 role(u,'admin')
 with transaction() as s:
  sh=shipment(s,u,sid);t=s.get(HubTransfer,sid)
  if not t or t.stage!='at_hub' or sh.status!='at_hub':deny(409,'Shipment is not awaiting hub inspection.')
  b=s.get(Batch,sh.batch_id);h=s.get(Hub,t.hub_id);receiver=s.get(User,sh.receiver_id);need=s.get(Demand,sh.demand_id)
  failed=d.appearance=='concern' or d.seal=='damaged' or screening(b)['blocked'] or not h.open or (b.storage=='hot' and d.temperature<60) or (b.storage=='chilled' and d.temperature>5)
  failed=failed or not diet_matches(s,b,need) or not receiver.open or not receiver.verified or (need.category!='any' and need.category!=b.category) or bool(tags(b.allergens)&tags(need.excluded)) or (b.storage=='chilled' and not receiver.cold) or (b.storage=='hot' and not (receiver.hot or receiver.immediate))
  arrived=t.inspection.get('arrived_at',time.time())
  if not failed and time.time()<arrived+12*60:deny(409,'The 12-minute hub inspection buffer has not elapsed.')
  if not failed and time.time()+(minutes(h,receiver)+15)*60>=min(screening(b)['deadline'],need.deadline):failed=True
  t.inspection={**d.model_dump(),'inspector_id':u.id,'at':time.time(),'arrived_at':arrived}
  custody(s,sh,u.id,'hub_inspection',dict(**d.model_dump(),passed=not failed,hub_id=h.id))
  if failed:stop_batch(s,b,u.id,'Hub inspection or onward handling deadline failed.');return dict(blocked=True)
  t.stage='cleared';sh.status='allocated';sh.pickup_token=secrets.token_urlsafe(32);s.flush();report=apply_plan(s)
  return dict(blocked=False,status=sh.status,plan=report,notice='Hub cleared. A driver must scan the new hub pickup code; the donor pickup code is no longer valid.')
@router.get('/api/pool')
def pool(lat:float=13.145,lng:float=77.619,radius:float=10,window:Literal['all','two_hours','urgent','direct']='all',u=Depends(current)):
 role(u,'admin','donor','receiver');active(u)
 if not(-90<=lat<=90 and -180<=lng<=180 and 0<radius<=100):deny(400,'Invalid area coordinates or radius.')
 at=time.time();point=type('Point',(),dict(lat=lat,lng=lng));items=[]
 with Session() as s:
  for b in s.scalars(select(Batch).where(Batch.status=='approved',Batch.remaining>0)):
   if u.role=='donor' and b.donor_id!=u.id:continue
   if km(b,point)>radius:continue
   check=screening(b,at);ttl=check['minutes']
   if check['blocked']:continue
   if window=='two_hours' and ttl<120 or window=='urgent' and not 60<=ttl<120 or window=='direct' and ttl>=60:continue
   row=dict(batch_id=b.id,title=b.title,servings=b.remaining,minutes=ttl,deadline=check['deadline'],priority='direct' if ttl<60 else 'urgent' if ttl<120 else 'two_hours')
   items.append(row)
  horizon=[dict(hours=h,servings=sum(b['servings'] for b in items if b['deadline']>at+h*3600)) for h in range(5)]
  held=0
  for sh in s.scalars(select(Shipment).where(Shipment.status=='at_hub')):
   if not (u.role=='admin' or sh.donor_id==u.id or sh.receiver_id==u.id):continue
   transfer=s.get(HubTransfer,sh.id);hub=s.get(Hub,transfer.hub_id) if transfer else None
   if hub and km(hub,point)<=radius:held+=sh.meals
  return dict(at=at,horizon=horizon,batches=items if u.role in ('admin','donor') else [],hub_reserved_servings=held,notice='Unallocated pool only; reserved hub food is counted separately. Future columns project current declared handling deadlines, not measured future temperature or certified shelf life. Device data can go stale before the projected time.')

def safety_tick():
 """Idempotent periodic escalation. Every mutation still performs its own checks."""
 with transaction() as s:
  for b in s.scalars(select(Batch).where(Batch.status.in_(['pending','approved']))):
   # Allow device provisioning for 60 seconds, while all dispatch remains blocked.
   if b.policy.get('telemetry_required') and not b.policy.get('telemetry') and time.time()-b.policy.get('telemetry_started_at',0)<60:continue
   check=screening(b)
   if check['blocked']:stop_batch(s,b,b.donor_id,' '.join(check['reasons']))

@router.get('/api/shipments/{sid}/hub-arrival-qr')
def hub_arrival_qr(sid:int,u=Depends(current)):
 role(u,'admin')
 import io,qrcode
 from fastapi import Response
 with Session() as s:
  t=s.get(HubTransfer,sid)
  if not t or t.stage!='scheduled':deny(409,'No pending hub arrival.')
  buffer=io.BytesIO();qrcode.make(t.inspection['arrival_token']).save(buffer,format='PNG')
  return Response(buffer.getvalue(),media_type='image/png')
@router.get('/api/photo-status')
def photo_status(u=Depends(current)):
 role(u,'admin','donor')
 import os
 return dict(configured=bool(os.getenv('NVIDIA_API_KEY')),model='nvidia/nemotron-nano-12b-v2-vl',notice='Requires your own NVIDIA access and available quota. No paid fallback is configured.')

@router.post('/api/batches/preview')
def preview(d:FoodInput,u=Depends(current)):
 role(u,'donor')
 from types import SimpleNamespace
 b=SimpleNamespace(**d.model_dump(),policy={})
 check=screening(b)
 if d.declared_until<=d.prepared_at:check['blocked']=True;check['reasons'].append('Deadline must follow preparation.')
 return check
