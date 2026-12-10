import functools
import io
import json
import math
import secrets
from datetime import timedelta
from flask import Blueprint, abort, g, jsonify, render_template, request, session, Response
from werkzeug.security import generate_password_hash, check_password_hash
from . import db
from .safety import now, stamp, parse_time, screen, NOTICE
from .optimizer import distance, travel, route

bp = Blueprint('api', __name__)
CATEGORIES = ('vegetarian', 'vegan', 'non_vegetarian', 'packaged')
ALLERGENS = {'milk', 'egg', 'fish', 'shellfish', 'nuts', 'peanuts', 'wheat', 'soy', 'sesame', 'unknown'}


def one(sql, params=()):
    row = db().execute(sql, params).fetchone()
    return dict(row) if row else None


def rows(sql, params=()):
    return [dict(x) for x in db().execute(sql, params).fetchall()]


def data():
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        abort(400, 'A JSON object is required.')
    return d


def text(d, key, maximum=500, default=None):
    v = d.get(key, default)
    if not isinstance(v, str) or not v.strip() or len(v)>maximum:
        abort(400, f'{key}: enter text between 1 and {maximum} characters.')
    return v.strip()


def number(d, key, low, high, integer=False):
    v = d.get(key)
    if isinstance(v, bool):
        abort(400, f'{key}: enter a number.')
    try:
        n = float(v)
    except (ValueError, TypeError):
        abort(400, f'{key}: enter a number.')
    if not math.isfinite(n) or not low <= n <= high or (integer and n != int(n)):
        abort(400, f'{key}: enter a number from {low} to {high}.')
    return int(n) if integer else n


def choice(d, key, allowed):
    v = d.get(key)
    if v not in allowed:
        abort(400, f'{key}: choose one of {", ".join(allowed)}.')
    return v


def boolean(d, key):
    if type(d.get(key)) is not bool:
        abort(400, f'{key}: choose true or false.')
    return d[key]


def date(d, key):
    try:
        return stamp(parse_time(d.get(key)))
    except ValueError as e:
        abort(400, f'{key}: {e}')


def allergens(d, key):
    a = d.get(key, [])
    if not isinstance(a, list) or any(not isinstance(x,str) or x not in ALLERGENS for x in a):
        abort(400, 'Choose allergens from the listed options.')
    return ','.join(sorted(set(a)))


def login_required(*roles):
    def outer(fn):
        @functools.wraps(fn)
        def inner(*args, **kwargs):
            g.user = one('SELECT * FROM users WHERE id=? AND active=1', (session.get('uid'),))
            if not g.user:
                abort(401, 'Please sign in.')
            if roles and g.user['role'] not in roles:
                abort(403, 'This action is not available for your role.')
            return fn(*args, **kwargs)
        return inner
    return outer


def verified():
    if not g.user['verified']:
        abort(403, 'An administrator must verify your account first.')


def audit(action, entity, detail=''):
    db().execute('INSERT INTO audit(actor_id,action,entity,detail,created_at) VALUES(?,?,?,?,?)',
                 (g.user['id'], action, str(entity), detail, stamp()))


def event(delivery_id, action, detail=''):
    db().execute('INSERT INTO events(delivery_id,actor_id,action,detail,created_at) VALUES(?,?,?,?,?)',
                 (delivery_id, g.user['id'], action, detail, stamp()))
    audit(action, f'delivery:{delivery_id}', detail)


def public_user(u):
    return {k:v for k,v in u.items() if k not in ('password',)}


def food_query():
    return 'SELECT f.*, u.name donor_name FROM foods f JOIN users u ON u.id=f.donor_id'


def delivery_query():
    return '''SELECT d.*, f.title, f.meals, f.category, f.donor_id, f.consume_by, f.prepared_at,
 f.storage, f.temperature, f.ambient_minutes, f.packaged, f.contaminated,
 f.address pickup_address, f.lat pickup_lat, f.lng pickup_lng,
 n.ngo_id, n.deadline demand_deadline, u.name ngo_name, u.address drop_address,
 u.lat drop_lat, u.lng drop_lng, r.name driver_name, v.name donor_name
 FROM deliveries d JOIN foods f ON f.id=d.food_id JOIN demands n ON n.id=d.demand_id
 JOIN users u ON u.id=n.ngo_id JOIN users v ON v.id=f.donor_id
 LEFT JOIN users r ON r.id=d.driver_id'''


