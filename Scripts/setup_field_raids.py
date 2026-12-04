"""Editor-only: three walk-in raids, themed terrain cover, all-zone cover/nav.

Idempotent for actors owned by this generator. Existing patrols/zone bosses and
map textures are preserved. Run outside PIE; wait for passed=true before tests.
"""
import importlib
import json
import math
from pathlib import Path
import sys
import time
import traceback
import shutil
import unreal as u

sys.path.insert(0,str(Path(u.Paths.project_dir())/'Scripts'))
import raid_layout as layout
import raid_editor_assets as assets
import world_layout as world
import patrol_layout as terrain
importlib.reload(layout);importlib.reload(assets)
levels=u.get_editor_subsystem(u.LevelEditorSubsystem);actors=u.get_editor_subsystem(u.EditorActorSubsystem)
assert not levels.is_in_play_in_editor()
output=Path(u.Paths.project_saved_dir())/'Codex'/globals().get('output_name','FieldRaidSetup.json')
output.parent.mkdir(parents=True,exist_ok=True)
if output.exists():
    history=output.parent/'FieldRaidSetupHistory';history.mkdir(exist_ok=True)
    shutil.copy2(output,history/(str(time.time_ns())+'.json'))
report={'passed':None,'regions':[],'removed_scenery':[]}
output.write_text(json.dumps(report),encoding='utf-8')
try:
    data=assets.create_assets();report['character_settings_before']=data['character_settings_before']
except Exception:
    report.update(passed=False,error=traceback.format_exc());output.write_text(json.dumps(report,indent=2),encoding='utf-8');raise
sites=layout.raids();clusters=layout.cover_clusters()
site_class=u.load_class(None,'/Script/ProjectFG.FGFieldRaidSite')
cube=u.load_asset('/Engine/BasicShapes/Cube');sphere=u.load_asset('/Engine/BasicShapes/Sphere');cylinder=u.load_asset('/Engine/BasicShapes/Cylinder')
stage='load';region=0;ready_at=0;deadline=0;handle=None;current=None


def write():output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')


def static(label,mesh,p,size,mat,yaw=0,pitch=0,roll=0,collision=True,tag='RaidDressing'):
    actor=actors.spawn_actor_from_class(u.StaticMeshActor,u.Vector(*p),u.Rotator(pitch=pitch,yaw=yaw,roll=roll))
    actor.set_actor_label(label);actor.set_folder_path('World/FieldRaids' if tag=='RaidDressing' else 'World/CombatCover')
    component=actor.static_mesh_component;component.set_static_mesh(mesh);component.set_material(0,mat)
    component.set_collision_profile_name('BlockAll' if collision else 'NoCollision')
    actor.set_actor_scale3d(u.Vector(*(v/100 for v in size)))
    actor.tags=[tag];return actor


def cover(cluster):
    r=cluster['region'];cx,cy,_=cluster['position'];a=math.radians(cluster['yaw'])
    f=(math.cos(a),math.sin(a));side=(-f[1],f[0]);mat=data['covers'][r]
    specifications=[(0,0,120,720,260,0),(50,490,470,115,230,8),(-350,-610,320,200,150,-19),(330,-620,220,260,240,24)]
    for i,(front,lateral,dx,dy,h,turn) in enumerate(specifications):
        x=cx+f[0]*front+side[0]*lateral;y=cy+f[1]*front+side[1]*lateral
        z=terrain.surface(r,x,y)[0]
        actor=static('FG_CombatCover_'+cluster['id']+'_'+str(i),sphere if r==1 and i==3 else cube,
                     (x,y,z+h*.5-8),(dx,dy,h),mat,cluster['yaw']+turn,roll=3 if r==2 and i==0 else 0,tag='CombatCover')
        actor.tags=list(actor.tags)+['Zone_'+str(cluster['zone']),cluster['id']]


