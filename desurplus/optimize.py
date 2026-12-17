"""Joint integer allocation and expiry-aware multi-vehicle routing."""
import math,time,os
from urllib.request import urlopen
import json
from ortools.sat.python import cp_model
from ortools.constraint_solver import pywrapcp,routing_enums_pb2
from sqlalchemy import select
from .models import User,Batch,Demand,Shipment,Hub,HubTransfer,DemandPreference
from .policy import screening

def km(a,b):
 x,y,u,v=map(math.radians,(a.lat,a.lng,b.lat,b.lng));h=math.sin((u-x)/2)**2+math.cos(x)*math.cos(u)*math.sin((v-y)/2)**2
 return 6371*2*math.asin(min(1,math.sqrt(h)))
def minutes(a,b):return max(1,math.ceil(km(a,b)*1.3/25*60))
def tags(s):return {x.strip().lower() for x in s.split(',') if x.strip()}
def diet_matches(s,b,d):
 preference=s.get(DemandPreference,d.id)
 return not preference or preference.diet=='any' or (b.policy or {}).get('diet','unknown')==preference.diet
def compatible(b,d,r,at,s=None):
 check=screening(b,at)
 return (s is None or diet_matches(s,b,d)) and not check['blocked'] and r.open and r.verified and (d.category=='any' or d.category==b.category) and not(tags(b.allergens)&tags(d.excluded)) and (b.storage!='chilled' or r.cold) and (b.storage!='hot' or r.hot or r.immediate) and at+(minutes(b,r)+15)*60<min(check['deadline'],d.deadline)
def intake_used(s,rid,at=None):
 from datetime import datetime,timezone
 at=at or time.time();day=datetime.fromtimestamp(at,timezone.utc).replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
 from .models import Custody
 received_ids=set(s.scalars(select(Custody.shipment_id).where(Custody.action=='receipt',Custody.at>=day)))
 return sum((sh.accepted or 0) if sh.status=='received' else sh.meals for sh in s.scalars(select(Shipment).where(Shipment.receiver_id==rid,Shipment.status!='cancelled')) if sh.status!='received' or sh.id in received_ids)

def allocate(s):
 at=time.time();bs=list(s.scalars(select(Batch).where(Batch.status=='approved',Batch.remaining>0)));ds=list(s.scalars(select(Demand).where(Demand.remaining>0,Demand.deadline>at)))
 receivers={u.id:u for u in s.scalars(select(User).where(User.role=='receiver'))}
 model=cp_model.CpModel();edges={};scores={}
 for b in bs:
  for d in ds:
   r=receivers[d.receiver_id]
   if compatible(b,d,r,at,s):
    key=(b.id,d.id);edges[key]=model.NewIntVar(0,min(b.remaining,d.remaining),f'meals_{b.id}_{d.id}')
    # Bounded distance penalty cannot outweigh a single delivered meal globally.
    recent=sum(sh.accepted or 0 for sh in s.scalars(select(Shipment).where(Shipment.receiver_id==r.id,Shipment.created>at-7*86400)))
    scores[key]=d.urgency*100+(100 if recent==0 else 0)-min(99,round(km(b,r)))
 for b in bs:model.Add(sum(v for (bid,_),v in edges.items() if bid==b.id)<=b.remaining)
 for d in ds:model.Add(sum(v for (_,did),v in edges.items() if did==d.id)<=d.remaining)
 for rid,r in receivers.items():
  used=intake_used(s,rid,at)
  ids={d.id for d in ds if d.receiver_id==rid}
  model.Add(sum(v for (_,did),v in edges.items() if did in ids)<=max(0,r.capacity-used))
 if not edges:return dict(engine='OR-Tools CP-SAT',allocations=[],unallocated=sum(b.remaining for b in bs),reason='No compatible supply/demand pairs.')
 total=sum(b.remaining for b in bs);major=total*501+1
 model.Maximize(sum(v*(major+scores[k]) for k,v in edges.items()))
 solver=cp_model.CpSolver();solver.parameters.max_time_in_seconds=2;solver.parameters.num_search_workers=1
 result=solver.Solve(model)
 if result not in (cp_model.OPTIMAL,cp_model.FEASIBLE):return dict(engine='OR-Tools CP-SAT',allocations=[],unallocated=total,reason='No allocation found within solver budget.')
 rows=[dict(batch_id=k[0],demand_id=k[1],meals=solver.Value(v)) for k,v in edges.items() if solver.Value(v)>0]
 return dict(engine='OR-Tools CP-SAT',optimal=result==cp_model.OPTIMAL,allocations=rows,unallocated=total-sum(x['meals'] for x in rows))

