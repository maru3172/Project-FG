"""Shared deterministic geography for the exploration blockout and its atlas.

Units are Unreal centimetres. Regions have different dimensions; each one's
four patrol spaces share terrain and roads. These are editable blockout sizes.
"""
import math
from functools import lru_cache

REGION_NAMES = ['평원 · 초원', '설원 · 기지', '폐허 · 정글']
DESCRIPTIONS = ['사람이 살던 곳', '인적이 드문 곳', '미지의 구역']
ZONE_NAMES = [
    ['옛 경작지', '바람 능선', '구릉 초원', '버려진 마을'],
    ['눈바람 고개', '관측 기지', '얼어붙은 분지', '산기슭 초소'],
    ['무너진 성곽', '깊은 수림', '뿌리 협곡', '잠긴 도시'],
]
COLORS = [(0.46,0.65,0.31),(0.56,0.76,0.85),(0.3,0.66,0.55)]
SPLITS = [(-16000,10000),(18000,-8000),(-6000,-16000)]
HALF_SIZES=[(110000,62500),(77500,107500),(102500,90000)]
VERSION='Battlefield03'
REGIONS=[]
ZONES=[]
ROADS=[]


def smooth(a,b,x):
    t=max(0,min(1,(x-a)/(b-a)))
    return t*t*(3-2*t)


def noise(x,y,seed=0):
    ix,iy=math.floor(x),math.floor(y);fx=x-ix;fy=y-iy
    fx=fx*fx*(3-2*fx);fy=fy*fy*(3-2*fy)
    def value(a,b):
        n=(a*374761393+b*668265263+seed*1442695041)&0xffffffff
        n=((n^(n>>13))*1274126177)&0xffffffff
        return ((n^(n>>16))&65535)/32767.5-1
    a=value(ix,iy)*(1-fx)+value(ix+1,iy)*fx
    b=value(ix,iy+1)*(1-fx)+value(ix+1,iy+1)*fx
    return a*(1-fy)+b*fy


@lru_cache(maxsize=250000)
def raw_height(r,x,y):
    # Irregular drainage and large landforms, without repeated sinusoidal rows.
    hx,hy=HALF_SIZES[r];nx=x/hx;ny=y/hy
    base=1800+noise(x/36000,y/36000,r+17)*1400+noise(x/12000,y/12000,r+53)*430
    detail=noise(x/3000,y/3000,r+91)*105
    if r==0:
        ridge=6400*math.exp(-((ny-.55-.18*math.sin(nx*3))/ .24)**2)*smooth(-.1,.7,nx)
        fields=-900*math.exp(-((nx+.52)/.4)**2-((ny-.38)/.38)**2)
        valley=-900*math.exp(-((ny+.28-.1*math.sin(nx*4))/.17)**2)
        return base+ridge+fields+valley+detail
    if r==1:
        peaks=11000*math.exp(-((nx+.05-.25*math.sin(ny*4))/.3)**2)*smooth(-.4,.8,ny)
        basin=-1100*math.exp(-((nx-.45)/.38)**2-((ny+.56)/.3)**2)
        return base+peaks+basin+detail*.6
    ravine=-2100*math.exp(-((nx-.18-.16*math.sin(ny*4))/.075)**2)
    terraces=3300*smooth(-.5,-.2,nx)*smooth(-.4,.3,ny)
    ridge=4800*math.exp(-((nx+.55)/.2)**2)*smooth(-.1,.7,ny)
    return base+ravine+terraces+ridge+detail*1.2


def catmull(points,steps=6):
    result=[]
    p=[points[0]]+points+[points[-1]]
    for i in range(1,len(p)-2):
        a,b,c,d=p[i-1:i+3]
        for j in range(steps):
            t=j/steps
            result.append(tuple(.5*((2*b[k])+(-a[k]+c[k])*t+(2*a[k]-5*b[k]+4*c[k]-d[k])*t*t+(-a[k]+3*b[k]-3*c[k]+d[k])*t*t*t) for k in range(2)))
    return result+[points[-1]]


def contains(poly,x,y):
    inside=False
    for a,b in zip(poly,poly[-1:]+poly[:-1]):
        if (a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]: inside=not inside
    return inside


def area(poly):
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(poly,poly[1:]+poly[:1])))*.5


