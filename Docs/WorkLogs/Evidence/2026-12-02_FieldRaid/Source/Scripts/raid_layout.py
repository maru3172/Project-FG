"""Deterministic field-raid clearings and ordinary combat cover on actual terrain."""
from functools import lru_cache
import heapq
import math
import boss_layout
import patrol_layout as patrol
import world_layout as w

RAID_NAMES=['철갑 수확자 · 몰록','백야 관측병기 · 보레아스','뿌리의 포식자 · 베르단트']
ARENA_NAMES=['무너진 수확장','빙하 관측 분지','침식된 제단']
PREFERRED_ZONES=[3,6,8]


def _route(r, start, end):
    """Terrain-only A*: editor nav/capsule walking is a separate later check."""
    from traversal_geometry import geometry
    geometry_data=geometry(r)
    step=1250;ox,oy=w.REGIONS[r]['min']
    def cell(p):return (round((p[0]-ox)/step-.5),round((p[1]-oy)/step-.5))
    def point(c):return (ox+(c[0]+.5)*step,oy+(c[1]+.5)*step)
    @lru_cache(maxsize=None)
    def ground(c):
        x,y=point(c)
        ix,iy=c
        if not (0<=ix<geometry_data['nx'] and 0<=iy<geometry_data['ny']):return None
        if not geometry_data['reachable'][iy*geometry_data['nx']+ix]:return None
        if not w.contains(w.REGIONS[r]['boundary'],x,y):return None
        z,n=patrol.surface(r,x,y)
        return z if n>=.76 else None
    a,b=cell(start),cell(end)
    if ground(a) is None or ground(b) is None:return None
    q=[(0,a)];cost={a:0};parent={}
    while q:
        _,c=heapq.heappop(q)
        if c==b:
            route=[c]
            while route[-1]!=a:route.append(parent[route[-1]])
            return [(*start,patrol.surface(r,*start)[0])]+[(*point(i),ground(i)) for i in reversed(route)]+[(*end,patrol.surface(r,*end)[0])]
        for dx,dy in [(1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)]:
            n=(c[0]+dx,c[1]+dy);z=ground(n)
            if z is None or abs(z-ground(c))>step*math.hypot(dx,dy)*.6:continue
            if dx and dy and (ground((c[0]+dx,c[1])) is None or ground((c[0],c[1]+dy)) is None):continue
            v=cost[c]+step*math.hypot(dx,dy)*(1+abs(z-ground(c))/step)
            if v<cost.get(n,math.inf):
                cost[n]=v;parent[n]=c;heapq.heappush(q,(v+math.dist(point(n),point(b)),n))
    return None


@lru_cache(maxsize=1)
def raids():
    import raid_geography as geography
    result=[]
    for data in geography.DEFINITIONS:
        r=data['region'];x,y,_=data['position'];entrance=data['entrance_zone']
        route=_route(r,w.ZONES[entrance]['spawn_xy'],(x,y))
        assert route,('Dedicated raid has no continuous approach',r)
        result.append(dict(data,name=RAID_NAMES[r],arena_name=ARENA_NAMES[r],position=(x,y,patrol.surface(r,x,y)[0]),
                           route=route,health=[14000,15500,13500][r],recommended_players=3))
    return result


def cover_clusters():
    result=[]
    for c in patrol.camps():
        r=c['region'];zi=c['zone'];x,y,_=c['position']
        # One irregular cluster near each of the three patrols in every zone.
        for a in [c['yaw']+95,c['yaw']-100,c['yaw']+150,c['yaw']-50]:
            a=math.radians(a);cx=x+math.cos(a)*3300;cy=y+math.sin(a)*3300
            if w.zone_at(r,cx,cy)!=zi or patrol.surface(r,cx,cy)[1]<.87:continue
            if min(math.dist((cx,cy),z['spawn_xy']) for z in w.ZONES[r*4:r*4+4])<6000:continue
            if any(s['region']==r and math.dist((cx,cy),s['position'][:2])<9500 for s in raids()):continue
            result.append({'id':c['id']+'_Cover','region':r,'zone':zi,'position':(cx,cy,patrol.surface(r,cx,cy)[0]),
                           'yaw':math.degrees(math.atan2(y-cy,x-cx)),'enemy_origin':c['position']})
            break
    assert all(sum(c['zone']==z for c in result)>=2 for z in range(12)), 'Every zone needs multiple cover clusters'
    return result


if __name__=='__main__':
    import json
    print(json.dumps({'raids':raids(),'cover_clusters':len(cover_clusters())},ensure_ascii=False,indent=2))
