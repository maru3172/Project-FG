"""Common saved-terrain traversal cells for maps and physical cliff boundaries."""
from collections import deque
from functools import lru_cache
import math
import world_layout as w
import raid_geography as geography
STEP=1250
FLOOR_Z=.71

@lru_cache(maxsize=3)
def geometry(region):
    definition=w.REGIONS[region];ox,oy=definition['min'];mx,my=definition['max']
    spanx,spany=mx-ox,my-oy;nx=math.ceil(spanx/STEP);ny=math.ceil(spany/STEP)
    # These are the saved mesh's own 12.5m lattice values and triangle normals.
    heights=[[w.height(region,ox+x*STEP,oy+y*STEP) for x in range(nx+1)] for y in range(ny+1)]
    normals=[];inside=[];access=[];altitude=[]
    for y in range(ny):
        for x in range(nx):
            a,b=heights[y][x:x+2];c,d=heights[y+1][x:x+2]
            normal=min(1/math.sqrt(1+((b-a)/STEP)**2+((d-b)/STEP)**2),1/math.sqrt(1+((d-c)/STEP)**2+((c-a)/STEP)**2))
            xx,yy=ox+(x+.5)*STEP,oy+(y+.5)*STEP
            normals.append(normal)
            # Saved mesh clipping tests each triangle centroid. A cell with
            # only one remaining triangle must not become an open map floor
            # extending over a silhouette hole before its collision cliff.
            inside.append(all(w.contains(definition['boundary'],xx+dx,yy+dy) for dx,dy in [(0,0),(STEP/6,-STEP/6),(-STEP/6,STEP/6)]))
            access.append(geography.access_at(region,xx,yy));altitude.append((a+b+c+d)/4)
    walkable=[n>=FLOOR_Z and valid for n,valid in zip(normals,inside)]
    reachable=[False]*len(walkable);queue=deque()
    for zone in w.ZONES[region*4:region*4+4]:
        sx,sy=zone['spawn_xy'];ix=int((sx-ox)/STEP);iy=int((sy-oy)/STEP)
        nearby=[(x,y) for y in range(max(0,iy-2),min(ny,iy+3)) for x in range(max(0,ix-2),min(nx,ix+3)) if walkable[y*nx+x]]
        assert nearby,('Arrival has no walkable cell',zone['id'])
        x,y=min(nearby,key=lambda p:(p[0]-ix)**2+(p[1]-iy)**2);queue.append(y*nx+x);reachable[y*nx+x]=True
    while queue:
        i=queue.popleft();x,y=i%nx,i//nx
        for xx,yy in [(x-1,y),(x+1,y),(x,y-1),(x,y+1)]:
            if 0<=xx<nx and 0<=yy<ny:
                k=yy*nx+xx
                if walkable[k] and not reachable[k]:reachable[k]=True;queue.append(k)
    edges=[]
    for i,valid in enumerate(reachable):
        if not valid:continue
        x,y=i%nx,i//nx
        for dx,dy in [(1,0),(-1,0),(0,1),(0,-1)]:
            xx,yy=x+dx,y+dy
            if 0<=xx<nx and 0<=yy<ny and reachable[yy*nx+xx]:continue
            if dx: a=(ox+(x+(dx>0))*STEP,oy+y*STEP);b=(a[0],a[1]+STEP)
            else: a=(ox+x*STEP,oy+(y+(dy>0))*STEP);b=(a[0]+STEP,a[1])
            edges.append((a,b,(dx,dy)))
    return dict(nx=nx,ny=ny,ox=ox,oy=oy,heights=heights,normals=normals,inside=inside,access=access,altitude=altitude,walkable=walkable,reachable=reachable,edges=edges)
