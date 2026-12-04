"""Editor -server/-game developer probe. Commands require explicit verify mode."""
import json,math,os,time,traceback
from pathlib import Path
import unreal as u

folder=Path(os.environ['FG_DEDICATED_RUN_DIR']);role=os.environ['FG_DEDICATED_ROLE']
verify=os.environ.get('FG_DEDICATED_VERIFY')=='1';move=(0,0);last_command=None;next_snapshot=0
def write(path,data):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
    for attempt in range(10):
        try:tmp.replace(path);return
        except PermissionError:
            if attempt==9:raise
            time.sleep(.002)
def world():
    for index in range(1,4):
        w=u.find_object(None,f'/Game/World/Prototype/Levels/Lvl_Region{index:02d}.Lvl_Region{index:02d}')
        if w and u.GameplayStatics.get_game_state(w):return w
    return None
def press(p,name):u.SystemLibrary.set_timer(p,name,.01,False)
def pawn_data(w,p,d):
    state=p.get_motion_state();pc=p.get_controller();weapon=p.get_current_weapon();v=p.get_velocity()
    return {'player_id':p.get_editor_property('player_state').get_editor_property('player_id'),
      'local':p.is_locally_controlled(),'authority':p.has_authority(),'hp':p.get_current_health(),
      'slot':p.get_equipped_weapon_slot(),'inventory':p.get_weapon_count(),
      'ammo':{a.get_class().get_path_name():a.get_bullet_count() for a in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterWeapon) if a.get_owner()==p},
      'clip':weapon.get_bullet_count() if weapon else None,'location':p.get_actor_location().to_tuple(),
      'speed':math.hypot(v.x,v.y),'speed_limit':p.get_movement_component().get_editor_property('max_walk_speed'),
      'sprinting':p.is_sprinting(),'falling':p.get_movement_component().is_falling(),
      'motion':{name:state.get_editor_property(name) for name in ['bInitialized','bSprinting','bAiming','bAirborne','bSwitching','bDrawing','WeaponProfile','LastShotTime','GaitStartTime','SwitchStartTime']},
      'presentation_visible':p.get_third_person_presentation().is_visible(),
      'right_hand':p.get_third_person_presentation().get_socket_location('hand_r').to_tuple(),
      'zone':d.get_player_zone(pc) if pc else None,'phase':d.get_player_phase(pc) if pc else None,
      'session_id':[pc.session_player_id.get_editor_property(k) for k in ['a','b','c','d']] if pc else None}
def ground(w,point):
    ignore=list(u.GameplayStatics.get_all_actors_of_class(w,u.Character))
    hit=u.SystemLibrary.line_trace_single(w,point+u.Vector(0,0,500),point-u.Vector(0,0,1500),u.TraceTypeQuery.ECC_VISIBILITY,True,ignore,u.DrawDebugTrace.NONE,True)
    assert hit,'No fixture ground';return hit.to_tuple()[4]+u.Vector(0,0,100)
