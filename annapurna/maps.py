"""Explicit OSM-backed lookup/routing, with persistent caches and global throttles."""
import hashlib
import json
import math
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request
from .network import urlopen
from flask import Blueprint, current_app, jsonify, request, abort
from . import db
from .api import login_required, data, text

maps=Blueprint('maps',__name__)

class MapUnavailable(Exception): pass


def fetch(service,path,params,ttl):
    base=current_app.config['NOMINATIM_URL' if service=='geocode' else 'OSRM_URL'].rstrip('/')
    if not base: raise MapUnavailable('This map service is disabled by the operator.')
    parsed=urlsplit(base)
    if parsed.scheme not in ('https','http') or not parsed.netloc or parsed.query or parsed.fragment:
        raise MapUnavailable('The map service URL is misconfigured.')
    url=base+path+'?'+urlencode(params)
    key=hashlib.sha256(url.encode()).hexdigest();at=time.time()
    cached=db().execute('SELECT body FROM map_cache WHERE key=? AND expires>?',(key,at)).fetchone()
    if cached: return json.loads(cached['body'])
    # Shared across threads/workers using this SQLite database; never sleep or bypass a limit.
    db().execute('BEGIN IMMEDIATE')
    last=db().execute('SELECT last FROM map_throttle WHERE service=?',(service,)).fetchone()
    if last and at-last['last']<1.0:
        db().rollback();raise MapUnavailable('Map service rate limit: wait a moment and try again.')
    db().execute('INSERT OR REPLACE INTO map_throttle(service,last) VALUES(?,?)',(service,at));db().commit()
    try:
        req=Request(url,headers={'User-Agent':current_app.config['MAP_USER_AGENT'],'Accept':'application/json'})
        with urlopen(req,timeout=8) as response:
            raw=response.read(2*1024*1024+1)
        if len(raw)>2*1024*1024: raise ValueError('oversized')
        result=json.loads(raw)
    except Exception:
        raise MapUnavailable('The map provider is unavailable. Coordinates and estimated planning remain usable.') from None
    db().execute('DELETE FROM map_cache WHERE expires<?',(at,))
    db().execute('INSERT OR REPLACE INTO map_cache(key,body,expires) VALUES(?,?,?)',(key,json.dumps(result),at+ttl))
    db().commit();return result


@maps.post('/api/maps/search')
@login_required('donor','ngo','driver','admin')
def search():
    d=data()
    if d.get('consent') is not True: abort(400,'Confirm permission to send a public place name to the map provider.')
    q=text(d,'query',180)
    if len(q)<3: abort(400,'Enter at least three characters.')
    try: result=fetch('geocode','/search',{'q':q,'format':'jsonv2','limit':5},86400*7)
    except MapUnavailable as e: return jsonify(error=str(e)),503
    places=[]
    try:
        for p in result[:5]:
            lat,lng=float(p['lat']),float(p['lon'])
            if math.isfinite(lat) and math.isfinite(lng) and -90<=lat<=90 and -180<=lng<=180:
                places.append(dict(label=str(p['display_name'])[:500],lat=lat,lng=lng))
    except (KeyError,ValueError,TypeError): return jsonify(error='Invalid map provider response.'),502
    return jsonify(places=places,attribution='© OpenStreetMap contributors, ODbL')


def coordinates(nodes):
    return ';'.join(f"{n['lng']:.6f},{n['lat']:.6f}" for n in nodes)


def road_matrix(nodes):
    if len(nodes)>25: raise MapUnavailable('Road planning supports at most 24 active stops.')
    r=fetch('route','/table/v1/driving/'+coordinates(nodes),{'annotations':'duration,distance'},300)
    n=len(nodes)
    if not isinstance(r,dict) or r.get('code')!='Ok': raise MapUnavailable('No road route connects these locations.')
    for field in ('durations','distances'):
        m=r.get(field,[])
        if not isinstance(m,list) or len(m)!=n or any(not isinstance(row,list) or len(row)!=n for row in m): raise MapUnavailable('Invalid road matrix.')
        if any(type(v) not in (float,int) or not math.isfinite(v) or v<0 for row in m for v in row):
            raise MapUnavailable('Some stops cannot be reached by road.')
    return r


def road_geometry(nodes):
    r=fetch('route','/route/v1/driving/'+coordinates(nodes),{'overview':'full','geometries':'geojson','steps':'false'},300)
    if not isinstance(r,dict) or r.get('code')!='Ok' or not isinstance(r.get('routes'),list) or not r['routes']:
        raise MapUnavailable('Road geometry unavailable.')
    first=r['routes'][0]
    geometry=first.get('geometry') if isinstance(first,dict) else None
    if not isinstance(geometry,dict) or geometry.get('type')!='LineString':
        raise MapUnavailable('Invalid road geometry.')
    points=geometry.get('coordinates')
    if not isinstance(points,list) or not 2<=len(points)<=100000:
        raise MapUnavailable('Invalid road geometry.')
    for point in points:
        if not isinstance(point,list) or len(point)!=2 or any(type(v) not in (float,int) or not math.isfinite(v) for v in point):
            raise MapUnavailable('Invalid road geometry.')
        if not -180<=point[0]<=180 or not -90<=point[1]<=90:
            raise MapUnavailable('Invalid road geometry.')
    return geometry
