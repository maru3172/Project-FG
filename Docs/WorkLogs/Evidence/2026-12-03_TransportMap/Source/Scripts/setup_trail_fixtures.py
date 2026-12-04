"""Unsaved editor-only NPC fixtures for sustained-health regression checks."""
import unreal as u
levels=u.get_editor_subsystem(u.LevelEditorSubsystem);actors=u.get_editor_subsystem(u.EditorActorSubsystem)
assert not levels.is_in_play_in_editor()
site=next(a for a in actors.get_all_level_actors() if isinstance(a,u.FGFieldRaidSite))
enemy=u.load_class(None,'/Game/World/Prototype/Enemies/BP_RegionalPatrol.BP_RegionalPatrol_C')
for actor in actors.get_all_level_actors():
    if any(actor.actor_has_tag(t) for t in ['TrailNormalFixture','TrailBossFixture','HealthBarVerification']):actors.destroy_actor(actor)
for i,(tag,hp) in enumerate([('TrailNormalFixture',200.0),('TrailBossFixture',900.0),('HealthBarVerification',200.0)]):
    actor=actors.spawn_actor_from_class(enemy,site.get_actor_location()+u.Vector(-1500-i*700,-2200,100),u.Rotator())
    actor.set_actor_label('Temporary_'+tag);actor.tags=[tag]
    actor.set_editor_property('current_hp',hp);actor.set_editor_property('bIsZoneBoss',i==1)
    actor.set_editor_property('auto_possess_ai',u.AutoPossessAI.DISABLED);actor.set_editor_property('can_be_damaged',False)
u.log('UNSAVED_TRAIL_FIXTURES_READY')
