"""Lossless PNG scanline decoding for engine-produced top-down map captures."""
import struct
import zlib
from array import array


def read_png(path):
    data=path.read_bytes();assert data[:8]==b'\x89PNG\r\n\x1a\n'
    offset=8;compressed=bytearray()
    while offset<len(data):
        size=struct.unpack_from('>I',data,offset)[0];kind=data[offset+4:offset+8];chunk=data[offset+8:offset+8+size]
        assert len(chunk)==size and zlib.crc32(kind+chunk)&0xffffffff==struct.unpack_from('>I',data,offset+8+size)[0],'Invalid PNG chunk'
        if kind==b'IHDR':width,height,bits,color,_,_,interlace=struct.unpack('>IIBBBBB',chunk)
        if kind==b'IDAT':compressed.extend(chunk)
        offset+=12+size
        if kind==b'IEND':break
    assert bits==8 and color in (2,6) and interlace==0,(bits,color,interlace)
    channels=4 if color==6 else 3;stride=width*channels;raw=zlib.decompress(compressed)
    rows=[];previous=bytearray(stride);offset=0
    for y in range(height):
        filt=raw[offset];offset+=1;row=bytearray(raw[offset:offset+stride]);offset+=stride
        for x in range(stride):
            a=row[x-channels] if x>=channels else 0;b=previous[x];c=previous[x-channels] if x>=channels else 0
            if filt==1:value=a
            elif filt==2:value=b
            elif filt==3:value=(a+b)//2
            elif filt==4:
                p=a+b-c;da,db,dc=abs(p-a),abs(p-b),abs(p-c);value=a if da<=db and da<=dc else b if db<=dc else c
            else:assert filt==0;value=0
            row[x]=(row[x]+value)&255
        rows.append(row);previous=row
    return width,height,channels,rows


def write_png(path,width,height,rows):
    def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,6,0,0,0))
                     +chunk(b'IDAT',zlib.compress(b''.join(b'\0'+bytes(row) for row in rows),6))+chunk(b'IEND',b''))


def geographic_map(source,destination,region):
    import world_layout as layout
    width,height,channels,raw=read_png(source);rows=[];nonblack=0
    bounds=layout.REGIONS[region];spanx=bounds['max'][0]-bounds['min'][0];spany=bounds['max'][1]-bounds['min'][1]
    gx=144;gy=round(gx*spany/spanx)
    heights=[[layout.raw_height(region,bounds['min'][0]+x/gx*spanx,bounds['max'][1]-y/gy*spany) for x in range(gx+1)] for y in range(gy+1)]
    context_color=[(46,61,53),(59,71,82),(35,57,52)][region]
    raw.reverse()
    # Fade the real terrain silhouette into the atlas background instead of
    # exposing the blockout's stair-stepped mesh edge as an administrative line.
    distance=array('f',[0])*(width*height)
    # The saved terrain is clipped to this same polygon. Use its silhouette
    # for the blend, so dark interior cliff shadows are never mistaken for void.
    polygon=bounds['boundary']
    for y in range(height):
        wy=bounds['max'][1]-y/(height-1)*spany;crossings=[]
        for a,b in zip(polygon,polygon[1:]+polygon[:1]):
            if (a[1]>wy)!=(b[1]>wy):
                wx=a[0]+(wy-a[1])/(b[1]-a[1])*(b[0]-a[0]);crossings.append((wx-bounds['min'][0])/spanx*(width-1))
        crossings.sort()
        for left,right in zip(crossings[::2],crossings[1::2]):
            lo=max(0,int(left)+1);hi=min(width,int(right)+1)
            distance[y*width+lo:y*width+hi]=array('f',[9999])*max(0,hi-lo)
    for y in range(height):
        for x in range(width):
            i=y*width+x
            if x:distance[i]=min(distance[i],distance[i-1]+1)
            if y:distance[i]=min(distance[i],distance[i-width]+1)
    for y in range(height-1,-1,-1):
        for x in range(width-1,-1,-1):
            i=y*width+x
            if x+1<width:distance[i]=min(distance[i],distance[i+1]+1)
            if y+1<height:distance[i]=min(distance[i],distance[i+width]+1)
    # The camera looks down (-Z), right=+X, up=-Y. Flip scanlines so the
    # resulting PNG uses the HUD convention: east +X right, north +Y up.
    for y,original in enumerate(raw):
        row=bytearray()
        fy=y/(height-1)*gy;iy=min(gy-1,int(fy));ty=fy-iy
        for x in range(width):
            rgb=original[x*channels:x*channels+3];lum=sum(rgb)/3
            fx=x/(width-1)*gx;ix=min(gx-1,int(fx));tx=fx-ix
            a,b=heights[iy][ix:ix+2];c,d=heights[iy+1][ix:ix+2]
            h=(a*(1-tx)+b*tx)*(1-ty)+(c*(1-tx)+d*tx)*ty
            shade=max(.62,min(1.3,.96-(b-a)/(spanx/gx)*1.25-(c-a)/(spany/gy)*.9))
            contour=1.10 if h%800<38 else 1
            background=[v*shade*contour for v in context_color]
            blend=min(1,distance[y*width+x]/48);blend=blend*blend*(3-2*blend)
            edge=min(x/(width-1),1-x/(width-1),y/(height-1),1-y/(height-1))
            t=min(1,edge/.065);alpha=round(255*t*t*(3-2*t))
            row.extend([max(0,min(255,round((v*.82+lum*.12)*blend+bg*(1-blend)))) for v,bg in zip(rgb,background)]+[alpha])
            nonblack+=lum>3
        rows.append(row)
    assert nonblack>width*height*.6,'Capture is mostly blank; do not install it'
    write_png(destination,width,height,rows)
    return {'width':width,'height':height,'nonblack_fraction':nonblack/(width*height),'vertical_flip':True,
            'outer_context':'Low-contrast surrounding raw geography; decorative non-playable continuation without added roads',
            'silhouette_blend_pixels':48,'outer_frame_fade_fraction':.065}


if __name__=='__main__':
    import json
    from pathlib import Path
    root=Path(__file__).resolve().parent.parent
    report={'regions':[],'method':'Offline restyling of existing actual level captures; polygon-matched exterior blend preserves dark interior relief'}
    for r in range(3):
        metrics=geographic_map(root/'Saved/Codex'/f'Region{r+1}_TopDownRaw.png',root/'SourceArt/World'/f'T_Region_{r+1}_TerrainCapture.png',r)
        metrics['region']=r;report['regions'].append(metrics)
    report['passed']=True
    (root/'Saved/Codex/RegionalTerrainMapStyling.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('Restyled three regional map PNGs from saved captures; import them into Unreal next.')
