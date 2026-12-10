"""Opt-in community directory, OSM leads, connections and food collection events."""
import json
import re
import time
from datetime import timedelta
from urllib.parse import urlencode, urlsplit
from urllib.request import Request
from flask import Blueprint, current_app, g, jsonify, abort
from . import db
from .api import login_required, verified, data, text, number, boolean, date, one, rows, audit
from .safety import now, stamp, parse_time
from .optimizer import distance
from .network import urlopen
from .maps import MapUnavailable

community=Blueprint('community',__name__)
SCHEMA='''
CREATE TABLE IF NOT EXISTS community_profiles (
 user_id INTEGER PRIMARY KEY REFERENCES users(id), listed INTEGER NOT NULL DEFAULT 0,
 description TEXT NOT NULL, address TEXT NOT NULL, lat REAL NOT NULL, lng REAL NOT NULL);
CREATE TABLE IF NOT EXISTS community_connections (
 id INTEGER PRIMARY KEY, sender_id INTEGER NOT NULL REFERENCES users(id),
 receiver_id INTEGER NOT NULL REFERENCES users(id), note TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL,
 UNIQUE(sender_id,receiver_id), CHECK(sender_id!=receiver_id));
CREATE TABLE IF NOT EXISTS community_places (
 id TEXT PRIMARY KEY, body TEXT NOT NULL, fetched_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS community_saved (
 user_id INTEGER NOT NULL REFERENCES users(id), place_id TEXT NOT NULL REFERENCES community_places(id),
 PRIMARY KEY(user_id,place_id));
CREATE TABLE IF NOT EXISTS community_events (
 id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL REFERENCES users(id), title TEXT NOT NULL,
 description TEXT NOT NULL, address TEXT NOT NULL, lat REAL NOT NULL, lng REAL NOT NULL,
 starts_at TEXT NOT NULL, ends_at TEXT NOT NULL, expected_meals INTEGER NOT NULL,
 status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS community_event_window ON community_events(status,ends_at);
CREATE TABLE IF NOT EXISTS community_interest (
 event_id INTEGER NOT NULL REFERENCES community_events(id), user_id INTEGER NOT NULL REFERENCES users(id),
 created_at TEXT NOT NULL, PRIMARY KEY(event_id,user_id));
'''


def area(d):
    return dict(lat=number(d,'lat',-90,90),lng=number(d,'lng',-180,180)),number(d,'radius_km',1,10)


def safe_website(value):
    if not isinstance(value,str): return ''
    try:p=urlsplit(value)
    except ValueError:return ''
    return value[:500] if p.scheme in ('http','https') and p.hostname and not p.username and not p.password else ''


def normalize_places(body,center,radius):
    if not isinstance(body,dict) or not isinstance(body.get('elements'),list) or body.get('remark'):
        raise MapUnavailable('The places provider returned incomplete data. Try later.')
    found={}
    for item in body['elements'][:1000]:
        if not isinstance(item,dict) or item.get('type') not in ('node','way','relation') or type(item.get('id')) is not int:continue
        tags=item.get('tags',{});point=item.get('center',item)
        if not isinstance(tags,dict) or not isinstance(point,dict):continue
        lat,lng=point.get('lat'),point.get('lon')
        if any(type(v) not in (int,float) for v in (lat,lng)):continue
        if not -90<=lat<=90 or not -180<=lng<=180:continue
        km=distance(center,dict(lat=lat,lng=lng))
        if km>radius:continue
        amenity=tags.get('amenity');facility=tags.get('social_facility')
        if amenity in ('restaurant','cafe','fast_food','food_court'):kind='restaurant'
        elif facility in ('shelter','group_home','nursing_home','assisted_living'):kind='shelter'
        elif facility in ('food_bank','soup_kitchen'):kind='food_bank'
        elif amenity in ('community_centre','social_centre') or tags.get('office')=='ngo':kind='community'
        else:continue
        def val(key,limit=300):return str(tags.get(key,'')).strip()[:limit]
        identifier=f"{item['type']}/{item['id']}"
        phone=val('contact:phone') or val('phone')
        phone=re.sub(r'[^0-9+() ;.-]','',phone)[:100]
        found[identifier]=dict(id=identifier,name=val('name') or kind.replace('_',' ').title(),kind=kind,
            lat=lat,lng=lng,distance_km=round(km,2),address=', '.join(filter(None,[val('addr:housenumber'),val('addr:street'),val('addr:suburb'),val('addr:city')])),
            phone=phone,website=safe_website(tags.get('contact:website') or tags.get('website')),
            opening_hours=val('opening_hours'),osm_url='https://www.openstreetmap.org/'+identifier)
    ordered=sorted(found.values(),key=lambda p:p['distance_km'])
    # Keep recipient facilities discoverable even in restaurant-dense neighborhoods.
    support=[p for p in ordered if p['kind']!='restaurant'][:50]
    restaurants=[p for p in ordered if p['kind']=='restaurant'][:150-len(support)]
    return sorted(support+restaurants,key=lambda p:p['distance_km'])


