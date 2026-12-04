"""Sharp shared maps: physical traversal mask, no blur or outer fade."""
import math
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/'Saved/Codex/PythonPackages'))
import numpy as np
import world_layout as w
from traversal_geometry import geometry,STEP
from terrain_map_image import write_png


def frame(region,overview):
    minimum=np.array(w.REGIONS[region]['min'],dtype=float);maximum=np.array(w.REGIONS[region]['max'],dtype=float)
    if overview:
        pad=np.ceil((maximum-minimum)*np.array([.045,.12])/STEP)*STEP
        minimum-=pad;maximum+=pad
    return minimum,maximum


def build(region,path,overview=False,size=4096):
    g=geometry(region);minimum,maximum=frame(region,overview);span=maximum-minimum
    nx,ny=g['nx'],g['ny'];mask=np.array(g['reachable'],dtype=bool).reshape(ny,nx)
    ox,oy=minimum;gx=math.ceil(span[0]/STEP);gy=math.ceil(span[1]/STEP)
    heights=np.array([[w.height(region,ox+x*STEP,oy+y*STEP) for x in range(gx+1)] for y in range(gy+1)],dtype=np.float32) if overview else np.array(g['heights'],dtype=np.float32)
    hy,hx=np.gradient(heights,STEP)
    signed=np.array(g['signed'],dtype=np.float32).reshape(ny+2,nx+2)
    x=np.linspace(0,span[0],size,dtype=np.float32)[None,:];ix=np.minimum((x/STEP).astype(np.int32),heights.shape[1]-2);tx=np.clip(x/STEP-ix,0,1)
    wx=x+ox;cx=np.clip((wx-g['ox'])/STEP+.5,0,nx+.99999);px=cx.astype(np.int32);fx=cx-px
    floor=np.array([(163,183,142),(180,207,222),(108,178,143)][region],dtype=float)
    rock=np.array([(47,57,65),(48,61,79),(39,58,50)][region],dtype=float)
    rows=[];floor_count=0;edge_count=0;pixel=max(span)/(size-1)
    for start in range(0,size,128):
        end=min(size,start+128);py=np.arange(start,end,dtype=np.float32)[:,None]
        y=(1-py/(size-1))*span[1];iy=np.minimum((y/STEP).astype(np.int32),heights.shape[0]-2);ty=np.clip(y/STEP-iy,0,1)
        wy=y+oy;cy=np.clip((wy-g['oy'])/STEP+.5,0,ny+.99999);qy=cy.astype(np.int32);fy=cy-qy
        sa=signed[qy,px];sb=signed[qy,px+1];sc=signed[qy+1,px];sd=signed[qy+1,px+1]
        field=(sa*(1-fx)+sb*fx)*(1-fy)+(sc*(1-fx)+sd*fx)*fy
        dx=((sb-sa)*(1-fy)+(sd-sc)*fy)/STEP;dy=((sc-sa)*(1-fx)+(sd-sb)*fx)/STEP
        distance=field/np.maximum(.25,np.sqrt(dx*dx+dy*dy));inside=field>=0;floor_count+=int(inside.sum())
        coverage=np.clip(distance/max(pixel,1)+.5,0,1)
        def sample(a):return (a[iy,ix]*(1-tx)+a[iy,ix+1]*tx)*(1-ty)+(a[iy+1,ix]*(1-tx)+a[iy+1,ix+1]*tx)*ty
        a=heights[iy,ix];b=heights[iy,ix+1];c=heights[iy+1,ix];d=heights[iy+1,ix+1]
        altitude=np.where(tx>ty,a+(b-a)*tx+(d-b)*ty,a+(d-c)*tx+(c-a)*ty)
        sx=sample(hx);sy=sample(hy);shade=np.clip(1.04-sx*.17-sy*.22,.72,1.22)
        footprint=np.abs(sx)*span[0]/(size-1)+np.abs(sy)*span[1]/(size-1)
        delta=np.minimum(altitude%500,500-altitude%500)
        contour=1-.22*np.clip((4+footprint*.65-delta)/np.maximum(footprint*1.3,1),0,1)
        # Crisp curved cliff face. The scalar iso-contour is also the world
        # wall; antialiasing covers at most one source pixel at the silhouette.
        face=np.clip((500+distance)/max(pixel,1),0,1)*(~inside)
        rim=np.clip((180+pixel*.5-distance)/max(pixel,1),0,1)*inside
        hatch=np.clip((65-np.minimum((wx+wy)%1600,1600-(wx+wy)%1600))/max(pixel,1),0,1)*(~inside)
        pixels=np.empty((end-start,size,4),dtype=np.uint8)
        for channel in range(3):
            base=(floor[channel]*coverage+rock[channel]*(1-coverage))*shade*contour*(1-.15*hatch)
            base=base*(1-face)+[25,31,39][channel]*face
            base=base*(1-rim)+min(235,floor[channel]*1.35)*rim
            pixels[:,:,channel]=np.clip(np.rint(base),0,255).astype(np.uint8)
        pixels[:,:,3]=255;edge_count+=int((np.abs(distance)<500).sum());rows.extend(row.tobytes() for row in pixels)
    write_png(path,size,size,rows)
    return {'region':region,'size':[size,size],'map_minimum':minimum.tolist(),'map_maximum':maximum.tolist(),
            'world_cm_per_source_pixel':(span/(size-1)).tolist(),'color_blur_passes':0,'boundary_field_rounding_passes':1,'opaque_pixels':size*size,
            'floor_pixels':floor_count,'cliff_edge_pixels':edge_count,'source':path.relative_to(ROOT).as_posix(),
            'legend':'Distinct light basin floors versus dark raised rock; shared curved physical boundary, 500cm contours',
            'limitation':'12.5m saved terrain cells; small props, dynamic actors and jumping are not classified'}
