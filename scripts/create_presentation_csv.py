"""Generate presentation inputs, not observations from an operating kitchen."""
import argparse,csv,random
from pathlib import Path
from datetime import date,timedelta,datetime
from zoneinfo import ZoneInfo

def generate(end,days=90):
 rng=random.Random(20261215);rows=[]
 for i in range(days):
  day=end-timedelta(days=days-1-i);holiday=day.weekday()==6 and i%3==0;rain=rng.choice([0,0,0,1.5,4,9,16]);event=rng.choice([1,1,1,1.2,1.35]);foot=round((185 if day.weekday()<5 else 145)*event-(18 if holiday else 0)-rain*.8+rng.uniform(-14,14));prepared=round(foot*1.1+25+rng.uniform(-7,7));consumed=max(0,min(prepared,round(foot*.92-rain*.3+rng.uniform(-10,10))));rows.append(dict(day=day.isoformat(),prepared=prepared,consumed=consumed,footfall=foot,rain_mm=rain,event_scale=event,holiday=int(holiday)))
 return rows
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--end-date',type=date.fromisoformat,default=datetime.now(ZoneInfo('Asia/Kolkata')).date()-timedelta(days=1));p.add_argument('--output',type=Path,default=Path('examples/kitchen-history.csv'));args=p.parse_args();rows=generate(args.end_date);args.output.parent.mkdir(parents=True,exist_ok=True)
 with args.output.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
 print(f'{len(rows)} generated presentation records written to {args.output}')
