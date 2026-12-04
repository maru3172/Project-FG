"""Editor only: preserve ordinary camps, add four boss sites per regional level."""
import json
import importlib
from pathlib import Path
import sys
import time
import traceback
import unreal as u

sys.path.insert(0,str(Path(u.Paths.project_dir())/'Scripts'))
import world_layout as layout
import boss_layout
importlib.reload(boss_layout)

levels=u.get_editor_subsystem(u.LevelEditorSubsystem)
actors=u.get_editor_subsystem(u.EditorActorSubsystem)
assert not levels.is_in_play_in_editor()
camp_class=u.load_class(None,'/Script/ProjectFG.FGPatrolCamp')
path='/Game/World/Prototype/Enemies/BP_RegionalBoss'
if not u.EditorAssetLibrary.does_asset_exist(path):
    assert u.EditorAssetLibrary.duplicate_asset('/Game/World/Prototype/Enemies/BP_RegionalPatrol',path)
enemy_class=u.load_class(None,path+'.BP_RegionalBoss_C')
enemy=u.get_default_object(enemy_class)
enemy.set_editor_property('weapon_class',u.load_class(None,'/Game/Variant_Shooter/Blueprints/Pickups/Weapons/BP_ShooterWeapon_Rifle.BP_ShooterWeapon_Rifle_C'))
enemy.set_editor_property('aim_variance_half_angle',9.0)
assert u.EditorAssetLibrary.save_asset(path,False)
sites=boss_layout.bosses()
report={'regions':[]};region=0;stage='load';deadline=0;current=[]
ready_at=0
output=Path(u.Paths.project_saved_dir())/'Codex'/globals().get('output_name','ZoneBossSetup.json')
report['passed']=None;output.write_text(json.dumps(report)+'\n',encoding='utf-8')


def update_definitions():
    director=next(a for a in actors.get_all_level_actors() if isinstance(a,u.FGWorldDirector))
    zones=list(director.zones)
    for site in sites:
        z=zones[site['zone']]
        z.set_editor_property('boss_location',u.Vector(*site['position']))
        z.set_editor_property('boss_name',site['name'])
        zones[site['zone']]=z
    director.set_editor_property('zones',zones)


def tick(dt):
    global stage,region,deadline,current,ready_at
    try:
        if stage=='busy':return
        if stage=='load':
            stage='busy';assert levels.load_level(layout.REGIONS[region]['level'])
            ready_at=time.monotonic()+1;stage='place';return
        if stage=='place':
            if time.monotonic()<ready_at:return
            stage='busy'
            current=[]
            for actor in actors.get_all_level_actors():
                if actor.get_actor_label().startswith('FG_Boss_'):actors.destroy_actor(actor)
            for site in (s for s in sites if s['region']==region):
                camp=actors.spawn_actor_from_class(camp_class,u.Vector(*site['position'])+u.Vector(0,0,40),u.Rotator(yaw=site['yaw']))
                camp.set_actor_label('FG_Boss_'+site['id']);camp.set_folder_path('World/Bosses')
                camp.tags=[site['id'],'ZoneBossEncounter']
                for key,value in {'zone_index':site['zone'],'group_size':1,'npc_class':enemy_class,
                                  'boss_encounter':True,'boss_name':site['name'],'boss_health':site['health'],
                                  'respawn_seconds':180.0,'activation_radius':22000.0,'despawn_radius':30000.0}.items():
                    camp.set_editor_property(key,value)
                current.append(camp)
            update_definitions();ready_at=time.monotonic()+1;deadline=time.monotonic()+300;stage='build';return
        if stage=='build':
            if time.monotonic()<ready_at:return
            assert time.monotonic()<deadline,'Boss navigation load lock timed out'
            world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
            if u.NavigationSystemV1.is_navigation_being_built_or_locked(world):return
            stage='busy';current[0].build_patrol_navigation()
            deadline=time.monotonic()+240;stage='navigation';return
        world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
        assert time.monotonic()<deadline,'Boss navigation bake timed out'
        if u.NavigationSystemV1.is_navigation_being_built(world) or not all(c.has_patrol_navigation() for c in current):return
        stage='busy'
        ordinary=[a for a in actors.get_all_level_actors() if isinstance(a,u.FGPatrolCamp) and not a.get_editor_property('boss_encounter')]
        assert len(current)==4 and len(ordinary)==12
        assert levels.save_current_level()
        report['regions'].append({'region':region,'bosses':4,'ordinary_camps':len(ordinary),'all_boss_sites_navigable':True})
        output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        region+=1
        if region<3:stage='load';return
        assert levels.load_level('/Game/World/Prototype/Lvl_Regions_Prototype')
        update_definitions();assert levels.save_current_level()
        report['passed']=True;output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        u.unregister_slate_post_tick_callback(handle)
    except Exception:
        report.update(passed=False,error=traceback.format_exc());output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        u.unregister_slate_post_tick_callback(handle);u.log_error(report['error'])


handle=u.register_slate_post_tick_callback(tick)
