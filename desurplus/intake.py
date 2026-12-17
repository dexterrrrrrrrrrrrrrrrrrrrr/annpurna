"""Free, local conversational collection. Explicit parsing, never invented kitchen values."""
import csv,io,os,re,tempfile,threading,unicodedata
from datetime import date,timedelta
from pathlib import Path
from sqlalchemy import select
from .models import DATA,Session,History
COLUMNS=('day','prepared','consumed','footfall','rain_mm','event_scale','holiday')
QUESTIONS={
 'day':'Kis completed day ka record hai? Enter YYYY-MM-DD, DD/MM/YYYY, or yesterday / kal. Aaj ka unfinished day save nahi hoga.',
 'prepared':'Us din kitne meals prepare kiye? Example: prepared 250. Meal portions chahiye, kg nahi.',
 'consumed':'Actually kitne meals consume / serve hue? Example: consumed 210. Footfall alag poochunga.',
 'footfall':'Us din actual footfall kitna tha? Example: 220 people visited. Meals se automatically assume nahi karunga.',
 'rain_mm':'Us din rain kitni thi, mm mein? No rain / barish nahi = 0. Unknown ho to record complete hone se pehle check karein.',
 'event_scale':'Event scale kya tha? Normal day = 1; 20% higher event demand = 1.2. Enter a known multiplier, not an attendance count.',
 'holiday':'Kya us din holiday tha? Holiday yes / no, or haan / nahi.'}
ALIASES={
 'prepared':r'prepared|prepare|cooked|banaye|banaya|banaya tha|bana(?:e|ye)|बनाए|बनाया|तैयार',
 'consumed':r'consumed|consume|served|serve|khaye|khaya|खाए|खाया|परोसे',
 'footfall':r'footfall|visitors|people visited|log aaye|लोग आए|लोग आये',
 'rain_mm':r'rain(?:fall)?(?:\s*(?:mm|in mm))?|barish|baarish|बारिश',
 'event_scale':r'event(?:\s*(?:scale|multiplier))?|इवेंट(?:\s*स्केल)?'}
NUMBER=r'[-+]?\d+(?:\.\d+)?'
WELCOME='Namaste! Main aapka kitchen record collect karunga. English ya Hinglish mein ek saath details bhejein, ya ek-ek answer dein. Save se pehle sab review hoga. '+QUESTIONS['day']
class IntakeError(ValueError):pass

def next_field(draft):return next((k for k in COLUMNS if k not in draft),None)
def normalize(text):
 text=''.join(str(unicodedata.digit(c)) if c.isdigit() else c for c in text)
 return text.lower().strip()
