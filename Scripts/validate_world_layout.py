"""Validate exploration layout before creating binary Unreal assets."""
import math
import world_layout as w

assert len(w.REGIONS)==3 and len(w.ZONES)==12
assert len({tuple(r['max']) for r in w.REGIONS})==3
assert len({r['level'] for r in w.REGIONS})==3
for r,region in enumerate(w.REGIONS):
    zones=w.ZONES[r*4:r*4+4]
    area=sum(z['area'] for z in zones)
    assert abs(area-w.area(region['boundary']))<.01,'Zone polygons must partition the real region silhouette.'
    for i,z in enumerate(zones):
        for other in z['neighbors']:
            assert r*4+i in w.ZONES[other]['neighbors'],'Adjacency must be reciprocal.'
        assert w.zone_at(r,*z['spawn_xy'])==r*4+i
        assert w.zone_at(r,*z['label_xy'])==r*4+i
        assert w.zone_at(r,*z['event_xy'])==r*4+i
    for road in (road for road in w.ROADS if road['region']==r):
        assert road['to']==road['from'] or road['to'] in w.ZONES[road['from']]['neighbors']
        assert road['xy'][0]==w.ZONES[road['from']]['spawn_xy']
        if road['from']!=road['to']:assert road['xy'][-1]==w.ZONES[road['to']]['spawn_xy']
        for x,y in road['xy']:
            owner=w.zone_at(r,x,y)
            assert owner in (road['from'],road['to']),'Road must only pass through its neighboring endpoints.'
            ox,oy=region['min'];step=1250
            ax=ox+math.floor((x-ox)/step)*step;ay=oy+math.floor((y-oy)/step)*step
            tx=(x-ax)/step;ty=(y-ay)/step
            a=w.height(r,ax,ay);b=w.height(r,ax+step,ay)
            c=w.height(r,ax,ay+step);d=w.height(r,ax+step,ay+step)
            dx=(b-a if tx>ty else d-c)/step;dy=(d-b if tx>ty else c-a)/step
            assert 1/math.sqrt(1+dx*dx+dy*dy)>.7,'The triangulated terrain must keep road passes walkable.'
        grade=max(abs(b-a)/math.dist(p,q) for a,b,p,q in zip(road['heights'],road['heights'][1:],road['xy'],road['xy'][1:]))
        assert grade<.65,'A road grade must be walkable without jumping.'
    # Neighboring terrain chunks evaluate the same world coordinates, so their
    # joining edges must remain continuous even inside a flattened road bed.
    for x in range(region['min'][0]+20000,region['max'][0],20000):
        for y in range(region['min'][1],region['max'][1],1250):
            assert abs(w.height(r,x-.01,y)-w.height(r,x+.01,y))<.1
    for ix in range(1,60):
        for iy in range(1,60):
            x=region['min'][0]+ix/60*(region['max'][0]-region['min'][0]);y=region['min'][1]+iy/60*(region['max'][1]-region['min'][1])
            owners=[z for z in zones if w.contains(z['boundary'],x,y)]
            assert len(owners)==int(w.contains(region['boundary'],x,y)),'No overlapping or missing zone interiors.'
print('WORLD_LAYOUT_VALIDATED: separate regional levels, distinct sizes and silhouettes, polygonal zones and terrain-specific routes')
