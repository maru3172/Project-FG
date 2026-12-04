"""Editor asset helpers for the three region-specific field-raid encounters."""
from array import array
import math
from pathlib import Path
import random
import wave
import unreal as u

BASE='/Game/World/FieldRaids'
lib=u.MaterialEditingLibrary
tools=u.AssetToolsHelpers.get_asset_tools()


def scalar(mat,name,value):
    n=lib.create_material_expression(mat,u.MaterialExpressionScalarParameter)
    n.set_editor_property('parameter_name',name);n.set_editor_property('default_value',value)
    return n


def vector(mat,name,color):
    n=lib.create_material_expression(mat,u.MaterialExpressionVectorParameter)
    n.set_editor_property('parameter_name',name);n.set_editor_property('default_value',u.LinearColor(*color,1))
    return n


def material(name,color,metal=.3,rough=.6,core=False,decal=False):
    path=BASE+'/Materials/'+name
    mat=u.load_asset(path) if u.EditorAssetLibrary.does_asset_exist(path) else tools.create_asset(name,BASE+'/Materials',u.Material,u.MaterialFactoryNew())
    lib.delete_all_material_expressions(mat)
    if decal:
        mat.set_editor_property('material_domain',u.MaterialDomain.MD_DEFERRED_DECAL)
        mat.set_editor_property('blend_mode',u.BlendMode.BLEND_TRANSLUCENT)
    tint=vector(mat,'Tint',color)
    lib.connect_material_property(tint,'',u.MaterialProperty.MP_BASE_COLOR)
    lib.connect_material_property(scalar(mat,'Metallic',metal),'',u.MaterialProperty.MP_METALLIC)
    lib.connect_material_property(scalar(mat,'Roughness',rough),'',u.MaterialProperty.MP_ROUGHNESS)
    if core or decal:
        glow=scalar(mat,'Glow',2 if core else 1.0)
        multiply=lib.create_material_expression(mat,u.MaterialExpressionMultiply)
        lib.connect_material_expressions(tint,'',multiply,'A');lib.connect_material_expressions(glow,'',multiply,'B')
        lib.connect_material_property(multiply,'',u.MaterialProperty.MP_EMISSIVE_COLOR)
    if decal:
        uv=lib.create_material_expression(mat,u.MaterialExpressionTextureCoordinate)
        custom=lib.create_material_expression(mat,u.MaterialExpressionCustom)
        custom.set_editor_property('output_type',u.CustomMaterialOutputType.CMOT_FLOAT1)
        names=['UV','Shape','Wave','Radius','Intensity'];inputs=[]
        for name_in in names:
            ci=u.CustomInput();ci.set_editor_property('input_name',name_in);inputs.append(ci)
        custom.set_editor_property('inputs',inputs)
        custom.set_editor_property('code','''
float2 p=UV*2-1;
float d=length(p);
if (Shape>1.5) {
    float grain=.7+.15*sin(p.x*9+p.y*4)+.15*cos(p.y*13-p.x*6);
    return (1-smoothstep(.65,1,d))*grain*.45;
}
if (Shape>.5) {
    float edge=max(abs(p.x),abs(p.y));
    return (1-smoothstep(.98,1,edge))*(.10+.55*smoothstep(.87,.96,edge))*Intensity;
}
if (Wave>.5) return (1-smoothstep(.025,.065,abs(d-Radius)))*.78;
float rim=1-smoothstep(.018,.045,abs(d-.96));
return max((1-smoothstep(.98,1,d))*.12,rim*.65)*Intensity;
''')
        lib.connect_material_expressions(uv,'',custom,'UV')
        for name_in,value in [('Shape',0),('Wave',0),('Radius',1),('Intensity',.8)]:
            lib.connect_material_expressions(scalar(mat,name_in,value),'',custom,name_in)
        lib.connect_material_property(custom,'',u.MaterialProperty.MP_OPACITY)
    lib.recompile_material(mat)
    assert u.EditorAssetLibrary.save_loaded_asset(mat,only_if_is_dirty=False)
    return mat


def ground_material(r,color):
    name='MI_RaidGround_R'+str(r+1);path=BASE+'/Materials/'+name
    if u.EditorAssetLibrary.does_asset_exist(path):return u.load_asset(path)
    asset=tools.create_asset(name,BASE+'/Materials',u.MaterialInstanceConstant,u.MaterialInstanceConstantFactoryNew())
    asset.set_editor_property('parent',u.load_asset(BASE+'/Materials/M_RaidWarning'))
    lib.set_material_instance_scalar_parameter_value(asset,'Shape',2)
    lib.set_material_instance_scalar_parameter_value(asset,'Glow',0)
    lib.set_material_instance_scalar_parameter_value(asset,'Roughness',.18 if r==1 else .8)
    lib.set_material_instance_vector_parameter_value(asset,'Tint',u.LinearColor(*color,1))
    assert u.EditorAssetLibrary.save_loaded_asset(asset,only_if_is_dirty=False)
    return asset


