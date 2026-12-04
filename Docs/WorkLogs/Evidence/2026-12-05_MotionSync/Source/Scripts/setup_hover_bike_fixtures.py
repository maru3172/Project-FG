"""Unsaved editor fixtures; PIE toggles them for collision acceptance tests."""
import unreal as u
levels=u.get_editor_subsystem(u.LevelEditorSubsystem);actors=u.get_editor_subsystem(u.EditorActorSubsystem)
assert not levels.is_in_play_in_editor()
d=next(a for a in actors.get_all_level_actors() if isinstance(a,u.FGWorldDirector));assert d.active_region_index==0
spawn=d.zones[0].spawn_location;cube=u.load_asset('/Engine/BasicShapes/Cube')
for a in actors.get_all_level_actors():
    if a.actor_has_tag('BikeClearanceFixture') or a.actor_has_tag('BikeWallFixture'):actors.destroy_actor(a)
for tag,x,width in [('BikeClearanceFixture',110,2000),('BikeWallFixture',1500,2000)]:
    a=actors.spawn_actor_from_class(u.StaticMeshActor,spawn+u.Vector(x,0,130),u.Rotator());a.set_actor_label('Unsaved_'+tag);a.tags=[tag]
    a.static_mesh_component.set_static_mesh(cube);a.set_actor_scale3d(u.Vector(1,width/100,8));a.static_mesh_component.set_collision_profile_name('NoCollision');a.set_actor_hidden_in_game(True)
u.log('UNSAVED_HOVER_COLLISION_FIXTURES_READY')
