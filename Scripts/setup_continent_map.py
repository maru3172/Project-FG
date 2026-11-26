"""Create the macro geography behind the three separately loaded destinations."""
import math
from pathlib import Path
import struct
import sys
import zlib
import unreal as u

sys.path.insert(0,str(Path(u.Paths.project_dir())/'Scripts'))
import world_layout as geo

# Normalized atlas coordinates; this is geographic context, not playable terrain.
coast=[(.09,.28),(.17,.24),(.20,.15),(.31,.17),(.40,.08),(.48,.11),(.57,.04),(.64,.10),(.73,.09),(.77,.18),(.70,.25),(.75,.33),(.68,.38),(.72,.48),(.66,.54),(.68,.65),(.60,.69),(.58,.80),(.49,.84),(.42,.75),(.36,.88),(.29,.80),(.23,.82),(.19,.70),(.12,.65),(.16,.55),(.08,.49),(.12,.43),(.06,.37)]
island=[(.78,.58),(.84,.60),(.85,.66),(.92,.69),(.89,.77),(.94,.84),(.87,.89),(.79,.85),(.74,.89),(.73,.80),(.69,.75),(.74,.68)]
polygons=[geo.catmull(coast+[coast[0]],8),geo.catmull(island+[island[0]],8)]
polygons += [[(.13,.76),(.16,.75),(.18,.79),(.15,.83),(.12,.81)],[(.71,.56),(.73,.55),(.75,.58),(.73,.61)]]
W,H=1200,760
pixels=bytearray(W*H*4)

def elevation(x,y):
    mountain=math.exp(-((y-.22-.10*math.sin(x*10))/.085)**2)*1.5
    return mountain+geo.noise(x*8,y*8,215)*.28+geo.noise(x*24,y*24,67)*.09

for py in range(H):
    y=py/(H-1)
    for px in range(W):
        x=px/(W-1);k=(py*W+px)*4
        land=any(geo.contains(p,x,y) for p in polygons)
        if land:
            h=elevation(x,y);dx=elevation(x+.002,y)-h;dy=elevation(x,y+.003)-h
            shade=max(.54,min(1.24,.93-dx*5-dy*4))
            snow=geo.smooth(.25,1.0,h)*(1-geo.smooth(.3,.5,y))
            base=[64,80,77] if x<.7 else [49,73,69]
            base=[v*(1-snow)+s*snow for v,s in zip(base,[142,154,157])]
            contour=1.20 if (h+.8)%.15<.012 else 1
            grain=geo.noise(x*130,y*130,12)*3
            rgb=[max(0,min(255,int(v*shade*contour+grain))) for v in base]
        else:
            ripple=math.sin((x+y)*95)*.7
            rgb=[int(v+ripple) for v in [20,35,44]]
        pixels[k:k+4]=bytes(rgb+[255])

def line(a,b,color,radius=1):
    length=max(1,math.ceil(math.dist((a[0]*W,a[1]*H),(b[0]*W,b[1]*H))))
    for i in range(length+1):
        x=round((a[0]+(b[0]-a[0])*i/length)*(W-1));y=round((a[1]+(b[1]-a[1])*i/length)*(H-1))
        for oy in range(-radius,radius+1):
            for ox in range(-radius,radius+1):
                if 0<=x+ox<W and 0<=y+oy<H:
                    k=((y+oy)*W+x+ox)*4;pixels[k:k+3]=bytes(color)

for polygon in polygons:
    for a,b in zip(polygon,polygon[1:]+polygon[:1]):line(a,b,(123,151,150),0)
# A broad drainage running from the northern range to the inhabited west coast.
river=geo.catmull([(.53,.31),(.46,.36),(.48,.43),(.40,.49),(.39,.56),(.29,.61),(.22,.60),(.15,.56)],10)
for a,b in zip(river,river[1:]):line(a,b,(33,53,61),1)

directory=Path(u.Paths.project_dir())/'SourceArt'/'World';directory.mkdir(parents=True,exist_ok=True)
source=directory/'T_WorldContinent.png'
def chunk(tag,data):return struct.pack('!I',len(data))+tag+data+struct.pack('!I',zlib.crc32(tag+data)&0xffffffff)
raw=b''.join(b'\0'+pixels[y*W*4:(y+1)*W*4] for y in range(H))
source.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',W,H,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(raw,8))+chunk(b'IEND',b''))
task=u.AssetImportTask();task.filename=str(source);task.destination_path='/Game/World/Prototype/Maps';task.destination_name='T_WorldContinent';task.automated=True;task.replace_existing=True;task.save=True
u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
asset=u.load_asset('/Game/World/Prototype/Maps/T_WorldContinent')
asset.set_editor_property('lod_group',u.TextureGroup.TEXTUREGROUP_UI)
asset.set_editor_property('mip_gen_settings',u.TextureMipGenSettings.TMGS_NO_MIPMAPS)
asset.set_editor_property('filter',u.TextureFilter.TF_TRILINEAR)
u.EditorAssetLibrary.save_loaded_asset(asset,only_if_is_dirty=False)
u.log('CONTINENT_ATLAS_CREATED')