ARCS=[
 [[(-.12,1),(.35,.95),(.70,.78),(1,.34),(.94,-.12)],[(.94,-.12),(.82,-.55),(.55,-.72),(.35,-1),(-.02,-.92)],[(-.02,-.92),(-.45,-1),(-.75,-.73),(-1,-.40),(-.92,.12)],[(-.92,.12),(-1,.5),(-.73,.73),(-.48,.92),(-.12,1)]],
 [[(.28,1),(.66,.87),(.58,.6),(.94,.43),(.83,.13)],[(.83,.13),(1,-.18),(.72,-.48),(.79,-.83),(.24,-1)],[(.24,-1),(-.21,-.86),(-.61,-.98),(-.83,-.62),(-.94,-.20)],[(-.94,-.20),(-.76,.1),(-1,.45),(-.64,.71),(-.22,.83),(.28,1)]],
 [[(-.26,.91),(.14,.76),(.44,1),(.69,.82),(.58,.52),(.96,.27)],[(.96,.27),(.75,-.02),(1,-.35),(.59,-.55),(.37,-.92),(-.03,-.76)],[(-.03,-.76),(-.32,-1),(-.55,-.79),(-.89,-.87),(-.74,-.39),(-1,-.07)],[(-1,-.07),(-.8,.19),(-.93,.51),(-.60,.68),(-.52,.95),(-.26,.91)]]]
CENTERS=[(-.06,.08),(.14,-.1),(-.17,-.12)]
BRANCH_MIDS=[
 [[(-.12,.35),(-.02,.54),(-.17,.78)],[(.2,-.08),(.48,.12),(.72,-.14)],[(-.17,-.22),(.03,-.45),(-.08,-.68)],[(-.25,.16),(-.45,.05),(-.7,.2)]],
 [[(.02,.2),(.28,.42),(.12,.72)],[(.38,.08),(.58,-.07),(.72,.17)],[(.36,-.3),(.15,-.49),(.35,-.7)],[(-.1,.03),(-.36,-.2),(-.65,-.08)]],
 [[(-.34,.1),(-.20,.34),(-.39,.65)],[(.05,.05),(.38,-.06),(.64,.18)],[(-.07,-.31),(-.24,-.49),(.06,-.64)],[(-.44,-.04),(-.64,-.2),(-.78,.02)]]]
SPAWNS=[[(-.66,.52),(.58,.48),(.46,-.62),(-.58,-.50)], [(-.58,.46),(.58,.37),(.49,-.63),(-.55,-.55)], [(-.64,.46),(.48,.58),(.57,-.42),(-.59,-.54)]]
LABELS=[[(-.64,.26),(.35,.75),(.12,-.40),(-.62,-.77)],[(-.67,.18),(.38,.64),(.30,-.84),(-.65,-.34)],[(-.56,.65),(.12,.35),(.25,-.64),(-.62,-.78)]]
DETAILS=[['낮은 경작지','높은 능선','굴곡진 구릉','마을과 저지대'],['설산 통로','고지 관측소','넓은 얼음 분지','산기슭 전초'],['성곽과 언덕','깊은 수림','좁은 협곡','무너진 시가지']]
# Each route is authored for a landform and gateway. None is a cloned ring
# between four cell centers. Shared trunks and dead-end spurs create junctions.
ROUTE_SPECS=[
 [(0,1,[(-.46,.34),(-.30,.60),(-.12,.68),(.08,.76),(.29,.48),(.45,.55)],1100),
  (0,3,[(-.46,.34),(-.58,.24),(-.72,.28),(-.76,.03),(-.55,-.17),(-.39,-.31)],800),
  (3,2,[(-.39,-.31),(-.26,-.48),(-.17,-.74),(.02,-.79),(.22,-.59)],950),
  (0,0,[(-.46,.34),(-.59,.68),(-.77,.60)],600),
  (1,1,[(.58,.48),(.72,.38),(.71,.15)],600)],
 [(0,1,[(-.63,.63),(-.38,.67),(-.26,.52),(-.09,.66),(.08,.79),(.35,.77),(.4,.52)],750),
  (1,2,[(.68,.25),(.62,.07),(.78,-.11),(.56,-.29),(.62,-.48)],1200),
  (2,3,[(.3,-.73),(.03,-.68),(-.12,-.79),(-.33,-.67)],900),
  (3,0,[(-.67,-.38),(-.75,-.21),(-.59,-.04),(-.65,.17)],650)],
 [(0,1,[(-.49,.5),(-.40,.28),(-.24,.48),(-.05,.51),(.10,.66),(.29,.55)],700),
  (0,3,[(-.73,.30),(-.66,.12),(-.78,-.06),(-.55,-.30)],600),
  (3,2,[(-.45,-.53),(-.31,-.67),(-.08,-.59),(.1,-.68),(.25,-.48),(.42,-.58)],650),
  (1,2,[(.44,.43),(.63,.30),(.56,.04),(.69,-.15),(.47,-.24)],800),
  (2,2,[(.57,-.42),(.72,-.30),(.82,-.40)],500)]]


