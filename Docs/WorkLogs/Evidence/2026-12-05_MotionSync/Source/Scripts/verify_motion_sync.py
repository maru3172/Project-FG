"""Input-driven owner/authority/observer integration, physical poses, death/respawn."""
import json,time,math,traceback
from pathlib import Path
import unreal as u
folder=Path(u.Paths.project_saved_dir())/'Codex/MotionSync';folder.mkdir(parents=True,exist_ok=True)
out=folder/globals().get('output_name','Runtime.json');report={'passed':None,'checks':[],'cases':[],'air_samples':[],
 'fixture':'Real Region01 server + two owning-client worlds; normal native input/RPC and movement; invulnerable controls, ordinary camp/raid ticks disabled; final actual death/respawn. No raid balance claim.'}
stage='ready';deadline=0;limit=time.monotonic()+220;slot=0;moving=False;max_arm_error=0;handle=None
def pid(p):return p.get_editor_property('player_state').get_editor_property('player_id')
def press(p,f):u.SystemLibrary.set_timer(p,f,.01,False)
def frame(p):return p.get_motion_state()
def flag(p,k):return frame(p).get_editor_property(k)
def body(p):return next(c for c in p.get_components_by_class(u.SkeletalMeshComponent) if c.get_name()=='CharacterMesh0')
def gunmesh(p):return next(c for c in p.get_current_weapon().get_components_by_class(u.SkeletalMeshComponent) if c.get_name()=='Third Person Mesh')
def check(ok,msg):report['checks'].append({'passed':bool(ok),'slot':slot,'message':msg});save();assert ok,msg
def save():out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def arm_error(p):
    src=body(p);dst=p.get_third_person_presentation();error=0
    for side in ['l','r']:
        for a,b in [('upperarm_','lowerarm_'),('lowerarm_','hand_')]:
            expected=math.dist(src.get_socket_location(a+side).to_tuple(),src.get_socket_location(b+side).to_tuple())
            actual=math.dist(dst.get_socket_location(a+side).to_tuple(),dst.get_socket_location(b+side).to_tuple())
            error=max(error,abs(expected-actual))
    return error
def pose(p):
    m=p.get_third_person_presentation();g=gunmesh(p);hand=m.get_socket_transform('hand_r');v=p.get_velocity()
    return {'speed':math.hypot(v.x,v.y),'max_speed':p.get_movement_component().get_editor_property('MaxWalkSpeed'),
     'flags':{k:flag(p,k) for k in ['bSprinting','bAiming','bAirborne','bFiring','bSwitching','bDrawing','WeaponProfile']},
     'hands':{s:u.MathLibrary.inverse_transform_location(m.get_world_transform(),m.get_socket_location('hand_'+s)).to_tuple() for s in ['l','r']},
     'right_grip':u.MathLibrary.inverse_transform_location(hand,g.get_world_location()).to_tuple(),'arm_length_error_cm':arm_error(p)}
def record(name):report['cases'].append({'name':name,'slot':slot,'views':{role:pose(p) for role,p in views()}});save()
def views():return [('authority',auth),('owner',owner),('observer',observer)]
def ground(v):
    ignored=list(u.GameplayStatics.get_all_actors_of_class(server,u.Character))
    hit=u.SystemLibrary.line_trace_single(server,v+u.Vector(0,0,500),v-u.Vector(0,0,1500),u.TraceTypeQuery.ECC_VISIBILITY,True,ignored,u.DrawDebugTrace.NONE,True)
    assert hit;return hit.to_tuple()[4]+u.Vector(0,0,100)
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error;report['maximum_sampled_arm_length_error_cm']=max_arm_error
    if error:report['error']=error
    try:
        if globals().get('emulate',False):
            for world in globals().get('worlds',[]):u.SystemLibrary.execute_console_command(world,'NetEmulation.Off',u.GameplayStatics.get_player_controller(world,0))
        cp=u.GameplayStatics.get_player_pawn(owner_world,0)
        for f in ['DoStopFiring','DoStopAiming','DoStopSprinting','DoJumpEnd']:press(cp,f)
        cp.do_move(0,0);cp.enable_input(owner_pc);owner_pc.enable_input(owner_pc)
    except Exception:report.update(passed=False,cleanup_error=traceback.format_exc())
    save()