def fleet(s,roads=False):
 at=time.time();jobs=list(s.scalars(select(Shipment).where(Shipment.status.in_(['allocated','assigned','picked_up']))));drivers=list(s.scalars(select(User).where(User.role=='driver',User.verified==True,User.open==True)))
 if len(jobs)>100:return dict(feasible=False,routes=[],dropped=[],reason='MVP limit: plan at most 100 active shipments at once.',at=at,road_matrix=False)
 if not jobs:return dict(feasible=True,engine='OR-Tools VRPTW',routes=[],dropped=[],at=at,road_matrix=False)
 if not drivers:return dict(feasible=False,routes=[],dropped=[j.id for j in jobs],reason='No verified available drivers.',at=at,road_matrix=False)
 nodes=[dict(lat=d.lat,lng=d.lng,kind='start',load=0,deadline=1440) for d in drivers];starts=list(range(len(drivers)));pairs=[];initial=[0]*len(drivers);driverids=[d.id for d in drivers]
 invalid=[];hub_links=[]
 for sh in jobs:
  b=s.get(Batch,sh.batch_id);d=s.get(Demand,sh.demand_id);r=s.get(User,sh.receiver_id)
  ttl=math.floor((min(screening(b,at)['deadline'],d.deadline)-at)/60)-10
  if screening(b,at)['blocked'] or ttl<1 or not diet_matches(s,b,d) or not r.open or not r.verified or bool(tags(b.allergens)&tags(d.excluded)) or (d.category!='any' and d.category!=b.category) or (b.storage=='chilled' and not r.cold) or (b.storage=='hot' and not (r.hot or r.immediate)):invalid.append(sh.id)
  ttl=max(0,min(1440,ttl))
  transfer=s.get(HubTransfer,sh.id);hub=s.get(Hub,transfer.hub_id) if transfer and transfer.mode=='hub' else None
  if hub and not hub.open:invalid.append(sh.id)
  origin=hub if hub and transfer.stage=='cleared' else b
  p=None
  if sh.status!='picked_up':
   p=len(nodes);nodes.append(dict(lat=origin.lat,lng=origin.lng,kind='pickup',load=sh.meals,deadline=ttl,shipment_id=sh.id,label=b.title))
  elif sh.driver_id not in driverids:return dict(feasible=False,routes=[],dropped=[],reason='An onboard shipment has no available assigned driver. Human intervention required.',at=at,road_matrix=False)
  else:initial[driverids.index(sh.driver_id)]+=sh.meals
  hidx=None
  if hub and transfer.stage=='scheduled':
   hidx=len(nodes);nodes.append(dict(lat=hub.lat,lng=hub.lng,kind='hub_check',load=0,deadline=ttl,shipment_id=sh.id,label=hub.name,service_minutes=12))
  q=len(nodes);nodes.append(dict(lat=r.lat,lng=r.lng,kind='dropoff',load=-sh.meals,deadline=ttl,shipment_id=sh.id,label=r.name))
  pairs.append((p,q,sh))
  if hidx is not None:hub_links.append((p,hidx,q,sh))
 if any(n>d.capacity for n,d in zip(initial,drivers)):return dict(feasible=False,routes=[],dropped=[],reason='Actual onboard load exceeds capacity.',at=at,road_matrix=False)
 ends=[]
 for d in drivers:ends.append(len(nodes));nodes.append(dict(lat=d.lat,lng=d.lng,kind='end',load=0,deadline=1440))
 warning='';road=None
 if roads:
  if os.getenv('ALLOW_PUBLIC_MAPS')!='1':warning='Public road API disabled. Using labeled distance estimates.'
  else:
   try:
    coords=';'.join(f"{n['lng']},{n['lat']}" for n in nodes)
    with urlopen('https://routing.openstreetmap.de/routed-car/table/v1/driving/'+coords+'?annotations=duration',timeout=8) as response:body=response.read(2000001)
    data=json.loads(body)
    if len(body)>2000000 or data.get('code')!='Ok':raise ValueError()
    road=data['durations']
    if len(road)!=len(nodes) or any(len(row)!=len(nodes) or any(v is None or v<0 or not math.isfinite(v) for v in row) for row in road):raise ValueError()
   except Exception:road=None;warning='Road service unavailable; using haversine estimates.'
 matrix=[[0 if j in ends or i==j else (max(1,math.ceil(road[i][j]/60)) if road else minutes(type('P',(),a),type('P',(),b)))+(0 if i in starts else a.get('service_minutes',5)) for j,b in enumerate(nodes)] for i,a in enumerate(nodes)]
 manager=pywrapcp.RoutingIndexManager(len(nodes),len(drivers),starts,ends);model=pywrapcp.RoutingModel(manager)
 cb=model.RegisterTransitCallback(lambda i,j:matrix[manager.IndexToNode(i)][manager.IndexToNode(j)])
 model.SetArcCostEvaluatorOfAllVehicles(cb);model.AddDimension(cb,0,1440,True,'Time');tm=model.GetDimensionOrDie('Time')
 loadcb=model.RegisterUnaryTransitCallback(lambda i:nodes[manager.IndexToNode(i)]['load'])
 model.AddDimensionWithVehicleCapacity(loadcb,0,[d.capacity for d in drivers],False,'Load');ld=model.GetDimensionOrDie('Load')
 for v,n in enumerate(initial):ld.CumulVar(model.Start(v)).SetValue(n)
 for p,q,sh in pairs:
  qi=manager.NodeToIndex(q);tm.CumulVar(qi).SetRange(0,nodes[q]['deadline'])
  if p is not None:
   pi=manager.NodeToIndex(p);tm.CumulVar(pi).SetRange(0,nodes[p]['deadline']);model.AddPickupAndDelivery(pi,qi)
   model.solver().Add(model.VehicleVar(pi)==model.VehicleVar(qi));model.solver().Add(tm.CumulVar(pi)<=tm.CumulVar(qi))
   model.AddDisjunction([pi],100000*sh.meals);model.AddDisjunction([qi],100000*sh.meals)
   model.solver().Add(model.ActiveVar(pi)==model.ActiveVar(qi))
   if sh.id in invalid:model.solver().Add(model.ActiveVar(pi)==0)
  else:
   model.SetAllowedVehiclesForIndex([driverids.index(sh.driver_id)],qi)
   if sh.id in invalid:return dict(feasible=False,routes=[],dropped=[],reason='An onboard batch is expired/blocked. Stop positive handoff and contact coordinator.',at=at,road_matrix=bool(road))
 for p,h,q,sh in hub_links:
  hi=manager.NodeToIndex(h);qi=manager.NodeToIndex(q)
  tm.CumulVar(hi).SetRange(0,nodes[h]['deadline'])
  model.solver().Add(model.VehicleVar(hi)==model.VehicleVar(qi));model.solver().Add(tm.CumulVar(hi)<=tm.CumulVar(qi));model.solver().Add(model.ActiveVar(hi)==model.ActiveVar(qi))
  if p is not None:
   pi=manager.NodeToIndex(p);model.solver().Add(tm.CumulVar(pi)<=tm.CumulVar(hi));model.AddDisjunction([hi],0)
  else:model.SetAllowedVehiclesForIndex([driverids.index(sh.driver_id)],hi)
 params=pywrapcp.DefaultRoutingSearchParameters();params.first_solution_strategy=(routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC if hub_links else routing_enums_pb2.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION)
 params.local_search_metaheuristic=routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH;params.time_limit.seconds=1
 sol=model.SolveWithParameters(params)
 if not sol:return dict(feasible=False,routes=[],dropped=[],reason='No feasible fleet route found within time budget. Check onboard jobs and deadlines.',at=at,road_matrix=bool(road))
 routes=[]
 for v,d in enumerate(drivers):
  idx=model.Start(v);stops=[]
  while not model.IsEnd(idx):
   n=manager.IndexToNode(idx)
   if n not in starts:
    eta=sol.Value(tm.CumulVar(idx));stops.append({**nodes[n], 'eta_minutes':eta,'eta':at+eta*60,'slack_minutes':nodes[n]['deadline']-eta})
   idx=sol.Value(model.NextVar(idx))
  if stops:routes.append(dict(driver_id=d.id,driver=d.name,vehicle=d.vehicle,stops=stops,start=dict(lat=d.lat,lng=d.lng),location_at=d.location_at))
 dropped=[sh.id for p,q,sh in pairs if p is not None and sol.Value(model.ActiveVar(manager.NodeToIndex(p)))==0]
 return dict(feasible=True,engine='OR-Tools multi-vehicle VRPTW',routes=routes,dropped=dropped,at=at,road_matrix=bool(road),warning=warning,assumptions='5 min service per stop (12 min at hubs) + 10 min handoff buffer; no live traffic. '+('OSRM road durations.' if road else 'Haversine x1.3 at 25 km/h.'))
