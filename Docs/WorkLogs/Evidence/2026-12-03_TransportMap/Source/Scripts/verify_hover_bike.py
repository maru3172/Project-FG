"""Controlled actual PIE travel, braking, weapon gates and collision/lifecycle."""
import json,math,time,traceback
from pathlib import Path
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
d=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector);bike=p.get_hover_bike();assert p and bike and d.active_region_index==0
folder=Path(u.Paths.project_saved_dir())/'Codex/HoverBike';output=folder/'Runtime.json';report={'passed':None,'checks':[],'cases':[],'samples':[],'network_test':False}
original_location=p.get_actor_location();spawn=d.zones[0].spawn_location;ground=u.SystemLibrary.line_trace_single(w,spawn+u.Vector(0,0,3000),spawn-u.Vector(0,0,3000),u.TraceTypeQuery.ECC_VISIBILITY,True,[p],u.DrawDebugTrace.NONE,True);assert ground;origin=ground.to_tuple()[4]+u.Vector(0,0,99);rotation=pc.get_control_rotation();damage=p.get_editor_property('can_be_damaged');slot=p.get_equipped_weapon_slot();hp=p.get_current_health()
movement=p.get_movement_component();capsule=p.get_component_by_class(u.CapsuleComponent);radius=capsule.get_scaled_capsule_radius();half=capsule.get_scaled_capsule_half_height();original_speed=movement.get_editor_property('max_walk_speed')
original_map_open=pc.is_world_map_open();report['initial_map_open']=original_map_open
if original_map_open:pc.toggle_world_map()
pc.reset_ignore_move_input();pc.reset_ignore_look_input();p.disable_input(pc);pc.disable_input(pc);p.set_editor_property('can_be_damaged',False);p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting();p.do_move(0,0);movement.stop_movement_immediately()
camps=[(a,a.is_actor_tick_enabled()) for a in u.GameplayStatics.get_all_actors_of_class(w,u.FGPatrolCamp)]
for a,_ in camps:a.set_actor_tick_enabled(False)
npcs=[];stage='ground';index=0;deadline=u.GameplayStatics.get_time_seconds(w)+.7;handle=None;timeout=time.monotonic()+100;wall=None;ride_captured=False

def check(ok,msg):
    report['checks'].append({'passed':bool(ok),'message':msg});assert ok,msg
def capture(name):u.SystemLibrary.execute_console_command(w,'shot filename='+str(folder/name)+' -nosuffix',pc)
def reset():
    if bike.is_mounted():bike.force_dismount()
    p.do_stop_sprinting();p.do_move(0,0);movement.stop_movement_immediately();p.set_actor_location(origin+u.Vector(0,0,3),False,True);pc.set_control_rotation(u.Rotator())
def create_wall(x,width=2000):
    tag='BikeClearanceFixture' if x==110 else 'BikeWallFixture'
    actor=u.GameplayStatics.get_all_actors_with_tag(w,tag)[0]
    actor.static_mesh_component.set_collision_profile_name('BlockAll');actor.set_actor_hidden_in_game(False)
    return actor