def delivery_get(delivery_id):
    d = one(delivery_query()+' WHERE d.id=?', (delivery_id,))
    if not d:
        abort(404, 'Rescue not found.')
    if g.user['role'] != 'admin' and g.user['id'] not in (d['donor_id'], d['ngo_id'], d['driver_id']):
        abort(403, 'This rescue belongs to another account.')
    return d


def job(d):
    return {**d, 'deadline':min(screen(d)['deadline'], d['demand_deadline'])}


def driver_route(driver, extra=None, roads=False):
    jobs = rows(delivery_query()+" WHERE d.driver_id=? AND d.status IN ('assigned','picked_up')", (driver['id'],))
    if extra:
        jobs.append(extra)
    vehicle = dict(driver)
    moving = next((j for j in jobs if j.get('location_at')), None)
    if moving:
        latest = max((j for j in jobs if j.get('location_at')), key=lambda j:j['location_at'])
        vehicle.update(lat=latest['lat'], lng=latest['lng'])
    return route(vehicle, [job(d) for d in jobs], roads=roads)


@bp.get('/')
def index():
    return render_template('index.html')


@bp.get('/api/session')
def current():
    session.setdefault('csrf', secrets.token_hex(32))
    u = one('SELECT * FROM users WHERE id=? AND active=1', (session.get('uid'),))
    return jsonify(user=public_user(u) if u else None, csrf=session['csrf'])


@bp.post('/api/login')
def login():
    d = data()
    email, password = text(d,'email',254).lower(), text(d,'password',128)
    # Bounded, per-session retry counter; deployment should also rate-limit by IP.
    attempts = session.get('attempts', [])
    cutoff = (now()-timedelta(minutes=5)).timestamp()
    attempts = [t for t in attempts if t>cutoff]
    if len(attempts)>=10:
        abort(429, 'Too many attempts. Try again in five minutes.')
    u = one('SELECT * FROM users WHERE email=? AND active=1', (email,))
    if not u or not check_password_hash(u['password'], password):
        session['attempts'] = attempts+[now().timestamp()]
        abort(401, 'Email or password is incorrect.')
    session.clear()
    session.update(uid=u['id'], csrf=secrets.token_hex(32))
    return jsonify(user=public_user(u), csrf=session['csrf'])


@bp.post('/api/logout')
def logout():
    session.clear()
    session['csrf'] = secrets.token_hex(32)
    return jsonify(ok=True, csrf=session['csrf'])


@bp.post('/api/register')
def register():
    d = data()
    role = choice(d,'role',('donor','ngo','driver'))
    email = text(d,'email',254).lower()
    if '@' not in email or '.' not in email.split('@')[-1]:
        abort(400, 'Enter a valid email address.')
    password = text(d,'password',128)
    if len(password)<12:
        abort(400, 'Use a password of at least 12 characters.')
    if one('SELECT id FROM users WHERE email=?',(email,)):
        abort(409, 'An account already uses this email.')
    cursor = db().execute('''INSERT INTO users(name,email,password,role,verified,address,lat,lng,created_at)
 VALUES(?,?,?,?,?,?,?,?,?)''',(text(d,'name',100),email,generate_password_hash(password, method="pbkdf2:sha256:1000000"),role,
                             int(role=='donor'),text(d,'address'),number(d,'lat',-90,90),number(d,'lng',-180,180),stamp()))
    db().commit()
    session.clear()
    session.update(uid=cursor.lastrowid, csrf=secrets.token_hex(32))
    return jsonify(user=public_user(one('SELECT * FROM users WHERE id=?',(cursor.lastrowid,))),csrf=session['csrf']),201


