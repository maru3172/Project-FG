"""Refresh only cartography from existing regional terrain and landmarks."""
from pathlib import Path
import runpy
import unreal as u

h=runpy.run_path(str(Path(u.Paths.project_dir())/'Scripts'/'setup_world.py'))
levels=h['levels'];actors=h['actors'];layout=h['layout']
assert not levels.is_in_play_in_editor()
for r in range(3):
    assert levels.load_level(layout.REGIONS[r]['level'])
    for actor in actors.get_all_level_actors():
        label=actor.get_actor_label()
        if not label.startswith(f'FG_R{r+1}_'):continue
        if label.endswith('_Trees'):
            c=actor.get_editor_property('instances')
            for i in range(c.get_instance_count()):
                t=c.get_instance_transform(i,world_space=True)
                if t.scale3d.x>0:h['MAP_DETAILS'][r]['trees'].append((t.translation.x,t.translation.y,350*t.scale3d.x))
        elif any(kind in label for kind in ['Homestead','Roof','Base','Tower','Observation','Ruin','Fallen','Cover','Field']):
            p=actor.get_actor_location();s=actor.get_actor_scale3d()
            h['MAP_DETAILS'][r]['structures'].append((p.x,p.y,s.x*100,s.y*100,actor.get_actor_rotation().yaw))
    h['map_texture'](r,force=True)
assert levels.load_level('/Game/World/Prototype/Lvl_Regions_Prototype')
u.log('WORLD_ATLAS_REFRESHED')
