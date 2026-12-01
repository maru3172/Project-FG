"""Build recessed terrain cartography from the same mesh heights as the world.

Broad walkable basins are carved into raised landforms. This is terrain-scale
guidance, not a navigation query for individual trees, cover or jump shortcuts.
"""
from collections import deque
import json
import math
from pathlib import Path
import sys
import time
import world_layout as w
import boss_layout
from terrain_map_image import write_png

ROOT=Path(__file__).resolve().parent.parent
STEP=1250
FLOOR_Z=.71


def distance_field(mask,nx,ny,target):
    result=[0.0 if bool(v)==target else 10000.0 for v in mask]
    for y in range(ny):
        for x in range(nx):
            i=y*nx+x
            if x:result[i]=min(result[i],result[i-1]+1)
            if y:result[i]=min(result[i],result[i-nx]+1)
            if x and y:result[i]=min(result[i],result[i-nx-1]+1.414)
    for y in range(ny-1,-1,-1):
        for x in range(nx-1,-1,-1):
            i=y*nx+x
            if x+1<nx:result[i]=min(result[i],result[i+1]+1)
            if y+1<ny:result[i]=min(result[i],result[i+nx]+1)
            if x+1<nx and y+1<ny:result[i]=min(result[i],result[i+nx+1]+1.414)
    return result


def render_pixels(fields,nx,ny,width,height,low,high):
    sys.path.insert(0,str(ROOT/'Saved/Codex/PythonPackages'))
    import numpy as np
    values={name:np.asarray(data,dtype=np.float32).reshape(ny,nx) for name,data in fields.items()}
    values['dy'],values['dx']=np.gradient(values['sculpt'])
    values['hy'],values['hx']=np.gradient(values['altitude'])
    gx=np.linspace(0,nx-1.00001,width,dtype=np.float32)[None,:];ix=gx.astype(np.int32);tx=gx-ix
    rows=[]
    for start in range(0,height,128):
        end=min(height,start+128)
        py=np.arange(start,end,dtype=np.float32)[:,None]
        gy=(height-1-py)/(height-1)*(ny-1.00001);iy=gy.astype(np.int32);ty=gy-iy
        def sample(name):
            data=values[name]
            return (data[iy,ix]*(1-tx)+data[iy,ix+1]*tx)*(1-ty)+(data[iy+1,ix]*(1-tx)+data[iy+1,ix+1]*tx)*ty
        f=sample('floor');signed=sample('signed');altitude=sample('altitude')
        shade=np.clip(.94-sample('dx')*.55-sample('dy')*.68,.23,1.38)
        inner=1-.30*np.exp(-((signed-.55)/.68)**2)
        # Height-space contour coverage uses a pixel footprint rather than a
        # hard modulo threshold; this avoids broken stair steps at the perimeter.
        footprint=np.abs(sample('hx'))*(nx-1)/(width-1)+np.abs(sample('hy'))*(ny-1)/(height-1)
        delta=np.minimum(altitude%650,650-altitude%650)
        coverage=np.clip((14+footprint*.6-delta)/np.maximum(footprint*1.2,1),0,1)
        contour=1-.13*coverage
        pixels=np.empty((end-start,width,4),dtype=np.uint8)
        for channel,(a,b) in enumerate(zip(low,high)):
            pixels[:,:,channel]=np.clip(np.rint((a*f+b*(1-f))*shade*inner*contour),0,255).astype(np.uint8)
        edge=np.minimum(np.minimum(np.arange(width,dtype=np.float32)[None,:]/(width-1),1-np.arange(width,dtype=np.float32)[None,:]/(width-1)),np.minimum(py/(height-1),1-py/(height-1)))
        alpha=np.clip(edge/.065,0,1);pixels[:,:,3]=np.rint(255*alpha*alpha*(3-2*alpha)).astype(np.uint8)
        rows.extend(row.tobytes() for row in pixels)
    return rows


