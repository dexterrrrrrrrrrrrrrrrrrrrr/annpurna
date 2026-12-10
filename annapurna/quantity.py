"""Auditable planning ranges from visual evidence and explicit physical calibration."""
import json
import math
import secrets
from flask import Blueprint, g, abort, jsonify
from . import db
from .api import login_required, verified, data, number, choice, one, audit
from .safety import stamp

quantity=Blueprint('quantity',__name__)
SCHEMA='''CREATE TABLE IF NOT EXISTS quantity_estimates (
 id TEXT PRIMARY KEY, photo_id TEXT NOT NULL REFERENCES food_photos(id),
 owner_id INTEGER NOT NULL REFERENCES users(id), food_id INTEGER UNIQUE REFERENCES foods(id),
 inputs TEXT NOT NULL, result TEXT NOT NULL, created_at TEXT NOT NULL);'''
NOTICE=('Planning estimate, not measured weight, a calibrated confidence interval, a complete meal '
        'or a safety assessment. Hidden food, perspective, recipe density and serving size can change the result. '
        'Check the batch before committing quantities; actual accepted meals remain recorded at receipt.')


def calculate(observation,d):
    if observation.get('food_present')!='yes' or observation.get('image_suitability')!='usable':
        abort(409,'Use a usable photo with visible food before estimating quantity.')
    mode=choice(d,'mode',('photo','count','container'))
    assumptions=[];volume=None;mass=None;visible=None;fill_source=None
    if mode=='photo':
        from .vision import validate_analysis
        validate_analysis(observation)
        q=observation.get('photo_quantity')
        if not q:
            abort(409,'This older analysis has no direct quantity estimate. Analyze a new photo to use photo-only estimation.')
        if q['status']!='estimated':
            abort(409,'The photo does not support a useful quantity estimate. '+q['evidence'])
        mass=[q['weight_low_kg'],q['weight_high_kg']]
        serving=q['portion_g']
        portions=q.get('servings_range') or [math.floor(mass[0]*1000/serving),math.floor(mass[1]*1000/serving)]
        assumptions=[*q['assumptions'],f"Visual basis: {q['basis'].replace('_',' ')}. {q['evidence']}",
                     (f'{serving:g} g of the pictured food per person.' if serving is not None else 'Mixed-food serving count uses the limiting component.')+' Portions are a planning proxy, not a complete meal or nutritional guarantee.',
                     'Photo-only estimate: real scale and depth were not measured; the weight interval is a heuristic, not a validated confidence interval.']
    elif mode=='count':
        index=number(d,'item_index',0,19,True)
        items=observation['food_items']
        if index>=len(items) or type(items[index].get('visible_units')) is not int or items[index]['visible_units']<1:
            abort(400,'Choose a food item with a visible count. Bulk trays cannot be counted as meals.')
        if d.get('confirm_individual_food_units') is not True:
            abort(400,'Confirm these are individual food items, not containers, and that the photo shows the whole batch.')
        visible=items[index]['visible_units'];per_portion=number(d,'units_per_portion',1,100,True)
        # Deliberately broad heuristic for model miscounts; not a calibrated confidence interval.
        low=max(0,math.floor(visible*0.8));high=math.ceil(visible*1.2)
        portions=[math.floor(low/per_portion),math.floor(high/per_portion)]
        assumptions=[f'Model observed {visible} visible {items[index]["name"]} units; heuristic ±20% count allowance.',
                     f'{per_portion} individual units per portion; only the pictured batch is included.']
        if d.get('unit_weight_low_g') not in (None,'') or d.get('unit_weight_high_g') not in (None,''):
            a=number(d,'unit_weight_low_g',1,10000);b=number(d,'unit_weight_high_g',a,10000)
            mass=[low*a/1000,high*b/1000]
            assumptions.append(f'User supplied {a:g}–{b:g} g per edible unit; no weight was inferred from pixels.')
    else:
        if d.get('confirm_single_container') is not True:
            abort(400,'Confirm this is one uniform container and the dimensions describe its usable interior.')
        shape=choice(d,'shape',('rectangular','cylindrical'))
        height=number(d,'height_cm',0.5,100)
        if shape=='rectangular':
            length=number(d,'length_cm',1,200);width=number(d,'width_cm',1,200)
            capacity=length*width*height;dimensions=f'{length:g} × {width:g} × {height:g} cm'
        else:
            diameter=number(d,'diameter_cm',1,200);capacity=math.pi*(diameter/2)**2*height
            dimensions=f'{diameter:g} cm diameter × {height:g} cm height'
        hint=observation.get('quantity_hint') or {}
        if d.get('use_model_fill') is True:
            low,high=hint.get('fill_fraction_low'),hint.get('fill_fraction_high')
            if hint.get('kind')!='bulk' or type(low) not in (int,float) or type(high) not in (int,float) or not 0<low<=high<=1:
                abort(409,'The model could not judge container fill. Enter an observed fill range or take a clearer side view.')
            fill_source='model visual suggestion'
        else:
            low=number(d,'fill_low_percent',1,100)/100;high=number(d,'fill_high_percent',low*100,100)/100
            fill_source='user observed fill range'
        # Interior geometry / fill ambiguity adds ±15%, independent of recipe-density bounds.
        volume=[capacity*low*0.85/1000,capacity*high*1.15/1000]
        preset=choice(d,'density_preset',('cooked_rice','custom'))
        if preset=='cooked_rice':
            density_low,density_high=0.55,0.85
            assumptions.append('Cooked rice assumption: 0.55–0.85 g/mL. Broad planning range around USDA household rice measures, not recipe-specific calibration.')
        else:
            density_low=number(d,'density_low_g_ml',0.05,3);density_high=number(d,'density_high_g_ml',density_low,3)
            assumptions.append(f'User-supplied food density {density_low:g}–{density_high:g} g/mL.')
        mass=[volume[0]*density_low,volume[1]*density_high]
        serving=number(d,'portion_g',25,1500)
        portions=[math.floor(mass[0]*1000/serving),math.floor(mass[1]*1000/serving)]
        assumptions.extend([f'{shape.title()} interior {dimensions} ({capacity/1000:.2f} L full capacity); one uniform container, no extrapolation to hidden trays.',
            f'{low*100:g}–{high*100:g}% fill from {fill_source}, plus heuristic ±15% geometry allowance.',
            f'{serving:g} g of this food per portion. A rice portion is not a complete meal.'])
    if mass and mass[1]>10000:abort(400,'Estimate exceeds the supported batch weight; check your dimensions and units.')
    return dict(method=('visual-components-v1' if observation.get('photo_quantity',{}).get('conversion_version') else 'photo-only-prior-v1') if mode=='photo' else 'photo-calibration-v1',mode=mode,visible_units=visible,
        volume_l_range=[round(v,2) for v in volume] if volume else None,
        weight_kg_range=[round(v,3) for v in mass] if mass else None,
        portions_range=portions,fill_source=fill_source,assumptions=assumptions,notice=NOTICE)


@quantity.post('/api/photos/<photo_id>/estimate')
@login_required('donor')
def estimate(photo_id):
    verified();photo=one('SELECT * FROM food_photos WHERE id=? AND owner_id=?',(photo_id,g.user['id']))
    if not photo:abort(404)
    if photo['status']!='complete' or photo['food_id']:abort(409,'Estimate a completed photo before attaching it to a listing.')
    if one('SELECT count(*) n FROM quantity_estimates WHERE photo_id=?',(photo_id,))['n']>=30:abort(429,'Estimate limit for this photo reached. Verify the batch with a measurement.')
    d=data();analysis=json.loads(photo['analysis']);result=calculate(analysis['observations'],d)
    identifier=secrets.token_hex(16)
    db().execute('INSERT INTO quantity_estimates VALUES(?,?,?,NULL,?,?,?)',
        (identifier,photo_id,g.user['id'],json.dumps(d),json.dumps(result),stamp()))
    audit('quantity.estimated',identifier,result['mode']);db().commit()
    return jsonify(id=identifier,**result),201
