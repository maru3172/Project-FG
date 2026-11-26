"""Create the compact impact material/audio and apply gun-feel feedback defaults."""
import array
import math
from pathlib import Path
import random
import wave
import unreal as ue

BASE = '/Game/Variant_Shooter/GunFeel'


def create_assets():
    tools = ue.AssetToolsHelpers.get_asset_tools()
    path = BASE+'/Materials/M_ImpactGlow'
    # The effect's native class keeps its material rooted. Preserve the existing
    # graph instead of attempting to remove expressions from a rooted asset.
    if not ue.EditorAssetLibrary.does_asset_exist(path):
        mat = tools.create_asset('M_ImpactGlow',BASE+'/Materials',ue.Material,ue.MaterialFactoryNew())
        mat.set_editor_property('blend_mode',ue.BlendMode.BLEND_ADDITIVE)
        mat.set_editor_property('shading_model',ue.MaterialShadingModel.MSM_UNLIT)
        mat.set_editor_property('two_sided',True)
        color = ue.MaterialEditingLibrary.create_material_expression(mat,ue.MaterialExpressionVectorParameter)
        color.set_editor_property('parameter_name','ImpactColor')
        color.set_editor_property('default_value',ue.LinearColor(1.0,0.8,0.42,1.0))
        fade = ue.MaterialEditingLibrary.create_material_expression(mat,ue.MaterialExpressionScalarParameter)
        fade.set_editor_property('parameter_name','Fade')
        fade.set_editor_property('default_value',1.0)
        assert ue.MaterialEditingLibrary.connect_material_property(color,'',ue.MaterialProperty.MP_EMISSIVE_COLOR)
        assert ue.MaterialEditingLibrary.connect_material_property(fade,'',ue.MaterialProperty.MP_OPACITY)
        ue.MaterialEditingLibrary.recompile_material(mat)
        ue.EditorAssetLibrary.save_loaded_asset(mat,only_if_is_dirty=False)
    glow = ue.load_asset(path)
    ue.MaterialEditingLibrary.set_base_material_usage(glow,ue.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES)
    ue.EditorAssetLibrary.save_loaded_asset(glow,only_if_is_dirty=False)
    directory = Path(ue.Paths.project_dir())/'SourceArt'/'GunFeel'
    directory.mkdir(parents=True,exist_ok=True)
    for kind in ['Hit','Headshot']:
        rng = random.Random(821)
        rate = 48000
        length = 0.18 if kind=='Hit' else 0.29
        samples = []
        previous = 0.0
        for i in range(int(rate*length)):
            t = i/rate
            noise = rng.uniform(-1,1)
            sharp = noise-previous*0.85
            previous = noise
            value = sharp*math.exp(-t*145)*0.38
            value += math.sin(2*math.pi*(150*t-160*t*t))*math.exp(-t*65)*0.33
            value += math.sin(2*math.pi*1570*t)*math.exp(-t*95)*0.12
            if kind=='Headshot':
                value += sharp*math.exp(-t*80)*0.26
                value += math.sin(2*math.pi*(2300*t-1600*t*t))*math.exp(-t*40)*0.18
                if t>0.024:
                    value += math.sin(2*math.pi*680*(t-0.024))*math.exp(-(t-0.024)*65)*0.25
            value *= min(1,t*8000)
            samples.append(int(math.tanh(value*1.8)*0.82*32767))
        source = directory/('SW_'+kind+'.wav')
        with wave.open(str(source),'wb') as wav:
            wav.setparams((1,2,rate,0,'NONE','not compressed'))
            wav.writeframes(array.array('h',samples).tobytes())
        task = ue.AssetImportTask()
        task.filename = str(source)
        task.destination_path = BASE+'/Audio'
        task.destination_name = 'SW_'+kind
        task.replace_existing = task.automated = task.save = True
        tools.import_asset_tasks([task])
    ue.log('HIT_FEEDBACK_ASSETS_OK')