def nearby_places(center,radius):
    base=current_app.config['OVERPASS_URL']
    parsed=urlsplit(base)
    if not base or parsed.scheme not in ('https','http') or not parsed.netloc or parsed.query or parsed.fragment:
        raise MapUnavailable('Nearby map discovery is disabled or misconfigured. The member directory and events still work.')
    # Round the explicitly selected search center before sending and keying the cache.
    lat,lng=round(center['lat'],3),round(center['lng'],3)
    key=f'nearby-v2:{base}:{lat}:{lng}:{radius}'
    at=time.time();cached=one('SELECT body FROM map_cache WHERE key=? AND expires>?',(key,at))
    if cached:return json.loads(cached['body'])
    db().execute('BEGIN IMMEDIATE')
    last=one("SELECT last FROM map_throttle WHERE service='overpass'")
    if last and at-last['last']<10:
        db().rollback();raise MapUnavailable('Nearby places are rate limited. Wait ten seconds before searching another area.')
    db().execute("INSERT OR REPLACE INTO map_throttle(service,last) VALUES('overpass',?)",(at,));db().commit()
    around=f'(around:{int(radius*1000+100)},{lat},{lng})'
    query=('[out:json][timeout:20];'
        'nwr[amenity~"^(restaurant|cafe|fast_food|food_court)$"]'+around+';out center tags 600;'
        'nwr[social_facility~"^(shelter|group_home|nursing_home|assisted_living|food_bank|soup_kitchen)$"]'+around+';out center tags 200;'
        '(nwr[amenity~"^(community_centre|social_centre)$"]'+around+';nwr[office=ngo]'+around+';);out center tags 200;')
    try:
        req=Request(base,data=urlencode({'data':query}).encode(),headers={'Content-Type':'application/x-www-form-urlencoded','Accept':'application/json','User-Agent':current_app.config['MAP_USER_AGENT']})
        with urlopen(req,timeout=30) as response: raw=response.read(4*1024*1024+1)
        if len(raw)>4*1024*1024:raise ValueError('oversized')
        places=normalize_places(json.loads(raw),dict(lat=lat,lng=lng),radius+0.1)
    except MapUnavailable:raise
    except Exception:raise MapUnavailable('Nearby map provider unavailable. Member connections, saved places and events remain available.') from None
    fetched=stamp()
    for p in places:db().execute('INSERT OR REPLACE INTO community_places VALUES(?,?,?)',(p['id'],json.dumps(p),fetched))
    result=dict(places=places,fetched_at=fetched,truncated=len(places)>=150)
    db().execute('INSERT OR REPLACE INTO map_cache VALUES(?,?,?)',(key,json.dumps(result),at+86400));db().commit()
    return result


