"""One deterministic provisional boss site per zone, on existing walkable ground."""
import math
from functools import lru_cache
import patrol_layout as patrol
import world_layout as w

NAMES = ['경작지 파수꾼','능선 사냥꾼','초원 추적자','마을 집행자',
         '설원 쇄빙자','관측소 감시관','분지 포식자','전초 지휘관',
         '성곽 파괴자','수림 잠복자','협곡 수문장','침수지 수호자']

def road_gap(r,x,y):
    # world_layout.road_sample intentionally culls segments beyond 50 m;
    # this placement clearance needs the actual distance to every route.
    best=math.inf
    for ax,ay,dx,dy,length2,_,_ in w.SEGMENTS[r]:
        t=max(0,min(1,((x-ax)*dx+(y-ay)*dy)/length2))
        best=min(best,math.hypot(x-ax-t*dx,y-ay-t*dy))
    return best


def perimeter_gap(r,x,y):
    result=math.inf;polygon=w.REGIONS[r]['boundary']
    for a,b in zip(polygon,polygon[1:]+polygon[:1]):
        dx=b[0]-a[0];dy=b[1]-a[1];t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy)))
        result=min(result,math.hypot(x-a[0]-t*dx,y-a[1]-t*dy))
    return result


@lru_cache(maxsize=1)
def bosses():
    camps = patrol.camps()
    result = []
    for index, zone in enumerate(w.ZONES):
        r = zone['region']
        import raid_geography
        candidates=[]
        xs=[p[0] for p in zone['boundary']];ys=[p[1] for p in zone['boundary']]
        for x in range(math.ceil(min(xs)/2500)*2500,math.floor(max(xs)/2500)*2500+1,2500):
            for y in range(math.ceil(min(ys)/2500)*2500,math.floor(max(ys)/2500)*2500+1,2500):
                if w.zone_at(r,x,y)!=index or raid_geography.owns(r,x,y) or w.patrol_access(r,x,y)<.75:continue
                if perimeter_gap(r,x,y)<20000:continue
                if road_gap(r,x,y)<7000:continue
                if min(math.dist((x,y),z['spawn_xy']) for z in w.ZONES[r*4:r*4+4])<11000:continue
                if min(math.dist((x,y),z['event_xy']) for z in w.ZONES[r*4:r*4+4])<3500:continue
                if min(math.dist((x,y),c['position'][:2]) for c in camps if c['region']==r)<3500:continue
                if any(p['region']==r and math.dist((x,y),p['position'][:2])<16000 for p in result):continue
                height,normal=patrol.surface(r,x,y)
                if normal<.86:continue
                samples=[patrol.surface(r,x+math.cos(a*math.tau/8)*2500,y+math.sin(a*math.tau/8)*2500) for a in range(8)]
                if min(n for _,n in samples)<.76:continue
                candidates.append((x,y,height))
        assert candidates,('No off-route boss pocket',zone['id'])
        point=min(candidates,key=lambda p:abs(math.dist(p[:2],zone['spawn_xy'])-18000)+.6*math.dist(p[:2],zone['label_xy'])+max(0,22000-perimeter_gap(r,*p[:2]))*3+max(0,10000-road_gap(r,*p[:2]))*2)
        result.append({'id':zone['id']+'_Boss','name':NAMES[index],'region':r,'zone':index,
                       'position':point,'health':900,
                       'yaw':math.degrees(math.atan2(zone['spawn_xy'][1]-point[1],zone['spawn_xy'][0]-point[0]))})
    return result


if __name__ == '__main__':
    import json
    print(json.dumps(bosses(), ensure_ascii=False, indent=2))