def tick(dt):
    global stage,deadline,slot,moving,max_arm_error,server,worlds,owner_world,observer_world,owner_pc,owner,auth,observer,d,origin,shot_before,ammo_before,air_start,air_stop,gait_before,switch_samples,old_auth_path,owner_id
    try:
        now=time.monotonic();assert now<limit,'Motion integration timeout'
        if stage not in ['ready','copies','dead','respawn']:
            if moving:owner.do_move(0,1)
            max_arm_error=max(max_arm_error,max(arm_error(p) for _,p in views()))
        if now<deadline:return
        if stage=='ready':
            worlds=list(u.EditorLevelLibrary.get_pie_worlds(True));servers=[w for w in worlds if u.GameplayStatics.get_game_mode(w)]
            if len(worlds)!=3 or len(servers)!=1:return
            server=servers[0];clients=[w for w in worlds if w!=server];owner_world,observer_world=clients
            if globals().get('emulate',False):
                for world in worlds:
                    pc=u.GameplayStatics.get_player_controller(world,0)
                    for command in ['NetEmulation.PktLag 80','NetEmulation.PktLoss 1']:u.SystemLibrary.execute_console_command(world,command,pc)
                report['network_emulation']={'pkt_lag_ms_each_driver':80,'packet_loss_percent':1,'drivers_requested':len(worlds),'rtt':'not measured'}
            owner=u.GameplayStatics.get_player_pawn(owner_world,0);owner_pc=u.GameplayStatics.get_player_controller(owner_world,0)
            if not owner or owner.get_weapon_count()!=3:return
            owner_id=pid(owner);auth=next(p for p in u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter) if pid(p)==owner_id)
            d=u.GameplayStatics.get_actor_of_class(server,u.FGWorldDirector);check(d.active_region_index==0,'Three genuine worlds use the real plain region')
            report['authority_has_local_pawn']=any(p.is_locally_controlled() for p in u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter))
            origin=d.zones[0].spawn_location
            for i,p in enumerate(u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter)):
                p.set_editor_property('can_be_damaged',False);p.set_actor_location(ground(origin+u.Vector(-500,700+i*350,0)),False,True);p.get_movement_component().stop_movement_immediately()
            for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGPatrolCamp):a.set_actor_tick_enabled(False)
            for a in u.GameplayStatics.get_all_actors_of_class(server,u.FGFieldRaidSite):a.set_actor_tick_enabled(False)
            owner.disable_input(owner_pc);owner_pc.disable_input(owner_pc);stage='copies';deadline=now+1;return
        if stage=='copies':
            others=[p for p in u.GameplayStatics.get_all_actors_of_class(observer_world,u.ShooterCharacter) if pid(p)==owner_id]
            if not others:return
            observer=others[0];stage='equip';return
        if stage=='equip':
            moving=False;owner.do_move(0,0)
            for f in ['DoStopFiring','DoStopAiming','DoStopSprinting','DoJumpEnd']:press(owner,f)
            auth.set_actor_location(ground(origin),False,True);auth.get_movement_component().stop_movement_immediately();owner_pc.set_control_rotation(u.Rotator())
            press(owner,['SelectFirstWeapon','SelectSecondWeapon','SelectThirdWeapon'][slot]);stage='equipped';deadline=now+1.3;return
        if stage=='equipped':
            if not all(p.get_current_weapon() and not p.is_switching_weapons() and flag(p,'WeaponProfile')==slot for _,p in views()):deadline=now+.15;return
            check(all(flag(p,'bInitialized') and not flag(p,'bSprinting') for _,p in views()),'All views have the selected weapon and a settled ready state')
            for role,p in views():
                mesh=p.get_third_person_presentation();check(mesh.is_visible() and not body(p).is_visible(),role+' renders the presented body while preserving its animation source')
                g=gunmesh(p);check(g.get_attach_parent()==mesh,role+' world weapon follows its actual displayed hand skeleton')
                for s in ['r','l']:
                    upper=u.MathLibrary.inverse_transform_location(p.get_actor_transform(),mesh.get_socket_location('upperarm_'+s))
                    elbow=u.MathLibrary.inverse_transform_location(p.get_actor_transform(),mesh.get_socket_location('lowerarm_'+s))
                    check(elbow.z<upper.z+9,role+' ready elbow stays below the shoulder instead of lifting over the head')
            record('ready');owner_pc.set_control_rotation(u.Rotator(pitch=20));press(owner,'DoStartAiming');stage='ads';deadline=now+.7;return
        if stage=='ads':
            if not all(flag(p,'bAiming') for _,p in views()):deadline=now+.15;return
            check(all(abs(p.get_movement_component().get_editor_property('MaxWalkSpeed')-384)<2 for _,p in views()),'ADS movement speed converges to 384 on authority, owner and observer')
            check(owner.get_component_by_class(u.CameraComponent).field_of_view<70,'Owner still receives its actual first-person ADS zoom')
            record('ads');shot_before=frame(auth).last_shot_time;ammo_before=auth.get_current_weapon().get_bullet_count();press(owner,'DoStartFiring');stage='fire';deadline=now+.45;return
        if stage=='fire':press(owner,'DoStopFiring');stage='fired';deadline=now+.4;return
        if stage=='fired':
            current=frame(auth).last_shot_time;used=ammo_before-auth.get_current_weapon().get_bullet_count()
            check(current>shot_before and used>0,'Actual accepted server shot advances shared shot timing and consumes ammunition')
            check(all(abs(frame(p).last_shot_time-current)<.001 for _,p in views()),'Authority shot time reaches both the owner and the observing player')
            check(used>=2 if slot==0 else used==1,'Automatic rifle and held semi-auto weapons retain their firing rules')
            record('after_fire');press(owner,'DoStopAiming');owner_pc.set_control_rotation(u.Rotator());stage='run_start';deadline=now+.6;return
        if stage=='run_start':moving=True;press(owner,'DoStartSprinting');stage='run';deadline=now+1.2;return
        if stage=='run':
            check(all(p.is_sprinting() and flag(p,'bSprinting') for _,p in views()),'Real moving sprint state is visible in every world')
            check(all(abs(p.get_movement_component().get_editor_property('MaxWalkSpeed')-900)<.1 and math.hypot(p.get_velocity().x,p.get_velocity().y)>850 for _,p in views()),'Authority, predicted owner and observer really run at the 900 cm/s setting')
            record('sprint');gait_before=frame(auth).gait_start_time;press(owner,'DoJumpStart');stage='air';deadline=now+.35;return
        if stage=='air':
            if not all(p.get_movement_component().is_falling() and flag(p,'bAirborne') for _,p in views()):deadline=now+.05;return
            check(all(p.is_sprinting() and flag(p,'bSprinting') for _,p in views()),'Jump input preserves the existing sprint in all worlds')
            check(all(math.hypot(p.get_velocity().x,p.get_velocity().y)>850 for _,p in views()),'Sprint jump preserves actual horizontal movement speed')
            air_start=now;air_stop=now+.12;stage='air_probe';return
        if stage=='air_probe':
            report['air_samples'].append({'slot':slot,'views':{role:pose(p) for role,p in views()}})
            if now<air_stop:return
            samples=[s for s in report['air_samples'] if s['slot']==slot]
            for role,_ in views():
                # Component space removes network-root smoothing from the hand measurement.
                ys=[s['views'][role]['hands']['r'][0] for s in samples]
                check(max(ys)-min(ys)<1.2,role+' airborne running hand has no continuing lateral footfall swing')
            record('sprint_jump');press(owner,'DoJumpEnd');stage='land';deadline=now+.3;return
        if stage=='land':
            if any(p.get_movement_component().is_falling() or flag(p,'bAirborne') for _,p in views()):deadline=now+.1;return
            check(all(p.is_sprinting() for _,p in views()),'Landing continues the held sprint without cancelling the carrying state')
            record('landed');press(owner,['SelectSecondWeapon','SelectThirdWeapon','SelectFirstWeapon'][slot]);switch_samples=[];stage='switch_run';deadline=now+.15;return
        if stage=='switch_run':
            if not all(p.is_switching_weapons() for _,p in views()):deadline=now+.03;return
            phases=[flag(p,'bDrawing') for _,p in views()]
            if len(set(phases))!=1:deadline=now+.03;return
            check(all(p.is_switching_weapons() for _,p in views()),'Running weapon change reaches a common transition phase on authority and both clients')
            times=[frame(p).switch_start_time for _,p in views()];check(max(times)-min(times)<.001,'Stow/draw playback uses the same authoritative phase timestamp')
            record('running_stow');stage='switch_wait';deadline=now+.1;return
        if stage=='switch_wait':
            switch_samples.append({role:p.is_sprinting() for role,p in views()})
            if any(p.is_switching_weapons() or flag(p,'WeaponProfile')!=(slot+1)%3 for _,p in views()):deadline=now+.07;return
            check(all(all(s.values()) for s in switch_samples),'Running motion continues throughout the actual weapon change')
            check(abs(frame(auth).gait_start_time-gait_before)<.001,'Weapon change and jump never restart the running gait clock')
            record('running_new_weapon');slot+=1
            if slot<3:stage='equip';return
            moving=False;owner.do_move(0,0);press(owner,'DoStopSprinting');press(owner,'DoStopFiring');stage='death_start';deadline=now+.6;return
        if stage=='death_start':
            check(max_arm_error<.7,'Sampled displayed upper/lower arm lengths stay consistent with the animated skeleton')
            old_auth_path=auth.get_path_name();auth.set_editor_property('can_be_damaged',True);u.GameplayStatics.apply_damage(auth,10000,None,None,None);stage='dead';deadline=now+.8;return
        if stage=='dead':
            check(all(p.get_current_health()<=0 and not p.get_third_person_presentation().is_visible() for _,p in views()),'Actual death stops the procedural body and returns to the original death presentation')
            stage='respawn';deadline=now+.6;return
        if stage=='respawn':
            candidate=u.GameplayStatics.get_player_pawn(owner_world,0)
            if not candidate or candidate==owner or candidate.get_weapon_count()!=3:return
            owner=candidate;auth=next(p for p in u.GameplayStatics.get_all_actors_of_class(server,u.ShooterCharacter) if pid(p)==owner_id and p.get_current_health()>0)
            candidates=[p for p in u.GameplayStatics.get_all_actors_of_class(observer_world,u.ShooterCharacter) if pid(p)==owner_id and p.get_current_health()>0]
            if not candidates:return
            observer=candidates[0]
            if not all(flag(p,'bInitialized') for _,p in views()):return
            check(auth.get_path_name()!=old_auth_path and all(p.get_third_person_presentation().is_visible() for _,p in views()),'Respawn creates and initializes a fresh visible network presentation')
            finish()
    except Exception:finish(traceback.format_exc())
save();handle=u.register_slate_post_tick_callback(tick);u._fg_motion_check={'finish':finish,'output':str(out)}
