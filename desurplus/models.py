import os, time, hashlib, json
from contextlib import contextmanager
from sqlalchemy import LargeBinary, create_engine, String, Integer, Float, Boolean, JSON, Text, ForeignKey, event, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from pathlib import Path
DATA=Path(os.getenv('DATA_DIR','instance')).resolve();DATA.mkdir(parents=True,exist_ok=True)
URL=os.getenv('DATABASE_URL','sqlite:///'+str(DATA/'desurplus.sqlite'))
engine=create_engine(URL,connect_args={'check_same_thread':False,'timeout':30} if URL.startswith('sqlite') else {},pool_pre_ping=True)
if URL.startswith('sqlite'):
 @event.listens_for(engine,'connect')
 def sqlite_options(connection,_):
  connection.execute('PRAGMA foreign_keys=ON');connection.execute('PRAGMA journal_mode=WAL')
Session=sessionmaker(engine,expire_on_commit=False)
class Base(DeclarativeBase):pass
class Evidence(Base):
 __tablename__="evidence"
 name:Mapped[str]=mapped_column(String(68),primary_key=True)
 data:Mapped[bytes]=mapped_column(LargeBinary)
class User(Base):
 __tablename__='users'
 id:Mapped[int]=mapped_column(primary_key=True)
 email:Mapped[str]=mapped_column(String(200),unique=True)
 name:Mapped[str]=mapped_column(String(120))
 password:Mapped[str]=mapped_column(Text)
 role:Mapped[str]=mapped_column(String(20))
 verified:Mapped[bool]=mapped_column(default=False)
 lat:Mapped[float]=mapped_column(default=13.145)
 lng:Mapped[float]=mapped_column(default=77.619)
 address:Mapped[str]=mapped_column(default='')
 capacity:Mapped[int]=mapped_column(default=100)
 open:Mapped[bool]=mapped_column(default=True)
 cold:Mapped[bool]=mapped_column(default=False)
 hot:Mapped[bool]=mapped_column(default=False)
 immediate:Mapped[bool]=mapped_column(default=True)
 vehicle:Mapped[str]=mapped_column(default='')
 location_at:Mapped[float]=mapped_column(default=0.)
 closing_hour:Mapped[int]=mapped_column(default=22)
 timezone:Mapped[str]=mapped_column(default='Asia/Kolkata')
class Login(Base):
 __tablename__='sessions'
 token:Mapped[str]=mapped_column(String(64),primary_key=True)
 user_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
 csrf:Mapped[str]=mapped_column(String(64))
 expires:Mapped[float]
class History(Base):
 __tablename__='history'
 id:Mapped[int]=mapped_column(primary_key=True)
 donor_id:Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
 day:Mapped[str]=mapped_column(String(10))
 prepared:Mapped[int];consumed:Mapped[int];footfall:Mapped[int]
 rain_mm:Mapped[float];event_scale:Mapped[float];holiday:Mapped[bool]
 synthetic:Mapped[bool]=mapped_column(default=False)
class IntakeConversation(Base):
 __tablename__='intake_conversations'
 donor_id:Mapped[int]=mapped_column(ForeignKey('users.id'),primary_key=True)
 draft:Mapped[dict]=mapped_column(JSON,default=dict)
 messages:Mapped[list]=mapped_column(JSON,default=list)
 revision:Mapped[int]=mapped_column(default=0)
 updated:Mapped[float]=mapped_column(default=time.time)
class Forecast(Base):
 __tablename__='forecasts'
 id:Mapped[int]=mapped_column(primary_key=True)
 donor_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
 day:Mapped[str]
 planned:Mapped[int]
 report:Mapped[dict]=mapped_column(JSON)
 created:Mapped[float]=mapped_column(default=time.time)
 confirmed:Mapped[bool]=mapped_column(default=False)
class Batch(Base):
 __tablename__='batches'
 id:Mapped[int]=mapped_column(primary_key=True)
 donor_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
 title:Mapped[str];category:Mapped[str];allergens:Mapped[str]
 meals:Mapped[int];remaining:Mapped[int]
 prepared_at:Mapped[float];declared_until:Mapped[float];deadline:Mapped[float]
 storage:Mapped[str];temperature:Mapped[float];ambient_c:Mapped[float];ambient_minutes:Mapped[int]
 packaged:Mapped[bool];handling_known:Mapped[bool]
 lat:Mapped[float];lng:Mapped[float]
 status:Mapped[str]=mapped_column(default='pending')
 policy:Mapped[dict]=mapped_column(JSON)
 forecast_id:Mapped[int|None]=mapped_column(ForeignKey('forecasts.id'),nullable=True)
class Demand(Base):
 __tablename__='demands'
 id:Mapped[int]=mapped_column(primary_key=True)
 receiver_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
 meals:Mapped[int];remaining:Mapped[int]
 category:Mapped[str];excluded:Mapped[str]
 urgency:Mapped[int];deadline:Mapped[float]
class Shipment(Base):
 __tablename__='shipments'
 id:Mapped[int]=mapped_column(primary_key=True)
 batch_id:Mapped[int]=mapped_column(ForeignKey('batches.id'))
 demand_id:Mapped[int]=mapped_column(ForeignKey('demands.id'))
 donor_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
 receiver_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
 driver_id:Mapped[int|None]=mapped_column(ForeignKey('users.id'),nullable=True)
 meals:Mapped[int];accepted:Mapped[int|None]=mapped_column(nullable=True)
 status:Mapped[str]=mapped_column(default='allocated')
 pickup_token:Mapped[str];drop_token:Mapped[str]
 created:Mapped[float]=mapped_column(default=time.time)