def parse(text,draft,today):
 t=normalize(text);updates={};errors=[];recognized=False
 def put(k,raw):
  nonlocal recognized
  recognized=True
  try:
   val=float(raw)
   if k in ('prepared','consumed','footfall'):
    if not val.is_integer():raise ValueError('Use whole meal / visitor counts.')
    val=int(val)
   maximum=1000 if k=='rain_mm' else 10 if k=='event_scale' else 100000
   if not 0<=val<=maximum:raise ValueError(f'{k}: enter a value between 0 and {maximum}.')
   if k in updates and updates[k]!=val:raise ValueError(f'Two different {k} values found. Please clarify.')
   updates[k]=val
  except ValueError as e:errors.append(str(e))
 if re.search(r'\bkg\b|kilogram|किलो',t):return {},['Meal counts chahiye; kg ko portions mein guess nahi karunga. Please enter prepared / consumed meal portions.']
 without_dates=re.sub(r'\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}','',t)
 if re.search(r'\d\s*(?:-|–|\bto\b)\s*\d|\b(?:about|around|approximately|approx|lagbhag)\b',without_dates):return {},['Please give one actual numeric value per field, rather than an approximate range.']
 if re.search(r"\b(?:not|did not|didn't)\s+(?:prepare|prepared|cook|cooked|serve|served|consume|consumed)\b",t):return {},['That quantity is negated. Please clarify the actual prepared or consumed count.']
 dates=re.findall(r'(?<!\d)(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})(?!\d)',t)
 for raw in dates:
  recognized=True
  try:
   if '/' in raw:a,b,c=raw.split('/');day=date(int(c),int(b),int(a))
   else:day=date.fromisoformat(raw)
   if 'day' in updates and updates['day']!=day.isoformat():raise ValueError()
   updates['day']=day.isoformat()
  except ValueError:errors.append('Please give one valid completed date as YYYY-MM-DD or DD/MM/YYYY.')
 if not dates:
  if re.search(r'\byesterday\b|\bkal\b|कल|ನಿನ್ನೆ',t):updates['day']=(today-timedelta(days=1)).isoformat();recognized=True
  elif re.search(r'\btoday\b|\baaj\b|आज',t):updates['day']=today.isoformat();recognized=True
  elif re.search(r'\btomorrow\b',t):updates['day']=(today+timedelta(days=1)).isoformat();recognized=True
 for key,alias in ALIASES.items():
  # Require an explicit label beside the value. Do not infer consumption from visitors.
  patterns=[rf'(?:{alias})(?:\s+(?:meals?|portions?|tha|the|were|was|is|hai|हुए|था|थी))?\s*(?:[:=]|है)?\s*({NUMBER})(?![\d.])',rf'(?:^|[,;]|\band\b|\byesterday\b|\bkal\b|कल)\s*({NUMBER})\s*(?:meals?|portions?|mm|people|log|लोग)?\s+(?:{alias})(?!\w)']
  found=[]
  for pattern in patterns:found.extend(re.findall(pattern,t))
  if found:
   for val in found:put(key,val)
 if re.search(r'\bno rain\b|\bdry day\b|\b(?:barish|baarish)\s+(?:nahi|nahin)\b|बारिश\s*नहीं',t):put('rain_mm',0)
 if re.search(r'\bnormal(?:\s+day)?\b|\bno event\b|\b(?:event)\s+(?:nahi|nahin)\b|सामान्य',t):put('event_scale',1)
 no_holiday=bool(re.search(r'\bnot (?:a )?holiday\b|\bno holiday\b|\bholiday\s*(?:[:=]\s*)?(?:no|false|nahi|nahin|0)\b|छुट्टी\s*नहीं',t))
 yes_holiday=bool(re.search(r'\bholiday\s*(?:[:=]\s*)?(?:yes|true|haan|ha|1)\b|\bwas a holiday\b|छुट्टी\s*थी',t))
 if no_holiday and yes_holiday:errors.append('Holiday ke conflicting answers hain. Please say holiday yes or holiday no.')
 elif no_holiday or yes_holiday:updates['holiday']=yes_holiday;recognized=True
 field=next_field(draft)
 if not recognized and field in ('prepared','consumed','footfall','rain_mm','event_scale'):
  match=re.fullmatch(rf'({NUMBER})(?:\s*(?:meals?|portions?|people|visitors|mm|log|ಊಟ|ಊಟಗಳು|ಜನ|भोजन|लोग))?[.!]?',t)
  if match:put(field,match.group(1))
  elif field=='rain_mm' and t in ('no','none','zero','nahi','nahin','नहीं'):put(field,0)
 if not recognized and field=='holiday':
  if t in ('yes','haan','ha','हाँ','हां','ಹೌದು','true','1'):updates['holiday']=True;recognized=True
  elif t in ('no','nahi','nahin','नहीं','ಇಲ್ಲ','false','0'):updates['holiday']=False;recognized=True
 if 'day' in updates and date.fromisoformat(updates['day'])>=today:errors.append('Only completed past days can be recorded. Please give yesterday or an earlier date.')
 trial={**draft,**updates}
 if 'prepared' in trial and 'consumed' in trial and trial['consumed']>trial['prepared']:errors.append('Consumed meals cannot exceed prepared meals. Please correct the prepared or consumed count.')
 if errors:return {},list(dict.fromkeys(errors))
 if not updates:return {},['I could not confidently read that value. Use numeric counts or explicit field labels; I will not guess.']
 return updates,[]

def reply(draft,updates,errors):
 if errors:return ' '.join(errors)+' '+(QUESTIONS.get(next_field(draft),'Please correct a field, then review the record.'))
 labels=', '.join(f'{k}: {"yes" if v is True else "no" if v is False else v}' for k,v in updates.items())
 field=next_field(draft)
 return 'Noted '+labels+'. '+(QUESTIONS[field] if field else 'Sab details mil gayi. Review the record on the right. Correct anything in chat, then click Save record & CSV. Nothing is saved to history until you confirm.')

def csv_text(rows):
 out=io.StringIO(newline='');w=csv.writer(out);w.writerow(COLUMNS)
 for h in rows:w.writerow([int(getattr(h,k)) if k=='holiday' else getattr(h,k) for k in COLUMNS])
 return out.getvalue()
CSV_LOCK=threading.Lock()
def sync_csv(uid):
 """CSV is a private materialized export of committed history, atomically replaced."""
 with CSV_LOCK:
  with Session() as s:content=csv_text(s.scalars(select(History).where(History.donor_id==uid).order_by(History.day)))
  folder=DATA/'exports';folder.mkdir(mode=0o700,exist_ok=True)
  target=folder/f'kitchen-{int(uid)}.csv';tmp=None
  try:
   fd,tmp=tempfile.mkstemp(prefix='.kitchen-',suffix='.csv',dir=folder)
   with os.fdopen(fd,'w',encoding='utf-8',newline='') as f:f.write(content);f.flush();os.fsync(f.fileno())
   os.replace(tmp,target)
  finally:
   if tmp and Path(tmp).exists():Path(tmp).unlink()
  return content
