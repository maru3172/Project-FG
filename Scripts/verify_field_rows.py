"""Editor: probe actual terrain collision under every field vertex/face center."""
import json
import math
from pathlib import Path
import statistics
import traceback
import unreal as u
levels=u.get_editor_subsystem(u.LevelEditorSubsystem);actors=u.get_editor_subsystem(u.EditorActorSubsystem)
assert not levels.is_in_play_in_editor()
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world();all_actors=actors.get_all_level_actors()
fields=[a for a in all_actors if a.get_actor_label().startswith('FG_R1_Field_')]
ignore=[a for a in all_actors if not a.get_actor_label().startswith('FG_R1_Terrain_')]
report={'passed':None,'fields':[],'checks':[],'before_method':'Reconstructed original level-cube top from unchanged actor centers, compared at the same XY sample points; not a new pre-fix run'}
output=Path(u.Paths.project_saved_dir())/'Codex/FieldBand/Verification.json'
try:
    assert len(fields)==10
    for actor in fields:
        mesh=u.DynamicMesh();asset=actor.static_mesh_component.get_editor_property('static_mesh')
        _,result=u.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(asset,mesh,u.GeometryScriptCopyMeshFromAssetOptions(),u.GeometryScriptMeshReadLOD());assert result==u.GeometryScriptOutcomePins.SUCCESS
        transform=actor.get_actor_transform();vertices={};points={};area=0
        for i in range(mesh.get_num_vertex_i_ds()):
            p,valid=mesh.get_vertex_position(i)
            if valid:
                p=u.MathLibrary.transform_location(transform,p);vertices[i]=p;points[tuple(round(v,4) for v in p.to_tuple())]=p
        for i in range(mesh.get_num_triangle_i_ds()):
            tri,valid=mesh.get_triangle_indices(i)
            if not valid:continue
            a,b,c=[vertices[k] for k in [tri.x,tri.y,tri.z]];p=(a+b+c)/3;points[tuple(round(v,4) for v in p.to_tuple())]=p
            area+=abs((b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x))*.5
        gaps=[];before=[]
        for p in points.values():
            hit=u.SystemLibrary.line_trace_single(w,p+u.Vector(0,0,2000),p-u.Vector(0,0,5000),u.TraceTypeQuery.ECC_VISIBILITY,True,ignore,u.DrawDebugTrace.NONE,True)
            assert hit,('Missing ground',actor.get_actor_label(),p)
            ground=hit.to_tuple()[4].z;gaps.append(p.z-ground);before.append(actor.get_actor_location().z+10-ground)
        correct=max(abs(g-2) for g in gaps)<.1 and abs(area-630000)<10
        report['checks'].append({'passed':correct,'message':'Full row area follows actual terrain at 2cm offset','actor':actor.get_actor_label()})
        report['fields'].append({'actor':actor.get_actor_label(),'samples':len(gaps),'ground_gap_cm':{'min':min(gaps),'mean':statistics.mean(gaps),'max':max(gaps)},'original_top_gap_cm':{'min':min(before),'mean':statistics.mean(before),'max':max(before)},'horizontal_area_cm2':area,'asset':asset.get_path_name()})
    report['passed']=all(c['passed'] for c in report['checks'])
except Exception:report.update(passed=False,error=traceback.format_exc())
output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');u.log('FIELD_ROWS_VERIFIED '+str(report['passed']))
