"""Transparent demonstration policy. This code cannot establish food safety."""
from datetime import datetime, timezone, timedelta

NOTICE = 'Screening uses unverified, user-entered details. It does not certify food safety. A trained person must inspect food and follow applicable local procedures.'


def now():
    return datetime.now(timezone.utc)


def stamp(value=None):
    return (value or now()).isoformat(timespec='seconds')


def parse_time(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValueError()
        return parsed.astimezone(timezone.utc)
    except (ValueError, TypeError):
        raise ValueError('Use a valid date and time with a timezone.')


def screen(food, at=None):
    at = at or now()
    prepared, deadline = parse_time(food['prepared_at']), parse_time(food['consume_by'])
    age = (at-prepared).total_seconds()/60
    reasons = []
    if age < 0:
        reasons.append('Preparation time is in the future.')
    if deadline <= at or deadline <= prepared:
        reasons.append('The declared consumption deadline has passed or is invalid.')
    if age >= 24*60:
        reasons.append('Preparation exceeds the 24-hour demonstration policy limit.')
    if not food['packaged']:
        reasons.append('Food must be covered in clean, food-grade packaging.')
    if food['contaminated']:
        reasons.append('Spoilage, contamination or uncertain handling was reported.')
    storage, temp = food['storage'], float(food['temperature'])
    exposure = int(food['ambient_minutes'])
    if storage == 'ambient':
        exposure = max(exposure, max(0, age))
    elif storage == 'chilled' and temp > 5:
        reasons.append('Declared chilled temperature exceeds the 5°C policy threshold.')
    elif storage == 'hot' and temp < 60:
        reasons.append('Declared hot-holding temperature is below the 60°C policy threshold.')
    elif storage not in ('chilled', 'hot'):
        reasons.append('Storage conditions are unknown.')
    if exposure >= 120:
        reasons.append('Declared or elapsed ambient exposure reaches the 120-minute policy limit.')
    policy_deadline = prepared + timedelta(hours=24)
    if storage == 'ambient':
        policy_deadline = min(policy_deadline, at + timedelta(minutes=max(0, 120-exposure)))
    effective = min(deadline, policy_deadline)
    return dict(result='blocked' if reasons else 'review_required', reasons=reasons or [
        'Declared details meet the demonstration rules; human inspection is still required.'],
        deadline=stamp(effective), remaining_minutes=max(0, int((effective-at).total_seconds()/60)),
        policy='demo-v1', notice=NOTICE)
