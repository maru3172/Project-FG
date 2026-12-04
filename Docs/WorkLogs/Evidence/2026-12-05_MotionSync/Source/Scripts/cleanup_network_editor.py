"""Discard test worlds and restore the recorded editor preferences/view."""
import json
from pathlib import Path
import unreal as u
folder=Path(u.Paths.project_saved_dir())/'Codex'
original=json.loads((folder/'TerrainBandSession.json').read_text(encoding='utf-8'))
levels=u.get_editor_subsystem(u.LevelEditorSubsystem)
assert not levels.is_in_play_in_editor()
assert levels.load_level('/Game/World/Prototype/Lvl_Regions_Prototype')
sub=u.get_editor_subsystem(u.UnrealEditorSubsystem)
position=u.Vector(*original['camera_location']);r=original['camera_rotation']
sub.set_level_viewport_camera_info(position,u.Rotator(roll=r[0],pitch=r[1],yaw=r[2]))
u.get_editor_subsystem(u.EditorActorSubsystem).set_selected_level_actors([])
performance=u.get_default_object(u.load_class(None,'/Script/UnrealEd.EditorPerformanceSettings'))
performance.set_editor_property('bThrottleCPUWhenNotForeground',original['throttle_before'])
world=sub.get_editor_world();u.SystemLibrary.execute_console_command(world,'Slate.bAllowThrottling '+str(int(original['slate_throttle_before'])))
dirty_maps=[p.get_name() for p in u.EditorLoadingAndSavingUtils.get_dirty_map_packages()]
dirty_assets=[p.get_name() for p in u.EditorLoadingAndSavingUtils.get_dirty_content_packages()]
report={'passed':not dirty_maps and not dirty_assets,'map':world.get_path_name(),
    'dirty_maps':dirty_maps,'dirty_assets':dirty_assets,'play_active':levels.is_in_play_in_editor(),
    'camera_restored':True,'selected':[],
    'throttle_restored':performance.get_editor_property('bThrottleCPUWhenNotForeground')==original['throttle_before'],
    'slate_throttle_restored':u.SystemLibrary.get_console_variable_bool_value('Slate.bAllowThrottling')==original['slate_throttle_before'],
    'pie_preferences':'Restored separately through configure_pie.py --restore',
    'fixture_saved':False}
report['passed']=report['passed'] and report['throttle_restored'] and report['slate_throttle_restored']
(folder/'NetworkFoundation/Cleanup.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
assert report['passed'],report
print(report)