def create_impact_decal():
    path = BASE+'/Materials/M_BulletImpact_Deep'
    if ue.EditorAssetLibrary.does_asset_exist(path):
        return ue.load_asset(path)
    tools = ue.AssetToolsHelpers.get_asset_tools()
    mat = tools.create_asset('M_BulletImpact_Deep',BASE+'/Materials',ue.Material,ue.MaterialFactoryNew())
    mat.set_editor_property('material_domain',ue.MaterialDomain.MD_DEFERRED_DECAL)
    mat.set_editor_property('blend_mode',ue.BlendMode.BLEND_TRANSLUCENT)
    lib = ue.MaterialEditingLibrary
    def node(kind, **props):
        obj = lib.create_material_expression(mat,kind)
        for key,value in props.items(): obj.set_editor_property(key,value)
        return obj
    uv = node(ue.MaterialExpressionTextureCoordinate)
    common='''float2 p=UV-0.5; float r=max(length(p),0.0001); float a=atan2(p.y,p.x);
float jag=0.013*sin(a*11+sin(a*23)*1.4)+0.008*sin(a*37);
float hole=0.118+jag*0.45; float edge=0.305+jag;
float grain=frac(sin(dot(floor(UV*220),float2(12.9898,78.233)))*43758.5453);
float core=1-smoothstep(hole-0.004,hole+0.004,r);
float rim=smoothstep(hole,hole+0.025,r)*(1-smoothstep(edge-0.035,edge,r));
float crack=pow(saturate(0.5+0.5*sin(a*13+sin(a*3)*2)),80);
crack*=smoothstep(0.20,0.26,r)*(1-smoothstep(0.37,0.39,r));
'''
    def custom(code,output):
        value=node(ue.MaterialExpressionCustom)
        value.set_editor_property('output_type',output)
        item=ue.CustomInput()
        item.set_editor_property('input_name','UV')
        value.set_editor_property('inputs',[item])
        value.set_editor_property('code',common+code)
        assert lib.connect_material_expressions(uv,'',value,'UV')
        return value
    color=custom('float3 c=lerp(float3(0.022,0.018,0.014),float3(0.20,0.18,0.15)*(0.65+grain*0.5),rim); return lerp(c,float3(0.003,0.0025,0.002),core);',ue.CustomMaterialOutputType.CMOT_FLOAT3)
    opacity=custom('return max(1-smoothstep(edge,edge+0.006,r),step(0.35,crack));',ue.CustomMaterialOutputType.CMOT_FLOAT1)
    normal=custom('float lip=exp(-pow((r-0.175-jag*0.6)/0.028,2)); float slope=1.65*exp(-pow((r-hole)/0.018,2))-0.65*(r-0.175)/0.028*lip; return normalize(float3(-p/r*slope,1));',ue.CustomMaterialOutputType.CMOT_FLOAT3)
    roughness = node(ue.MaterialExpressionConstant,r=0.92)
    assert lib.connect_material_property(color,'',ue.MaterialProperty.MP_BASE_COLOR)
    assert lib.connect_material_property(opacity,'',ue.MaterialProperty.MP_OPACITY)
    assert lib.connect_material_property(normal,'',ue.MaterialProperty.MP_NORMAL)
    assert lib.connect_material_property(roughness,'',ue.MaterialProperty.MP_ROUGHNESS)
    lib.recompile_material(mat)
    ue.EditorAssetLibrary.save_loaded_asset(mat,only_if_is_dirty=False)
    return mat


def create_launcher_sight_material():
    # The template launcher has an opaque insert in its sight. Open only the
    # lens area so aiming through the centered frame does not hide the target.
    path = BASE+'/Materials/M_LauncherSight'
    mat = ue.load_asset(path) if ue.EditorAssetLibrary.does_asset_exist(path) else ue.EditorAssetLibrary.duplicate_asset('/Game/Weapons/GrenadeLauncher/Materials/M_GrenadeLauncher',path)
    mat.set_editor_property('blend_mode',ue.BlendMode.BLEND_MASKED)
    lib = ue.MaterialEditingLibrary
    aperture = next((n for n in ue.ObjectIterator(ue.MaterialExpressionCustom) if n.get_outer()==mat and n.get_editor_property('desc')=='Clear launcher sight aperture'),None)
    if not aperture:
        position = lib.create_material_expression(mat,ue.MaterialExpressionPreSkinnedPosition)
        aperture = lib.create_material_expression(mat,ue.MaterialExpressionCustom)
        aperture.set_editor_property('desc','Clear launcher sight aperture')
        aperture.set_editor_property('output_type',ue.CustomMaterialOutputType.CMOT_FLOAT1)
        custom_input = ue.CustomInput()
        custom_input.set_editor_property('input_name','P')
        aperture.set_editor_property('inputs',[custom_input])
    aperture.set_editor_property('code','return (abs(P.x)<(2.1-0.24*(P.z-19.1)) && P.y>3.0 && P.y<15.5 && P.z>19.1 && P.z<21.6) ? 0.0 : 1.0;')
    position = next(n for n in ue.ObjectIterator(ue.MaterialExpressionPreSkinnedPosition) if n.get_outer()==mat)
    interpolator = next((n for n in ue.ObjectIterator(ue.MaterialExpressionVertexInterpolator) if n.get_outer()==mat),None)
    if not interpolator: interpolator = lib.create_material_expression(mat,ue.MaterialExpressionVertexInterpolator)
    assert lib.connect_material_expressions(position,'',interpolator,'')
    assert lib.connect_material_expressions(interpolator,'',aperture,'P')
    terminal = next((n for n in ue.ObjectIterator(ue.MaterialExpressionBlendMaterialAttributes) if n.get_outer()==mat and n.get_editor_property('desc')=='Sight aperture attributes'),None)
    if not terminal:
        original = lib.get_material_property_input_node(mat,ue.MaterialProperty.MP_MATERIAL_ATTRIBUTES)
        output = lib.get_material_property_input_node_output_name(mat,ue.MaterialProperty.MP_MATERIAL_ATTRIBUTES)
        terminal = lib.create_material_expression(mat,ue.MaterialExpressionBlendMaterialAttributes)
        terminal.set_editor_property('desc','Sight aperture attributes')
        clear = lib.create_material_expression(mat,ue.MaterialExpressionMakeMaterialAttributes)
        zero = lib.create_material_expression(mat,ue.MaterialExpressionConstant)
        zero.set_editor_property('r',0.0)
        inverse = lib.create_material_expression(mat,ue.MaterialExpressionOneMinus)
        assert lib.connect_material_expressions(zero,'',clear,'OpacityMask')
        assert lib.connect_material_expressions(aperture,'',inverse,'')
        assert lib.connect_material_expressions(original,output,terminal,'A')
        assert lib.connect_material_expressions(clear,'',terminal,'B')
        assert lib.connect_material_expressions(inverse,'',terminal,'Alpha')
    mat.set_editor_property('use_material_attributes',True)
    assert lib.connect_material_property(terminal,'',ue.MaterialProperty.MP_MATERIAL_ATTRIBUTES)
    lib.recompile_material(mat)
    ue.EditorAssetLibrary.save_loaded_asset(mat,only_if_is_dirty=False)
    return mat


