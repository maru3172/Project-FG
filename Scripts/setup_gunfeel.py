"""Build the focused gun-feel test range with the project's existing assets.

Run through UE 5.8's PythonScript commandlet, with the interactive editor closed.
Only the named range assets and weapon/character defaults are saved.
"""
import array
import json
import math
from pathlib import Path
import random
import wave
import unreal as ue

ROOT = Path(ue.Paths.project_dir())
ASSET_ROOT = '/Game/Variant_Shooter/GunFeel'
tools = ue.AssetToolsHelpers.get_asset_tools()


def audio(name, kind):
    directory = ROOT / 'SourceArt' / 'GunFeel'
    directory.mkdir(parents=True, exist_ok=True)
    rate = 48000
    duration = 1.0 if kind == 'reload' else 0.32 if kind in ('rifle', 'pistol') else 0.24
    rng = random.Random(3172)
    samples = []
    low = previous = 0.0
    for i in range(int(rate * duration)):
        t = i / rate
        noise = rng.uniform(-1, 1)
        low = low * 0.8 + noise * 0.2
        sharp = noise - previous * 0.9
        previous = noise
        if kind in ('rifle', 'pistol'):
            heavy = 1.0 if kind == 'rifle' else 0.8
            body = math.sin(2 * math.pi * (105*t - 100*t*t)) * math.exp(-t*34)
            value = body*0.56*heavy + sharp*math.exp(-t*110)*0.5
            value += low*math.exp(-t*24)*0.65 + math.sin(t*2*math.pi*1370)*math.exp(-t*85)*0.1
            value += noise*math.exp(-t*17)*0.035
        elif kind == 'reload':
            value = 0.0
            for onset, weight, freq in [(0.045,0.5,1800),(0.28,0.3,950),(0.73,0.8,720),(0.89,0.5,1400)]:
                dt = t-onset
                if dt >= 0:
                    value += weight*(sharp*0.36 + math.sin(dt*2*math.pi*freq)*0.3 + math.sin(dt*2*math.pi*110)*0.25)*math.exp(-dt*75)
            if 0.12 < t < 0.29:
                value += low * 0.06
        else:
            freq = 1450 if kind == 'hit' else 920
            value = math.sin(t*2*math.pi*freq)*math.exp(-t*52)*0.28
            value += sharp*math.exp(-t*100)*0.12
            if kind == 'kill':
                value += math.sin(t*2*math.pi*1840)*math.exp(-t*25)*0.18
        # Smooth transient onset and a bounded peak leave room for repeated fire.
        value *= min(1.0, t*5000)
        samples.append(math.tanh(value*1.6)*0.82)
    source = directory / (name+'.wav')
    with wave.open(str(source), 'wb') as wav:
        wav.setparams((1,2,rate,0,'NONE','not compressed'))
        wav.writeframes(array.array('h', (int(x*32767) for x in samples)).tobytes())
    task = ue.AssetImportTask()
    task.filename = str(source)
    task.destination_path = ASSET_ROOT+'/Audio'
    task.destination_name = name
    task.automated = True
    task.replace_existing = True
    task.save = True
    tools.import_asset_tasks([task])
    sound = ue.load_asset(ASSET_ROOT+'/Audio/'+name)
    sound.set_editor_property('volume', 0.8)
    ue.EditorAssetLibrary.save_loaded_asset(sound)
    return sound


