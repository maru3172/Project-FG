"""Ordinary patrol placements, derived from each region's real routes and ground."""
import math
from functools import lru_cache
import world_layout as w

def surface(r,x,y):
    step=1250;ox,oy=w.REGIONS[r]['min']
    ax=ox+math.floor((x-ox)/step)*step;ay=oy+math.floor((y-oy)/step)*step
    tx=(x-ax)/step;ty=(y-ay)/step
    a=w.height(r,ax,ay);b=w.height(r,ax+step,ay);c=w.height(r,ax,ay+step);d=w.height(r,ax+step,ay+step)
    dx=(b-a if tx>ty else d-c)/step;dy=(d-b if tx>ty else c-a)/step
    height=a+(b-a)*tx+(d-b)*ty if tx>ty else a+(d-c)*tx+(c-a)*ty
    return height,1/math.sqrt(1+dx*dx+dy*dy)

def corridor_gap(r,x,y):
    import raid_geography
    best=raid_geography.path_sample(r,x,y)[0]
    for ax,ay,dx,dy,length2,_,_ in w.SEGMENTS[r]:
        t=max(0,min(1,((x-ax)*dx+(y-ay)*dy)/length2))
        best=min(best,math.hypot(x-ax-t*dx,y-ay-t*dy))
    return best


@lru_cache(maxsize=1)
def camps():
    output=[]
    for zone_index,zone in enumerate(w.ZONES):
        r=zone['region'];sx,sy=zone['spawn_xy'];candidates=[]
        def consider(x,y):
            import raid_geography
            if w.zone_at(r,x,y)!=zone_index:return
            if raid_geography.owns(r,x,y) or corridor_gap(r,x,y)<7500:return
            if min(math.dist((x,y),z['spawn_xy']) for z in w.ZONES[r*4:r*4+4])<8500:return
            if min(math.dist((x,y),z['event_xy']) for z in w.ZONES[r*4:r*4+4])<3000:return
            if w.patrol_access(r,x,y)<.75:return
            height,normal=surface(r,x,y)
            if normal<.84:return
            candidates.append((x,y,height))
        for road in (road for road in w.ROADS if road['region']==r):
            for a,b in zip(road['xy'],road['xy'][1:]):
                steps=max(1,math.ceil(math.dist(a,b)/1800))
                for i in range(steps):
                    t=i/steps;x=a[0]+(b[0]-a[0])*t;y=a[1]+(b[1]-a[1])*t
                    consider(x+500,y-400)
        for radius in [10000,15000,21000,26000]:
            for i in range(32):
                angle=i*2*math.pi/32+zone_index*.31
                consider(sx+math.cos(angle)*radius,sy+math.sin(angle)*radius)
        xs=[p[0] for p in zone['boundary']];ys=[p[1] for p in zone['boundary']]
        for x in range(math.ceil(min(xs)/3500)*3500,math.floor(max(xs)/3500)*3500+1,3500):
            for y in range(math.ceil(min(ys)/3500)*3500,math.floor(max(ys)/3500)*3500+1,3500):consider(x,y)
        assert candidates,zone['id']
        selected=[]
        for n in range(3):
            available=[p for p in candidates if all(math.dist(p[:2],q[:2])>9500 for q in selected)]
            assert available,('Not enough dispersed, walkable patrol positions',zone['id'])
            p=min(available,key=lambda p:math.dist(p[:2],(sx,sy))) if not selected else max(available,key=lambda p:min(math.dist(p[:2],q[:2]) for q in selected))
            selected.append(p)
            output.append({'id':zone['id']+f'_Patrol{n+1:02d}','region':r,'zone':zone_index,'position':p,'yaw':math.degrees(math.atan2(sy-p[1],sx-p[0])),'group_size':3})
    return output

if __name__=='__main__':
    import json
    points=camps();print(json.dumps({'groups':len(points),'per_region':[sum(c['region']==r for c in points) for r in range(3)],'potential_enemies':sum(c['group_size'] for c in points)}))
