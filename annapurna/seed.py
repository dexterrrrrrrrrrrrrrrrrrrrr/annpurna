import click
from datetime import timedelta
from flask.cli import with_appcontext
from werkzeug.security import generate_password_hash
from . import db
from .safety import now, stamp, screen
import json

@click.command('seed')
@with_appcontext
def seed_command():
    """Add local demo accounts and records without resetting existing data."""
    seed()
    click.echo('Demo ready. Password: RescueDemo!2026. See README for accounts.')


def seed():
    accounts=[('donor','Green Table Kitchen','donor', 'Koramangala, Bengaluru',12.9352,77.6245,200,''),
              ('ngo','Asha Community Kitchen','ngo','Jayanagar, Bengaluru',12.9250,77.5938,200,''),
              ('driver','Arjun Kumar','driver','HSR Layout, Bengaluru',12.9116,77.6389,120,'KA 01 AB 2048 · insulated van'),
              ('admin','Rescue Coordinator','admin','Bengaluru',12.9716,77.5946,100,''),
              ('ngo2','Hope Shelter','ngo','Indiranagar, Bengaluru',12.9784,77.6408,150,''),
              ('driver2','Meera Shah','driver','Indiranagar, Bengaluru',12.9784,77.6408,60,'KA 03 CD 4621 · cargo bike')]
    ids={}
    demo_hash=generate_password_hash('RescueDemo!2026', method='pbkdf2:sha256:1000000')
    for alias,name,role,address,lat,lng,capacity,vehicle in accounts:
        email=alias+'@annapurna.local'
        old=db().execute('SELECT id FROM users WHERE email=?',(email,)).fetchone()
        if old:
            ids[alias]=old['id']
            continue
        cursor=db().execute('''INSERT INTO users(name,email,password,role,verified,address,lat,lng,capacity,vehicle,created_at)
 VALUES(?,?,?,?,1,?,?,?,?,?,?)''',(name,email,demo_hash,role,address,lat,lng,capacity,vehicle,stamp()))
        ids[alias]=cursor.lastrowid
    if db().execute('SELECT count(*) FROM foods').fetchone()[0]:
        db().commit()
        return
    for alias,title,meals,category in [('ngo','Lunch for our community',160,'vegetarian'),('ngo2','Evening shelter meals',120,'any')]:
        db().execute('INSERT INTO demands(ngo_id,title,meals,category,exclude_allergens,deadline,created_at) VALUES(?,?,?,?,?,?,?)',
                     (ids[alias],title,meals,category,'nuts,peanuts',stamp(now()+timedelta(hours=6)),stamp()))
    for title,category,meals,weight,storage,temp,status,age in [
        ('Fresh vegetable pulao','vegetarian',60,18,'hot',65,'available',45),
        ('Whole-wheat chapati & dal','vegetarian',40,12,'hot',64,'available',60),
        ('Seasonal fruit boxes','vegan',30,9,'chilled',4,'pending',30),
        ('Packed vegetable sandwiches','vegetarian',25,7.5,'chilled',12,'blocked',180)]:
        f=dict(donor_id=ids['donor'],title=title,category=category,meals=meals,weight=weight,allergens='wheat' if 'chapati' in title or 'sandwiches' in title else '',
               prepared_at=stamp(now()-timedelta(minutes=age)),consume_by=stamp(now()+timedelta(hours=5)),storage=storage,
               temperature=temp,ambient_minutes=15,packaged=1,contaminated=0,address='Green Table Kitchen, Koramangala, Bengaluru',lat=12.9352,lng=77.6245,
               notes='Demo batch. Keep covered and inspect at every handoff.',status=status,
               screening='',review_note='Demo human review recorded.' if status=='available' else '',created_at=stamp())
        f['screening']=json.dumps(screen(f))
        db().execute(f'INSERT INTO foods({",".join(f)}) VALUES({",".join("?" for _ in f)})',tuple(f.values()))
    db().commit()


@click.command('create-admin')
@click.option('--email', prompt=True)
@click.option('--name', prompt=True)
@click.password_option(confirmation_prompt=True)
@with_appcontext
def admin_command(email, name, password):
    """Create an administrator without adding demo data."""
    email=email.strip().lower()
    if '@' not in email or len(password)<12 or not name.strip():
        raise click.ClickException('Use a valid email, a name and at least 12 password characters.')
    if db().execute('SELECT id FROM users WHERE email=?',(email,)).fetchone():
        raise click.ClickException('Email already exists; existing passwords are never reset.')
    db().execute("INSERT INTO users(name,email,password,role,verified,address,lat,lng,created_at) VALUES(?,?,?,'admin',1,'Set your profile',0,0,?)",
                 (name.strip(),email,generate_password_hash(password,method='pbkdf2:sha256:1000000'),stamp()))
    db().commit()
    click.echo('Administrator created.')