def clear_scenery(site):
    import raid_geography
    r=site['region'];cx,cy,_=site['position'];removed=[]
    for actor in actors.get_all_level_actors():
        label=actor.get_actor_label()
        if not label.startswith(f'FG_R{r+1}_') or not label.endswith(('_Trees','_Rocks')):continue
        component=actor.get_editor_property('instances');indices=[];original=[]
        for i in range(component.get_instance_count()):
            t=component.get_instance_transform(i,world_space=True);p=t.translation
            if math.hypot(p.x-cx,p.y-cy)<site['radius']+600 or raid_geography.path_sample(r,p.x,p.y)[0]<site['pass_width']+2000:
                indices.append(i);original.append({'p':p.to_tuple(),'q':t.rotation.to_tuple(),'s':t.scale3d.to_tuple()})
        for i in reversed(indices):component.remove_instance(i)
        if indices:removed.append({'actor':label,'transforms':original})
    return removed


def decorate(site,actor):
    r=site['region'];cx,cy,cz=site['position'];mat=data['covers'][r]
    covers=actor.get_editor_property('terrain_covers');ramps=actor.get_editor_property('access_ramps')
    for i,(cover_component,ramp) in enumerate(zip(covers,ramps)):
        angle=i*math.tau/3+.35;x=cx+math.cos(angle)*2700;y=cy+math.sin(angle)*2700
        ground=terrain.surface(r,x,y)[0];h=[480,520,140][r]
        cover_component.set_editor_property('relative_location',u.Vector(x-cx,y-cy,ground-cz+h*.5))
        cover_component.set_editor_property('relative_rotation',u.Rotator(yaw=math.degrees(angle)))
        cover_component.set_editor_property('relative_scale3d',u.Vector(*[(2.2,2.2,4.8),(2.2,12,5.2),(5.5,5.5,1.4)][r]))
        cover_component.set_material(0,mat)
        if r==2:
            # A broad sloped slab makes high ground accessible without a
            # special movement unlock or a jump higher than the player's kit.
            rx=x+math.cos(angle)*600;ry=y+math.sin(angle)*600
            foot=terrain.surface(r,rx+math.cos(angle)*350,ry+math.sin(angle)*350)[0]
            top=ground+140
            ramp.set_editor_property('relative_location',u.Vector(rx-cx,ry-cy,(foot+top)*.5-cz))
            ramp.set_editor_property('relative_scale3d',u.Vector(9,4.5,.25))
            ramp.set_editor_property('relative_rotation',u.Rotator(pitch=-math.degrees(math.atan2(top-foot,900)),yaw=math.degrees(angle)))
            ramp.set_material(0,mat)
        else:
            ramp.set_hidden_in_game(True);ramp.set_visibility(False);ramp.set_collision_profile_name('NoCollision')
            ramp.set_editor_property('relative_scale3d',u.Vector(.01))
    # Region character: inhabited agricultural ruins, a remote observation
    # installation, and a broken, overgrown sanctuary rather than cloned rings.
    if r==0:
        specs=[(-3900,-1700,1300,160,240,10),(-3000,1900,140,1200,230,-18),(3900,1500,900,180,210,35),(-1700,-4000,700,220,170,63)]
    elif r==1:
        specs=[(-3900,-1200,900,220,310,12),(3600,1800,1100,200,250,-22),(-1400,3900,800,200,240,47)]
    else:
        specs=[(-3900,-900,1100,240,220,-25),(3500,1700,800,260,240,38),(-1600,-3900,900,250,180,68)]
    for i,(dx,dy,sx,sy,h,yaw) in enumerate(specs):
        x=cx+dx;y=cy+dy;z=terrain.surface(r,x,y)[0]
        static(f'FG_Raid_R{r+1}_Remnant{i}',cube,(x,y,z+h*.5),(sx,sy,h),mat,yaw)
    if r==0:
        for i in range(2):
            x=cx-4500+i*1400;y=cy+3900;z=terrain.surface(r,x,y)[0]
            static(f'FG_Raid_R1_Silo{i}',cylinder,(x,y,z+350),(700,700,700),mat,collision=False)
    elif r==1:
        x=cx+4300;y=cy-3700;z=terrain.surface(r,x,y)[0]
        static('FG_Raid_R2_ObservationMast',cylinder,(x,y,z+600),(160,160,1200),mat)
        static('FG_Raid_R2_ObservationDish',sphere,(x,y,z+1200),(1300,1300,200),mat,pitch=24,collision=False)
    else:
        for i in range(7):
            angle=.5+i*.79;x=cx+math.cos(angle)*5100;y=cy+math.sin(angle)*5100;z=terrain.surface(r,x,y)[0]
            static(f'FG_Raid_R3_FallenColumn{i}',cylinder,(x,y,z+120),(240,240,1100),mat,yaw=math.degrees(angle),pitch=74,collision=i%2==0)
    for i,(dx,dy,span) in enumerate([(-2200,-700,2200),(1300,1400,2600),(600,-2700,1800)]):
        x=cx+dx;y=cy+dy;z=terrain.surface(r,x,y)[0]
        decal=actors.spawn_actor_from_class(u.DecalActor,u.Vector(x,y,z+800),u.Rotator(pitch=-90,yaw=i*71))
        decal.set_actor_label(f'FG_Raid_R{r+1}_Ground{i}');decal.set_folder_path('World/FieldRaids');decal.tags=['RaidDressing']
        component=decal.get_component_by_class(u.DecalComponent);component.set_decal_material(data['ground'][r]);component.set_editor_property('decal_size',u.Vector(3000,span,span*.75))


