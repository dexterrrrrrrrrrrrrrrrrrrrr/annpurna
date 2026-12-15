"""Explicit bootstrap; never seeds or resets data on application startup."""
import argparse,getpass,random,time
from datetime import date,timedelta
from sqlalchemy import select
from .models import *
from .api import password
from .policy import screening

def seed():
 init()
 with transaction() as s:
  if s.scalar(select(User)):raise SystemExit('Refusing to seed a nonempty database. Use a separate DATA_DIR.')
  people=[('donor','Northside Community Kitchen',250,13.145,77.619),('receiver','Asha Shelter',100,13.151,77.624),('receiver2','Uday Community Home',100,13.135,77.613),('driver','Arjun Kumar',120,13.145,77.619),('driver2','Meera Singh',120,13.143,77.615),('admin','Operations Admin',1000,13.145,77.619)]
  ids={}
  for key,name,cap,lat,lng in people:
   u=User(email=key+'@desurplus.local',name=name,password=password('DemoRescue!2026'),role=key.rstrip('2'),verified=True,capacity=cap,lat=lat,lng=lng,address='Hunusmaranahalli, Bengaluru',hot=True,cold=True,immediate=True,vehicle='Insulated van · '+key if 'driver' in key else '',closing_hour=22)
   s.add(u);s.flush();ids[key]=u.id
  rng=random.Random(42)
  for i in range(70,0,-1):
   day=date.today()-timedelta(days=i);rain=rng.choice([0,0,0,4,12]);foot=round(150+(25 if day.weekday()<5 else -20)+rng.uniform(-15,15));prep=220
   consumed=max(0,min(prep,round(foot*.9-rain*.9+rng.uniform(-8,8))))
   s.add(History(donor_id=ids['donor'],day=day.isoformat(),prepared=prep,consumed=consumed,footfall=foot,rain_mm=rain,event_scale=1,holiday=False,synthetic=True))
  at=time.time();b=Batch(donor_id=ids['donor'],title='Demo · vegetable rice',category='cooked',allergens='mustard',meals=200,remaining=200,prepared_at=at-600,declared_until=at+3*3600,deadline=at+3*3600,storage='hot',temperature=65,ambient_c=28,ambient_minutes=10,packaged=True,handling_known=True,lat=13.145,lng=77.619,status='pending',policy={})
  b.policy=screening(b);s.add(b)
  for key in ['receiver','receiver2']:s.add(Demand(receiver_id=ids[key],meals=100,remaining=100,category='any',excluded='peanuts',urgency=3 if key=='receiver' else 2,deadline=at+3*3600))
 print('Synthetic demo seeded. donor/receiver/receiver2/driver/driver2/admin@desurplus.local | DemoRescue!2026')
def main():
 p=argparse.ArgumentParser();p.add_argument('action',choices=['seed','create-admin','worker-once']);args=p.parse_args()
 if args.action=='seed':seed()
 elif args.action=='worker-once':
  from .api import worker_tick
  init();worker_tick();print('Worker tick completed.')
 else:
  init();email=input('Admin email: ').strip().lower();name=input('Name: ').strip();raw=getpass.getpass('Password (12+ characters): ')
  if '@' not in email or len(raw)<12 or not name:raise SystemExit('Invalid account details.')
  with transaction() as s:
   if s.scalar(select(User).where(User.email==email)):raise SystemExit('Email already exists.')
   s.add(User(email=email,name=name,password=password(raw),role='admin',verified=True))
  print('Administrator created.')
if __name__=='__main__':main()
