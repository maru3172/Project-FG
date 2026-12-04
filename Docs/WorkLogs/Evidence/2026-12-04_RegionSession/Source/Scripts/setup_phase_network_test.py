"""Use the real saved field; only lower phase capacity in an unsaved test copy."""
import unreal as u
levels=u.get_editor_subsystem(u.LevelEditorSubsystem);assert not levels.is_in_play_in_editor()
assert levels.load_level('/Game/World/Prototype/Levels/Lvl_Region01')
d=next(a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors() if isinstance(a,u.FGWorldDirector))
d.set_editor_property('MaxPlayersPerPhase',2)
u.log('UNSAVED_PHASE_CAPACITY_TWO_FOR_THREE_NETWORK_PLAYERS')
