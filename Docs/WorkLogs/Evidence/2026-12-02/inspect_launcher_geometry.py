import json
from pathlib import Path
import unreal as u
base='/Game/Variant_Shooter/GunFeel/Meshes/'
result={}
for name,offset in [('SM_GrenadeLauncher_Body',u.Vector()),('SM_Launcher_LoadingMagazine',u.Vector(0,14.3199,8.3295))]:
    mesh=u.DynamicMesh()
    _,ok=u.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(u.load_asset(base+name),mesh,u.GeometryScriptCopyMeshFromAssetOptions(),u.GeometryScriptMeshReadLOD())
    assert ok==u.GeometryScriptOutcomePins.SUCCESS
    vertices={}
    for i in range(mesh.get_num_vertex_i_ds()):
        v,valid=mesh.get_vertex_position(i)
        if valid:vertices[i]=(v+offset).to_tuple()
    triangles=[]
    for i in range(mesh.get_num_triangle_i_ds()):
        t,valid=mesh.get_triangle_indices(i)
        if valid:triangles.append([t.x,t.y,t.z])
    hits=[]
    for y in [13,15,17]:
        for z in [4.1,6.5,8.3295,8.9,10.8]:
            xs=[]
            for ti in triangles:
                a,b,c=[vertices[v] for v in ti]
                ab=(b[1]-a[1],b[2]-a[2]);ac=(c[1]-a[1],c[2]-a[2]);ap=(y-a[1],z-a[2])
                det=ab[0]*ac[1]-ac[0]*ab[1]
                if abs(det)<1e-8:continue
                s=(ap[0]*ac[1]-ac[0]*ap[1])/det;t=(ab[0]*ap[1]-ap[0]*ab[1])/det
                if s>=-1e-7 and t>=-1e-7 and s+t<=1+1e-7:xs.append(a[0]+s*(b[0]-a[0])+t*(c[0]-a[0]))
            hits.append({'y':y,'z':z,'xs':sorted(set(round(x,5) for x in xs))})
    result[name]={'bounds':[min(v[i] for v in vertices.values()) for i in range(3)]+[max(v[i] for v in vertices.values()) for i in range(3)],'axis_surface_hits':hits}
(Path(u.Paths.project_saved_dir())/'Codex'/'LauncherGeometry.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
