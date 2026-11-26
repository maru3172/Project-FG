"""Read-only capture of the current view. Does not fire, move or change input."""
import json
from pathlib import Path
import unreal as u

w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0);pc=u.GameplayStatics.get_player_controller(w,0)
index=0;samples=[];next_time=u.GameplayStatics.get_time_seconds(w)+.5
folder=Path(u.Paths.project_dir()).resolve()/'Saved'/'Codex'
prefix=globals().get('output_prefix','IdleFrame')

def tick(dt):
    global index,next_time
    now=u.GameplayStatics.get_time_seconds(w)
    if now<next_time:return
    camera=p.get_component_by_class(u.CameraComponent);arms=p.get_arms_presentation();poses={}
    for bone in ['hand_l','hand_r','lowerarm_l','lowerarm_r']:
        t=u.MathLibrary.make_relative_transform(arms.get_socket_transform(bone),camera.get_world_transform())
        poses[bone]={'p':t.translation.to_tuple(),'q':t.rotation.to_tuple()}
    samples.append({'t':now,'poses':poses,'speed':p.get_velocity().length(),'reload':p.get_current_weapon().is_reloading(),'sprint':p.is_sprinting()})
    u.SystemLibrary.execute_console_command(w,'shot filename='+str(folder/f'{prefix}{index}.png')+' -nosuffix',pc)
    index+=1;next_time=now+.2
    if index==6:
        (folder/f'{prefix}Capture.json').write_text(json.dumps(samples,indent=2))
        u.unregister_slate_post_tick_callback(handle);u.log('READ_ONLY_IDLE_CAPTURE_DONE')

handle=u.register_slate_post_tick_callback(tick)
