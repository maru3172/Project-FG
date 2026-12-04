"""Independent rendered-pixel oracles for heading and cartographic sources."""
import json,math,struct,zlib,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/'Saved/Codex/PythonPackages'));import numpy as np
from terrain_map_image import read_png

def source(path):
    data=path.read_bytes();offset=8;blocks=[]
    while offset<len(data):
        n=struct.unpack_from('>I',data,offset)[0];kind=data[offset+4:offset+8];chunk=data[offset+8:offset+8+n];offset+=n+12
        if kind==b'IHDR':width,height=struct.unpack_from('>II',chunk)
        if kind==b'IDAT':blocks.append(chunk)
    raw=np.frombuffer(zlib.decompress(b''.join(blocks)),dtype=np.uint8).reshape(height,width*4+1)
    assert not raw[:,0].any();return raw[:,1:].reshape(height,width,4)

def rendered(path):
    width,height,ch,rows=read_png(path);return np.array([list(row) for row in rows],dtype=np.uint8).reshape(height,width,ch)

def verify():
    folder=ROOT/'Saved/Codex/FieldPolish';data=json.loads((folder/'MapOrientation.json').read_text(encoding='utf-8'))
    checks=[];cases=[];width,height=data['viewport'];s=height/900;size=min(270,max(160,200*s));margin=max(12,20*s)
    center=np.array([width-size*.5-margin,margin+size*.5]);r=data['region']
    meta=json.loads((ROOT/'Saved/Codex/MinimapCartography.json').read_text(encoding='utf-8'))['regions'][r]
    texture=source(ROOT/meta['source']);mn=np.array(meta['map_minimum']);mx=np.array(meta['map_maximum'])
    for case in data['cases']:
        shot=rendered(folder/case['minimap']);yaw=math.radians(case['yaw']);forward=np.array([math.cos(yaw),math.sin(yaw)]);right=np.array([-forward[1],forward[0]])
        player=np.array(case['player'][:2]);delta=np.array(case['target'][:2])-player
        expected=center+np.array([delta@right,-delta@forward])/10000*size*.5;x,y=np.rint(expected).astype(int)
        box=shot[y-3:y+4,x-3:x+4,:3];red=(box[:,:,0]>210)&(box[:,:,1]<180)&(box[:,:,2]<180)
        tip=np.rint(center+np.array([0,-10])).astype(int);x,y=tip;white=np.min(shot[y-2:y+3,x-2:x+3,:3],axis=2)>205
        errors=[]
        for offset in [(3500,4500),(-4200,2200),(6100,-3300),(-5400,-5800),(1000,-6500),(-7000,1000),(4500,7000),(-1500,7600)]:
            delta=np.array(offset);pos=center+np.array([delta@right,-delta@forward])/10000*size*.5;wx,wy=player+delta
            u=(wx-mn[0])/(mx[0]-mn[0]);v=(mx[1]-wy)/(mx[1]-mn[1]);tx=min(4095,max(0,round(u*4095)));ty=min(4095,max(0,round(v*4095)))
            x,y=np.rint(pos).astype(int);rgb=shot[y,x,:3].astype(float);expected_rgb=texture[ty,tx,:3].astype(float)
            errors.append(float(np.max(np.abs(rgb-expected_rgb))))
        full=rendered(folder/case['fullmap']);a=np.array(case['map_minimum']);b=np.array(case['map_maximum']);scale=np.array([width,height])/(b-a)
        p=np.array([(player[0]-a[0])*scale[0],(b[1]-player[1])*scale[1]])
        f=forward*scale*np.array([1,-1]);f/=np.linalg.norm(f);x,y=np.rint(p+f*13*s).astype(int)
        box=full[max(0,y-3):y+4,max(0,x-3):x+4,:3];cyan=(box[:,:,0]<205)&(box[:,:,1]>215)&(box[:,:,2]>175)
        entry={'yaw':case['yaw'],'expected_enemy_pixel':expected.tolist(),'enemy_red_pixels':int(red.sum()),'upward_tip_pixels':int(white.sum()),'fullmap_heading_pixels':int(cyan.sum()),'terrain_sample_max_channel_errors':errors}
        cases.append(entry)
        checks.append({'passed':red.any() and white.any() and cyan.any(),'message':'Known enemy and both actual player heading arrows match projection','yaw':case['yaw']})
        checks.append({'passed':sum(e<45 for e in errors)>=5,'message':'Rotated terrain pixels match independently sampled fixed world locations','yaw':case['yaw']})
    sources=[]
    for filename in ['RegionalTraversalRelief.json','MinimapCartography.json']:
        for region in json.loads((ROOT/'Saved/Codex'/filename).read_text(encoding='utf-8'))['regions']:
            pixels=source(ROOT/region['source']);opaque=bool(np.all(pixels[:,:,3]==255))
            checks.append({'passed':opaque,'message':'Full source remains opaque through all outer edges','source':region['source']})
            sources.append({'source':region['source'],'size':list(pixels.shape[:2]),'alpha_minimum':int(pixels[:,:,3].min()),'alpha_maximum':int(pixels[:,:,3].max())})
    # np.bool_ must be normalized before JSON serialization.
    for c in checks:c['passed']=bool(c['passed'])
    return {'passed':all(c['passed'] for c in checks),'checks':checks,'cases':cases,'sources':sources,'method':'Actual screenshots compared against known actor coordinates and fixed source-world samples; source PNG alpha check'}

if __name__=='__main__':
    report=verify();(ROOT/'Saved/Codex/FieldPolish/MapPixels.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print(json.dumps({'passed':report['passed'],'failed':[c for c in report['checks'] if not c['passed']]}))
