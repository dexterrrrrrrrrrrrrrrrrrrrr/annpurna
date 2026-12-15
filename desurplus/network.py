"""Explicit-consent OpenStreetMap discovery, fixed public endpoints and bounded cache."""
import json,math,time,threading
from urllib.request import Request,urlopen
from urllib.parse import urlencode
CACHE={};LOCK=threading.Lock();LAST=0
class Unavailable(Exception):pass

def fetch(url,body=None):
 req=Request(url,data=body,headers={'User-Agent':'ANNAPURNA/3.0 (https://github.com/dexterrrrrrrrrrrrrrrrrrrrr/annpurna)','Accept':'application/json'})
 try:
  with urlopen(req,timeout=9) as r:raw=r.read(1500001)
  if len(raw)>1500000:raise ValueError('oversized')
  return json.loads(raw)
 except Exception as e:raise Unavailable('Public map service unavailable or rate limited. Retry later or use manual coordinates.') from e

def lookup(key,callback,ttl=900):
 global LAST
 with LOCK:
  now=time.time()
  if key in CACHE and CACHE[key][0]>now:return {**CACHE[key][1],'cached':True}
  if now-LAST<1.1:time.sleep(1.1-(now-LAST))
  LAST=now
  # Serialize public calls to respect Nominatim's request budget across clients.
  result=callback()
  if len(CACHE)>=100:CACHE.pop(next(iter(CACHE)))
  CACHE[key]=(time.time()+ttl,result)
  return {**result,'cached':False}

def geocode(q):
 original=q
 head=q.split(',')[0].strip().casefold()
 if head in {'hunusmaranahalli','hunasmaranahalli','hunusmaranahali','hunusamaranahalli'}:q='Hunasamaranahalli'
 def call():
  data=fetch('https://nominatim.openstreetmap.org/search?'+urlencode(dict(q=q,format='jsonv2',limit=5,countrycodes='in')))
  results=[]
  for row in data:
   try:
    lat,lng=float(row['lat']),float(row['lon'])
    if not(-90<=lat<=90 and -180<=lng<=180):continue
    results.append(dict(label=str(row['display_name'])[:400],lat=lat,lng=lng))
   except (ValueError,TypeError,KeyError):continue
  return dict(results=results,query_used=q,original_query=original,attribution='© OpenStreetMap contributors; Nominatim. Choose a result explicitly.')
 return lookup(('geocode',q.casefold()),call,86400)

def nearby(lat,lng,radius,category):
 def call():
  filters={'restaurants':'["amenity"~"^(restaurant|cafe|fast_food|food_court)$"]','shelters':'["social_facility"~"^(shelter|food_bank|group_home)$"]'}
  query=f'[out:json][timeout:15];nwr(around:{int(radius*1000)},{lat:.6f},{lng:.6f}){filters[category]};out center tags 100;'
  data=None;provider=None
  for endpoint in ['https://ovp.dresel.systems/api-as/interpreter','https://overpass.kumi.systems/api/interpreter']:
   try:
    response=fetch(endpoint,urlencode({'data':query}).encode())
    if not isinstance(response.get('elements'),list):raise Unavailable('Invalid map response.')
    data=response;provider=endpoint;break
   except Unavailable:continue
  if data is None:raise Unavailable('Both public map services are unavailable. Your location remains selected; retry later.')
  results=[]
  for row in data.get('elements',[]):
   tags=row.get('tags',{});point=row.get('center',row)
   try:
    a,b=float(point['lat']),float(point['lon'])
    if not(-90<=a<=90 and -180<=b<=180):continue
    x,y,u,v=map(math.radians,(lat,lng,a,b));h=math.sin((u-x)/2)**2+math.cos(x)*math.cos(u)*math.sin((v-y)/2)**2;distance=6371*2*math.asin(min(1,math.sqrt(h)))
    if distance>radius:continue
    results.append(dict(name=str(tags.get('name','Unnamed mapped place'))[:160],lat=a,lng=b,distance_km=round(distance,3),category=str(tags.get('amenity',tags.get('social_facility','community'))),address=', '.join(str(tags[k]) for k in ['addr:street','addr:suburb','addr:city'] if k in tags),osm_url=f"https://www.openstreetmap.org/{row['type']}/{int(row['id'])}"))
   except (ValueError,KeyError,TypeError):continue
  return dict(provider=provider,results=sorted(results,key=lambda r:r['distance_km']),truncated=len(data.get('elements',[]))>=100,attribution='© OpenStreetMap contributors; Overpass. Mapped places are unverified leads, not confirmed donors or available food.',searched_at=time.time())
 return lookup(('nearby',round(lat,6),round(lng,6),radius,category),call)

TILE_LOCK=threading.Lock()
TILE_REQUESTS=[]
def tile(z,x,y,folder,referer):
 """Fixed-host tile relay for browsers with blocked direct tile connections.
 Seven-day disk cache, bounded to 128 tiles; no bulk downloading or paid fallback.
 """
 if not(0<=z<=18 and 0<=x<2**z and 0<=y<2**z):raise Unavailable('Invalid tile coordinates.')
 from pathlib import Path
 folder=Path(folder);folder.mkdir(exist_ok=True)
 key=folder/f'{z}-{x}-{y}.png';at=time.time()
 with TILE_LOCK:
  if key.exists() and key.stat().st_mtime>at-7*86400:return key.read_bytes()
  for p in folder.glob('*.png'):
   if p.stat().st_mtime<=at-7*86400:p.unlink()
  if len(list(folder.glob('*.png')))>=128:raise Unavailable('Local map cache limit reached. Use the external map links until older tiles expire.')
  TILE_REQUESTS[:]=[t for t in TILE_REQUESTS if t>at-60]
  if len(TILE_REQUESTS)>=60:raise Unavailable('Map tile request limit reached. Retry in one minute.')
  TILE_REQUESTS.append(at)
  req=Request(f'https://tile.openstreetmap.org/{z}/{x}/{y}.png',headers={'User-Agent':'ANNAPURNA/3.0 (https://github.com/dexterrrrrrrrrrrrrrrrrrrrr/annpurna)','Referer':referer})
  try:
   with urlopen(req,timeout=8) as r:raw=r.read(131073)
   if len(raw)>131072 or not raw.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError()
   key.write_bytes(raw);return raw
  except Exception as e:raise Unavailable('Public map tile unavailable. Coordinates and place links remain usable.') from e