def material(name, color, roughness=0.7, emissive=0.0, pulse=False):
    path = ASSET_ROOT+'/Materials'
    mat = ue.load_asset(path+'/'+name) if ue.EditorAssetLibrary.does_asset_exist(path+'/'+name) else tools.create_asset(name,path,ue.Material,ue.MaterialFactoryNew())
    ue.MaterialEditingLibrary.delete_all_material_expressions(mat)
    node = ue.MaterialEditingLibrary.create_material_expression(mat,ue.MaterialExpressionConstant3Vector)
    node.constant = ue.LinearColor(*color)
    ue.MaterialEditingLibrary.connect_material_property(node,'',ue.MaterialProperty.MP_BASE_COLOR)
    rough = ue.MaterialEditingLibrary.create_material_expression(mat,ue.MaterialExpressionConstant)
    rough.r = roughness
    ue.MaterialEditingLibrary.connect_material_property(rough,'',ue.MaterialProperty.MP_ROUGHNESS)
    if emissive or pulse:
        strength = ue.MaterialEditingLibrary.create_material_expression(mat,ue.MaterialExpressionScalarParameter if pulse else ue.MaterialExpressionConstant)
        if pulse:
            strength.set_editor_property('parameter_name','HitPulse')
            strength.set_editor_property('default_value',0.0)
        else:
            strength.r = emissive
        mul = ue.MaterialEditingLibrary.create_material_expression(mat,ue.MaterialExpressionMultiply)
        ue.MaterialEditingLibrary.connect_material_expressions(node,'',mul,'A')
        ue.MaterialEditingLibrary.connect_material_expressions(strength,'',mul,'B')
        if pulse:
            # Base-color flashes avoid leaving stale emissive light in Lumen.
            flash = ue.MaterialEditingLibrary.create_material_expression(mat,ue.MaterialExpressionConstant3Vector)
            flash.constant = ue.LinearColor(1.0,0.68,0.25)
            alpha = ue.MaterialEditingLibrary.create_material_expression(mat,ue.MaterialExpressionSaturate)
            assert ue.MaterialEditingLibrary.connect_material_expressions(strength,'',alpha,''), 'Saturate input connection failed'
            lerp = ue.MaterialEditingLibrary.create_material_expression(mat,ue.MaterialExpressionLinearInterpolate)
            ue.MaterialEditingLibrary.connect_material_expressions(node,'',lerp,'A')
            ue.MaterialEditingLibrary.connect_material_expressions(flash,'',lerp,'B')
            ue.MaterialEditingLibrary.connect_material_expressions(alpha,'',lerp,'Alpha')
            ue.MaterialEditingLibrary.connect_material_property(lerp,'',ue.MaterialProperty.MP_BASE_COLOR)
        else:
            ue.MaterialEditingLibrary.connect_material_property(mul,'',ue.MaterialProperty.MP_EMISSIVE_COLOR)
    ue.MaterialEditingLibrary.recompile_material(mat)
    ue.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def defaults(path):
    return ue.get_default_object(ue.load_class(None,path+'.'+path.rsplit('/',1)[-1]+'_C'))


sounds = {k:audio('SW_'+k.title(),k) for k in ['rifle','pistol','reload','hit','kill']}
weapon_root = '/Game/Variant_Shooter/Blueprints/Pickups/Weapons/BP_ShooterWeapon_'
for name,magazine,interval,spread in [('Rifle',30,0.105,0.32),('Pistol',12,0.24,0.12)]:
    obj = defaults(weapon_root+name)
    obj.set_editor_property('weapon_profile',ue.ShooterWeaponProfile.RIFLE if name == 'Rifle' else ue.ShooterWeaponProfile.PISTOL)
    reload_animation = ue.load_asset('/Game/Characters/Mannequins/Anims/'+name+'/MM_'+name+'_Reload')
    obj.set_editor_property('sprint_animation',ue.load_asset('/Game/Characters/Mannequins/Anims/'+name+'/Jog/MF_'+name+'_Jog_Fwd'))
    for prop,value in [('magazine_size',magazine),('refire_rate',interval),('aim_variance',spread),('reload_duration',1.85 if name == 'Rifle' else 1.5),('empty_reload_extra_time',0.25),('shot_sound',sounds[name.lower()]),('reload_sound',sounds['reload']),('reload_animation',reload_animation)]:
        obj.set_editor_property(prop,value)
    ue.EditorAssetLibrary.save_asset(weapon_root+name,only_if_is_dirty=False)