@bp.put('/api/profile')
@login_required()
def profile():
    d = data()
    capacity = number(d,'capacity',1,10000,True)
    db().execute('BEGIN IMMEDIATE')
    if g.user['role']=='ngo':
        reserved=one('SELECT COALESCE(sum(reserved),0) total FROM demands WHERE ngo_id=?',(g.user['id'],))['total']
        if capacity<reserved: abort(409,'Capacity cannot be below currently reserved meals.')
        if reserved and any(str(d.get(k))!=str(g.user[k]) for k in ('address','lat','lng')):
            abort(409,'Resolve active reservations before changing the receiving location.')
    # Keep existing reservations valid when changing capacity or coordinates.
    if g.user['role']=='driver' and one("SELECT id FROM deliveries WHERE driver_id=? AND status IN ('assigned','picked_up')",(g.user['id'],)):
        abort(409, 'Finish active deliveries before changing vehicle capacity or starting location.')
    db().execute('UPDATE users SET name=?,address=?,lat=?,lng=?,capacity=?,available=?,vehicle=? WHERE id=?',
                 (text(d,'name',100),text(d,'address'),number(d,'lat',-90,90),number(d,'lng',-180,180),capacity,
                  int(boolean(d,'available')),text(d,'vehicle',100,'Unspecified'),g.user['id']))
    audit('profile.updated',g.user['id'])
    db().commit()
    return jsonify(ok=True)


@bp.get('/api/state')
@login_required()
def state():
    u, role = g.user, g.user['role']
    condition, args = '', ()
    if role=='donor':
        condition,args=' WHERE f.donor_id=?',(u['id'],)
    elif role=='ngo':
        condition,args=" WHERE (f.status='available' AND ?=1) OR f.id IN (SELECT food_id FROM deliveries WHERE demand_id IN (SELECT id FROM demands WHERE ngo_id=?))",(u['verified'],u['id'])
    elif role=='driver':
        condition,args=' WHERE f.id IN (SELECT food_id FROM deliveries WHERE driver_id=?)',(u['id'],)
    foods = rows(food_query()+condition+' ORDER BY f.id DESC',args)
    for f in foods:
        f['screening'] = screen(f)
        from .vision import photo_summary
        photo=one('SELECT * FROM food_photos WHERE food_id=?',(f['id'],))
        f['photo']=photo_summary(photo) if photo else None
        estimate=one('SELECT result FROM quantity_estimates WHERE food_id=?',(f['id'],))
        f['quantity_estimate']=json.loads(estimate['result']) if estimate else None
    deliveries = rows(delivery_query()+' ORDER BY d.id DESC')
    deliveries = [d for d in deliveries if role=='admin' or u['id'] in (d['donor_id'],d['ngo_id'],d['driver_id'])]
    for d in deliveries:
        d['events'] = rows('SELECT e.*,u.name actor FROM events e JOIN users u ON u.id=e.actor_id WHERE delivery_id=? ORDER BY e.id',(d['id'],))
        d['screening'] = screen(d)
    demands = rows('''SELECT n.*, u.name ngo_name, u.lat, u.lng, u.address FROM demands n JOIN users u ON u.id=n.ngo_id
 WHERE n.ngo_id=? OR (? IN ('admin','donor') AND u.verified=1) ORDER BY n.id DESC''',(u['id'],role))
    users = [public_user(x) for x in rows('SELECT * FROM users ORDER BY id')] if role=='admin' else []
    log = rows('SELECT a.*, u.name actor FROM audit a JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 100') if role=='admin' else []
    counts = {status:sum(f['status']==status for f in foods) for status in ('pending','available','blocked','received')}
    analytics = dict(listings=len(foods),available=sum(f['status']=='available' and f['screening']['result']!='blocked' for f in foods),pending=counts['pending'],
                     meals_received=sum(d['received_meals'] or 0 for d in deliveries if d['status']=='received'),
                     active_rescues=sum(d['status'] not in ('received','cancelled') for d in deliveries),
                     status_counts={s:sum(f['status']==s for f in foods) for s in sorted(set(f['status'] for f in foods))},
                     daily=rows('''SELECT substr(e.created_at,1,10) day, sum(d.received_meals) meals
 FROM events e JOIN deliveries d ON d.id=e.delivery_id WHERE e.action='received'
 AND (?='admin' OR d.driver_id=? OR d.food_id IN (SELECT id FROM foods WHERE donor_id=?)
 OR d.demand_id IN (SELECT id FROM demands WHERE ngo_id=?)) GROUP BY day ORDER BY day''',(role,u['id'],u['id'],u['id'])))
    return jsonify(user=public_user(u), foods=foods, demands=demands, deliveries=deliveries, users=users,
                   audit=log, analytics=analytics, notice=NOTICE)


@bp.post('/api/screen')
@login_required('donor','admin')
def preview_screen():
    f = validate_food(data())
    return jsonify(screen(f))


