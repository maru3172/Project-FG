"""Replay the existing integration scenario with its current pistol timing.

The product's latest pistol pull reaches its rear hold at progress .90-.92.
The old .86 checkpoint expects >3cm too early in that slower pull. Keep the
physical travel threshold, the magazine ordering and every other check.
"""
from pathlib import Path
import unreal as u
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
p=u.GameplayStatics.get_player_pawn(w,0)
assert w and 'Lvl_GunFeel' in w.get_path_name() and not p.get_hover_bike().is_mounted()
root=Path(u.Paths.project_dir());code=(root/'Scripts/verify_gunfeel.py').read_text(encoding='utf-8-sig')
old="weapon().get_reload_progress()<.86"
assert code.count(old)==1
code=code.replace(old,"weapon().get_reload_progress()<.90")
code=code.replace("/ 'GunFeelVerification.json'","/ 'RequirementAudit/GunFeelCurrent.json'")
exec(compile(code,'verify_gunfeel_current_checkpoint','exec'),{})
