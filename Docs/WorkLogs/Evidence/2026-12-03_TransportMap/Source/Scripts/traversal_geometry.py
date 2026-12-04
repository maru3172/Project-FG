"""Common saved-terrain traversal cells for maps and physical cliff boundaries."""
from collections import deque
from functools import lru_cache
import math
import world_layout as w
import raid_geography as geography
STEP=1250
FLOOR_Z=.71


def distance_field(mask,nx,ny,target):
    out=[0.0 if bool(v)==target else 10000.0 for v in mask]
    for y in range(ny):
        for x in range(nx):
            i=y*nx+x
            for dx,dy,cost in [(-1,0,1),(0,-1,1),(-1,-1,1.414),(1,-1,1.414)]:
                xx,yy=x+dx,y+dy
                if 0<=xx<nx and yy>=0:out[i]=min(out[i],out[yy*nx+xx]+cost)
    for y in range(ny-1,-1,-1):
        for x in range(nx-1,-1,-1):
            i=y*nx+x
            for dx,dy,cost in [(1,0,1),(0,1,1),(1,1,1.414),(-1,1,1.414)]:
                xx,yy=x+dx,y+dy
                if 0<=xx<nx and yy<ny:out[i]=min(out[i],out[yy*nx+xx]+cost)
    return out


def curved_boundary(mask,nx,ny,ox,oy):
    """Metric signed field and subcell iso-contour shared by UI and solid walls.

    Filtering this scalar field rounds corners; the final map still has a
    hard iso-contour with only a pixel of antialiasing, never a blurred color.
    """
    sx=nx+2;sy=ny+2;padded=[False]*(sx*sy)
    for y in range(ny):padded[(y+1)*sx+1:(y+1)*sx+nx+1]=mask[y*nx:(y+1)*nx]
    positive=distance_field(padded,sx,sy,False);negative=distance_field(padded,sx,sy,True)
    signed=[(a-.5)*STEP if valid else -(b-.5)*STEP for a,b,valid in zip(positive,negative,padded)]
    kernel=[(dx,dy,(2 if dx==0 else 1)*(2 if dy==0 else 1)) for dx in [-1,0,1] for dy in [-1,0,1]]
    signed=[sum(signed[min(sy-1,max(0,y+dy))*sx+min(sx-1,max(0,x+dx))]*weight for dx,dy,weight in kernel)/16 for y in range(sy) for x in range(sx)]
    edges=[]
    for y in range(sy-1):
        for x in range(sx-1):
            a,b=signed[y*sx+x:y*sx+x+2];c,d=signed[(y+1)*sx+x:(y+1)*sx+x+2]
            if min(a,b,c,d)>=0 or max(a,b,c,d)<0:continue
            def sample(tx,ty):return a*(1-tx)*(1-ty)+b*tx*(1-ty)+c*(1-tx)*ty+d*tx*ty
            # 6.25m segments round the 12.5m cell corners without staircase boxes.
            for j in range(2):
                for i in range(2):
                    points=[(i/2,j/2),((i+1)/2,j/2),((i+1)/2,(j+1)/2),(i/2,(j+1)/2)]
                    for triangle in [(0,1,2),(0,2,3)]:
                        hits=[]
                        for ai,bi in zip(triangle,triangle[1:]+triangle[:1]):
                            p=points[ai];q=points[bi];v=sample(*p);z=sample(*q)
                            if (v>=0)==(z>=0):continue
                            t=v/(v-z);hits.append((p[0]+(q[0]-p[0])*t,p[1]+(q[1]-p[1])*t))
                        if len(hits)!=2:continue
                        p,q=hits;tx=(p[0]+q[0])*.5;ty=(p[1]+q[1])*.5
                        dx=(b-a)*(1-ty)+(d-c)*ty;dy=(c-a)*(1-tx)+(d-b)*tx;length=math.hypot(dx,dy)
                        if length<1e-6:continue
                        first=(ox+(x-.5+p[0])*STEP,oy+(y-.5+p[1])*STEP);second=(ox+(x-.5+q[0])*STEP,oy+(y-.5+q[1])*STEP)
                        if math.dist(first,second)>1:edges.append((first,second,(-dx/length,-dy/length)))
    return signed,edges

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
    # Flat high mesas are not additional combat floor. Keep the authored four
    # basins and passes readable and physically contained, including the raid.
    walkable=[n>=FLOOR_Z and valid and a>=.45 for n,valid,a in zip(normals,inside,access)]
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
    signed,edges=curved_boundary(reachable,nx,ny,ox,oy)
    return dict(nx=nx,ny=ny,ox=ox,oy=oy,heights=heights,normals=normals,inside=inside,access=access,altitude=altitude,walkable=walkable,reachable=reachable,signed=signed,edges=edges)