def make_sound(r,impact=False):
    name=f'SW_Raid_R{r+1}_'+('Impact' if impact else 'Tell');path=BASE+'/Audio/'+name
    if u.EditorAssetLibrary.does_asset_exist(path):return u.load_asset(path)
    directory=Path(u.Paths.project_saved_dir())/'Codex'/'RaidAudio';directory.mkdir(parents=True,exist_ok=True)
    filename=directory/(name+'.wav');rate=22050;duration=.52 if impact else .72;rng=random.Random(871+r+int(impact)*7)
    values=[];low=0
    for i in range(int(rate*duration)):
        t=i/rate;n=rng.uniform(-1,1);low=.93*low+.07*n
        if impact:
            body=math.sin(2*math.pi*(70*t-24*t*t))*math.exp(-t*13)
            value=body*.7+low*math.exp(-t*10)*1.7+n*math.exp(-t*40)*.12
        else:
            frequency=[95,180,62][r]
            envelope=min(1,t/.025)*min(1,(duration-t)/.07)
            value=(math.sin(2*math.pi*(frequency*t+45*t*t))*.2+low*.65)*envelope
            value+=math.sin(t*2*math.pi*620)*max(0,1-(t%.16)/.04)*.06*envelope
        values.append(int(math.tanh(value*1.3)*24000))
    with wave.open(str(filename),'wb') as f:f.setparams((1,2,rate,0,'NONE','not compressed'));f.writeframes(array('h',values).tobytes())
    task=u.AssetImportTask();task.set_editor_property('filename',str(filename));task.set_editor_property('destination_path',BASE+'/Audio')
    task.set_editor_property('destination_name',name);task.set_editor_property('automated',True);task.set_editor_property('save',True)
    tools.import_asset_tasks([task]);asset=u.load_asset(path);assert asset
    return asset


def attenuation():
    path=BASE+'/Audio/ATT_Raid'
    if u.EditorAssetLibrary.does_asset_exist(path):return u.load_asset(path)
    asset=tools.create_asset('ATT_Raid',BASE+'/Audio',u.SoundAttenuation,u.SoundAttenuationFactory())
    settings=u.SoundAttenuationSettings()
    settings.set_editor_property('attenuation_shape_extents',u.Vector(1800,0,0))
    settings.set_editor_property('falloff_distance',10000)
    asset.set_editor_property('attenuation',settings)
    u.EditorAssetLibrary.save_loaded_asset(asset,only_if_is_dirty=False);return asset


def create_assets():
    warning=material('M_RaidWarning',(1,.28,.06),0,.5,decal=True)
    colors=[(.24,.15,.075),(.34,.52,.67),(.12,.24,.11)]
    cores=[(1,.39,.07),(.32,.85,1),(.64,1,.18)]
    floors=[(.16,.105,.055),(.36,.6,.74),(.06,.135,.05)]
    covers=[];classes=[];ground=[]
    skeletal=u.load_asset('/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple')
    source=u.get_default_object(u.load_class(None,'/Game/World/Prototype/Enemies/BP_RegionalBoss.BP_RegionalBoss_C')).get_editor_property('mesh')
    for r in range(3):
        armor=material(f'M_RaidArmor_R{r+1}',colors[r],.7 if r<2 else .15,.38 if r<2 else .85)
        core=material(f'M_RaidCore_R{r+1}',cores[r],.3,.35,core=True)
        covers.append(material(f'M_Cover_R{r+1}',[(.32,.25,.17),(.31,.39,.44),(.25,.29,.20)][r],.1,.85))
        ground.append(ground_material(r,floors[r]))
        name=f'BP_FieldRaid_R{r+1}';path=BASE+'/Bosses/'+name
        if not u.EditorAssetLibrary.does_asset_exist(path):
            factory=u.BlueprintFactory();factory.set_editor_property('parent_class',u.load_class(None,'/Script/ProjectFG.FGFieldRaidBoss'))
            assert tools.create_asset(name,BASE+'/Bosses',u.Blueprint,factory)
        cls=u.load_class(None,path+'.'+name+'_C');obj=u.get_default_object(cls)
        mesh=obj.get_editor_property('mesh');mesh.set_skinned_asset_and_update(skeletal)
        mesh.set_editor_property('relative_location',source.get_editor_property('relative_location'))
        mesh.set_editor_property('relative_rotation',source.get_editor_property('relative_rotation'))
        mesh.set_collision_profile_name(source.get_collision_profile_name());mesh.set_cast_shadow(True);mesh.set_owner_no_see(False)
        for i in range(source.get_num_materials()):mesh.set_material(i,source.get_material(i))
        for key,value in {'weapon_class':None,'archetype':r,'warning_material':warning,
            'idle_animation':u.load_asset('/Game/Characters/Mannequins/Anims/Unarmed/MM_Idle'),
            'walk_animation':u.load_asset('/Game/Characters/Mannequins/Anims/Unarmed/Jog/MF_Unarmed_Jog_Fwd'),
            'attack_animation':u.load_asset('/Game/Characters/Mannequins/Anims/Unarmed/Attack/'+['MM_ChargedAttack','MM_Attack_03','MM_Attack_02'][r]),
            'telegraph_sound':make_sound(r),'impact_sound':make_sound(r,True),'sound_attenuation':attenuation()}.items():obj.set_editor_property(key,value)
        for i,part in enumerate(obj.get_editor_property('armor_pieces')):
            part.set_material(0,core if i==6 else armor)
            if r==1 and i in [1,2,5]:part.set_static_mesh(u.load_asset('/Engine/BasicShapes/Cylinder'))
            if r==2 and i in [1,2,3,4]:
                part.set_static_mesh(u.load_asset('/Engine/BasicShapes/Cone'))
                part.set_editor_property('relative_rotation',u.Rotator(pitch=30+i*9,roll=15))
        assert u.EditorAssetLibrary.save_asset(path,only_if_is_dirty=False)
        classes.append(cls)
    character='/Game/Variant_Shooter/Blueprints/BP_ShooterCharacter'
    p=u.get_default_object(u.load_class(None,character+'.BP_ShooterCharacter_C'))
    before={key:p.get_editor_property(key) for key in ['feedback_intensity','camera_recoil_scale']}
    p.set_editor_property('feedback_intensity',.75);p.set_editor_property('camera_recoil_scale',.65)
    assert u.EditorAssetLibrary.save_asset(character,only_if_is_dirty=False)
    return {'classes':classes,'covers':covers,'ground':ground,'character_settings_before':before}
