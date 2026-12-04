import unreal as u,json,sys,math
from pathlib import Path
sys.path.insert(0,'C:/ProjectFG/ProjectFG/Scripts');import raid_layout as l,raid_geography as g
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world();route=l.raids()[1]['route'];result=[]
for i,a in enumerate(route):
 p=u.Vector(*a);hit=u.SystemLibrary.line_trace_single(w,p+u.Vector(0,0,5000),p-u.Vector(0,0,5000),u.TraceTypeQuery.ECC_VISIBILITY,True,[],u.DrawDebugTrace.NONE,True)
 b=route[min(i+1,len(route)-1)];path=u.NavigationSystemV1.find_path_to_location_synchronously(w,p+u.Vector(0,0,110),u.Vector(*b)+u.Vector(0,0,110))
 result.append({'index':i,'xy':a[:2],'expected_z':a[2],'hit':hit.to_tuple()[4].to_tuple() if hit else None,'normal':hit.to_tuple()[7].to_tuple() if hit else None,'valid_path':bool(path and path.is_valid() and not path.is_partial())})
Path('C:/ProjectFG/ProjectFG/Saved/Codex/MapClarity/NavTrace.json').write_text(json.dumps(result,indent=2));print([a for a in result if not a['valid_path'] or a['hit'] and abs(a['hit'][2]-a['expected_z'])>100])
