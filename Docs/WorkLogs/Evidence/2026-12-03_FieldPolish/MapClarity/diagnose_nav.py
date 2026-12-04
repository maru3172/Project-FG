import unreal as u,json,sys
from pathlib import Path
sys.path.insert(0,'C:/ProjectFG/ProjectFG/Scripts')
import raid_layout as l
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world();route=l.raids()[1]['route'];result=[]
for a,b in zip(route,route[1:]):
 start=u.Vector(*a)+u.Vector(0,0,110);end=u.Vector(*b)+u.Vector(0,0,110);path=u.NavigationSystemV1.find_path_to_location_synchronously(w,start,end)
 if not path or not path.is_valid() or path.is_partial():result.append({'a':a,'b':b,'points':[p.to_tuple() for p in path.path_points] if path else []})
Path('C:/ProjectFG/ProjectFG/Saved/Codex/MapClarity/NavSegments.json').write_text(json.dumps(result,indent=2));print(result)