def build(region,long_edge=4096):
    started=time.monotonic();definition=w.REGIONS[region];ox,oy=definition['min'];mx,my=definition['max']
    spanx,spany=mx-ox,my-oy;nx=math.ceil(spanx/STEP);ny=math.ceil(spany/STEP)
    # These are the saved mesh's own 12.5m lattice values and triangle normals.
    heights=[[w.height(region,ox+x*STEP,oy+y*STEP) for x in range(nx+1)] for y in range(ny+1)]
    normals=[];inside=[];access=[];altitude=[]
    for y in range(ny):
        for x in range(nx):
            a,b=heights[y][x:x+2];c,d=heights[y+1][x:x+2]
            normal=min(1/math.sqrt(1+((b-a)/STEP)**2+((d-b)/STEP)**2),1/math.sqrt(1+((d-c)/STEP)**2+((c-a)/STEP)**2))
            xx,yy=ox+(x+.5)*STEP,oy+(y+.5)*STEP
            normals.append(normal);inside.append(w.contains(definition['boundary'],xx,yy))
            access.append(w.patrol_access(region,xx,yy));altitude.append((a+b+c+d)/4)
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
    # Recess every connected walkable cell. The actual authored basins receive
    # extra depth to make their wide shapes readable, not just their roads.
    inward=distance_field(reachable,nx,ny,False);outward=distance_field(reachable,nx,ny,True)
    signed=[a-b for a,b in zip(inward,outward)]
    for _ in range(2):
        signed=[sum(signed[yy*nx+xx] for yy in range(max(0,y-1),min(ny,y+2)) for xx in range(max(0,x-1),min(nx,x+2))) /
                ((min(ny,y+2)-max(0,y-1))*(min(nx,x+2)-max(0,x-1))) for y in range(ny) for x in range(nx)]
    sculpt=[];floor=[]
    for i in range(len(signed)):
        is_floor=w.smooth(-.8,1.4,signed[i]);basin=w.smooth(.2,.85,access[i]);floor.append(is_floor*(.3+.7*basin))
        sculpt.append(altitude[i]/6500+3.8*(1-is_floor)+4.2*(1-basin))
    # Both screen axes receive a complete 4K source. Screen-space regional
    # projection fits the entire world extent at zoom 1, without a crop.
    width=height=long_edge
    bases=[((51,87,86),(79,87,91)),((72,101,114),(100,113,124)),((45,81,76),(74,90,86))]
    low,high=bases[region]
    rows=render_pixels({'floor':floor,'signed':signed,'altitude':altitude,'sculpt':sculpt},nx,ny,width,height,low,high)
    destination=ROOT/'SourceArt/World'/f'T_Region_{region+1}_TraversalRelief.png'
    write_png(destination,width,height,rows)
    positions=[]
    for site in boss_layout.bosses():
        if site['region']!=region:continue
        x,y,_=site['position'];ix=min(nx-1,max(0,int((x-ox)/STEP)));iy=min(ny-1,max(0,int((y-oy)/STEP)))
        positions.append({'zone':site['zone'],'reachable_cell':reachable[iy*nx+ix]})
    return {'region':region,'width':width,'height':height,'grid_step_cm':STEP,'floor_normal_z':FLOOR_Z,
            'terrain_cells':sum(inside),'walkable_cells':sum(walkable),'arrival_connected_cells':sum(reachable),
            'boss_cells':positions,'elapsed_seconds':time.monotonic()-started,'source':destination.relative_to(ROOT).as_posix()}


if __name__=='__main__':
    regions=[int(x) for x in sys.argv[1:]] or [0,1,2]
    report={'regions':[build(r) for r in regions],
            'method':'Saved mesh lattice triangle slope + arrival flood fill, north-up recessed terrain relief; no route strokes',
            'limitations':'12.5m macro terrain; small props, capsule width, steps, jumping and runtime obstacles are not resolved'}
    report['passed']=all(all(p['reachable_cell'] for p in r['boss_cells']) for r in report['regions'])
    (ROOT/'Saved/Codex/RegionalTraversalRelief.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))