for r in range(3):
    hx,hy=HALF_SIZES[r]
    def scaled(p): return (p[0]*hx,p[1]*hy)
    arcs=[[scaled(p) for p in arc] for arc in ARCS[r]]
    outer=[p for arc in arcs for p in arc[:-1]]
    branches=[[scaled(CENTERS[r])]+[scaled(p) for p in mid]+[arcs[i][0]] for i,mid in enumerate(BRANCH_MIDS[r])]
    REGIONS.append({'name':REGION_NAMES[r],'description':DESCRIPTIONS[r],'color':COLORS[r],'min':(-hx,-hy),'max':(hx,hy),'offset':0,'boundary':outer,'ridges':branches,'level':f'/Game/World/Prototype/Levels/Lvl_Region{r+1:02d}'})
    for local,branch_index in enumerate([3,0,1,2]):
        boundary=branches[branch_index]+arcs[branch_index][1:]+list(reversed(branches[(branch_index+1)%4][:-1]))
        boundary=boundary[:-1]
        spawn=scaled(SPAWNS[r][local]);label=scaled(LABELS[r][local])
        ZONES.append({'id':f'R{r+1}_Z{local+1}','name':ZONE_NAMES[r][local],'region':r,'boundary':boundary,
          'min':(min(p[0] for p in boundary),min(p[1] for p in boundary)),
          'max':(max(p[0] for p in boundary),max(p[1] for p in boundary)),
          'center':spawn,'spawn_xy':spawn,'label_xy':label,'area':area(boundary),'description':DETAILS[r][local],
          'event_xy':(spawn[0]+5000,spawn[1]-4500),'neighbors':[r*4+(local-1)%4,r*4+(local+1)%4]})
    for a,b,mids,width in ROUTE_SPECS[r]:
        controls=[ZONES[r*4+a]['spawn_xy']]+[scaled(p) for p in mids]
        if a!=b: controls.append(ZONES[r*4+b]['spawn_xy'])
        controls=[p for i,p in enumerate(controls) if i==0 or p!=controls[i-1]]
        route=catmull(controls,steps=4)
        heights=[raw_height(r,x,y) for x,y in route]
        # Smooth road profiles; route geometry still follows the authored pass.
        for _ in range(3):
            heights=[heights[0]]+[(heights[i-1]+2*heights[i]+heights[i+1])/4 for i in range(1,len(heights)-1)]+[heights[-1]]
        ROADS.append({'region':r,'from':r*4+a,'to':r*4+b,'xy':route,'heights':heights,'width':width})


# Reserve a left-edge snow basin by opening the old inward notch. The regional
# extent/lattice and all four original patrol polygons/spawns stay unchanged.
REGIONS[1]['boundary']=[(REGIONS[1]['min'][0] if abs(x+HALF_SIZES[1][0]*.76)<.01 and abs(y-HALF_SIZES[1][1]*.10)<.01 else x,y) for x,y in REGIONS[1]['boundary']]


def zone_at(r,x,y):
    for i,z in enumerate(ZONES[r*4:r*4+4]):
        if contains(z['boundary'],x,y):return r*4+i
    return -1

SEGMENTS=[[] for _ in REGIONS]
for road in ROADS:
    for i in range(1,len(road['xy'])):
        a,b=road['xy'][i-1:i+1]
        dx,dy=b[0]-a[0],b[1]-a[1]
        SEGMENTS[road['region']].append((a[0],a[1],dx,dy,dx*dx+dy*dy,road['heights'][i-1],road['heights'][i]))


def road_sample(r,x,y):
    best=1e30;z=0
    for ax,ay,dx,dy,length2,az,bz in SEGMENTS[r]:
        # Far segments cannot affect terrain or object placement.
        if x<min(ax,ax+dx)-5000 or x>max(ax,ax+dx)+5000 or y<min(ay,ay+dy)-5000 or y>max(ay,ay+dy)+5000: continue
        t=max(0,min(1,((x-ax)*dx+(y-ay)*dy)/length2))
        distance=(x-ax-t*dx)**2+(y-ay-t*dy)**2
        if distance<best: best=distance;z=az+(bz-az)*t
    return math.sqrt(best),z


