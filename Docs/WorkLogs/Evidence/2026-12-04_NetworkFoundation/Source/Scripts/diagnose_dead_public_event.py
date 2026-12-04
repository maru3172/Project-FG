"""Diagnostic: does a dead, still possessed field pawn advance capture?

passed means the controlled diagnostic completed; feature_requirement_met and
defect_reproduced carry the actual product verdict. End PIE after this probe.
"""
import json,time,traceback
from pathlib import Path
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
d=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector);assert d.active_region_index==0
site=next(a for a in u.GameplayStatics.get_all_actors_of_class(w,u.FGPublicEventSite) if a.zone_index==0)
old_events=list(d.public_events);old_capture=site.get_editor_property('capture_seconds')
p.disable_input(pc);pc.disable_input(pc);p.do_stop_firing();p.do_stop_aiming();p.do_stop_sprinting();p.do_move(0,0);p.get_movement_component().stop_movement_immediately()
if pc.is_world_map_open():pc.toggle_world_map()
p.set_editor_property('can_be_damaged',False)
point=site.get_actor_location();hit=u.SystemLibrary.line_trace_single(w,point+u.Vector(0,0,4000),point-u.Vector(0,0,4000),u.TraceTypeQuery.ECC_VISIBILITY,True,[p],u.DrawDebugTrace.NONE,True);assert hit
p.set_actor_location(hit.to_tuple()[4]+u.Vector(0,0,99),False,True)
event=u.FGPublicEvent();event.set_editor_property('region_index',0);event.set_editor_property('zone_index',0)
event.set_editor_property('start_time',d.get_world_time()-.1);event.set_editor_property('end_time',d.get_world_time()+60);event.set_editor_property('sequence',101)
d.set_editor_property('public_events',[event]);site.set_editor_property('capture_seconds',30)
folder=Path(u.Paths.project_saved_dir())/'Codex/RequirementAudit';report={'passed':None,'samples':[],'method':'Real lethal damage; unchanged 30s capture rate and 5s respawn delay; exactly one player'}
stage='warm';deadline=u.GameplayStatics.get_time_seconds(w)+.7;timeout=time.monotonic()+15;handle=None
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    try:
        d.set_editor_property('public_events',old_events);site.set_editor_property('capture_seconds',old_capture);p.enable_input(pc);pc.enable_input(pc)
    except Exception:report.update(passed=False,cleanup_error=traceback.format_exc())
    (folder/'DeadPublicEvent.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def tick(dt):
    global stage,deadline,before,phase,alive_start
    try:
        assert time.monotonic()<timeout,'Dead capture diagnostic timeout'
        now=u.GameplayStatics.get_time_seconds(w)
        if now<deadline:
            if stage=='dead':report['samples'].append({'hp':p.get_current_health(),'progress':site.get_progress(phase)})
            return
        if stage=='warm':
            assert d.get_player_zone(pc)==site.zone_index and u.GameplayStatics.get_player_pawn(w,0)==p
            assert len(u.GameplayStatics.get_all_actors_of_class(w,u.ShooterCharacter))==1
            phase=d.get_player_phase(pc);alive_start=site.get_progress(phase);stage='alive';deadline=now+.7;return
        if stage=='alive':
            before=site.get_progress(phase);assert before>alive_start+.01,'Live control must actually capture'
            report.update(live_progress_delta=before-alive_start,dead_start_progress=before)
            p.set_editor_property('can_be_damaged',True);u.GameplayStatics.apply_damage(p,p.get_max_health()+100,pc,None,None);assert p.get_current_health()<=0
            stage='dead';deadline=now+1;return
        after=site.get_progress(phase);assert u.GameplayStatics.get_player_pawn(w,0)==p and p.get_current_health()<=0
        assert report['samples'] and all(s['hp']<=0 for s in report['samples'])
        report.update(dead_end_progress=after,dead_progress_delta=after-before,defect_reproduced=after>before+.005,feature_requirement_met=after<=before+.005)
        finish()
    except Exception:finish(traceback.format_exc())
(folder/'DeadPublicEvent.json').write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