def apply_defaults():
    decal = create_impact_decal()
    launcher_sight = create_launcher_sight_material()
    root = '/Game/Variant_Shooter/Blueprints/Pickups/Weapons/BP_ShooterWeapon_'
    for name in ['Rifle','Pistol','GrenadeLauncher']:
        path = root+name
        obj = ue.get_default_object(ue.load_class(None,path+'.BP_ShooterWeapon_'+name+'_C'))
        animation = 'Pistol' if name=='Pistol' else 'Rifle'
        obj.set_editor_property('equip_animation',ue.load_asset('/Game/Characters/Mannequins/Anims/'+animation+'/MM_'+animation+'_Equip'))
        obj.set_editor_property('reload_duration',1.5 if name=='Pistol' else 1.85)
        obj.set_editor_property('empty_reload_extra_time',0.25)
        obj.set_editor_property('sight_location',ue.Vector(0,-2.0,12.15) if name=='Pistol' else ue.Vector(0,1.8,16.2) if name=='Rifle' else ue.Vector(0,4.5,20.35))
        obj.set_editor_property('sight_eye_relief',28.0 if name=='Rifle' else 34.0)
        if name=='GrenadeLauncher': obj.get_first_person_mesh().set_material(0,launcher_sight)
        ue.EditorAssetLibrary.save_asset(path,only_if_is_dirty=False)
    for name in ['Bullet']:
        path = '/Game/Variant_Shooter/Blueprints/Pickups/Projectiles/BP_ShooterProjectile_'+name
        if ue.EditorAssetLibrary.does_asset_exist(path):
            obj = ue.get_default_object(ue.load_class(None,path+'.BP_ShooterProjectile_'+name+'_C'))
            obj.set_editor_property('bullet_impact_material',decal)
            ue.EditorAssetLibrary.save_asset(path,only_if_is_dirty=False)
    path = '/Game/Variant_Shooter/Blueprints/BP_ShooterCharacter'
    obj = ue.get_default_object(ue.load_class(None,path+'.BP_ShooterCharacter_C'))
    obj.set_editor_property('headshot_confirm_sound',ue.load_asset(BASE+'/Audio/SW_Headshot'))
    obj.set_editor_property('feedback_intensity',0.6)
    obj.set_editor_property('camera_recoil_scale',0.3)
    ue.EditorAssetLibrary.save_asset(path,only_if_is_dirty=False)
    level = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    level.load_level(BASE+'/Lvl_GunFeel')
    editor = ue.get_editor_subsystem(ue.EditorActorSubsystem)
    for actor in editor.get_all_level_actors():
        if actor.get_actor_label().startswith('GF_TargetNumber'):
            loc = actor.get_actor_location()
            loc.z = 290.0
            actor.set_actor_location(loc,False,True)
    level.save_current_level()
    # Reload mechanics own their longer per-weapon durations and component assets.
    if ue.EditorAssetLibrary.does_asset_exist(BASE+'/Meshes/SM_Rifle_Magazine'):
        import runpy
        runpy.run_path(str(Path(ue.Paths.project_dir())/'Scripts'/'setup_reload_parts.py'),run_name='__main__',init_globals={'configure_defaults':True})
    ue.log('HIT_FEEDBACK_DEFAULTS_OK')


if __name__=='__main__':
    create_assets()
    apply_defaults()