@lru_cache(maxsize=250000)
def base_height(r,x,y):
    z=raw_height(r,x-REGIONS[r]['offset'],y)
    distance,roadz=road_sample(r,x,y)
    z=roadz+(z-roadz)*smooth(900,2800,distance)
    # Arrival plazas are flat and wide enough for teleport collision checks.
    for zone in ZONES[r*4:r*4+4]:
        px,py=zone['spawn_xy']
        distance=math.hypot(x-px,y-py)
        if distance<3500:
            plane=raw_height(r,px-REGIONS[r]['offset'],py)
            z=plane+(z-plane)*smooth(1800,3500,distance)
    boundary=REGIONS[r]['boundary'];edge=1e30
    for a,b in zip(boundary,boundary[1:]+boundary[:1]):
        dx,dy=b[0]-a[0],b[1]-a[1]
        t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy)))
        edge=min(edge,math.hypot(x-a[0]-t*dx,y-a[1]-t*dy))
    z += [4500,8000,5500][r]*(1-smooth(500,8500,edge))
    if r==1:
        # The western switchback cuts through the perimeter ridge. Keep this
        # saddle on the road profile instead of climbing over the cliff lip.
        pass_weight=1-smooth(1200,5000,math.hypot(x+48825,y-67725))
        z=roadz*pass_weight+z*(1-pass_weight)
    return z


@lru_cache(maxsize=250000)
def patrol_height(r,x,y,clear_start=1600,clear_end=3600):
    z=base_height(r,x,y)
    distance=1e30
    for branch in REGIONS[r]['ridges']:
        for a,b in zip(branch,branch[1:]):
            dx,dy=b[0]-a[0],b[1]-a[1]
            t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy)))
            distance=min(distance,math.hypot(x-a[0]-t*dx,y-a[1]-t*dy))
    road_distance,_=road_sample(r,x,y)
    # Large patrol basins are separated by high ridges. Roads cut gateways
    # through them, so crossing into another zone feels like traversing a pass.
    ridge=[4200,6000,4800][r]*(1-smooth(250,3600,distance))
    return z+ridge*smooth(clear_start,clear_end,road_distance)


@lru_cache(maxsize=250000)
def patrol_access(r,x,y):
    # Broad, irregular patrol spaces joined by visible traversable corridors.
    # Administrative zone borders have no role in terrain or map drawing.
    radii=[[(31000,20000),(26000,19000),(30000,20000),(28000,22000)],
           [(22000,29000),(22000,27000),(27000,26000),(23000,30000)],
           [(28000,26000),(30000,26000),(28000,28000),(27000,25000)]]
    openness=0
    for i,zone in enumerate(ZONES[r*4:r*4+4]):
        sx,sy=zone['spawn_xy'];lx,ly=zone['label_xy'];rx,ry=radii[r][i]
        cx=sx*.8+lx*.2;cy=sy*.8+ly*.2
        radius=math.hypot((x-cx)/rx,(y-cy)/ry)+noise(x/12000,y/12000,r*4+i+311)*.16
        openness=max(openness,1-smooth(.78,1.18,radius))
    road_distance,_=road_sample(r,x,y)
    return max(openness,1-smooth(1600,4200,road_distance))


@lru_cache(maxsize=250000)
def original_height(r,x,y):
    return base_height(r,x,y)+[2200,3500,2800][r]*(1-patrol_access(r,x,y))


@lru_cache(maxsize=250000)
def height(r,x,y):
    import raid_geography
    return raid_geography.height_at(r,x,y,original_height(r,x,y))


def ground_height(r,x,y):
    # Match the terrain's fixed 12.5 m triangulation exactly, including roads.
    spacing=1250
    ox,oy=REGIONS[r]['min']
    ix=math.floor((x-ox)/spacing);iy=math.floor((y-oy)/spacing)
    a=ox+ix*spacing;b=oy+iy*spacing
    tx=(x-a)/spacing;ty=(y-b)/spacing
    # Slightly above either diagonal choice; safe spawn height also adds 110cm.
    return max(height(r,a,b),height(r,a+spacing,b),height(r,a,b+spacing),height(r,a+spacing,b+spacing))


if __name__=='__main__':
    import json
    print(json.dumps({'regions':3,'zones':len(ZONES),'roads':len(ROADS),
       'region_dimensions_m':[[2*x/100,2*y/100] for x,y in HALF_SIZES],
       'zone_areas_km2':[round(z['area']/1e10,3) for z in ZONES]},indent=2))
