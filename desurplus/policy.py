"""Conservative screening constraints, not validated shelf-life predictions."""
import time,math
NOTICE='Self-reported handling; no safety certification. Trained inspection and local approved procedures required.'
def screening(b,at=None):
 at=at or time.time();reasons=[];policy=getattr(b,'policy',None) or {};sensor=policy.get('telemetry');danger=None
 if policy.get('operational_block'):reasons.append(policy['operational_block'])
 if policy.get('telemetry_required'):
  if not sensor:reasons.append('A fresh reading is required from the bound device.')
  elif at-sensor['at']>300:reasons.append('Device telemetry is stale; dispatch requires human intervention.')
  if policy.get('telemetry_gap'):reasons.append('Device history has an unobserved gap; do not infer missing handling.')
 if sensor:
  danger=sensor['danger_minutes']+(max(0,at-sensor['at'])/60 if 5<sensor['tempC']<60 else 0)
  if danger>=240 or sensor['gasIndex']>=65 or policy.get('telemetry_critical'):reasons.append('Device exposure or gas escalation reached the blocking threshold.')
 if (getattr(b,'policy',None) or {}).get('inspection_failed'):reasons.append('Physical inspection failed; dispatch is blocked.')
 limit=60 if b.ambient_c>32 else 120
 exposure=max(b.ambient_minutes,(at-b.prepared_at)/60 if b.storage=='ambient' else 0)
 if b.prepared_at>at:reasons.append('Preparation cannot be in the future.')
 if not b.packaged or not b.handling_known:reasons.append('Covered packaging and known handling required.')
 if b.storage=='chilled' and b.temperature>5:reasons.append('Chilled declaration above 5 C.')
 if b.storage=='hot' and b.temperature<60:reasons.append('Hot declaration below conservative 60 C threshold.')
 if exposure>=limit:reasons.append('Cumulative ambient exposure limit reached.')
 # No generic food-type TTL: cap declared window under a conservative demo ceiling.
 deadline=min(b.declared_until,b.prepared_at+24*3600)
 if b.storage=='ambient':deadline=min(deadline,at+max(0,limit-exposure)*60)
 if sensor and 5<sensor['tempC']<60:deadline=min(deadline,at+max(0,240-danger)*60)
 if deadline<=at:reasons.append('Effective handling deadline has passed.')
 return dict(blocked=bool(reasons),reasons=reasons,deadline=deadline,minutes=max(0,math.floor((deadline-at)/60)),notice=NOTICE,version='screening-v2',device_danger_minutes=round(danger,2) if danger is not None else None,urgency='USE_NOW' if sensor and (sensor['gasIndex']>=38 or danger>=120) else 'WITHIN_CONFIGURED_LIMITS')