# Preserve the launcher while giving its spread the same degree-based semantics.
launcher = defaults(weapon_root+'GrenadeLauncher')
launcher.set_editor_property('aim_variance',0.5)
launcher.set_editor_property('weapon_profile',ue.ShooterWeaponProfile.LAUNCHER)
launcher.set_editor_property('sprint_animation',ue.load_asset('/Game/Characters/Mannequins/Anims/Rifle/Jog/MF_Rifle_Jog_Fwd'))
ue.EditorAssetLibrary.save_asset(weapon_root+'GrenadeLauncher',only_if_is_dirty=False)
char_path = '/Game/Variant_Shooter/Blueprints/BP_ShooterCharacter'
character = defaults(char_path)
character.set_editor_property('starting_weapon',ue.load_class(None,weapon_root+'Rifle.BP_ShooterWeapon_Rifle_C'))
character.set_editor_property('additional_starting_weapons',[ue.load_class(None,weapon_root+'Pistol.BP_ShooterWeapon_Pistol_C'),ue.load_class(None,weapon_root+'GrenadeLauncher.BP_ShooterWeapon_GrenadeLauncher_C')])
character.set_editor_property('hit_confirm_sound',sounds['hit'])
character.set_editor_property('kill_confirm_sound',sounds['kill'])
character.set_editor_property('camera_recoil_scale',0.3)
character.set_editor_property('feedback_intensity',0.6)
ue.EditorAssetLibrary.save_asset(char_path,only_if_is_dirty=False)
context = ue.load_asset('/Game/Variant_Shooter/Input/IMC_Weapons')
swap_action = character.get_editor_property('switch_weapon_action')
for mapping in list(context.get_editor_property('default_key_mappings').get_editor_property('mappings')):
    if mapping.action == swap_action and mapping.key.export_text() in ('LeftShift','RightShift'):
        context.unmap_key(mapping.action,mapping.key)
ue.EditorAssetLibrary.save_loaded_asset(context,only_if_is_dirty=False)

floor = material('M_Floor',(0.045,0.065,0.08),0.85)
wall = material('M_Wall',(0.28,0.34,0.37),0.75)
dark = material('M_Frame',(0.018,0.025,0.034),0.4)
teal = material('M_Teal',(0.035,0.52,0.45),0.4,0.25)
orange = material('M_Orange',(1.0,0.24,0.055),0.5,0.1)
white = material('M_Light',(0.7,0.9,1.0),0.45,3.0)
plate_mat = material('M_ReactivePlate',(0.42,0.81,0.73),0.8,pulse=True)

# Reuse the rifle's authored textures and normal map with a calmer graphite finish.
rifle_material_path = ASSET_ROOT+'/Materials/M_RifleGraphite'
rifle_material = ue.load_asset(rifle_material_path) if ue.EditorAssetLibrary.does_asset_exist(rifle_material_path) else ue.EditorAssetLibrary.duplicate_asset('/Game/Weapons/Rifle/Materials/M_Rifle',rifle_material_path)
base_node = ue.MaterialEditingLibrary.get_material_property_input_node(rifle_material,ue.MaterialProperty.MP_BASE_COLOR)
if not isinstance(base_node,ue.MaterialExpressionMultiply):
    tint = ue.MaterialEditingLibrary.create_material_expression(rifle_material,ue.MaterialExpressionConstant3Vector)
    tint.constant = ue.LinearColor(0.12,0.19,0.23)
    multiply = ue.MaterialEditingLibrary.create_material_expression(rifle_material,ue.MaterialExpressionMultiply)
    ue.MaterialEditingLibrary.connect_material_expressions(base_node,'RGB',multiply,'A')
    ue.MaterialEditingLibrary.connect_material_expressions(tint,'',multiply,'B')
    ue.MaterialEditingLibrary.connect_material_property(multiply,'',ue.MaterialProperty.MP_BASE_COLOR)
    ue.MaterialEditingLibrary.recompile_material(rifle_material)
