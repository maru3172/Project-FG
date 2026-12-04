"""Place ordinary enemy groups and bake local navigation in each destination."""
import importlib
import json
from pathlib import Path
import sys
import time
import traceback
import unreal as u

sys.path.insert(0,str(Path(u.Paths.project_dir())/'Scripts'))
import world_layout as layout
import patrol_layout
import raid_geography
importlib.reload(layout);importlib.reload(raid_geography);importlib.reload(patrol_layout)
levels=u.get_editor_subsystem(u.LevelEditorSubsystem);actors=u.get_editor_subsystem(u.EditorActorSubsystem)
assert not levels.is_in_play_in_editor()
u.get_default_object(u.load_class(None,'/Script/UnrealEd.EditorPerformanceSettings')).set_editor_property('bThrottleCPUWhenNotForeground',False)
u.SystemLibrary.execute_console_command(u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world(),'Slate.bAllowThrottling 0')
camp_class=u.load_class(None,'/Script/ProjectFG.FGPatrolCamp')
asset_path='/Game/World/Prototype/Enemies/BP_RegionalPatrol'
if not u.EditorAssetLibrary.does_asset_exist(asset_path):
    assert u.EditorAssetLibrary.duplicate_asset('/Game/Variant_Shooter/Blueprints/AI/BP_ShooterNPC',asset_path)
enemy_class=u.load_class(None,asset_path+'.BP_RegionalPatrol_C');enemy=u.get_default_object(enemy_class)
enemy.set_editor_property('min_aim_offset_z',15.0);enemy.set_editor_property('max_aim_offset_z',45.0)
enemy.set_editor_property('aim_variance_half_angle',7.0)
enemy.set_editor_property('use_controller_rotation_yaw',False)
enemy.get_movement_component().set_editor_property('use_controller_desired_rotation',True)
enemy.get_movement_component().set_editor_property('rotation_rate',u.Rotator(yaw=270))
assert u.EditorAssetLibrary.save_asset(asset_path,only_if_is_dirty=False)
positions=patrol_layout.camps();region=0;stage='load';deadline=0;current=[]
report={'regions':[]};output=Path(u.Paths.project_saved_dir())/'Codex'/globals().get('output_name','WorldPatrolSetup.json')
output.write_text(json.dumps(report),encoding='utf-8')

def place_region(r):
    world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    for actor in actors.get_all_level_actors():
        if actor.get_actor_label().startswith('FG_Patrol_'):actors.destroy_actor(actor)
    placed=[]
    for definition in (d for d in positions if d['region']==r):
        x,y,z=definition['position'];ground=None
        for dx,dy in [(0,0),(1000,0),(-1000,0),(0,1000),(0,-1000),(1600,800),(-1600,-800)]:
            xx,yy=x+dx,y+dy
            if layout.zone_at(r,xx,yy)!=definition['zone']:continue
            if patrol_layout.corridor_gap(r,xx,yy)<7500:continue
            height,normal=patrol_layout.surface(r,xx,yy)
            if normal<.8:continue
            hit=u.SystemLibrary.line_trace_single(world,u.Vector(xx,yy,height+3000),u.Vector(xx,yy,height-3000),u.TraceTypeQuery.ECC_VISIBILITY,False,[],u.DrawDebugTrace.NONE,True)
            if hit:
                values=hit.to_tuple();p=values[4]
                if abs(p.z-height)>100 or values[7].z<.8:continue
                ground=p
            else:
                # Editor worlds can lack a query physics scene. The atlas and
                # mesh share this exact surface; nav projection validates it next.
                ground=u.Vector(xx,yy,height)
            break
        assert ground is not None,('No clear ground',definition['id'])
        u.log('PATROL_PLACING '+definition['id'])
        camp=actors.spawn_actor_from_class(camp_class,ground+u.Vector(0,0,40),u.Rotator(yaw=definition['yaw']))
        camp.set_actor_label('FG_Patrol_'+definition['id']);camp.set_folder_path('World/Enemies')
        camp.tags=[definition['id'],'OrdinaryWorldEnemies']
        camp.set_editor_property('zone_index',definition['zone']);camp.set_editor_property('group_size',definition['group_size'])
        camp.set_editor_property('npc_class',enemy_class)
        placed.append(camp)
    assert len(placed)==12
    u.log('PATROL_NAV_BUILD '+str(r+1))
    return placed

def tick(dt):
    global region,stage,deadline,current
    try:
        # Loading/saving levels pumps Slate events. Never re-enter this callback
        # while the previous invocation is still mutating an editor world.
        if stage=='busy':return
        if stage=='load':
            stage='busy'
            assert levels.load_level(layout.REGIONS[region]['level'])
            deadline=time.monotonic()+240;stage='settle';return
        if stage=='settle':
            if time.monotonic()<deadline-239:return
            stage='busy'
            current=place_region(region);stage='build';return
        assert time.monotonic()<deadline,'Navigation bake timed out'
        world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
        if stage=='build':
            if u.NavigationSystemV1.is_navigation_being_built_or_locked(world):return
            stage='busy';current[0].build_patrol_navigation();stage='navigation';return
        if u.NavigationSystemV1.is_navigation_being_built(world):return
        if not all(c.has_patrol_navigation() for c in current):return
        stage='busy'
        assert levels.save_current_level()
        report['regions'].append({'region':region,'groups':len(current),'potential_enemies':sum(c.group_size for c in current),'all_camps_navigable':True})
        u.log('REGIONAL_PATROLS_SAVED '+str(region+1))
        region+=1
        if region<3:stage='load';return
        assert levels.load_level('/Game/World/Prototype/Lvl_Regions_Prototype')
        report['passed']=True;output.write_text(json.dumps(report,indent=2));u.unregister_slate_post_tick_callback(handle)
        u.log('WORLD_PATROLS_SETUP_OK')
    except Exception:
        report['passed']=False;report['error']=traceback.format_exc();output.write_text(json.dumps(report,indent=2))
        u.unregister_slate_post_tick_callback(handle);u.log_error(report['error'])

handle=u.register_slate_post_tick_callback(tick)
u.log('WORLD_PATROLS_SETUP_STARTED')