def validate_food(d):
    return dict(title=text(d,'title',120), category=choice(d,'category',CATEGORIES),
                meals=number(d,'meals',1,10000,True), weight=number(d,'weight',0.1,10000),
                allergens=allergens(d,'allergens'), prepared_at=date(d,'prepared_at'),consume_by=date(d,'consume_by'),
                storage=choice(d,'storage',('chilled','hot','ambient','unknown')),temperature=number(d,'temperature',-30,150),
                ambient_minutes=number(d,'ambient_minutes',0,14400,True),packaged=int(boolean(d,'packaged')),
                contaminated=int(boolean(d,'contaminated')),address=text(d,'address'),lat=number(d,'lat',-90,90),
                lng=number(d,'lng',-180,180),notes=str(d.get('notes',''))[:500])


@bp.post('/api/foods')
@login_required('donor')
def create_food():
    verified()
    declaration=data()
    f = validate_food(declaration)
    result = screen(f)
    db().execute('BEGIN IMMEDIATE')
    photo_id=declaration.get('photo_id')
    if photo_id:
        if not isinstance(photo_id,str): abort(400,'Invalid photo identifier.')
        photo=one('SELECT * FROM food_photos WHERE id=? AND owner_id=?',(photo_id,g.user['id']))
        if not photo: abort(403,'Use a photo uploaded by your account.')
        if photo['food_id'] or photo['status']!='complete':
            abort(409,'Wait for completed analysis and use a photo not already attached to a batch.')
    estimate_id=declaration.get('estimate_id')
    if estimate_id:
        estimate=one('SELECT * FROM quantity_estimates WHERE id=? AND owner_id=?',(str(estimate_id),g.user['id']))
        if not estimate or estimate['photo_id']!=photo_id or estimate['food_id']:abort(409,'Use your unattached estimate for this exact photo.')
        if declaration.get('estimate_acknowledged') is not True:abort(400,'Acknowledge the planning estimate and confirm the proposed quantities.')
    f.update(donor_id=g.user['id'], screening=json.dumps(result),
             status='blocked' if result['result']=='blocked' else 'pending',created_at=stamp())
    cols=','.join(f)
    cursor=db().execute(f'INSERT INTO foods({cols}) VALUES({",".join("?" for _ in f)})',tuple(f.values()))
    if photo_id:
        db().execute('UPDATE food_photos SET food_id=? WHERE id=?',(cursor.lastrowid,photo_id))
    if estimate_id:db().execute('UPDATE quantity_estimates SET food_id=? WHERE id=?',(cursor.lastrowid,estimate_id))
    audit('food.submitted',cursor.lastrowid,result['result'])
    db().commit()
    return jsonify(id=cursor.lastrowid,screening=result),201


@bp.post('/api/foods/<int:food_id>/review')
@login_required('admin')
def review_food(food_id):
    d=data()
    action=choice(d,'action',('approve','reject'))
    db().execute('BEGIN IMMEDIATE')
    f=one('SELECT * FROM foods WHERE id=?',(food_id,))
    if not f: abort(404,'Listing not found.')
    if f['status'] not in ('pending','available'): abort(409,'Listing cannot be reviewed in its current state.')
    result=screen(f)
    if action=='approve':
        if result['result']=='blocked': abort(409,'Screening currently blocks this listing: '+' '.join(result['reasons']))
        if not boolean(d,'inspected'): abort(400,'Confirm that a human inspection has been completed.')
        photo=one('SELECT id FROM food_photos WHERE food_id=?',(food_id,))
        if photo and d.get('photo_reviewed') is not True:
            abort(400,'Review the photograph and AI observations, and acknowledge any discrepancies or concerns.')
        if photo:
            audit('photo.reviewed',photo['id'],'Photo and model observations acknowledged during batch inspection.')
    note=text(d,'note',500)
    db().execute('UPDATE foods SET status=?,review_note=? WHERE id=?',('available' if action=='approve' else 'rejected',note,food_id))
    audit('food.'+action,food_id,note)
    db().commit()
    return jsonify(ok=True)


@bp.post('/api/foods/<int:food_id>/cancel')
@login_required('donor')
def cancel_food(food_id):
    cursor=db().execute("UPDATE foods SET status='cancelled' WHERE id=? AND donor_id=? AND status IN ('pending','available','blocked')",(food_id,g.user['id']))
    if not cursor.rowcount: abort(409,'Only your unallocated listings can be cancelled.')
    audit('food.cancelled',food_id)
    db().commit()
    return jsonify(ok=True)


