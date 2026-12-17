"""Educational scenario only. Coefficients are illustrative, not food safety evidence."""
import math
FACTORS={'Dry Sabzi & Chapati':.85,'South Indian Thali':1,'Rice & Sambar':1.08,'Biryani / Pulav':1.12,'Curd Rice & Sides':1.15,'Non-Veg Curry & Rice':1.25}
def simulate(start=85,ambient=28,humidity=60,covered=True,category='South Indian Thali',reheats=()):
 temperature=start;danger=0;gas=0;rows=[];factor=FACTORS[category];k=.004 if covered else .009
 for minute in range(721):
  if minute in reheats:temperature=82
  state='DO_NOT_SERVE' if danger>=240 or gas>=65 else 'USE_NOW' if danger>=120 or gas>=38 else 'WITHIN_SCENARIO_LIMITS'
  rows.append(dict(minute=minute,temp=round(temperature,2),danger_minutes=danger,gas_index=round(gas,2),state=state))
  temperature=ambient+(temperature-ambient)*math.exp(-k)
  if 5<temperature<60:danger+=1
  if 20<=temperature<=48:gas=min(100,gas+.06*factor*(.5+humidity/100)*(1+danger/120))
 first=next((r['minute'] for r in rows if r['state']=='DO_NOT_SERVE'),None)
 for r in rows:r['remaining_scenario_minutes']=max(0,first-r['minute']) if first is not None else None
 return dict(rows=rows,first_scenario_block=next((r['minute'] for r in rows if r['state']=='DO_NOT_SERVE'),None),notice='Educational simulation only: temperature and VOC are not measured. Illustrative coefficients and dish multipliers are unvalidated. Do not use this result to decide whether food may be served. Reheating never resets the simulated exposure clock.')