def definitions():
    import raid_geography as geography
    director=next(a for a in actors.get_all_level_actors() if isinstance(a,u.FGWorldDirector))
    regions=list(director.regions)
    zones=list(director.zones)[:12]
    for s in sites:
        d=regions[s['region']];d.set_editor_property('raid_location',u.Vector(*s['position']))
        d.set_editor_property('minimum',u.Vector2D(*world.REGIONS[s['region']]['min']));d.set_editor_property('maximum',u.Vector2D(*world.REGIONS[s['region']]['max']))
        d.set_editor_property('boundary',[u.Vector2D(*p) for p in world.REGIONS[s['region']]['boundary']])
        d.set_editor_property('raid_name',s['name']);d.set_editor_property('raid_arena_name',s['arena_name']);regions[s['region']]=d
        boundary=geography.boundary(s['region']);vectors=[u.Vector2D(*p) for p in boundary]
        for i in range(s['region']*4,s['region']*4+4):
            z=zones[i];z.set_editor_property('excluded_boundary',vectors)
            neighbors=[n for n in z.neighbors if n<12]
            if i==s['entrance_zone']:neighbors.append(s['zone'])
            z.set_editor_property('neighbors',neighbors);zones[i]=z
        z=u.FGZoneDefinition()
        area=abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(boundary,boundary[1:]+boundary[:1])))*.5/10000
        values={'id':f'R{s["region"]+1}_Raid','name':s['arena_name'],'region_index':s['region'],
                'minimum':u.Vector2D(*(min(p[i] for p in boundary) for i in range(2))),
                'maximum':u.Vector2D(*(max(p[i] for p in boundary) for i in range(2))),
                'boundary':vectors,'label_location':u.Vector2D(*s['position'][:2]),'dedicated_raid_zone':True,
                'neighbors':[s['entrance_zone']],'terrain_description':'도보 접근 전용 레이드 구역','area_square_meters':area}
        for key,value in values.items():z.set_editor_property(key,value)
        zones.append(z)
    director.set_editor_property('regions',regions)
    director.set_editor_property('zones',zones)