@bp.post('/api/demands')
@login_required('ngo')
def create_demand():
    verified()
    d=data()
    deadline=date(d,'deadline')
    if parse_time(deadline)<=now(): abort(400,'Receiving deadline must be in the future.')
    cursor=db().execute('''INSERT INTO demands(ngo_id,title,meals,category,exclude_allergens,deadline,created_at)
 VALUES(?,?,?,?,?,?,?)''',(g.user['id'],text(d,'title',120),number(d,'meals',1,10000,True),
                         choice(d,'category',('any',)+CATEGORIES),allergens(d,'exclude_allergens'),deadline,stamp()))
    audit('demand.created',cursor.lastrowid)
    db().commit()
    return jsonify(id=cursor.lastrowid),201


@bp.post('/api/demands/<int:demand_id>/close')
@login_required('ngo')
def close_demand(demand_id):
    db().execute('BEGIN IMMEDIATE')
    n=one('SELECT * FROM demands WHERE id=? AND ngo_id=?',(demand_id,g.user['id']))
    if not n: abort(404,'Demand not found.')
    if n['reserved']: abort(409,'Complete or cancel reserved rescues before closing the demand.')
    db().execute("UPDATE demands SET status='closed' WHERE id=?",(demand_id,))
    audit('demand.closed',demand_id)
    db().commit()
    return jsonify(ok=True)


def candidates(food):
    screening=screen(food)
    if food['status']!='available' or screening['result']=='blocked': return []
    demands=rows('''SELECT n.*, u.name ngo_name, u.lat, u.lng, u.capacity, u.verified, u.active
 FROM demands n JOIN users u ON u.id=n.ngo_id WHERE n.status='open' AND u.verified=1 AND u.active=1''')
    result=[]
    for n in demands:
        remaining=n['meals']-n['reserved']-n['fulfilled']
        # Capacity is the total quantity currently reserved for the organization.
        reserved=one('SELECT COALESCE(sum(reserved),0) total FROM demands WHERE ngo_id=?',(n['ngo_id'],))['total']
        if food['meals']>remaining or food['meals']+reserved>n['capacity']: continue
        if n['category']!='any' and n['category']!=food['category']: continue
        if set(filter(None,n['exclude_allergens'].split(','))) & set(filter(None,food['allergens'].split(','))): continue
        minutes=min(screening['remaining_minutes'],int((parse_time(n['deadline'])-now()).total_seconds()/60))
        km=distance(food,n)*1.3
        if minutes<travel(food,n)+10: continue
        fulfillment=n['fulfilled']/max(1,n['meals'])
        score=round(100-min(km*2,35)-fulfillment*20+min(food['meals']/remaining*15,15),1)
        result.append(dict(demand_id=n['id'],ngo_id=n['ngo_id'],ngo_name=n['ngo_name'],title=n['title'],
                           remaining=remaining,distance_km=round(km,1),score=score,
                           explanation=f'{round(km,1)} km estimated • {remaining} meals needed • {round(fulfillment*100)}% fulfilled • dietary/allergen checks match'))
    return sorted(result,key=lambda n:(-n['score'],n['distance_km'],n['demand_id']))


@bp.get('/api/foods/<int:food_id>/matches')
@login_required('admin','ngo')
def matches(food_id):
    verified()
    f=one('SELECT * FROM foods WHERE id=?',(food_id,))
    if not f: abort(404,'Listing not found.')
    result=candidates(f)
    if g.user['role']=='ngo': result=[n for n in result if n['ngo_id']==g.user['id']]
    return jsonify(matches=result)


@bp.post('/api/allocate')
@login_required('admin','ngo')
def allocate():
    verified()
    d=data()
    food_id=number(d,'food_id',1,10**9,True)
    demand_id=number(d,'demand_id',1,10**9,True)
    db().execute('BEGIN IMMEDIATE')
    f=one('SELECT * FROM foods WHERE id=?',(food_id,))
    n=one('SELECT * FROM demands WHERE id=?',(demand_id,))
    if not f or not n: abort(404,'Food or demand not found.')
    if g.user['role']=='ngo' and n['ngo_id']!=g.user['id']: abort(403,'Choose your own demand.')
    if not any(c['demand_id']==demand_id for c in candidates(f)):
        abort(409,'This match no longer meets availability, screening, demand, capacity or deadline requirements.')
    db().execute("UPDATE foods SET status='allocated' WHERE id=?",(food_id,))
    db().execute('UPDATE demands SET reserved=reserved+? WHERE id=?',(f['meals'],demand_id))
    cursor=db().execute('INSERT INTO deliveries(food_id,demand_id,token,created_at) VALUES(?,?,?,?)',
                        (food_id,demand_id,secrets.token_urlsafe(24),stamp()))
    event(cursor.lastrowid,'allocated',f"{f['meals']} meals reserved")
    db().commit()
    return jsonify(id=cursor.lastrowid),201