@community.post('/api/community/discover')
@login_required()
def discover():
    d=data();center,radius=area(d)
    if d.get('consent') is not True:abort(400,'Confirm permission to send rounded search coordinates to the map provider.')
    try:result=nearby_places(center,radius)
    except MapUnavailable as error:return jsonify(error=str(error)),503
    saved={r['place_id'] for r in rows('SELECT place_id FROM community_saved WHERE user_id=?',(g.user['id'],))}
    places=[dict(p,distance_km=round(distance(center,p),2),saved=p['id'] in saved) for p in result['places'] if distance(center,p)<=radius]
    places.sort(key=lambda p:p['distance_km'])
    return jsonify(**dict(result,places=places),attribution='© OpenStreetMap contributors, ODbL',notice='Public map leads only. Participation, food availability, opening hours and suitability are unverified. Contact the organization yourself before visiting.')


@community.get('/api/community')
@login_required()
def overview():
    uid=g.user['id']
    members=rows('''SELECT u.id,u.name,u.role,p.description,p.address,p.lat,p.lng FROM community_profiles p
        JOIN users u ON u.id=p.user_id WHERE p.listed=1 AND u.verified=1 AND u.active=1 ORDER BY u.name''')
    connections=rows('''SELECT c.*,a.name sender_name,b.name receiver_name FROM community_connections c
        JOIN users a ON a.id=c.sender_id JOIN users b ON b.id=c.receiver_id
        WHERE c.sender_id=? OR c.receiver_id=? ORDER BY c.id DESC''',(uid,uid))
    events=rows('''SELECT e.*,u.name host_name,(SELECT count(*) FROM community_interest i WHERE i.event_id=e.id) interested_count,
        EXISTS(SELECT 1 FROM community_interest i WHERE i.event_id=e.id AND i.user_id=?) interested
        FROM community_events e JOIN users u ON u.id=e.owner_id
        WHERE u.active=1 AND u.verified=1 AND ((e.status='open' AND e.ends_at>?) OR e.owner_id=?) ORDER BY e.starts_at''',(uid,stamp(),uid))
    for event in events:
        event['participants']=rows('SELECT u.id,u.name,u.role FROM community_interest i JOIN users u ON u.id=i.user_id WHERE i.event_id=?',(event['id'],)) if event['owner_id']==uid else []
    saved=[]
    for p in rows('SELECT p.body,p.fetched_at FROM community_saved s JOIN community_places p ON p.id=s.place_id WHERE s.user_id=?',(uid,)):
        saved.append(dict(json.loads(p['body']),saved=True,fetched_at=p['fetched_at']))
    return jsonify(members=members,connections=connections,events=events,saved=saved,
                   profile=one('SELECT * FROM community_profiles WHERE user_id=?',(uid,)))


@community.put('/api/community/profile')
@login_required()
def profile():
    verified();d=data();listed=boolean(d,'listed')
    if listed:
        if d.get('consent') is not True:abort(400,'Confirm permission to share your organization name, role, public landmark and description with signed-in members.')
        values=(text(d,'description',500),text(d,'address',300),number(d,'lat',-90,90),number(d,'lng',-180,180))
        db().execute('INSERT OR REPLACE INTO community_profiles VALUES(?,?,?,?,?,?)',(g.user['id'],1,*values))
    else:db().execute('UPDATE community_profiles SET listed=0 WHERE user_id=?',(g.user['id'],))
    audit('community.profile',g.user['id'],'Listed' if listed else 'Hidden');db().commit();return jsonify(ok=True)


@community.post('/api/community/saved')
@login_required()
def save():
    d=data();place_id=text(d,'place_id',80);saved=boolean(d,'saved')
    if not one('SELECT id FROM community_places WHERE id=?',(place_id,)):abort(404,'Search for this place before saving it.')
    if saved:db().execute('INSERT OR IGNORE INTO community_saved VALUES(?,?)',(g.user['id'],place_id))
    else:db().execute('DELETE FROM community_saved WHERE user_id=? AND place_id=?',(g.user['id'],place_id))
    db().commit();return jsonify(ok=True)