def tick(dt):
    global stage,region,ready_at,deadline,current
    try:
        if stage=='busy':return
        if stage=='load':
            stage='busy';assert levels.load_level(world.REGIONS[region]['level'])
            ready_at=time.monotonic()+1;stage='place';return
        if stage=='place':
            if time.monotonic()<ready_at:return
            stage='busy';site=sites[region]
            for a in actors.get_all_level_actors():
                if a.get_actor_label().startswith(('FG_Raid_','FG_CombatCover_')):actors.destroy_actor(a)
            report['removed_scenery'].append({'region':region,'actors':clear_scenery(site)})
            for c in clusters:
                if c['region']==region:cover(c)
            current=actors.spawn_actor_from_class(site_class,u.Vector(*site['position']),u.Rotator())
            current.set_actor_label(f'FG_Raid_R{region+1}_Site');current.set_folder_path('World/FieldRaids');current.tags=['FieldRaidSite']
            for key,value in {'region_index':region,'zone_index':site['zone'],'arena_name':site['arena_name'],'raid_name':site['name'],
                              'boss_class':data['classes'][region],'arena_radius':site['radius'],'boss_health':site['health'],
                              'approach_location':u.Vector(*site['route'][0])}.items():current.set_editor_property(key,value)
            points=site['route']+[(x,y,terrain.surface(region,x,y)[0]) for x,y in site['route_xy']]+[tuple(site['position'][i]+(site['radius']+1800 if i==axis else 0) for i in range(3)) for axis in [0,1]]
            points+=[tuple(site['position'][i]-(site['radius']+1800 if i==axis else 0) for i in range(3)) for axis in [0,1]]
            minimum=[min(p[i] for p in points)-1200 for i in range(2)];maximum=[max(p[i] for p in points)+1200 for i in range(2)]
            bounds=current.get_editor_property('navigation_bounds')
            bounds.set_editor_property('relative_location',u.Vector((minimum[0]+maximum[0])*.5-site['position'][0],(minimum[1]+maximum[1])*.5-site['position'][1],0))
            bounds.set_box_extent(u.Vector((maximum[0]-minimum[0])*.5,(maximum[1]-minimum[1])*.5,8000))
            decorate(site,current);definitions();ready_at=time.monotonic()+1;deadline=time.monotonic()+300;stage='build';write();return
        if stage=='build':
            if time.monotonic()<ready_at:return
            assert time.monotonic()<deadline,'Navigation remained locked during map asset loading'
            editor_world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
            if u.NavigationSystemV1.is_navigation_being_built_or_locked(editor_world):return
            stage='busy';current.build_raid_navigation();deadline=time.monotonic()+300;stage='navigation';return
        if stage=='navigation':
            editor_world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
            assert time.monotonic()<deadline,'Raid navigation bake timed out'
            if u.NavigationSystemV1.is_navigation_being_built(editor_world) or not current.has_raid_navigation():return
            stage='busy';site=sites[region]
            start=u.Vector(*site['route'][0])+u.Vector(0,0,110);end=u.Vector(*site['position'])+u.Vector(0,0,110)
            path=u.NavigationSystemV1.find_path_to_location_synchronously(editor_world,start,end)
            assert path and path.is_valid() and not path.is_partial(),('No full walkable approach',region)
            camps=[a for a in actors.get_all_level_actors() if isinstance(a,u.FGPatrolCamp)]
            assert len(camps)==16 and sum(c.get_editor_property('boss_encounter') for c in camps)==4
            assert levels.save_current_level()
            report['regions'].append({'region':region,'raid_sites':1,'ordinary_camps':12,'zone_bosses':4,
                'cover_clusters':sum(c['region']==region for c in clusters),'full_navigation_path':True,
                'navigation_points':[p.to_tuple() for p in path.path_points],'site':{k:v for k,v in site.items() if k!='route'}})
            write();region+=1
            if region<3:stage='load';return
            assert levels.load_level('/Game/World/Prototype/Lvl_Regions_Prototype');definitions();assert levels.save_current_level()
            assert levels.load_level(world.REGIONS[0]['level'])
            report['passed']=True;write();u.unregister_slate_post_tick_callback(handle);return
    except Exception:
        report.update(passed=False,error=traceback.format_exc());write()
        u.unregister_slate_post_tick_callback(handle);u.log_error(report['error'])


handle=u.register_slate_post_tick_callback(tick)