@bp.post('/api/deliveries/<int:delivery_id>/assign')
@login_required('admin')
def assign(delivery_id):
    driver_id=number(data(),'driver_id',1,10**9,True)
    db().execute('BEGIN IMMEDIATE')
    d=delivery_get(delivery_id)
    if d['status']!='allocated': abort(409,'Only an allocated rescue can be assigned.')
    driver=one("SELECT * FROM users WHERE id=? AND role='driver' AND verified=1 AND active=1 AND available=1",(driver_id,))
    if not driver or not driver['vehicle']: abort(400,'Choose a verified, available driver with a vehicle.')
    if screen(d)['result']=='blocked': abort(409,'Food no longer passes screening.')
    plan=driver_route(driver,{**d,'status':'assigned'})
    if not plan['feasible']: abort(409,plan['reason'])
    db().execute("UPDATE deliveries SET driver_id=?,status='assigned' WHERE id=?",(driver_id,delivery_id))
    db().execute("UPDATE foods SET status='assigned' WHERE id=?",(d['food_id'],))
    event(delivery_id,'assigned',driver['name'])
    db().commit()
    return jsonify(ok=True,route=plan)


@bp.get('/api/routes/<int:driver_id>')
@login_required('admin','driver')
def get_route(driver_id):
    if g.user['role']=='driver' and driver_id!=g.user['id']: abort(403,'Choose your own vehicle.')
    driver=one("SELECT * FROM users WHERE id=? AND role='driver'",(driver_id,))
    if not driver: abort(404,'Driver not found.')
    return jsonify(driver_route(driver,roads=request.args.get('roads')=='1'))


@bp.post('/api/deliveries/<int:delivery_id>/action')
@login_required()
def delivery_action(delivery_id):
    payload=data()
    action=choice(payload,'action',('pickup','deliver','receive','cancel'))
    db().execute('BEGIN IMMEDIATE')
    d=delivery_get(delivery_id)
    if action in ('pickup','deliver'):
        if g.user['role']!='driver' or g.user['id']!=d['driver_id']: abort(403,'Only the assigned driver can do this.')
        verified()
        expected='assigned' if action=='pickup' else 'picked_up'
        if d['status']!=expected: abort(409,'The rescue has already changed state. Refresh before trying again.')
        if action=='pickup':
            onboard=one("SELECT COALESCE(sum(f.meals),0) total FROM deliveries r JOIN foods f ON f.id=r.food_id WHERE r.driver_id=? AND r.status='picked_up'",(g.user['id'],))['total']
            if onboard+d['meals']>g.user['capacity']: abort(409,'Unload an onboard batch before picking this one up; vehicle capacity would be exceeded.')
        if action=='pickup' and screen(d)['result']=='blocked': abort(409,'Screening blocks pickup. Contact the administrator and cancel this rescue.')
        if action=='pickup' and parse_time(d['demand_deadline'])<=now(): abort(409,'The receiving deadline has passed.')
        if not boolean(payload,'inspected'): abort(400,'Confirm packaging and handling were checked at handoff.')
        status='picked_up' if action=='pickup' else 'delivered'
        note=str(payload.get('note',''))[:500]
        if screen(d)['result']=='blocked': note='OVERDUE / BLOCKED ON ARRIVAL. '+note
        db().execute('UPDATE deliveries SET status=?,note=? WHERE id=?',(status,note,delivery_id))
    elif action=='receive':
        if g.user['role']!='ngo' or g.user['id']!=d['ngo_id']: abort(403,'Only the receiving NGO can confirm receipt.')
        verified()
        if d['status']!='delivered': abort(409,'The driver must mark the rescue delivered first.')
        received=number(payload,'received_meals',0,d['meals'],True)
        note=text(payload,'note',500)
        if received and not boolean(payload,'inspected'): abort(400,'Inspect the food before accepting receipt.')
        if received and screen(d)['result']=='blocked': abort(409,'This batch is now blocked. Record zero accepted meals and a rejection reason.')
        status='received'
        db().execute('UPDATE deliveries SET status=?,received_meals=?,note=? WHERE id=?',(status,received,note,delivery_id))
        db().execute('UPDATE demands SET reserved=reserved-?,fulfilled=fulfilled+? WHERE id=?',(d['meals'],received,d['demand_id']))
    else:
        if g.user['role'] not in ('admin','ngo') or (g.user['role']=='ngo' and g.user['id']!=d['ngo_id']): abort(403,'Only the administrator or receiving NGO can cancel.')
        if d['status'] in ('received','cancelled'): abort(409,'Rescue is already closed.')
        status='cancelled'
        note=text(payload,'note',500)
        db().execute('UPDATE deliveries SET status=?,note=? WHERE id=?',(status,note,delivery_id))
        db().execute('UPDATE demands SET reserved=reserved-? WHERE id=?',(d['meals'],d['demand_id']))
    db().execute('UPDATE foods SET status=? WHERE id=?',(status,d['food_id']))
    event(delivery_id,status,note)
    db().commit()
    return jsonify(ok=True)


