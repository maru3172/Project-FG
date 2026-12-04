import os,json,time,traceback
from pathlib import Path
import unreal as u
out=Path(u.Paths.project_saved_dir())/'Codex/DedicatedServer/Probe1.json'
start=time.monotonic()
def tick(dt):
    try:
        w=u.find_object(None,'/Game/World/Prototype/Levels/Lvl_Region01.Lvl_Region01')
        d=u.GameplayStatics.get_actor_of_class(w,u.FGWorldDirector) if w else None
        if not d:
            if time.monotonic()-start>100:raise RuntimeError('world not ready')
            return True
        pcs=list(u.GameplayStatics.get_all_actors_of_class(w,u.PlayerController))
        out.write_text(json.dumps({'passed':True,'pid':os.getpid(),'map':w.get_path_name(),'region':d.active_region_index,
          'dedicated':u.SystemLibrary.is_dedicated_server(w),'server':u.SystemLibrary.is_server(w),
          'local_controllers':sum(p.is_local_controller() for p in pcs),'controllers':len(pcs)}),encoding='utf-8')
        return False
    except Exception:
        out.write_text(json.dumps({'passed':False,'error':traceback.format_exc()}),encoding='utf-8');return False
u._fg_probe_handle=u.register_ticker_callback(tick,.2)
