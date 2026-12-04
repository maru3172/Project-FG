"""Read real owner/server/observer locomotion and skeletal presentation baseline."""
import json,time,traceback,math
from pathlib import Path
import unreal as u
folder=Path(u.Paths.project_saved_dir())/'Codex/MotionSync';folder.mkdir(parents=True,exist_ok=True)
out=folder/globals().get('output_name','Before.json');report={'passed':None,'meaning':'Diagnostic execution, not feature acceptance','samples':[]}
stage='ready';deadline=0;limit=time.monotonic()+45;handle=None;moving=False
def pid(p):return p.get_editor_property('player_state').get_editor_property('player_id')
def press(p,name):u.SystemLibrary.set_timer(p,name,.01,False)
def body(p):return next(c for c in p.get_components_by_class(u.SkeletalMeshComponent) if c.get_name()=='CharacterMesh0')
def snapshot(label):
    rows=[]
    for role,w,p in [('authority',server,auth),('owner',owner_world,owner),('observer',observer_world,observer)]:
        source=body(p);mesh=p.get_third_person_presentation() if hasattr(p,'get_third_person_presentation') else source
        anim=source.get_anim_instance();velocity=p.get_velocity()
        row={'role':role,'speed':math.hypot(velocity.x,velocity.y),'max_walk_speed':p.get_movement_component().get_editor_property('MaxWalkSpeed'),'sprinting':p.is_sprinting(),'falling':p.get_movement_component().is_falling(),'weapon':p.get_current_weapon().get_class().get_path_name() if p.get_current_weapon() else None,'switching':p.is_switching_weapons(),'hand_r':mesh.get_socket_location('hand_r').to_tuple(),'hand_l':mesh.get_socket_location('hand_l').to_tuple(),'anim_class':anim.get_class().get_path_name() if anim else None,'camera_fov':p.get_component_by_class(u.CameraComponent).field_of_view,'display_mesh':mesh.get_name(),'actor_location':p.get_actor_location().to_tuple(),
             'hand_r_actor':u.MathLibrary.inverse_transform_location(p.get_actor_transform(),mesh.get_socket_location('hand_r')).to_tuple(),
             'hand_l_actor':u.MathLibrary.inverse_transform_location(p.get_actor_transform(),mesh.get_socket_location('hand_l')).to_tuple()}
        if hasattr(p,'get_motion_state'):
            frame=p.get_motion_state();row['motion']={k:frame.get_editor_property(k) for k in ['bInitialized','bSprinting','bAiming','bAirborne','bFiring','bSwitching','bDrawing','WeaponProfile','LastShotTime','GaitStartTime','SwitchStartTime','SwitchDuration']}
        rows.append(row)
    report['samples'].append({'label':label,'world_time':u.GameplayStatics.get_time_seconds(server),'views':rows});out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    try:
        press(owner,'DoStopFiring');press(owner,'DoStopAiming');press(owner,'DoStopSprinting');press(owner,'DoJumpEnd');owner.do_move(0,0);owner.enable_input(owner_pc);owner_pc.enable_input(owner_pc)
    except Exception:report['cleanup_error']=traceback.format_exc()
    out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def tick(dt):
    global stage,deadline,server,worlds,owner_world,observer_world,owner,auth,observer,owner_pc,moving
    try:
        now=time.monotonic();assert now<limit,'Motion diagnostic timeout'
        if stage!='ready' and moving:owner.do_move(0,1)
        if now<deadline:return
        if stage=='ready':
            worlds=list(u.EditorLevelLibrary.get_pie_worlds(True));servers=[w for w in worlds if u.GameplayStatics.get_game_mode(w)]
            if len(worlds)!=3 or len(servers)!=1:return
            server=servers[0];clients=[w for w in worlds if w!=server];owner_world=clients[0];observer_world=clients[1]
            owner=u.GameplayStatics.get_player_pawn(owner_world,0);owner_pc=u.GameplayStatics.get_player_controller(owner_world,0)
            if not owner or owner.get_weapon_count()!=3:return
            auth=next(p for p in u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter) if pid(p)==pid(owner))
            d=u.GameplayStatics.get_actor_of_class(server,u.FGWorldDirector);assert d and d.active_region_index==0,'Use the real plain region arrival ground for movement'
            origin=d.zones[0].spawn_location
            ignored=list(u.GameplayStatics.get_all_actors_of_class(server,u.Character))
            def grounded(v):
                hit=u.SystemLibrary.line_trace_single(server,v+u.Vector(0,0,500),v-u.Vector(0,0,1500),u.TraceTypeQuery.ECC_VISIBILITY,True,ignored,u.DrawDebugTrace.NONE,True)
                assert hit;return hit.to_tuple()[4]+u.Vector(0,0,100)
            for i,p in enumerate(u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter)):
                p.set_editor_property('can_be_damaged',False);p.set_actor_location(grounded(origin+u.Vector(-500,500+i*500,0)),False,True);p.get_movement_component().set_movement_mode(u.MovementMode.MOVE_WALKING);p.get_movement_component().stop_movement_immediately()
            auth.set_actor_location(grounded(origin),False,True);owner_pc.set_control_rotation(u.Rotator());owner.disable_input(owner_pc);owner_pc.disable_input(owner_pc)
            press(owner,'DoStopFiring');press(owner,'DoStopAiming');press(owner,'DoStopSprinting');press(owner,'SelectFirstWeapon');stage='replication';deadline=now+1.2;return
        if stage=='replication':
            matches=[p for p in u.GameplayStatics.get_all_actors_of_class(observer_world,u.ShooterCharacter) if pid(p)==pid(owner)]
            if not matches:return
            observer=matches[0];stage='idle';return
        if stage=='idle':snapshot('idle_rifle');press(owner,'DoStartSprinting');moving=True;stage='run';deadline=now+1.3;return
        if stage=='run':snapshot('running');press(owner,'DoJumpStart');stage='jump';deadline=now+.25;return
        if stage=='jump':snapshot('sprint_jump');press(owner,'DoJumpEnd');stage='land';deadline=now+1.2;return
        if stage=='land':snapshot('after_jump');moving=False;owner.do_move(0,0);press(owner,'DoStopSprinting');press(owner,'DoStartAiming');owner_pc.set_control_rotation(u.Rotator(pitch=20));stage='ads';deadline=now+.7;return
        if stage=='ads':snapshot('ads');press(owner,'DoStartFiring');stage='fire';deadline=now+.2;return
        if stage=='fire':snapshot('firing');press(owner,'DoStopFiring');press(owner,'DoStopAiming');stage='rest';deadline=now+.6;return
        if stage=='rest':snapshot('pre_switch');press(owner,'SelectSecondWeapon');stage='stow';deadline=now+.17;return
        if stage=='stow':snapshot('stowing');stage='draw';deadline=now+.38;return
        if stage=='draw':snapshot('drawing');stage='end';deadline=now+.7;return
        snapshot('pistol_ready');finish()
    except Exception:finish(traceback.format_exc())
out.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
