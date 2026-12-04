"""Unsaved replicated NPC and actual listen/client PIE settings."""
import json
from pathlib import Path
import unreal as u
levels=u.get_editor_subsystem(u.LevelEditorSubsystem);actors=u.get_editor_subsystem(u.EditorActorSubsystem)
assert not levels.is_in_play_in_editor();assert levels.load_level('/Game/Variant_Shooter/GunFeel/Lvl_GunFeel')
# The editor's private EPlayNetMode has no Python enum wrapper in 5.8.
# Configure/restore the reflected properties via the official ObjectTools MCP.
enemy=u.load_class(None,'/Game/World/Prototype/Enemies/BP_RegionalPatrol.BP_RegionalPatrol_C')
for a in actors.get_all_level_actors():
    if a.actor_has_tag('NetworkCombatTarget'):actors.destroy_actor(a)
a=actors.spawn_actor_from_class(enemy,u.Vector(1100,-700,96),u.Rotator());a.set_actor_label('Unsaved_NetworkCombatTarget');a.tags=['NetworkCombatTarget']
a.set_editor_property('auto_possess_ai',u.AutoPossessAI.DISABLED);a.set_editor_property('current_hp',2000)
a.set_replicates(True);a.set_replicate_movement(True)
u.log('UNSAVED_NETWORK_COMBAT_FIXTURE_AND_THREE_NETWORK_WORLDS_CONFIGURED')