class Custody(Base):
 __tablename__='custody'
 id:Mapped[int]=mapped_column(primary_key=True)
 shipment_id:Mapped[int]=mapped_column(ForeignKey('shipments.id'))
 actor_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
 action:Mapped[str];at:Mapped[float];details:Mapped[dict]=mapped_column(JSON)
 previous:Mapped[str];digest:Mapped[str]
class Alert(Base):
 __tablename__='alerts'
 id:Mapped[int]=mapped_column(primary_key=True)
 user_id:Mapped[int]=mapped_column(ForeignKey('users.id'))
 key:Mapped[str]=mapped_column(unique=True)
 message:Mapped[str];created:Mapped[float]=mapped_column(default=time.time)
 read:Mapped[bool]=mapped_column(default=False)
class Plan(Base):
 __tablename__='plans'
 id:Mapped[int]=mapped_column(primary_key=True)
 at:Mapped[float]=mapped_column(default=time.time)
 report:Mapped[dict]=mapped_column(JSON)
class Mutex(Base):
 __tablename__='mutex'
 id:Mapped[int]=mapped_column(primary_key=True)
class Attempt(Base):
 __tablename__='attempts'
 key:Mapped[str]=mapped_column(primary_key=True)
 at:Mapped[float];count:Mapped[int]
@contextmanager
def transaction():
 with Session() as s:
  try:
   # Serialize ledger/chain changes in both supported databases, including workers.
   if engine.dialect.name=='sqlite':s.connection().exec_driver_sql('BEGIN IMMEDIATE')
   else:s.execute(select(Mutex).where(Mutex.id==1).with_for_update()).scalar_one()
   yield s;s.commit()
  except BaseException:s.rollback();raise

def init():
 Base.metadata.create_all(engine)
 with Session.begin() as s:
  if not s.get(Mutex,1):s.add(Mutex(id=1))

def chain_digest(shipment_id,actor_id,action,at,details,previous):
 return hashlib.sha256(json.dumps([shipment_id,actor_id,action,at,details,previous],sort_keys=True,separators=(',',':')).encode()).hexdigest()
def custody(s,sh,actor,action,details):
 last=s.scalars(select(Custody).where(Custody.shipment_id==sh.id).order_by(Custody.id.desc())).first()
 # Millisecond precision survives PostgreSQL text float round-trips.
 at=round(time.time(),3);prev=last.digest if last else '0'*64
 s.add(Custody(shipment_id=sh.id,actor_id=actor,action=action,at=at,details=details,previous=prev,digest=chain_digest(sh.id,actor,action,at,details,prev)))
def notify(s,uid,key,message):
 if not s.scalar(select(Alert).where(Alert.key==key)):s.add(Alert(user_id=uid,key=key,message=message))
def public(obj,exclude=()):return {c.name:getattr(obj,c.name) for c in obj.__table__.columns if c.name not in exclude}

class SensorDevice(Base):
 __tablename__='sensor_devices'
 id:Mapped[int]=mapped_column(primary_key=True)
 name:Mapped[str]=mapped_column(String(100))
 batch_id:Mapped[int]=mapped_column(ForeignKey('batches.id'),index=True)
 key_hash:Mapped[str]=mapped_column(String(64))
 enabled:Mapped[bool]=mapped_column(default=True)
 created:Mapped[float]=mapped_column(default=time.time)
class SensorReading(Base):
 __tablename__='sensor_readings'
 id:Mapped[int]=mapped_column(primary_key=True)
 device_id:Mapped[int]=mapped_column(ForeignKey('sensor_devices.id'),index=True)
 batch_id:Mapped[int]=mapped_column(ForeignKey('batches.id'),index=True)
 at:Mapped[float];received_at:Mapped[float]=mapped_column(default=time.time)
 temperature:Mapped[float];humidity:Mapped[float];gas_index:Mapped[float]
 danger_minutes:Mapped[float]
class Hub(Base):
 __tablename__='hubs'
 id:Mapped[int]=mapped_column(primary_key=True)
 name:Mapped[str]=mapped_column(String(100))
 address:Mapped[str]=mapped_column(String(300))
 lat:Mapped[float];lng:Mapped[float];capacity:Mapped[int]
 open:Mapped[bool]=mapped_column(default=True)
 cold:Mapped[bool]=mapped_column(default=False)
 hot:Mapped[bool]=mapped_column(default=False)
class HubTransfer(Base):
 __tablename__='hub_transfers'
 shipment_id:Mapped[int]=mapped_column(ForeignKey('shipments.id'),primary_key=True)
 hub_id:Mapped[int|None]=mapped_column(ForeignKey('hubs.id'),nullable=True)
 mode:Mapped[str];stage:Mapped[str];reason:Mapped[str]
 inspection:Mapped[dict]=mapped_column(JSON,default=dict)
 created:Mapped[float]=mapped_column(default=time.time)

class DemandPreference(Base):
 __tablename__='demand_preferences'
 demand_id:Mapped[int]=mapped_column(ForeignKey('demands.id'),primary_key=True)
 diet:Mapped[str]=mapped_column(String(20),default='any')