@community.post('/api/community/connections')
@login_required()
def connect():
    verified();d=data();target=number(d,'member_id',1,2**31,True);note=text(d,'note',500)
    if target==g.user['id']:abort(400,'Choose another member.')
    if not one('''SELECT p.user_id FROM community_profiles p JOIN users u ON u.id=p.user_id
        WHERE p.user_id=? AND p.listed=1 AND u.active=1 AND u.verified=1''',(target,)):abort(404,'This member is not accepting directory requests.')
    if not one('SELECT user_id FROM community_profiles WHERE user_id=? AND listed=1',(g.user['id'],)):abort(400,'List your organization before requesting connections.')
    db().execute('BEGIN IMMEDIATE')
    existing=one('SELECT * FROM community_connections WHERE (sender_id=? AND receiver_id=?) OR (sender_id=? AND receiver_id=?)',(g.user['id'],target,target,g.user['id']))
    if existing:abort(409,'A connection already exists. Use its current status or withdraw it.')
    db().execute('INSERT INTO community_connections(sender_id,receiver_id,note,created_at) VALUES(?,?,?,?)',(g.user['id'],target,note,stamp()))
    audit('community.request',target);db().commit();return jsonify(ok=True),201


@community.post('/api/community/connections/<int:identifier>')
@login_required()
def respond(identifier):
    verified();r=one('SELECT * FROM community_connections WHERE id=?',(identifier,))
    if not r or g.user['id'] not in (r['sender_id'],r['receiver_id']):abort(404)
    action=data().get('action')
    if action in ('accept','decline'):
        if r['receiver_id']!=g.user['id'] or r['status']!='pending':abort(409,'Only the recipient can respond to a pending request.')
        db().execute('UPDATE community_connections SET status=? WHERE id=?',('accepted' if action=='accept' else 'declined',identifier))
    elif action=='withdraw':db().execute("UPDATE community_connections SET status='withdrawn' WHERE id=?",(identifier,))
    else:abort(400,'Choose accept, decline or withdraw.')
    audit('community.connection',identifier,action);db().commit();return jsonify(ok=True)


@community.post('/api/community/events')
@login_required('donor','ngo','admin')
def new_event():
    verified();d=data()
    if d.get('consent') is not True:abort(400,'Confirm this public event may be shown to signed-in members. Use a public landmark, not a private home address.')
    start,end=date(d,'starts_at'),date(d,'ends_at')
    if not now()<parse_time(end)<=now()+timedelta(days=90) or parse_time(start)>=parse_time(end) or parse_time(start)<now()-timedelta(days=1):abort(400,'Choose a valid event window ending within 90 days.')
    if one("SELECT count(*) n FROM community_events WHERE owner_id=? AND status='open' AND ends_at>?",(g.user['id'],stamp()))['n']>=20:abort(429,'Close an existing event before posting another.')
    cur=db().execute('''INSERT INTO community_events(owner_id,title,description,address,lat,lng,starts_at,ends_at,expected_meals,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?)''',(g.user['id'],text(d,'title',120),text(d,'description',1000),text(d,'address',300),number(d,'lat',-90,90),number(d,'lng',-180,180),start,end,number(d,'expected_meals',1,100000,True),stamp()))
    audit('community.event',cur.lastrowid);db().commit();return jsonify(id=cur.lastrowid),201


@community.post('/api/community/events/<int:identifier>')
@login_required()
def event_action(identifier):
    verified();event=one('SELECT * FROM community_events WHERE id=?',(identifier,))
    if not event:abort(404)
    action=data().get('action')
    if action=='cancel':
        if event['owner_id']!=g.user['id'] and g.user['role']!='admin':abort(403)
        db().execute("UPDATE community_events SET status='cancelled' WHERE id=?",(identifier,))
    elif action=='leave':db().execute('DELETE FROM community_interest WHERE event_id=? AND user_id=?',(identifier,g.user['id']))
    elif action=='interest':
        if event['status']!='open' or parse_time(event['ends_at'])<=now():abort(409,'This event is closed.')
        if event['owner_id']==g.user['id']:abort(400,'You host this event.')
        db().execute('INSERT OR IGNORE INTO community_interest VALUES(?,?,?)',(identifier,g.user['id'],stamp()))
    else:abort(400,'Choose interest, leave or cancel.')
    audit('community.event.'+action,identifier);db().commit();return jsonify(ok=True)
