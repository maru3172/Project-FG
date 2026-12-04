"""Primary host observes a real remote player's idle/ADS/fire/run/jump/switch.
The host's viewmodel is temporarily hidden; no actors or assets are saved.
"""
import json,time,traceback,math
from pathlib import Path
import unreal as u
folder=Path(u.Paths.project_saved_dir())/'Codex/MotionSync';out=folder/globals().get('output_name','Visual_Attempt1.json')
report={'passed':None,'images':[],'poses':[]};stage='ready';deadline=0;limit=time.monotonic()+70;moving=False;hidden_markers=[]
def pid(p):return p.get_editor_property('player_state').get_editor_property('player_id')
def press(p,name):u.SystemLibrary.set_timer(p,name,.01,False)
def ground(v):
    ignored=list(u.GameplayStatics.get_all_actors_of_class(server,u.Character))
    hit=u.SystemLibrary.line_trace_single(server,v+u.Vector(0,0,500),v-u.Vector(0,0,1800),u.TraceTypeQuery.ECC_VISIBILITY,True,ignored,u.DrawDebugTrace.NONE,True)
    assert hit;return hit.to_tuple()[4]+u.Vector(0,0,100)
def follow():
    host.set_actor_location(ground(auth.get_actor_location()+u.Vector(320,240,0)),False,True);host.get_movement_component().stop_movement_immediately()
    eye=host.get_component_by_class(u.CameraComponent).get_world_location();host_pc.set_control_rotation(u.MathLibrary.find_look_at_rotation(eye,auth.get_actor_location()))
def capture(name):
    path=folder/(globals().get('image_prefix','TP_')+name+'.png')
    u.SystemLibrary.execute_console_command(server,'shot filename='+str(path)+' -nosuffix',host_pc)
    mesh=auth.get_third_person_presentation();actor=auth.get_actor_transform();frame=auth.get_motion_state()
    report['images'].append(path.name);report['poses'].append({'name':name,'hands':{s:u.MathLibrary.inverse_transform_location(actor,mesh.get_socket_location('hand_'+s)).to_tuple() for s in ['l','r']},'flags':{k:frame.get_editor_property(k) for k in ['bSprinting','bAiming','bAirborne','bSwitching','bDrawing','WeaponProfile']}})
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    try:
        for f in ['DoStopFiring','DoStopAiming','DoStopSprinting','DoJumpEnd']:press(owner,f)
        owner.do_move(0,0);owner.enable_input(owner_pc);owner_pc.enable_input(owner_pc)
        host.get_arms_presentation().set_visibility(True);host_fp.set_visibility(True,True);press(host,'DoStopAiming');host.enable_input(host_pc);host_pc.enable_input(host_pc)
        for actor,hidden in hidden_markers:actor.set_actor_hidden_in_game(hidden)
    except Exception:report['cleanup_error']=traceback.format_exc();report['passed']=False
    out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def tick(dt):
    global stage,deadline,server,owner_world,owner,auth,owner_pc,host,host_pc,host_fp,moving
    try:
        now=time.monotonic();assert now<limit,'Motion visual timeout'
        if stage!='ready':
            if moving:owner.do_move(0,1)
            follow()
        if now<deadline:return
        if stage=='ready':
            worlds=list(u.EditorLevelLibrary.get_pie_worlds(True));server=next(w for w in worlds if u.GameplayStatics.get_game_mode(w));owner_world=next(w for w in worlds if w!=server)
            owner=u.GameplayStatics.get_player_pawn(owner_world,0);owner_pc=u.GameplayStatics.get_player_controller(owner_world,0)
            host=u.GameplayStatics.get_player_pawn(server,0);host_pc=u.GameplayStatics.get_player_controller(server,0)
            auth=next(p for p in u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter) if pid(p)==pid(owner))
            d=u.GameplayStatics.get_actor_of_class(server,u.FGWorldDirector);assert d.active_region_index==0
            for a in u.GameplayStatics.get_all_actors_of_class(server,u.StaticMeshActor):
                if 'SpawnBeacon' in a.get_actor_label():hidden_markers.append((a,a.get_editor_property('hidden')));a.set_actor_hidden_in_game(True)
            for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGPatrolCamp):a.set_actor_tick_enabled(False)
            for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGFieldRaidSite):a.set_actor_tick_enabled(False)
            auth.set_actor_location(ground(d.zones[0].spawn_location),False,True);auth.get_movement_component().stop_movement_immediately()
            auth.set_editor_property('can_be_damaged',False)
            for p,pc in [(owner,owner_pc),(host,host_pc)]:p.disable_input(pc);pc.disable_input(pc);p.set_editor_property('can_be_damaged',False)
            host.get_arms_presentation().set_visibility(False)
            host_fp=next(c for c in host.get_current_weapon().get_components_by_class(u.SkeletalMeshComponent) if c.get_name()=='First Person Mesh');host_fp.set_visibility(False,True)
            press(host,'DoStartAiming')
            for f in ['DoStopFiring','DoStopAiming','DoStopSprinting','SelectFirstWeapon']:press(owner,f)
            owner_pc.set_control_rotation(u.Rotator());stage='rifle_idle';deadline=now+1.2;return
        if stage=='rifle_idle':capture('Rifle_Idle');stage='ads_start';deadline=now+.4;return
        if stage=='ads_start':owner_pc.set_control_rotation(u.Rotator(pitch=20));press(owner,'DoStartAiming');stage='ads';deadline=now+.7;return
        if stage=='ads':capture('Rifle_ADS');stage='fire_start';deadline=now+.4;return
        if stage=='fire_start':press(owner,'DoStartFiring');stage='fire';deadline=now+.13;return
        if stage=='fire':capture('Rifle_Fire');stage='fire_stop';deadline=now+.3;return
        if stage=='fire_stop':press(owner,'DoStopFiring');press(owner,'DoStopAiming');owner_pc.set_control_rotation(u.Rotator());stage='stow_start';deadline=now+.6;return
        if stage=='stow_start':press(owner,'SelectSecondWeapon');stage='stow';deadline=now+.2;return
        if stage=='stow':capture('Rifle_Stow');stage='draw';deadline=now+.38;return
        if stage=='draw':capture('Pistol_Draw');stage='pistol_idle';deadline=now+.8;return
        if stage=='pistol_idle':capture('Pistol_Idle');stage='run_start';deadline=now+.4;return
        if stage=='run_start':press(owner,'DoStartSprinting');moving=True;stage='pistol_run';deadline=now+1.2;return
        if stage=='pistol_run':capture('Pistol_Sprint');stage='jump_start';deadline=now+.4;return
        if stage=='jump_start':press(owner,'DoJumpStart');stage='jump';deadline=now+.24;return
        if stage=='jump':capture('Pistol_SprintJump');press(owner,'DoJumpEnd');stage='launcher_start';deadline=now+1;return
        if stage=='launcher_start':press(owner,'SelectThirdWeapon');stage='launcher_run';deadline=now+1.1;return
        if stage=='launcher_run':capture('Launcher_Sprint');stage='rifle_start';deadline=now+.4;return
        if stage=='rifle_start':press(owner,'SelectFirstWeapon');stage='rifle_run';deadline=now+1.1;return
        if stage=='rifle_run':capture('Rifle_Sprint');stage='end';deadline=now+.5;return
        finish()
    except Exception:finish(traceback.format_exc())
out.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
