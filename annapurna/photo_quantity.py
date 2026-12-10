"""Deterministic conversions for explicitly uncertain visual volume/item priors.

Densities and portions are broad, documented planning assumptions, not nutrition
prescriptions or measured food properties. No learned scale/depth reconstruction.
"""
import math
import re

PRESETS={'cooked_rice':((0.55,0.85),200), 'dal':((0.90,1.10),150)}
COMPONENT_KEYS={'name','food_type','volume_ml_range','visible_units','unit_mass_g_range','portion_g','density_g_ml_range','assumptions','evidence'}
INPUT_KEYS={'status','basis','components','evidence'}
OUTPUT_KEYS={'status','weight_low_kg','weight_high_kg','portion_g','basis','assumptions','evidence','components','servings_range','conversion_version'}


def text(v):return isinstance(v,str) and 0<len(v)<=1500

def bounds(values,minimum,maximum,spread=True):
    if not isinstance(values,list) or len(values)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in values):raise ValueError('photo quantity bounds')
    a,b=values
    if not minimum<=a<=b<=maximum or (spread and b<1.5*a):raise ValueError('photo quantity bounds')
    return a,b


def derive(q,observation):
    """Normalize v4 model input into the stored public quantity contract."""
    if not isinstance(q,dict):raise ValueError('photo_quantity')
    # Normalized analyses can be validated again when estimating a stored photo.
    if set(q)==OUTPUT_KEYS:
        source=dict(status=q['status'],basis=q['basis'],components=q['components'],evidence=q['evidence'])
        normalized=derive(source,observation)
        if normalized!=q:raise ValueError('photo quantity conversion mismatch')
        return q
    if set(q)!=INPUT_KEYS or q['status'] not in ('estimated','unavailable') or not text(q['evidence']):raise ValueError('photo_quantity')
    if not isinstance(q['components'],list) or len(q['components'])>10:raise ValueError('photo quantity components')
    if re.search(r'\b(?:safe|unsafe|fresh|freshness|ripe|overripe|edibility|spoilage|pathogens?)\b',q['evidence'],re.I):q['evidence']='Food condition is not assessed by quantity estimation; inspect and verify handling separately.'
    result=dict(status=q['status'],weight_low_kg=None,weight_high_kg=None,portion_g=None,
        basis=q['basis'],assumptions=[],evidence=q['evidence'],components=q['components'],servings_range=None,conversion_version='visual-components-v1')
    if q['status']=='unavailable':
        if q['components'] or q['basis']!='insufficient_evidence':raise ValueError('unavailable components')
        result['assumptions']=['A useful visual quantity prior could not be established.']
        return result
    if observation['food_present']!='yes' or observation['image_suitability']!='usable' or not q['components'] or q['basis'] not in ('visible_reference','typical_size_prior'):
        raise ValueError('photo quantity evidence')
    total=[0.,0.];groups={}
    for c in q['components']:
        if not isinstance(c,dict) or set(c)!=COMPONENT_KEYS or not text(c['name']) or not text(c['evidence']) or c['food_type'] not in (*PRESETS,'other_bulk','individual_item'):raise ValueError('photo quantity component')
        if not isinstance(c['assumptions'],list) or not 1<=len(c['assumptions'])<=8 or not all(text(a) for a in c['assumptions']):raise ValueError('component assumptions')
        kind=c['food_type']
        if kind in PRESETS:
            # Discard irrelevant model fields; these cannot override server presets.
            c.update(visible_units=None,unit_mass_g_range=None,density_g_ml_range=None,portion_g=None)
            a,b=bounds(c['volume_ml_range'],1,1_000_000,spread=False)
            a,b=a*.7,b*1.3
            density,portion=PRESETS[kind];mass=[a*density[0]/1000,b*density[1]/1000]
            result['assumptions'].append(f"{c['name']}: visual volume prior with heuristic ±30% scale allowance = {a:g}–{b:g} mL × planning density {density[0]:g}–{density[1]:g} g/mL = {mass[0]:.3f}–{mass[1]:.3f} kg; {portion:g} g per food portion. Volume and density are not measured.")
        elif kind=='individual_item':
            n=c['visible_units']
            if c['density_g_ml_range'] is not None:raise ValueError('individual density')
            if type(n) is not int or not 1<=n<=10000 or c['volume_ml_range'] is not None:raise ValueError('individual units')
            # Count must be corroborated by at least one visible food item, never a bowl/tray.
            if not any(i['name'].casefold()==c['name'].casefold() and i['visible_units']==n for i in observation['food_items']):raise ValueError('unconfirmed individual count')
            a,b=bounds(c['unit_mass_g_range'],1,10000,spread=False);portion=c['portion_g']
            mass=[math.floor(n*.8)*a/1000,math.ceil(n*1.2)*b/1000]
            result['assumptions'].append(f"{c['name']}: {n} visible individual items, heuristic ±20% count allowance, assumed {a:g}–{b:g} g per item; {portion} g per food portion.")
        else:
            if c['visible_units'] is not None or c['unit_mass_g_range'] is not None:raise ValueError('generic bulk units')
            a,b=bounds(c['volume_ml_range'],1,1_000_000,spread=False);a,b=a*.7,b*1.3
            density=bounds(c['density_g_ml_range'],0.05,3,spread=False);portion=c['portion_g']
            mass=[a*density[0]/1000,b*density[1]/1000]
            result['assumptions'].append(f"{c['name']}: visually assumed {a:g}–{b:g} mL × model-assumed density {density[0]:g}–{density[1]:g} g/mL = {mass[0]:.3f}–{mass[1]:.3f} kg; {portion} g per food portion. No physical measurement was supplied.")
        if kind in ('individual_item','other_bulk') and (type(portion) not in (int,float) or not 25<=portion<=1500):raise ValueError('component portion')
        total=[total[i]+mass[i] for i in (0,1)]
        # Repeated rice/dal containers combine; unlike foods constrain a combined plate.
        group=kind if kind in PRESETS else kind+':'+c['name'].casefold()
        g=groups.setdefault(group,dict(mass=[0.,0.],portion=portion))
        if g['portion']!=portion:raise ValueError('inconsistent component portion')
        g['mass']=[g['mass'][i]+mass[i] for i in (0,1)]
        claim=re.compile(r'\b(?:safe|unsafe|fresh|freshness|ripe|ripeness|overripe|edibility|spoilage|pathogens?)\b|(?:edible|suitable|fit)\s+(?:to eat|for consumption)',re.I)
        caution='Food condition is not assessed by quantity estimation; inspect and verify handling separately.'
        c['assumptions']=[caution if claim.search(a) else 'Model mass/density/serving claims are not used here; the structured conversion above governs the result.' if kind in PRESETS and re.search(r'densit|\bg/|\bkg\b|\bgrams?\b|portion|serving|requirement|satisfy|times the|1\.5',a,re.I) else a for a in c['assumptions']]
        if claim.search(c['evidence']):c['evidence']=caution
        result['assumptions'].extend(c['assumptions'])
    if total[1]>10000:raise ValueError('photo quantity mass limit')
    result['weight_low_kg'],result['weight_high_kg']=[round(v,4) for v in total]
    ranges=[[math.floor(g['mass'][i]*1000/g['portion']) for i in (0,1)] for g in groups.values()]
    result['servings_range']=[min(r[i] for r in ranges) for i in (0,1)]
    if len(groups)==1:result['portion_g']=next(iter(groups.values()))['portion']
    result['assumptions'].append('Mixed-food portions are limited by the least available required component; separate rice/dal serving counts are not added. These portion sizes are editable planning conventions, not nutrition advice or complete-meal certification.' if len(groups)>1 else 'This is a portion of the pictured food, not a complete-meal or nutritional guarantee.')
    return result
