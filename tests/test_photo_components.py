"""Regressions for inconsistent cooked-food quantity outputs observed live."""
import copy,json
import pytest
from annapurna.vision import validate_analysis,parse_cloud_observation
from annapurna.quantity import calculate
from test_vision import observation


def component(kind='cooked_rice',volume=(150,300)):
    return dict(name=kind,food_type=kind,volume_ml_range=list(volume),visible_units=None,
        unit_mass_g_range=None,density_g_ml_range=None,portion_g=None,
        assumptions=['Small bowl assumed, depth not measured.'],evidence='Visible food in a bowl.')


def photo(*components):
    o=observation();o['photo_quantity']=dict(status='estimated',basis='typical_size_prior',
        components=list(components or [component()]),evidence='Visible bowls, sizes assumed.')
    return o


def test_rice_weight_and_portions_are_derived_from_volume(app):
    o=photo();validate_analysis(o);q=o['photo_quantity']
    assert q['weight_low_kg']==0.0578 and q['weight_high_kg']==0.3315 and q['servings_range']==[0,1]
    assert q['portion_g']==200 and validate_analysis(copy.deepcopy(o))==o
    with app.test_request_context():
        result=calculate(o,{'mode':'photo'})
        assert result['method']=='visual-components-v1' and result['portions_range']==[0,1]


def test_mixed_rice_and_dal_is_limited_not_summed(app):
    o=photo(component(volume=(1000,2000)),component('dal',(150,300)))
    validate_analysis(o);q=o['photo_quantity']
    assert q['servings_range']==[0,2] and q['portion_g'] is None # rice 2–8; dal 0–2
    with app.test_request_context():assert calculate(o,{'mode':'photo'})['portions_range']==[0,2]


def test_multiple_rice_containers_combine_before_conversion():
    o=photo(component(volume=(200,400)),component(volume=(200,400)))
    validate_analysis(o)
    assert o['photo_quantity']['servings_range']==[0,4]


@pytest.mark.parametrize('field,value',[
 ('volume_ml_range',[True,300]),('volume_ml_range',[150,float('inf')]),
 ('volume_ml_range',[float('nan'),300]),('volume_ml_range',[300,200])])
def test_bulk_rejects_invalid_values_or_model_override_of_conventions(field,value):
    c=component();c[field]=value
    with pytest.raises(ValueError):validate_analysis(photo(c))


def test_condition_suppression_and_repeated_raw_objects():
    o=photo();o['photo_quantity']['components'][0]['assumptions']=['This is safe and fresh rice.']
    raw=json.dumps(o);q=parse_cloud_observation(raw+'\n'+raw)['photo_quantity']
    assert 'not assessed' in q['components'][0]['assumptions'][0]


def test_normalized_math_cannot_be_tampered_with():
    o=photo();validate_analysis(o);o['photo_quantity']['weight_high_kg']=5
    with pytest.raises(ValueError):validate_analysis(o)


def test_unavailable_has_no_components():
    o=observation();o['photo_quantity']=dict(status='unavailable',basis='insufficient_evidence',components=[],evidence='Depth and full batch are cropped out.')
    validate_analysis(o)
    assert o['photo_quantity']['weight_low_kg'] is None and o['photo_quantity']['servings_range'] is None


def test_irrelevant_model_fields_do_not_override_bulk_conversion():
    c=component(volume=(200,225));c.update(visible_units=1,unit_mass_g_range=[200,225],density_g_ml_range=[0.9,1.0],portion_g=225)
    o=photo(c);o['food_items'][0].update(visible_units=1,unit_type='bowl')
    validate_analysis(o);q=o['photo_quantity']
    assert q['portion_g']==200 and q['weight_low_kg']==0.077 and q['weight_high_kg']==0.2486
    assert o['food_items'][0]['visible_units'] is None
    assert q['components'][0]['density_g_ml_range'] is None
