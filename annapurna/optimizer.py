"""Capacity and pickup/delivery deadline routing, with an explicit fallback."""
import math
from .safety import now, parse_time


def distance(a, b):
    lat1, lng1, lat2, lng2 = map(math.radians, (a['lat'], a['lng'], b['lat'], b['lng']))
    x = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lng2-lng1)/2)**2
    return 6371*2*math.atan2(math.sqrt(x), math.sqrt(max(0, 1-x)))


def travel(a, b):
    return max(1, math.ceil(distance(a, b)*1.3/25*60))


def route(driver, jobs, force_fallback=False, roads=False):
    at = now()
    nodes = [dict(lat=driver['lat'], lng=driver['lng'], label='Vehicle start', kind='start', load=0, deadline=1440)]
    pairs = []
    initial = 0
    for job in jobs:
        mins = int((parse_time(job['deadline'])-at).total_seconds()/60)
        if mins <= 0:
            return dict(feasible=False, reason='A consumption or receiving deadline has passed.', engine='validation')
        pickup = None
        if job['status'] != 'picked_up':
            pickup = len(nodes)
            nodes.append(dict(lat=job['pickup_lat'], lng=job['pickup_lng'], label=job['title'],
                              kind='pickup', load=job['meals'], deadline=mins,
                              delivery_id=job['id'], address=job['pickup_address']))
        else:
            initial += job['meals']
        drop = len(nodes)
        nodes.append(dict(lat=job['drop_lat'], lng=job['drop_lng'], label=job['ngo_name'],
                          kind='dropoff', load=-job['meals'], deadline=mins,
                          delivery_id=job['id'], address=job['drop_address']))
        if pickup:
            pairs.append((pickup, drop))
    if initial > driver['capacity']:
        return dict(feasible=False, reason='Vehicle capacity is exceeded.', engine='validation')
    if not jobs:
        return dict(feasible=True, engine='none', stops=[], distance_km=0, duration_minutes=0)
    # A co-located dummy end makes an open route; its incoming cost is zero.
    nodes.append(dict(lat=driver['lat'], lng=driver['lng'], label='End', kind='end', load=0, deadline=1440))
    end = len(nodes)-1
    road=None; road_warning=''
    if roads:
        from .maps import road_matrix, MapUnavailable
        try: road=road_matrix(nodes[:-1])
        except MapUnavailable as e: road_warning=str(e)
    matrix = [[0 if i == end or j == end or i == j else
               (max(1,math.ceil(road['durations'][i][j]/60)) if road else travel(a,b))+(0 if i==0 else 5)
               for j,b in enumerate(nodes)] for i,a in enumerate(nodes)]
    engine = 'greedy fallback'
    order = []
    if not force_fallback:
        try:
            from ortools.constraint_solver import pywrapcp, routing_enums_pb2
        except ImportError:
            pass
        else:
            engine = 'OR-Tools'
            manager = pywrapcp.RoutingIndexManager(len(nodes), 1, [0], [end])
            model = pywrapcp.RoutingModel(manager)
            transit = model.RegisterTransitCallback(lambda i,j: matrix[manager.IndexToNode(i)][manager.IndexToNode(j)])
            model.SetArcCostEvaluatorOfAllVehicles(transit)
            model.AddDimension(transit, 0, 1440, True, 'Time')
            time = model.GetDimensionOrDie('Time')
            demand_cb = model.RegisterUnaryTransitCallback(lambda i: nodes[manager.IndexToNode(i)]['load'])
            model.AddDimensionWithVehicleCapacity(demand_cb, 0, [driver['capacity']], False, 'Load')
            model.GetDimensionOrDie('Load').CumulVar(model.Start(0)).SetValue(initial)
            for i in range(1,end):
                time.CumulVar(manager.NodeToIndex(i)).SetRange(0,nodes[i]['deadline'])
            for pickup, drop in pairs:
                p,d = manager.NodeToIndex(pickup), manager.NodeToIndex(drop)
                model.AddPickupAndDelivery(p,d)
                model.solver().Add(model.VehicleVar(p)==model.VehicleVar(d))
                model.solver().Add(time.CumulVar(p)<=time.CumulVar(d))
            params = pywrapcp.DefaultRoutingSearchParameters()
            params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
            params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
            params.time_limit.seconds = 1
            solution = model.SolveWithParameters(params)
            if not solution:
                return dict(feasible=False, engine=engine, reason='No route found within capacity/deadlines in the solver time limit. Try another vehicle.')
            index = model.Start(0)
            while not model.IsEnd(index):
                node = manager.IndexToNode(index)
                if node:
                    order.append(node)
                index = solution.Value(model.NextVar(index))
    if engine == 'greedy fallback':
        pending = set(range(1,end))
        elapsed, load, previous = 0, initial, 0
        while pending:
            allowed = [i for i in pending if 0 <= load+nodes[i]['load'] <= driver['capacity'] and
                       not any(d==i and p in pending for p,d in pairs) and
                       elapsed+matrix[previous][i] <= nodes[i]['deadline']]
            if not allowed:
                return dict(feasible=False, engine=engine, reason='Fallback could not find a feasible route; install OR-Tools or use another vehicle.')
            nxt = min(allowed, key=lambda i:(nodes[i]['deadline'], matrix[previous][i]))
            elapsed += matrix[previous][nxt]
            load += nodes[nxt]['load']
            order.append(nxt)
            pending.remove(nxt)
            previous = nxt
    elapsed, km, previous = 0, 0, 0
    stops = []
    for i in order:
        elapsed += matrix[previous][i]
        km += road['distances'][previous][i]/1000 if road else distance(nodes[previous], nodes[i])*1.3
        stops.append({**nodes[i], 'eta_minutes':elapsed})
        previous = i
    geometry=None
    if road:
        from .maps import road_geometry
        try: geometry=road_geometry([nodes[0]]+[nodes[i] for i in order])
        except MapUnavailable as e: road_warning=str(e)
    return dict(feasible=True, engine=engine, stops=stops, distance_km=round(km,1),
                duration_minutes=elapsed, generated_at=at.isoformat(),start=nodes[0],
                road_routed=bool(road),geometry=geometry,road_warning=road_warning,
                assumptions=('OSRM road matrix using OpenStreetMap data; no live traffic. ' if road else
                'Estimated distances: haversine × 1.3; 25 km/h. Road routing unavailable or not requested. ')+
                '5 min per stop. Open route; meals are the vehicle capacity unit. Recheck feasibility before departure.')
