"""Editor-only: expose a real loading port through BOTH launcher display meshes.

Preserves the source body/chamber assets. Does not reapply other weapon defaults.
"""
import json
from pathlib import Path
import runpy
import unreal as u

assert not u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world(), 'End PIE before editing assets'
BASE = '/Game/Variant_Shooter/GunFeel'
PORT = u.Vector(9, 15, 8.5)
MOUNT = u.Vector(0, 14.3199, 8.3295)
helpers = runpy.run_path(str(Path(u.Paths.project_dir()) / 'Scripts' / 'setup_reload_parts.py'), run_name='launcher_helpers')
dark = u.load_asset(BASE + '/Materials/M_LoadingHatch')
rim = helpers['simple_material']('M_LoadingPortRim', (.24, .27, .30), .75, .28)
source_material = u.load_asset(BASE + '/Meshes/SM_GrenadeLauncher_Body').get_material(0)
report = {'port': PORT.to_tuple(), 'radius_cm': 2.35, 'assets': [], 'geometry': {}}


def read_mesh(name):
    mesh = u.DynamicMesh()
    _, result = u.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(u.load_asset(BASE + '/Meshes/' + name), mesh,
        u.GeometryScriptCopyMeshFromAssetOptions(request_tangents=True), u.GeometryScriptMeshReadLOD())
    assert result == u.GeometryScriptOutcomePins.SUCCESS
    return mesh


def axis_hits(mesh, y, z):
    hits = []
    for i in range(mesh.get_num_triangle_i_ds()):
        tri, valid = mesh.get_triangle_indices(i)
        if not valid:
            continue
        a, b, c = [mesh.get_vertex_position(v)[0] for v in (tri.x, tri.y, tri.z)]
        ab = (b.y-a.y, b.z-a.z); ac = (c.y-a.y, c.z-a.z); ap = (y-a.y, z-a.z)
        det = ab[0]*ac[1]-ac[0]*ab[1]
        if abs(det) < 1e-8:
            continue
        s = (ap[0]*ac[1]-ac[0]*ap[1])/det
        t = (ab[0]*ap[1]-ap[0]*ab[1])/det
        if s >= -1e-7 and t >= -1e-7 and s+t <= 1+1e-7:
            hits.append(a.x+s*(b.x-a.x)+t*(c.x-a.x))
    return sorted(set(round(x, 5) for x in hits))


def save(mesh, name):
    path = BASE + '/Meshes/' + name
    if u.EditorAssetLibrary.does_asset_exist(path):
        asset = u.load_asset(path)
        _, result = u.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(mesh, asset,
            u.GeometryScriptCopyMeshToAssetOptions(), u.GeometryScriptMeshWriteLOD())
    else:
        asset, result = u.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(mesh, path,
            u.GeometryScriptCreateNewStaticMeshAssetOptions(enable_collision=False, enable_nanite=False,
                enable_recompute_normals=True, enable_recompute_tangents=True))
    assert result == u.GeometryScriptOutcomePins.SUCCESS
    for i, material in enumerate([source_material, dark, rim]):
        asset.set_material(i, material)
    u.EditorAssetLibrary.save_loaded_asset(asset, only_if_is_dirty=False)
    report['assets'].append(path)
    return asset


assets = {}
for source, name, is_body in [('SM_GrenadeLauncher_Body', 'SM_Launcher_LoadingBody', True),
                              ('SM_GrenadeLauncher_Chamber', 'SM_Launcher_LoadingChamber', False)]:
    mesh = read_mesh(source)
    if not is_body:
        u.GeometryScript_MeshTransforms.translate_mesh(mesh, MOUNT)
    if is_body:
        collar = u.DynamicMesh()
        u.GeometryScript_Primitives.append_box(collar, u.GeometryScriptPrimitiveOptions(),
            u.Transform(location=u.Vector(7.5, PORT.y, PORT.z)), dimension_x=3, dimension_y=5.8, dimension_z=5.8,
            origin=u.GeometryScriptPrimitiveOriginMode.CENTER)
        for i in range(collar.get_num_triangle_i_ds()):
            collar.set_triangle_material_id(i, 2)
        u.GeometryScript_MeshEdits.append_mesh(mesh, collar, u.Transform())
    cutter = u.DynamicMesh()
    u.GeometryScript_Primitives.append_cylinder(cutter, u.GeometryScriptPrimitiveOptions(),
        u.Transform(location=u.Vector(3, PORT.y, PORT.z), rotation=u.Rotator(pitch=90, yaw=0, roll=0)),
        radius=2.35, height=14, radial_steps=48, origin=u.GeometryScriptPrimitiveOriginMode.CENTER)
    for i in range(cutter.get_num_triangle_i_ds()):
        cutter.set_triangle_material_id(i, 1)
    u.GeometryScript_MeshBooleans.apply_mesh_boolean(mesh, u.Transform(), cutter, u.Transform(),
        u.GeometryScriptBooleanOperation.SUBTRACT, u.GeometryScriptMeshBooleanOptions())
    scans = []
    for dy, dz in [(0, 0), (1.9, 0), (-1.9, 0), (0, 1.9), (0, -1.9)]:
        hits = axis_hits(mesh, PORT.y+dy, PORT.z+dz)
        # The entire visible grenade envelope must fit between the seated nose
        # and port face, rather than crossing a still-solid outer receiver.
        assert not any(-.01 < x < 9.01 for x in hits), (name, dy, dz, hits)
        scans.append({'dy': dy, 'dz': dz, 'x_hits': hits})
    report['geometry'][name] = scans
    if not is_body:
        u.GeometryScript_MeshTransforms.translate_mesh(mesh, -MOUNT)
    assets[is_body] = save(mesh, name)

path = '/Game/Variant_Shooter/Blueprints/Pickups/Weapons/BP_ShooterWeapon_GrenadeLauncher'
obj = u.get_default_object(u.load_class(None, path + '.BP_ShooterWeapon_GrenadeLauncher_C'))
obj.set_editor_property('body_mesh_asset', assets[True])
obj.set_editor_property('magazine_mesh_asset', assets[False])
obj.set_editor_property('action_mount_location', PORT + u.Vector(0, 0, 2.5))
u.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False)
report['assets'].append(path)
report['passed'] = True
(Path(u.Paths.project_saved_dir()) / 'Codex' / 'LauncherPortSetup.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8', newline='\n')
u.log('LAUNCHER_PORT_SETUP_OK')
