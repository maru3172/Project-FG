"""Dedicated fifth zones, cut into previously inaccessible regional mountains.

Config/FieldRaidZones.json is the authored source of truth. No existing patrol
zone is reused as the arena, and each basin has one continuous approach pass.
"""
from functools import lru_cache
import json
import math
from pathlib import Path
import world_layout as w

DEFINITIONS=json.loads((Path(__file__).resolve().parent.parent/'Config/FieldRaidZones.json').read_text(encoding='utf-8'))['regions']


def path_sample(r,x,y):
    data=DEFINITIONS[r];points=data['route_xy'];best=math.inf;progress=0
    lengths=[math.dist(a,b) for a,b in zip(points,points[1:])];total=sum(lengths);elapsed=0
    for a,b,length in zip(points,points[1:],lengths):
        dx=b[0]-a[0];dy=b[1]-a[1];den=dx*dx+dy*dy
        t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/den)) if den else 0
        d=math.hypot(x-a[0]-t*dx,y-a[1]-t*dy)
        if d<best:best=d;progress=(elapsed+t*length)/total
        elapsed+=length
    return best,progress


@lru_cache(maxsize=250000)
def height_at(r,x,y,original):
    data=DEFINITIONS[r];cx,cy,floor=data['position'];distance=math.hypot(x-cx,y-cy)
    result=original
    if distance<16500:
        detail=w.noise(x/3200,y/3200,r+887)*45*w.smooth(2500,8000,distance)
        collar=floor+3300+w.noise(x/5000,y/5000,r+941)*350
        carved=(floor+detail)*(1-w.smooth(8000,10500,distance))+collar*w.smooth(8000,10500,distance)
        blend=w.smooth(13000,16500,distance)
        result=carved*(1-blend)+original*blend
    # Broad enough for the terrain lattice and three players, with a curved
    # entry rather than a portal or a teleport into an old patrol clearing.
    route=data['route_xy']
    if min(p[0] for p in route)-4000<x<max(p[0] for p in route)+4000 and min(p[1] for p in route)-4000<y<max(p[1] for p in route)+4000:
        distance,progress=path_sample(r,x,y)
        if distance<3400:
            plane=data['entry_height']*(1-progress)+floor*progress
            blend=w.smooth(data['pass_width'],3400,distance)
            result=plane*(1-blend)+result*blend
    if math.hypot(x-cx,y-cy)>10700:
        # Keep inter-zone travel and existing patrol pads outside the closed
        # inner arena ring. Only the authored curved pass cuts that ring.
        road_distance,_=w.road_sample(r,x,y)
        weight=w.smooth(1200,3600,road_distance)
        for point in data.get('preserve_patrol_centers',[]):
            weight=min(weight,w.smooth(1800,4500,math.hypot(x-point[0],y-point[1])))
        result=original*(1-weight)+result*weight
    return result


def access_at(r,x,y):
    data=DEFINITIONS[r];cx,cy,_=data['position']
    d=math.hypot(x-cx,y-cy)
    basin=1-w.smooth(8000,10500,d)
    if d<60000:
        distance,_=path_sample(r,x,y)
        basin=max(basin,1-w.smooth(1800,3400,distance))
    return max(w.patrol_access(r,x,y),basin)


@lru_cache(maxsize=3)
def boundary(r):
    data=DEFINITIONS[r];cx,cy,_=data['position']
    points=[(cx+math.cos(i*math.tau/64)*data['zone_radius'],cy+math.sin(i*math.tau/64)*data['zone_radius']) for i in range(64)]
    # Ownership must follow the entire curved approach, including a bend on
    # the opposite side of the basin. It may cover blocked mountains between
    # bends, but must never leave a walkable transit strip without a zone.
    radius=data['pass_width']+1200
    for x,y in data['route_xy']:
        points.extend((x+math.cos(i*math.tau/12)*radius,y+math.sin(i*math.tau/12)*radius) for i in range(12))
    points=sorted(set(points))
    def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    lower=[];upper=[]
    for point in points:
        while len(lower)>=2 and cross(lower[-2],lower[-1],point)<=0:lower.pop()
        lower.append(point)
    for point in reversed(points):
        while len(upper)>=2 and cross(upper[-2],upper[-1],point)<=0:upper.pop()
        upper.append(point)
    return lower[:-1]+upper[:-1]


def owns(r,x,y):return w.contains(boundary(r),x,y)
