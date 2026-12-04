"""Flat, metric building/scenery footprints; no baked 3D camera capture."""
import json,math
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parent.parent
def paint(pixels,region,minimum,maximum):
    path=ROOT/'Config/MapLandmarks.json'
    if not path.exists():return {'status':'not_exported','painted':0}
    data=json.loads(path.read_text(encoding='utf-8'));entries=data['regions'][region]['entries'];height,width=pixels.shape[:2];span=maximum-minimum
    styles={'tree':((57,101,77),.32,0),'rock':((101,110,112),.85,1),'field':((159,141,98),.48,0),'building':((204,198,175),1,1),'wall':((158,165,164),1,1)}
    count=0
    for item in sorted(entries,key=lambda e:['tree','field','rock','wall','building'].index(e['kind'])):
        if 'polygon' in item:polygon=np.array(item['polygon'],dtype=float)
        else:
            angles=np.linspace(0,math.tau,12,endpoint=False);yaw=math.radians(item['yaw']);rx,ry=item['radius'];cx,cy=item['center']
            xx=np.cos(angles)*rx;yy=np.sin(angles)*ry;polygon=np.stack([cx+xx*math.cos(yaw)-yy*math.sin(yaw),cy+xx*math.sin(yaw)+yy*math.cos(yaw)],axis=1)
        polygon[:,0]=(polygon[:,0]-minimum[0])/span[0]*(width-1);polygon[:,1]=(maximum[1]-polygon[:,1])/span[1]*(height-1)
        left=max(0,int(polygon[:,0].min())-2);right=min(width,int(polygon[:,0].max())+3);top=max(0,int(polygon[:,1].min())-2);bottom=min(height,int(polygon[:,1].max())+3)
        if left>=right or top>=bottom:continue
        yy,xx=np.mgrid[top:bottom,left:right].astype(float);xx+=.5;yy+=.5;inside=np.zeros(xx.shape,dtype=bool);distance=np.full(xx.shape,1e9)
        for a,b in zip(polygon,np.roll(polygon,-1,axis=0)):
            dx=b[0]-a[0];dy=b[1]-a[1];den=dx*dx+dy*dy
            if den<1e-8:continue
            t=np.clip(((xx-a[0])*dx+(yy-a[1])*dy)/den,0,1);distance=np.minimum(distance,np.hypot(xx-a[0]-t*dx,yy-a[1]-t*dy))
            if abs(dy)>1e-8:inside^=((a[1]>yy)!=(b[1]>yy))&(xx<(b[0]-a[0])*(yy-a[1])/dy+a[0])
        color,alpha,stroke=styles[item['kind']];coverage=np.clip(np.where(inside,distance,-distance)+.5,0,1)*alpha
        tile=pixels[top:bottom,left:right,:3].astype(float);fill=np.broadcast_to(np.array(color),tile.shape).copy()
        if stroke:fill=np.where((inside&(distance<1.1))[:,:,None],np.array([35,44,47]),fill)
        pixels[top:bottom,left:right,:3]=np.clip(np.rint(tile*(1-coverage[:,:,None])+fill*coverage[:,:,None]),0,255).astype(np.uint8);count+=1
    return {'status':'actual_saved_landmarks','painted':count,'source':'Config/MapLandmarks.json','method':'Metric flat footprints; projected bounds, elliptical scenery; no 3D extrusion'}