ue.EditorAssetLibrary.save_loaded_asset(rifle_material)
rifle = defaults(weapon_root+'Rifle')
rifle.get_first_person_mesh().set_material(0,rifle_material)
rifle.get_third_person_mesh().set_material(0,rifle_material)
ue.EditorAssetLibrary.save_asset(weapon_root+'Rifle',only_if_is_dirty=False)

game_mode_path = ASSET_ROOT+'/BP_GunFeelGameMode'
if not ue.EditorAssetLibrary.does_asset_exist(game_mode_path):
    factory = ue.BlueprintFactory()
    factory.set_editor_property('parent_class',ue.load_class(None,'/Script/ProjectFG.ShooterGameMode'))
    tools.create_asset('BP_GunFeelGameMode',ASSET_ROOT,ue.Blueprint,factory)
gm = defaults(game_mode_path)
gm.set_editor_property('default_pawn_class',ue.load_class(None,char_path+'.BP_ShooterCharacter_C'))
gm.set_editor_property('player_controller_class',ue.load_class(None,'/Game/Variant_Shooter/Blueprints/BP_ShooterPlayerController.BP_ShooterPlayerController_C'))
gm.set_editor_property('hud_class',ue.load_class(None,'/Script/ProjectFG.ShooterFeedbackHUD'))
ue.EditorAssetLibrary.save_asset(game_mode_path,only_if_is_dirty=False)

level = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
map_path = ASSET_ROOT+'/Lvl_GunFeel'
if ue.EditorAssetLibrary.does_asset_exist(map_path):
    level.load_level(map_path)
    for actor in list(actors.get_all_level_actors()):
        if actor.get_actor_label().startswith('GF_'):
            actors.destroy_actor(actor)
else:
    level.new_level(map_path)
cube = ue.load_asset('/Engine/BasicShapes/Cube')


def block(name,location,size,mat):
    actor = actors.spawn_actor_from_class(ue.StaticMeshActor,ue.Vector(*location))
    actor.set_actor_label('GF_'+name)
    component = actor.static_mesh_component
    component.set_static_mesh(cube)
    component.set_material(0,mat)
    actor.set_actor_scale3d(ue.Vector(*(x/100 for x in size)))
    return actor


def text(name,value,location,size=32,color=(165,230,218,255)):
    actor = actors.spawn_actor_from_class(ue.TextRenderActor,ue.Vector(*location),ue.Rotator(pitch=0,yaw=180,roll=0))
    actor.set_actor_label('GF_'+name)
    component = actor.get_component_by_class(ue.TextRenderComponent)
    component.set_text(value)
    component.set_world_size(size)
    component.set_text_render_color(ue.Color(*color))
    component.set_horizontal_alignment(ue.HorizTextAligment.EHTA_CENTER)
    return actor


block('Floor',(1500,0,-20),(5000,3200,40),floor)
block('BackWall',(3970,0,300),(60,3200,680),wall)
for side in [-1,1]:
    block('SideWall'+str(side),(1500,side*1600,280),(5000,40,640),wall)
    block('Lane'+str(side),(1500,side*520,1),(4700,6,1),teal)
    for x in [-700,500,1700,2900,3900]:
        block('Pillar'+str(side)+str(x),(x,side*1550,280),(45,65,620),dark)
        block('PillarAccent'+str(side)+str(x),(x-26,side*1530,250),(3,15,220),teal)
block('Roof',(1500,0,660),(5000,3200,25),dark)
for x in [-400,800,2000,3200]:
    block('RoofBeam'+str(x),(x,0,620),(35,3100,50),wall)
    block('LightBar'+str(x),(x,0,588),(22,2300,8),white)
    lamp = actors.spawn_actor_from_class(ue.RectLight,ue.Vector(x,0,565),ue.Rotator(pitch=-90,yaw=0,roll=0))
    lamp.set_actor_label('GF_Light'+str(x))
    light = lamp.get_component_by_class(ue.RectLightComponent)
    light.set_editor_property('intensity',180.0)
    light.set_editor_property('attenuation_radius',2200.0)
    light.set_editor_property('source_width',2000.0)
    light.set_editor_property('source_height',40.0)
    light.set_editor_property('specular_scale',0.3)
