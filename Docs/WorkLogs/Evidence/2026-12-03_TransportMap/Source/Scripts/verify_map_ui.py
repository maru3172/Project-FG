"""Normal/debug minimap presentation and empty encounter cue text."""
import json,time,traceback
from pathlib import Path
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world();pc=u.GameplayStatics.get_player_controller(w,0)
p=u.GameplayStatics.get_player_pawn(w,0);folder=Path(u.Paths.project_saved_dir())/'Codex/Followup';folder.mkdir(parents=True,exist_ok=True)
report={'passed':None,'checks':[]};old=u.SystemLibrary.get_console_variable_int_value('fg.WorldDebug');opened=pc.is_world_map_open()
pc.disable_input(pc);p.disable_input(pc)
if opened:pc.toggle_world_map()
u.SystemLibrary.execute_console_command(w,'fg.WorldDebug 0',pc)
stage=0;deadline=u.GameplayStatics.get_time_seconds(w)+.3;handle=None
def finish(error=None):
    u.unregister_slate_post_tick_callback(handle);report['passed']=not error
    if error:report['error']=error
    try:
        u.SystemLibrary.execute_console_command(w,'fg.WorldDebug '+str(old),pc);pc.enable_input(pc);p.enable_input(pc)
        if opened:pc.toggle_world_map()
    except Exception:report.update(passed=False,cleanup_error=traceback.format_exc())
    (folder/'MapUI.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
def tick(dt):
    global stage,deadline
    try:
        now=u.GameplayStatics.get_time_seconds(w)
        if now<deadline:return
        if stage==0:
            assert u.SystemLibrary.get_console_variable_int_value('fg.WorldDebug')==0
            u.SystemLibrary.execute_console_command(w,'shot filename='+str(folder/'MinimapNormal.png')+' -nosuffix',pc)
            bosses=list(u.GameplayStatics.get_all_actors_of_class(w,u.FGFieldRaidBoss));assert bosses
            assert all(not str(a.get_attack_cue()) for a in bosses)
            report['checks']+=['Normal debug value is zero','Raid cue getters return empty text']
            stage=1;deadline=now+.25;return
        if stage==1:
            u.SystemLibrary.execute_console_command(w,'fg.WorldDebug 1',pc);stage=2;deadline=now+.3;return
        if stage==2:
            assert u.SystemLibrary.get_console_variable_int_value('fg.WorldDebug')==1
            u.SystemLibrary.execute_console_command(w,'shot filename='+str(folder/'MinimapDebug.png')+' -nosuffix',pc)
            report['checks'].append('Debug switch can be explicitly enabled');stage=3;deadline=now+.25;return
        finish()
    except Exception:finish(traceback.format_exc())
(folder/'MapUI.json').write_text(json.dumps(report),encoding='utf-8');handle=u.register_slate_post_tick_callback(tick)