def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error and all(c['passed'] for c in report['checks'])
    if error:report['error']=error
    try:
        if wall and u.SystemLibrary.is_valid(wall):wall.destroy_actor()
        reset();pc.set_control_rotation(rotation);p.set_actor_location(original_location,False,True);p.set_editor_property('can_be_damaged',damage);p.enable_input(pc);pc.enable_input(pc)
        if original_map_open and not pc.is_world_map_open():pc.toggle_world_map()
        for a,value in camps:
            if u.SystemLibrary.is_valid(a):a.set_actor_tick_enabled(value)
        for a,collision,mode in npcs:
            if u.SystemLibrary.is_valid(a):a.set_actor_enable_collision(collision);a.get_movement_component().set_movement_mode(mode)
    except Exception:report.update(passed=False,cleanup_error=traceback.format_exc())
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def tick(dt):
    global stage,index,deadline,start,start_pos,wall,ammo,stable_start,rapid,ride_captured
    try:
        assert time.monotonic()<timeout,'Hover checks timed out'
        now=u.GameplayStatics.get_time_seconds(w)
        for actor in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterNPC):
            if not any(a==actor for a,_,_ in npcs):
                npcs.append((actor,actor.get_actor_enable_collision(),actor.get_movement_component().get_editor_property('movement_mode')));actor.set_actor_enable_collision(False);actor.get_movement_component().disable_movement()
        if stage in ['warm','measure','wall_drive','brake_speed']:
            if index==0:p.do_start_sprinting()
            elif index==2:p.do_start_sprinting()
            else:p.do_stop_sprinting()
            p.do_move(0,1)
            if stage=='measure' and index==2 and now>deadline-1 and not ride_captured:
                capture('Ride.png');ride_captured=True
            report['samples'].append({'stage':stage,'mode':index,'t':now,'p':p.get_actor_location().to_tuple(),'speed_cm_s':math.hypot(p.get_velocity().x,p.get_velocity().y),'mounted':bike.is_mounted()})
        if now<deadline:return
        if stage=='ground':
            check(not movement.is_falling(),'Grounded before each travel mode')
            if index:
                p.do_toggle_hover_bike();check(bike.is_mounted(),'V handler mounts the bike in the actual field')
                check(u.GameplayStatics.get_player_pawn(w,0)==p and p.get_current_health()==hp,'Same player pawn and health while mounted')
            start=now;stage='warm';deadline=now+1.8;return
        if stage=='warm':start_pos=p.get_actor_location();start=now;stage='measure';deadline=now+1.6;return
        if stage=='measure':
            values=[s['speed_cm_s'] for s in report['samples'] if s['stage']=='measure' and s['mode']==index];mean=sum(values)/len(values)
            report['cases'].append({'mode':['sprint','cruise','boost'][index],'mean_speed_cm_s':mean,'min_speed_cm_s':min(values),'max_speed_cm_s':max(values),'samples':len(values),'seconds':now-start,'distance_cm':math.dist(start_pos.to_tuple()[:2],p.get_actor_location().to_tuple()[:2])})
            check(mean>[800,1600,2700][index],'Actual measured travel speed is nonzero and reaches its mode target')
            p.do_move(0,0);movement.stop_movement_immediately();index+=1
            if index<3:reset();stage='ground';deadline=now+.6;return
            check(report['cases'][1]['mean_speed_cm_s']>=report['cases'][0]['mean_speed_cm_s']*1.8,'Cruise is at least 1.8x actual sprint speed')
            check(report['cases'][2]['mean_speed_cm_s']>=report['cases'][0]['mean_speed_cm_s']*2.8,'Boost is at least 2.8x actual sprint speed')
            ammo=p.get_current_weapon().get_bullet_count();p.do_start_firing();p.do_start_aiming();p.do_reload();p.do_equip_weapon_slot((slot+1)%3);stage='weapon_gates';deadline=now+.6;return
        if stage=='weapon_gates':
            check(p.get_equipped_weapon_slot()==slot and p.get_current_weapon().get_bullet_count()==ammo and not p.get_current_weapon().is_reloading(),'Mounted fire/ADS/reload/switch inputs leave weapons stowed')
            visual=bike.get_bike_presentation();check(visual and pc.get_view_target()==visual,'Third-person camera is the actual current view target')
            check(math.dist(visual.get_ride_camera().get_world_location().to_tuple(),p.get_actor_location().to_tuple())>250,'Ride camera stays behind the visible seated rider, outside the rider capsule')
            check(visual.get_rider_mesh().is_visible(),'Seated rider mesh is actually visible')
            frame=next(c for c in visual.get_components_by_class(u.SceneComponent) if c.get_name()=='Hover frame')
            limbs={}
            for side,sign in [('l',-1),('r',1)]:
                for part,target in [('hand',(46,sign*34,5)),('foot',(4,sign*31,-64))]:
                    point=u.MathLibrary.inverse_transform_location(frame.get_world_transform(),visual.get_rider_mesh().get_socket_location(part+'_'+side))
                    limbs[part+'_'+side]=math.dist(point.to_tuple(),target)
            report['rider_contact_error_cm']=limbs
            check(max(limbs.values())<4,'Seated hands and feet reach the real handlebar and foot-peg targets')
            check(abs(visual.get_ride_camera().get_editor_property('field_of_view')-90)<.01,'No boost FOV kick')
            p.do_stop_firing();p.do_stop_aiming();p.do_move(0,0);stage='brake_setup';deadline=now+.1;return
        if stage=='brake_setup':
            p.do_start_sprinting();p.do_move(0,1);stage='brake_speed';deadline=now+1;return
        if stage=='brake_speed':
            p.do_move(0,0);stage='braked';deadline=now+1.5;return
        if stage=='braked':
            check(math.hypot(p.get_velocity().x,p.get_velocity().y)<15,'Release movement input brakes the bike')
            bike.force_dismount();stage='foot';deadline=now+.7;return
        if stage=='foot':
            check(not bike.is_mounted() and abs(capsule.get_scaled_capsule_radius()-radius)<.01 and abs(capsule.get_scaled_capsule_half_height()-half)<.01,'Dismount restores original collision dimensions')
            check(abs(movement.get_editor_property('max_walk_speed')-original_speed)<.01 and not p.get_current_weapon().get_editor_property('hidden'),'Dismount restores walking and current weapon visibility')
            check(pc.get_view_target()==p,'First-person camera target restored')
            reset();wall=create_wall(110);stage='blocked_mount';deadline=now+.3;return
        if stage=='blocked_mount':
            p.do_toggle_hover_bike();check(not bike.is_mounted(),'No summon through a narrow occupied clearance')
            wall.destroy_actor();wall=None;stage='wall_setup';deadline=now+.3;return
        if stage=='wall_setup':
            p.do_toggle_hover_bike();check(bike.is_mounted(),'Mount succeeds after temporary obstruction is removed');wall=create_wall(1500);index=2;stage='wall_drive';deadline=now+2;return
        if stage=='wall_drive':
            p.do_move(0,0);check(p.get_actor_location().x<origin.x+1450 and math.hypot(p.get_velocity().x,p.get_velocity().y)<15,'Boost cannot cross a solid world collision wall');capture('WallStop.png');wall.destroy_actor();wall=None;bike.force_dismount();rapid=0;stage='rapid';deadline=now+.15;return
        if stage=='rapid':
            p.do_toggle_hover_bike();rapid+=1
            check(len(u.GameplayStatics.get_all_actors_of_class(w,u.FGHoverBike))<=1,'Rapid mount/dismount does not duplicate the visual actor')
            if rapid<6:deadline=now+.15;return
            if bike.is_mounted():bike.force_dismount()
            stage='cleanup';deadline=now+.7;return
        check(not u.GameplayStatics.get_all_actors_of_class(w,u.FGHoverBike),'Bike visual is removed after dismount blend');finish()
    except Exception:finish(traceback.format_exc())
reset();output.write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)

