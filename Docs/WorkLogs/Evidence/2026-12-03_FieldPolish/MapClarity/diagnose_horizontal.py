import unreal as u,json,sys
from pathlib import Path
sys.path.insert(0,'C:/ProjectFG/ProjectFG/Scripts');import raid_layout as l
world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world();route=l.raids()[1]['route'];out=[]
for i in [26,28,45,46]:
 a=route[i];b=route[i+1]
 hit=u.SystemLibrary.line_trace_single(world,u.Vector(*a)+u.Vector(0,0,200),u.Vector(*b)+u.Vector(0,0,200),u.TraceTypeQuery.ECC_VISIBILITY,True,[],u.DrawDebugTrace.NONE,True)
 out.append({'index':i,'hit':str(hit.to_tuple()) if hit else None})
print(out);Path('C:/ProjectFG/ProjectFG/Saved/Codex/MapClarity/NavHorizontal.json').write_text(json.dumps(out,indent=2))