def run(w,d,command):
    global move
    pcs=list(u.GameplayStatics.get_all_actors_of_class(w,u.PlayerController));local=next((pc for pc in pcs if pc.is_local_controller()),None)
    p=u.GameplayStatics.get_player_pawn(w,0) if local else None;kind=command['kind']
    if kind=='input':
        assert command['name'] in ['DoStartSprinting','DoStopSprinting','DoStartAiming','DoStopAiming','DoStartFiring','DoStopFiring','DoJumpStart','DoJumpEnd','DoReload','SelectFirstWeapon','SelectSecondWeapon','SelectThirdWeapon']
        assert p;press(p,command['name'])
    elif kind=='move':move=tuple(command['value'])
    elif kind=='look':assert local;local.set_control_rotation(u.Rotator(pitch=command.get('pitch',0),yaw=command.get('yaw',0)))
    elif kind=='travel':
        assert local
        if not local.is_world_map_open():local.toggle_world_map()
        local.request_world_travel(int(command['zone']))
    elif kind=='prepare':
        assert u.SystemLibrary.is_dedicated_server(w)
        origin=d.zones[next(i for i,z in enumerate(d.zones) if z.region_index==d.active_region_index and not z.get_editor_property('bDedicatedRaidZone'))].spawn_location
        for i,a in enumerate(u.GameplayStatics.get_all_actors_of_class(w,u.ShooterCharacter)):
            a.set_editor_property('can_be_damaged',False);a.set_actor_location(ground(w,origin+u.Vector(0,i*400,0)),False,True);a.get_movement_component().stop_movement_immediately()
        for cls in [u.FGPatrolCamp,u.FGFieldRaidSite]:
            for a in u.GameplayStatics.get_all_actors_of_class(w,cls):a.set_actor_tick_enabled(False)
        for a in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterNPC):
            a.set_actor_tick_enabled(False);a.get_movement_component().disable_movement()
            if a.get_controller():a.get_controller().set_actor_tick_enabled(False)
    elif kind=='damage':
        assert u.SystemLibrary.is_dedicated_server(w)
        target=next(a for a in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterCharacter) if a.get_editor_property('player_state').get_editor_property('player_id')==command['player_id'])
        target.set_editor_property('can_be_damaged',True);u.GameplayStatics.apply_damage(target,float(command['amount']),None,None,None);target.set_editor_property('can_be_damaged',False)
    elif kind=='shot_fixture':
        assert u.SystemLibrary.is_dedicated_server(w)
        target_p=next(a for a in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterCharacter) if a.get_editor_property('player_state').get_editor_property('player_id')==command['player_id'])
        target_pc=target_p.get_controller();zone=d.get_player_zone(target_pc);phase=d.get_player_phase(target_pc)
        def matches(a):
            owner=a.get_owner()
            for _ in range(5):
                if not owner:return False
                if isinstance(owner,u.FGPatrolCamp):return owner.zone_index==zone and owner.phase_index==phase
                owner=owner.get_owner()
            return False
        targets=[a for a in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterNPC) if matches(a)]
        if not targets:
            targets=[a for a in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterNPC) if not isinstance(a,u.FGFieldRaidBoss) and a.current_hp>0]
        assert targets,'No live ordinary NPC for the explicit combat fixture'
        target=targets[0];target.set_actor_location(ground(w,target_p.get_actor_location()+u.Vector(1100,0,0)),False,True)
        target.set_editor_property('WorldZoneIndex',zone);target.set_editor_property('WorldPhaseIndex',phase)
        target.set_editor_property('current_hp',2000);target.set_editor_property('can_be_damaged',True)
        return {'target':target.get_path_name(),'point':(target.get_actor_location()+u.Vector(0,0,35)).to_tuple(),'fixture_zone':zone,'fixture_phase':phase}
    elif kind=='aim_at':
        assert p and local;eye=p.get_component_by_class(u.CameraComponent).get_world_location();local.set_control_rotation(u.MathLibrary.find_look_at_rotation(eye,u.Vector(*command['point'])))
    elif kind=='observe':
        assert p and local
        target=next(a for a in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterCharacter) if a.get_editor_property('player_state').get_editor_property('player_id')==command['player_id'])
        eye=p.get_component_by_class(u.CameraComponent).get_world_location();local.set_control_rotation(u.MathLibrary.find_look_at_rotation(eye,target.get_actor_location()+u.Vector(0,0,20)))
    elif kind=='map':
        assert local
        if not local.is_world_map_open():local.toggle_world_map()
        local.select_map_region(int(command.get('region',d.active_region_index)));local.fit_world_map()
    elif kind=='screenshot':
        assert local;label=command.get('label','game');assert label.isalnum() or label.replace('_','').isalnum()
        u.SystemLibrary.execute_console_command(w,'shot filename='+str(folder/(role+'_'+label+'.png'))+' -nosuffix',local)
    else:raise ValueError('Unsupported developer command')
    return {}
def tick(dt):
    global last_command,next_snapshot
    try:
        w=world()
        if not w:return True
        d=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector)
        if not d:return True
        pcs=list(u.GameplayStatics.get_all_actors_of_class(w,u.PlayerController));local=next((p for p in pcs if p.is_local_controller()),None)
        local_pawn=u.GameplayStatics.get_player_pawn(w,0) if local else None
        if verify and local_pawn:local_pawn.do_move(*move)
        inbox=folder/(role+'.command.json')
        if verify and inbox.exists():
            cmd=json.loads(inbox.read_text(encoding='utf-8'))
            if cmd['id']!=last_command:
                last_command=cmd['id']
                try:result={'passed':True,'result':run(w,d,cmd)}
                except Exception:result={'passed':False,'error':traceback.format_exc()}
                write(folder/(role+'.reply.json'),dict(id=last_command,**result))
        if time.monotonic()<next_snapshot:return True
        next_snapshot=time.monotonic()+.08
        snapshot={'passed':True,'pid':os.getpid(),'role':role,'at':time.time(),'map':w.get_path_name(),
          'region':d.active_region_index,'dedicated':u.SystemLibrary.is_dedicated_server(w),'server':u.SystemLibrary.is_server(w),
          'local_controllers':sum(p.is_local_controller() for p in pcs),'controllers':len(pcs)}
        if verify:
            snapshot['pawns']=[pawn_data(w,p,d) for p in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterCharacter) if p.get_editor_property('player_state')]
            snapshot['npcs']=[{'path':a.get_path_name(),'hp':a.current_hp} for a in u.GameplayStatics.get_all_actors_of_class(w,u.ShooterNPC)]
        write(folder/(role+'.status.json'),snapshot)
        return verify
    except Exception:
        write(folder/(role+'.status.json'),{'passed':False,'pid':os.getpid(),'error':traceback.format_exc()});return True
u._fg_dedicated_ticker=u.register_ticker_callback(tick,0 if verify else .25)