for x,label in [(800,'10 M'),(1800,'20 M'),(2800,'30 M')]:
    block('DistanceLine'+label,(x,0,1),(4,3000,1),dark)
    text('Distance'+label,label,(x+15,-1100,220),50)

target_class = ue.load_class(None,'/Script/ProjectFG.ShooterTrainingTarget')
for i,(x,y) in enumerate([(850,-300),(850,0),(850,300),(1850,-250),(1850,250),(2850,0)]):
    block('Stand'+str(i),(x+16,y,62),(15,16,124),dark)
    block('Foot'+str(i),(x+16,y,8),(70,90,16),dark)
    block('Backing'+str(i),(x+15,y,158),(18,86,122),dark)
    block('TopEdge'+str(i),(x-1,y,219),(8,86,5),orange)
    target = actors.spawn_actor_from_class(target_class,ue.Vector(x-4,y,155))
    target.set_actor_label('GF_ReactiveTarget'+str(i+1))
    target.set_actor_scale3d(ue.Vector(0.12,0.66,1.0))
    target.get_component_by_class(ue.StaticMeshComponent).set_material(0,plate_mat)
    text('TargetNumber'+str(i),str(i+1).zfill(2),(x-18,y,250),20)

block('FiringLine',(-180,0,1),(8,3050,1),orange)
table = ue.load_asset('/Game/Variant_Shooter/Blueprints/Pickups/DT_WeaponData')
rows = ue.DataTableFunctionLibrary.get_data_table_row_names(table)
for weapon_name,y in [('Pistol',-760),('Rifle',760)]:
    row = next((r for r in rows if weapon_name.lower() in str(r).lower()),None)
    if row is not None:
        pickup = actors.spawn_actor_from_class(ue.load_class(None,'/Game/Variant_Shooter/Blueprints/Pickups/BP_ShooterPickup.BP_ShooterPickup_C'),ue.Vector(-300,y,45))
        pickup.set_actor_label('GF_'+weapon_name+'Pickup')
        pickup.set_editor_property('weapon_type',ue.DataTableRowHandle(data_table=table,row_name=row))
        text('PickupLabel'+weapon_name,weapon_name.upper(),(-315,y,240),30)
for side in [-1,1]:
    block('Booth'+str(side),(-420,side*900,80),(260,90,160),dark)
    block('BoothCap'+str(side),(-420,side*900,163),(280,105,8),teal)
text('Title','F I R I N G   /   L A B',(3925,0,410),110,(214,236,236,255))
text('Subtitle','0 1   -   R E A C T I O N',(3924,0,290),42)
start = actors.spawn_actor_from_class(ue.PlayerStart,ue.Vector(-350,0,110),ue.Rotator(0,0,0))
start.set_actor_label('GF_PlayerStart')
world = ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_editor_world()
post = actors.spawn_actor_from_class(ue.PostProcessVolume,ue.Vector(0,0,0))
post.set_actor_label('GF_Exposure')
post.set_editor_property('unbound',True)
settings = ue.PostProcessSettings()
settings.override_auto_exposure_min_brightness = True
settings.override_auto_exposure_max_brightness = True
settings.auto_exposure_min_brightness = 1.0
settings.auto_exposure_max_brightness = 1.0
settings.override_bloom_intensity = True
settings.bloom_intensity = 0.15
post.set_editor_property('settings',settings)
world.get_world_settings().set_editor_property('default_game_mode',ue.load_class(None,game_mode_path+'.BP_GunFeelGameMode_C'))
level.save_current_level()
print('GUNFEEL_SETUP_OK '+json.dumps({'map':map_path,'targets':6,'audio':list(sounds)}))
import runpy
runpy.run_path(str(ROOT/'Scripts'/'setup_hit_feedback.py'),run_name='__main__')