@bp.post('/api/deliveries/<int:delivery_id>/location')
@login_required('driver')
def location(delivery_id):
    verified()
    d=delivery_get(delivery_id)
    if d['driver_id']!=g.user['id'] or d['status'] not in ('assigned','picked_up'): abort(409,'Only active assigned deliveries can share location.')
    p=data()
    lat,lng=number(p,'lat',-90,90),number(p,'lng',-180,180)
    # A driver's shared position applies to all rescues in the same vehicle.
    db().execute("UPDATE deliveries SET lat=?,lng=?,location_at=? WHERE driver_id=? AND status IN ('assigned','picked_up')",
                 (lat,lng,stamp(),g.user['id']))
    audit('location.shared',delivery_id)
    db().commit()
    return jsonify(ok=True)


@bp.post('/api/users/<int:user_id>/verify')
@login_required('admin')
def verify_user(user_id):
    p=data()
    user=one('SELECT * FROM users WHERE id=?',(user_id,))
    if not user: abort(404,'Account not found.')
    if user['role']=='admin': abort(400,'Administrator accounts cannot be changed here.')
    value=boolean(p,'verified')
    if not value and one("SELECT d.id FROM deliveries d JOIN demands n ON n.id=d.demand_id WHERE d.status NOT IN ('received','cancelled') AND (d.driver_id=? OR n.ngo_id=?)",(user_id,user_id)):
        abort(409,'Resolve active rescues before withdrawing verification.')
    db().execute('UPDATE users SET verified=? WHERE id=?',(int(value),user_id))
    audit('user.verified',user_id,text(p,'note',500))
    db().commit()
    return jsonify(ok=True)


def trace_record(token):
    # Possession of the random QR token reveals only non-contact batch history.
    d=one('''SELECT d.id,d.status,d.received_meals,d.food_id,f.title,f.category,f.meals,
 f.prepared_at,f.consume_by,f.storage,f.temperature,f.ambient_minutes,f.packaged,f.contaminated
 FROM deliveries d JOIN foods f ON f.id=d.food_id WHERE d.token=?''',(token,))
    if not d: abort(404,'Trace record not found.')
    d['events']=rows('SELECT action,created_at FROM events WHERE delivery_id=? ORDER BY id',(d['id'],))
    d['screening']=screen(d)
    return d


@bp.get('/trace/<token>')
def trace_page(token):
    return render_template('trace.html',record=trace_record(token),notice=NOTICE)


@bp.get('/api/deliveries/<int:delivery_id>/qr.svg')
@login_required()
def qr(delivery_id):
    d=delivery_get(delivery_id)
    import qrcode
    import qrcode.image.svg
    url=request.url_root.rstrip('/')+'/trace/'+d['token']
    img=qrcode.make(url,image_factory=qrcode.image.svg.SvgPathImage,box_size=7,border=4)
    buffer=io.BytesIO()
    img.save(buffer)
    return Response(buffer.getvalue(),mimetype='image/svg+xml')


@bp.get('/api/health')
def health():
    db().execute('SELECT 1')
    return jsonify(status='ok',app='ANNAPURNA')
