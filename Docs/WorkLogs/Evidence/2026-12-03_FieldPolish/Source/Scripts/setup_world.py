"""Build an editable, full-scale regional exploration blockout in UE 5.8.

Run in the editor outside PIE. Reruns reuse assets and rebuild only this map.
Art is deliberately provisional; road grades, zone sizes and atlas coordinates
come from the same geography, rather than twelve disconnected test arenas.
"""
import json
import math
from pathlib import Path
import random
import runpy
import struct
import sys
import zlib
import unreal as u

sys.path.insert(0,str(Path(u.Paths.project_dir())/'Scripts'))
import world_layout as layout

BASE='/Game/World/Prototype'
MAP=BASE+'/Lvl_Regions_Prototype'
actors=u.get_editor_subsystem(u.EditorActorSubsystem)
levels=u.get_editor_subsystem(u.LevelEditorSubsystem)
tools=u.AssetToolsHelpers.get_asset_tools()
assets=u.EditorAssetLibrary
primitive=u.GeometryScriptPrimitiveOptions()
MAP_DETAILS={r:{'trees':[],'structures':[]} for r in range(3)}


def material(name,color,emission=0,terrain=False):
    path=BASE+'/Materials/'+name
    mat=u.load_asset(path) if assets.does_asset_exist(path) else tools.create_asset(name,BASE+'/Materials',u.Material,u.MaterialFactoryNew())
    if assets.get_metadata_tag(mat,'FGWorldVersion')=='1':
        u.MaterialEditingLibrary.set_base_material_usage(mat,u.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES)
        assets.save_loaded_asset(mat,only_if_is_dirty=True)
        return mat
    editor=u.MaterialEditingLibrary
    if terrain:
        pos=editor.create_material_expression(mat,u.MaterialExpressionWorldPosition)
        normal=editor.create_material_expression(mat,u.MaterialExpressionPixelNormalWS)
        node=editor.create_material_expression(mat,u.MaterialExpressionCustom)
        inputs=[]
        for name in ['P','N']:
            item=u.CustomInput();item.set_editor_property('input_name',name);inputs.append(item)
        node.set_editor_property('inputs',inputs)
        node.set_editor_property('output_type',u.CustomMaterialOutputType.CMOT_FLOAT3)
        node.set_editor_property('code',f'''float n=sin(P.x*.0017)*sin(P.y*.0023)*.5+.5;
float macro=sin(P.x*.00013+sin(P.y*.00009))*sin(P.y*.00015)*.5+.5;
float rock=smoothstep(.13,.42,1-abs(N.z));
float3 ground=float3({color[0]},{color[1]},{color[2]})*(.65+.4*macro+.12*n);
return lerp(ground,float3(.23,.25,.24)*(.8+.2*n),rock);''')
        assert editor.connect_material_expressions(pos,'',node,'P')
        assert editor.connect_material_expressions(normal,'',node,'N')
        editor.connect_material_property(node,'',u.MaterialProperty.MP_BASE_COLOR)
    else:
        node=editor.create_material_expression(mat,u.MaterialExpressionConstant3Vector)
        node.set_editor_property('constant',u.LinearColor(*color))
        editor.connect_material_property(node,'',u.MaterialProperty.MP_BASE_COLOR)
        if emission:
            glow=editor.create_material_expression(mat,u.MaterialExpressionConstant3Vector)
            glow.set_editor_property('constant',u.LinearColor(*(c*emission for c in color)))
            editor.connect_material_property(glow,'',u.MaterialProperty.MP_EMISSIVE_COLOR)
    rough=editor.create_material_expression(mat,u.MaterialExpressionConstant)
    rough.set_editor_property('r',.88)
    editor.connect_material_property(rough,'',u.MaterialProperty.MP_ROUGHNESS)
    editor.recompile_material(mat)
    editor.set_base_material_usage(mat,u.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES)
    assets.set_metadata_tag(mat,'FGWorldVersion','1')
    assets.save_loaded_asset(mat,only_if_is_dirty=False)
    return mat


def save_mesh(mesh,name,mats,collision=True):
    path=BASE+'/Meshes/'+name
    if assets.does_asset_exist(path): return u.load_asset(path)
    u.GeometryScript_Normals.set_per_vertex_normals(mesh)
    options=u.GeometryScriptCreateNewStaticMeshAssetOptions(enable_collision=collision,
        collision_mode=u.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE,
        enable_nanite=False,enable_recompute_normals=False,enable_recompute_tangents=True)
    asset,result=u.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(mesh,path,options)
    assert result==u.GeometryScriptOutcomePins.SUCCESS,path
    if name.startswith(('SM_Ground_','SM_Road_')):
        mesh_editor=u.get_editor_subsystem(u.StaticMeshEditorSubsystem)
        settings=mesh_editor.get_lod_build_settings(asset,0)
        settings.set_editor_property('distance_field_resolution_scale',0)
        mesh_editor.set_lod_build_settings(asset,0,settings)
    for i,mat in enumerate(mats): asset.set_material(i,mat)
    assert assets.save_loaded_asset(asset,only_if_is_dirty=False)
    return asset


def static(name,mesh,xyz,scale=(1,1,1),mat=None,yaw=0,collision=True):
    actor=actors.spawn_actor_from_class(u.StaticMeshActor,u.Vector(*xyz),u.Rotator(yaw=yaw))
    actor.set_actor_label('FG_'+name)
    component=actor.static_mesh_component
    component.set_static_mesh(mesh)
    component.set_mobility(u.ComponentMobility.STATIC)
    if mat: component.set_material(0,mat)
    if not collision: component.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
    actor.set_actor_scale3d(u.Vector(*scale))
    actor.set_folder_path('World/'+name.split('_')[0])
    return actor


def block(name,xyz,size,mat,yaw=0,collision=True):
    if name.startswith(('R1_','R2_','R3_')) and any(kind in name for kind in ('Homestead','Roof','Base','Tower','Observation','Ruin','Fallen','Cover','Field')):
        MAP_DETAILS[int(name[1])-1]['structures'].append((xyz[0],xyz[1],size[0],size[1],yaw))
    return static(name,u.load_asset('/Engine/BasicShapes/Cube'),xyz,tuple(v/100 for v in size),mat,yaw,collision)


def build_ground(r,mat):
    region=layout.REGIONS[r]
    # 12.5m shared samples, clipped to each region's actual silhouette.
    nx=math.ceil((region['max'][0]-region['min'][0])/20000)
    ny=math.ceil((region['max'][1]-region['min'][1])/20000)
    for ix in range(nx):
        for iy in range(ny):
            name=f'SM_Ground_{layout.VERSION}_R{r+1}_{ix}_{iy}'
            path=BASE+'/Meshes/'+name
            cx=region['min'][0]+ix*20000+10000
            cy=region['min'][1]+iy*20000+10000
            if not assets.does_asset_exist(path):
                mesh=u.DynamicMesh()
                u.GeometryScript_Primitives.append_rectangle_xy(mesh,primitive,u.Transform(),dimension_x=20000,dimension_y=20000,steps_width=17,steps_height=17)
                for i in range(mesh.get_num_vertex_i_ds()):
                    p,valid=mesh.get_vertex_position(i)
                    if valid: mesh.set_vertex_position(i,u.Vector(p.x,p.y,layout.height(r,cx+p.x,cy+p.y)),True)
                remove=[]
                for i in range(mesh.get_num_triangle_i_ds()):
                    tri,valid=mesh.get_triangle_indices(i)
                    points=[mesh.get_vertex_position(j)[0] for j in (tri.x,tri.y,tri.z)]
                    if not layout.contains(region['boundary'],cx+sum(p.x for p in points)/3,cy+sum(p.y for p in points)/3): remove.append(i)
                if remove: u.GeometryScript_MeshEdits.delete_triangles_from_mesh(mesh,u.GeometryScript_List.convert_array_to_index_list(remove,u.GeometryScriptIndexType.TRIANGLE))
                if mesh.get_triangle_count()==0: continue
                asset=save_mesh(mesh,name,[mat])
            else: asset=u.load_asset(path)
            static(f'R{r+1}_Terrain_{ix}_{iy}',asset,(cx,cy,0))
        u.log(f'WORLD_TERRAIN_PROGRESS region={r+1} strip={ix+1}/{nx}')


def surface(r,x,y):
    # Exact piecewise linear interpolation of FRectangleMeshGenerator's triangles.
    step=1250;x0,y0=layout.REGIONS[r]['min']
    ax=x0+math.floor((x-x0)/step)*step;ay=y0+math.floor((y-y0)/step)*step
    tx=(x-ax)/step;ty=(y-ay)/step
    h00=layout.height(r,ax,ay);h10=layout.height(r,ax+step,ay)
    h01=layout.height(r,ax,ay+step);h11=layout.height(r,ax+step,ay+step)
    # Terrain-cell diagonal runs from bottom-left to top-right.
    if tx>ty: return h00+(h10-h00)*tx+(h11-h10)*ty
    return h00+(h11-h01)*tx+(h01-h00)*ty


def build_roads(r,mat):
    for ri,road in enumerate(road for road in layout.ROADS if road['region']==r):
        name=f'SM_Road_{layout.VERSION}_R{r+1}_{ri+1}'
        path=BASE+'/Meshes/'+name
        route=road['xy']
        center=route[0]
        if not assets.does_asset_exist(path):
            mesh=u.DynamicMesh()
            u.GeometryScript_Primitives.append_rectangle_xy(mesh,primitive,u.Transform(),dimension_x=1,dimension_y=1,steps_width=161,steps_height=7)
            for i in range(mesh.get_num_vertex_i_ds()):
                p,valid=mesh.get_vertex_position(i)
                if not valid: continue
                t=(p.x+.5)*(len(route)-1)
                index=min(len(route)-2,int(t));fraction=t-index
                a,b=route[index:index+2]
                dx,dy=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dy)
                width=road['width']*(1+.1*math.sin(t*1.7+ri))
                x=a[0]+dx*fraction-dy/length*p.y*width
                y=a[1]+dy*fraction+dx/length*p.y*width
                z=surface(r,x,y)+8
                mesh.set_vertex_position(i,u.Vector(x-center[0],y-center[1],z),True)
            asset=save_mesh(mesh,name,[mat],collision=False)
        else: asset=u.load_asset(path)
        static(f'R{r+1}_Road_{ri+1}',asset,(center[0],center[1],0),collision=False)


def tree_mesh(name,kind,bark,leaf):
    path=BASE+'/Meshes/'+name
    if assets.does_asset_exist(path): return u.load_asset(path)
    mesh=u.DynamicMesh()
    u.GeometryScript_Primitives.append_cone(mesh,primitive,u.Transform(),base_radius=42,top_radius=24,height=1000,radial_steps=7,height_steps=1)
    before=mesh.get_num_triangle_i_ds()
    if kind=='pine':
        for z,radius,h in [(300,320,650),(650,250,550),(950,170,420)]:
            u.GeometryScript_Primitives.append_cone(mesh,primitive,u.Transform(location=u.Vector(0,0,z)),base_radius=radius,top_radius=10,height=h,radial_steps=9,height_steps=1)
    else:
        for x,y,z,rad in [(-180,40,950,350),(150,-120,1130,320),(20,160,1260,330)]:
            u.GeometryScript_Primitives.append_sphere_lat_long(mesh,primitive,u.Transform(location=u.Vector(x,y,z),scale=u.Vector(1,1,.72)),radius=rad,steps_phi=6,steps_theta=9)
    for i in range(before,mesh.get_num_triangle_i_ds()): mesh.set_triangle_material_id(i,1)
    return save_mesh(mesh,name,[bark,leaf],collision=False)


def populate(r,tree,rock,masonry):
    rng=random.Random(2900+r)
    region=layout.REGIONS[r]
    for kind,mesh,count in [('Trees',tree,[1300,1000,4200][r]),('Rocks',rock,350)]:
        batch=actors.spawn_actor_from_class(u.load_class(None,'/Script/ProjectFG.FGWorldScenery'),u.Vector())
        batch.set_actor_label(f'FG_R{r+1}_{kind}')
        component=batch.get_editor_property('instances');component.set_static_mesh(mesh)
        if kind=='Rocks': component.set_material(0,masonry)
        for i in range(count):
            x=rng.uniform(region['min'][0]+2000,region['max'][0]-2000)
            y=rng.uniform(region['min'][1]+2000,region['max'][1]-2000)
            if not layout.contains(region['boundary'],x,y):continue
            if kind=='Trees' and layout.noise(x/18000,y/18000,r+321)<-.12:continue
            if layout.road_sample(r,x,y)[0]<2400: continue
            if any(math.hypot(x-z['center'][0],y-z['center'][1])<4000 or math.hypot(x-z['event_xy'][0],y-z['event_xy'][1])<2600 for z in layout.ZONES[r*4:r*4+4]): continue
            scale=rng.uniform(.65,1.5) if kind=='Trees' else rng.uniform(2,6)
            component.add_instance(u.Transform(location=u.Vector(x,y,surface(r,x,y)-35),rotation=u.Rotator(yaw=rng.uniform(0,360)),scale=u.Vector(scale,scale,scale if kind=='Trees' else scale*.65)),world_space=True)
            if kind=='Trees': MAP_DETAILS[r]['trees'].append((x,y,350*scale))
    # Distinct silhouette landmarks and usable cover near each arrival plaza.
    for i,z in enumerate(layout.ZONES[r*4:r*4+4]):
        x,y=z['center'];x+=4200;y+=6500;h=surface(r,x,y)
        if r==0:
            for j in range(3 if i==3 else 2):
                xx=x+j*1500;hh=surface(r,xx,y)
                block(f'R1_Homestead_{i}_{j}',(xx,y,hh+250),(1000,1400,500),masonry)
                block(f'R1_Roof_{i}_{j}',(xx,y,hh+550),(1120,1520,100),masonry,yaw=0)
            if i==0:
                for row in range(10): block(f'R1_Field_{row}',(x-9000,y-2500+row*500,surface(r,x-9000,y-2500+row*500)+10),(7000,90,20),masonry,collision=False)
        elif r==1:
            for side in [-1,1]:
                block(f'R2_Base_{i}_{side}',(x,y+side*1200,h+300),(1800,900,600),masonry)
            block(f'R2_Tower_{i}',(x+1800,y,h+1700),(450,450,3400),masonry)
            block(f'R2_Observation_{i}',(x+1800,y,h+3450),(1200,1200,300),masonry)
        else:
            for j in range(8):
                xx=x+(j%4)*1100;yy=y+(j//4)*1500;hh=surface(r,xx,yy)
                block(f'R3_Ruin_{i}_{j}',(xx,yy,hh+450+j%3*200),(240,260,900+j%3*400),masonry,yaw=rng.uniform(-12,12))
            block(f'R3_Fallen_{i}',(x+1700,y,h+260),(4200,300,400),masonry,yaw=12)

    # Cover groups are placed at a second point of interest in each zone, rather
    # than repeating four arrival plazas. Broken walls leave usable sight gaps.
    for i,z in enumerate(layout.ZONES[r*4:r*4+4]):
        x,y=z['label_xy'];angle=[27,-38,71,13][i]+r*19
        for j in range(8 if r==2 else 5):
            a=math.radians(angle+j*48)
            xx=x+math.cos(a)*(1700+j%3*600);yy=y+math.sin(a)*(1200+j%2*700)
            if layout.road_sample(r,xx,yy)[0]<1800: continue
            h=surface(r,xx,yy);wall_height=120+(j%3)*55
            block(f'R{r+1}_Cover_{i}_{j}',(xx,yy,h+wall_height/2),(550+j%2*300,90,wall_height),masonry,yaw=angle+j*31)
            if r==2:
                static(f'R3_Rubble_{i}_{j}',rock,(xx+400,yy+300,h+90),(3.2,2,1.8),masonry,yaw=j*29)
    for i,road in enumerate(road for road in layout.ROADS if road['region']==r and road['from']!=road['to']):
        a,b=road['xy'][len(road['xy'])//2:len(road['xy'])//2+2]
        dx,dy=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dy)
        for side in [-1,1]:
            x=a[0]-dy/length*(road['width']/2+600)*side;y=a[1]+dx/length*(road['width']/2+600)*side
            h=surface(r,x,y)
            block(f'R{r+1}_Cover_Gateway_{i}_{side}',(x,y,h+85),(600,130,170),masonry,yaw=math.degrees(math.atan2(dy,dx))+20*side)
    if r==0:
        from field_rows import conform_fields
        conform_fields(r)


def png(path,width,height,pixels):
    def chunk(kind,data): return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
    raw=b''.join(b'\0'+pixels[y*width*4:(y+1)*width*4] for y in range(height))
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b''))


def map_texture(r,force=False):
    name=f'T_Region_{r+1}_{layout.VERSION}_Atlas';path=BASE+'/Maps/'+name
    if assets.does_asset_exist(path) and not force: return u.load_asset(path)
    region=layout.REGIONS[r];spanx=region['max'][0]-region['min'][0];spany=region['max'][1]-region['min'][1]
    width=640;height=round(width*spany/spanx)
    pixels=bytearray()
    bases=[(103,112,114),(118,127,135),(91,106,108)]
    # Low-resolution relief samples match the real terrain. Interpolation avoids
    # evaluating expensive geography for every display pixel.
    gx=160;gy=round(gx*spany/spanx)
    access=[[layout.patrol_access(r,region['min'][0]+x/gx*spanx,region['max'][1]-y/gy*spany) for x in range(gx+1)] for y in range(gy+1)]
    heights=[]
    for yy in range(gy+1):
        row=[]
        for xx in range(gx+1):
            x=region['min'][0]+xx/gx*spanx;y=region['max'][1]-yy/gy*spany
            context=layout.raw_height(r,x,y)
            row.append(context+(layout.height(r,x,y)-context)*access[yy][xx])
        heights.append(row)
    for py in range(height):
        y=region['max'][1]-py/(height-1)*spany
        fy=py/(height-1)*gy;iy=min(gy-1,int(fy));ty=fy-iy
        for px in range(width):
            x=region['min'][0]+px/(width-1)*spanx
            zone=layout.zone_at(r,x,y)
            fx=px/(width-1)*gx;ix=min(gx-1,int(fx));tx=fx-ix
            a,b=heights[iy][ix:ix+2];c,d=heights[iy+1][ix:ix+2]
            h=(a*(1-tx)+b*tx)*(1-ty)+(c*(1-tx)+d*tx)*ty
            dx=(b-a)/(spanx/gx);dy=(c-a)/(spany/gy)
            shade=max(.43,min(1.3,.95-dx*.85-dy*.65))
            cliff=layout.smooth(.2,.7,math.hypot(dx,dy))
            base=[v*(1-cliff*.4)+stone*cliff*.4 for v,stone in zip(bases[r],(49,57,61))]
            oa,ob=access[iy][ix:ix+2];oc,od=access[iy+1][ix:ix+2]
            openness=(oa*(1-tx)+ob*tx)*(1-ty)+(oc*(1-tx)+od*tx)*ty
            # Surrounding country continues behind the patrol spaces. Wider
            # gateways and soft relief show access without border strokes.
            tint=.30+openness*.70
            contour=1.17 if h%800<28 else 1
            edge=min(px/(width-1),1-px/(width-1),py/(height-1),1-py/(height-1))
            fade=layout.smooth(0,.075,edge)
            rgb=[max(0,min(255,int(v*shade*tint*contour))) for v in base]
            pixels.extend(rgb+[int(255*fade)])
    def project(x,y):return ((x-region['min'][0])/spanx*(width-1),(region['max'][1]-y)/spany*(height-1))
    def paint(x,y,color):
        if 0<=x<width and 0<=y<height:
            k=(y*width+x)*4
            if pixels[k+3]:pixels[k:k+3]=bytes(color)
    for x,y,radius in MAP_DETAILS[r]['trees']:
        if layout.patrol_access(r,x,y)<.4:continue
        px,py=project(x,y);rad=max(1,round(radius/spanx*width))
        for yy in range(round(py)-rad,round(py)+rad+1):
            for xx in range(round(px)-rad,round(px)+rad+1):
                if (xx-px)**2+(yy-py)**2<=rad*rad:paint(xx,yy,[(65,77,78),(89,104,112),(52,70,70)][r])
    for x,y,sx,sy,yaw in MAP_DETAILS[r]['structures']:
        px,py=project(x,y);rx=max(1,round(sx/spanx*width/2));ry=max(1,round(sy/spany*height/2))
        for yy in range(round(py)-ry,round(py)+ry+1):
            for xx in range(round(px)-rx,round(px)+rx+1):paint(xx,yy,(192,170,130) if r==0 else (176,168,147))
    directory=Path(u.Paths.project_dir())/'SourceArt'/'World';directory.mkdir(parents=True,exist_ok=True)
    source=directory/(name+'.png');png(source,width,height,pixels)
    task=u.AssetImportTask();task.filename=str(source);task.destination_path=BASE+'/Maps';task.destination_name=name;task.automated=True;task.replace_existing=True;task.save=True
    tools.import_asset_tasks([task])
    asset=u.load_asset(path)
    asset.set_editor_property('lod_group',u.TextureGroup.TEXTUREGROUP_UI)
    asset.set_editor_property('mip_gen_settings',u.TextureMipGenSettings.TMGS_NO_MIPMAPS)
    asset.set_editor_property('filter',u.TextureFilter.TF_TRILINEAR)
    assets.save_loaded_asset(asset,only_if_is_dirty=False)
    return asset


def open_scene(path):
    if assets.does_asset_exist(path):
        assert levels.load_level(path)
        for actor in actors.get_all_level_actors():
            if actor.get_actor_label().startswith('FG_'):actors.destroy_actor(actor)
    else:assert levels.new_level(path)


def definitions():
    import boss_layout
    boss_sites=boss_layout.bosses()
    regions=[];zones=[];roads=[]
    for i,r in enumerate(layout.REGIONS):
        item=u.FGRegionDefinition();texture_path=BASE+f'/Maps/T_Region_{i+1}_{layout.VERSION}_Atlas'
        captured=BASE+f'/Maps/T_Region_{i+1}_TerrainCapture'
        if assets.does_asset_exist(captured): texture_path=captured
        relief=BASE+f'/Maps/T_Region_{i+1}_TraversalRelief'
        if assets.does_asset_exist(relief): texture_path=relief
        for key,value in dict(name=r['name'],description=r['description'],minimum=u.Vector2D(*r['min']),maximum=u.Vector2D(*r['max']),color=u.LinearColor(*r['color']),map_texture=u.load_asset(texture_path) if assets.does_asset_exist(texture_path) else None,boundary=[u.Vector2D(*p) for p in r['boundary']],level_name=r['level']).items():item.set_editor_property(key,value)
        if texture_path==relief:
            pad=[math.ceil((r['max'][a]-r['min'][a])*f/1250)*1250 for a,f in enumerate([.045,.12])]
            item.set_editor_property('map_minimum',u.Vector2D(*(r['min'][a]-pad[a] for a in range(2))))
            item.set_editor_property('map_maximum',u.Vector2D(*(r['max'][a]+pad[a] for a in range(2))))
        local=BASE+f'/Maps/T_Region_{i+1}_Minimap'
        if assets.does_asset_exist(local):item.set_editor_property('minimap_texture',u.load_asset(local))
        regions.append(item)
    for index,z in enumerate(layout.ZONES):
        r=z['region'];x,y=z['spawn_xy'];ex,ey=z['event_xy']
        item=u.FGZoneDefinition()
        for key,value in dict(id=z['id'],name=z['name'],region_index=r,minimum=u.Vector2D(*z['min']),maximum=u.Vector2D(*z['max']),spawn_location=u.Vector(x,y,surface(r,x,y)+120),event_location=u.Vector(ex,ey,surface(r,ex,ey)+100),neighbors=z['neighbors'],boundary=[u.Vector2D(*p) for p in z['boundary']],label_location=u.Vector2D(*z['label_xy']),terrain_description=z['description'],area_square_meters=z['area']/10000).items():item.set_editor_property(key,value)
        zones.append(item)
        item.set_editor_property('boss_location',u.Vector(*boss_sites[index]['position']))
        item.set_editor_property('boss_name',boss_sites[index]['name'])
    for road in layout.ROADS:
        item=u.FGWorldRoad()
        for key,value in dict(from_zone=road['from'],to_zone=road['to'],points=[u.Vector(x,y,surface(road['region'],x,y)+10) for x,y in road['xy']]).items():item.set_editor_property(key,value)
        roads.append(item)
    return regions,zones,roads


def world_director(active):
    regions,zones,roads=definitions()
    director=actors.spawn_actor_from_class(u.load_class(None,'/Script/ProjectFG.FGWorldDirector'),u.Vector())
    director.set_actor_label('FG_WorldDirector')
    if active>=0:director.tags=['PatrolBasinsV3']
    for key,value in dict(regions=regions,zones=zones,roads=roads,active_region_index=active).items():director.set_editor_property(key,value)
    world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    world.get_world_settings().set_editor_property('default_game_mode',u.load_class(None,'/Script/ProjectFG.FGRegionGameMode'))
    return zones


def lighting():
    sun=actors.spawn_actor_from_class(u.DirectionalLight,u.Vector(0,0,20000),u.Rotator(pitch=-38,yaw=-28))
    sun.set_actor_label('FG_Sun');sun.light_component.set_editor_property('intensity',6)
    sun.light_component.set_editor_property('atmosphere_sun_light',True)
    sky=actors.spawn_actor_from_class(u.SkyAtmosphere,u.Vector());sky.set_actor_label('FG_Atmosphere')
    skylight=actors.spawn_actor_from_class(u.SkyLight,u.Vector(0,0,10000));skylight.set_actor_label('FG_SkyLight')
    skylight.light_component.set_editor_property('real_time_capture',True)
    fog=actors.spawn_actor_from_class(u.ExponentialHeightFog,u.Vector(0,0,0));fog.set_actor_label('FG_DistanceHaze')
    fog.component.set_editor_property('fog_density',.004)
    fog.component.set_editor_property('fog_height_falloff',.12)


def main():
    assert '-run=' not in u.SystemLibrary.get_command_line().lower(),'Use the full editor.'
    assert not levels.is_in_play_in_editor(),'Stop PIE before rebuilding.'
    if not assets.does_asset_exist(BASE+'/Maps/T_WorldContinent'):
        runpy.run_path(str(Path(u.Paths.project_dir())/'Scripts'/'setup_continent_map.py'))
    terrain=[material('M_Grassland',(.19,.27,.095),terrain=True),material('M_Snow',(.64,.73,.79),terrain=True),material('M_Jungle',(.08,.18,.09),terrain=True)]
    roadmat=material('M_WornRoad',(.19,.16,.11))
    stone=material('M_WeatheredStone',(.28,.29,.25))
    base=material('M_BaseConcrete',(.26,.34,.38))
    old=material('M_OldSettlement',(.38,.29,.19))
    bark=material('M_TreeBark',(.11,.075,.04))
    foliage=[material('M_Leaves',(.11,.23,.06)),material('M_Pine',(.12,.22,.19)),material('M_Canopy',(.045,.17,.07))]
    signal=material('M_SpawnSignal',(.2,.85,.7),emission=2)
    trees=[tree_mesh('SM_FieldTree','broad',bark,foliage[0]),tree_mesh('SM_SnowPine','pine',bark,foliage[1]),tree_mesh('SM_JungleTree','broad',bark,foliage[2])]
    for r in range(3):
        open_scene(layout.REGIONS[r]['level'])
        build_ground(r,terrain[r]);build_roads(r,roadmat)
        populate(r,trees[r],u.load_asset('/Engine/BasicShapes/Sphere'),[old,base,stone][r])
        region=layout.REGIONS[r]
        # Invisible collision follows the silhouette behind the perimeter ridges.
        for i,(a,b) in enumerate(zip(region['boundary'],region['boundary'][1:]+region['boundary'][:1])):
            dx,dy=b[0]-a[0],b[1]-a[1]
            wall=block(f'R{r+1}_Perimeter_{i}',((a[0]+b[0])/2,(a[1]+b[1])/2,20000),(math.hypot(dx,dy)+1000,1400,50000),stone,yaw=math.degrees(math.atan2(dy,dx)))
            wall.set_actor_hidden_in_game(True)
            wall.static_mesh_component.set_visibility(False)
        map_texture(r)
        zones=world_director(r)
        for index in range(r*4,r*4+4):
            item=zones[index];x,y,h=item.spawn_location.to_tuple();h-=120
            block(f'R{r+1}_Arrival_{index}',(x,y,h+10),(1800,1800,20),[old,base,stone][r])
            for side in [-1,1]:block(f'R{r+1}_SpawnBeacon_{index}_{side}',(x+side*850,y,h+160),(28,28,320),signal,collision=False)
            start=actors.spawn_actor_from_class(u.PlayerStart,item.spawn_location,u.Rotator(yaw=20));start.set_actor_label('FG_'+str(item.id));start.tags=[str(item.id)]+(['Player0'] if index%4==0 else [])
            site=actors.spawn_actor_from_class(u.load_class(None,'/Script/ProjectFG.FGPublicEventSite'),item.event_location+u.Vector(0,0,210))
            site.set_actor_label(f'FG_R{r+1}_PublicEvent_{index}');site.set_editor_property('zone_index',index);site.get_editor_property('signal').set_material(0,signal)
        lighting();assert levels.save_current_level()
    # Resolve all atlas texture references after all three independent scenes exist.
    for r in range(3):
        assert levels.load_level(layout.REGIONS[r]['level'])
        director=next(a for a in actors.get_all_level_actors() if a.get_actor_label()=='FG_WorldDirector')
        director.set_editor_property('regions',definitions()[0]);assert levels.save_current_level()
    open_scene(MAP);world_director(-1)
    block('AtlasEntry_Platform',(0,0,500),(4000,4000,100),stone)
    start=actors.spawn_actor_from_class(u.PlayerStart,u.Vector(0,0,680),u.Rotator());start.set_actor_label('FG_PlayerStart');start.tags=['Player0']
    lighting();assert levels.save_current_level()
    report={'map':MAP,'region_levels':[r['level'] for r in layout.REGIONS],'regions':3,'zones':12,'roads':len(layout.ROADS),
        'region_dimensions_m':[[2*x/100,2*y/100] for x,y in layout.HALF_SIZES],
        'zone_areas_km2':[round(z['area']/1e10,3) for z in layout.ZONES],
        'art_status':'battlefield_terrain_blockout','phase_status':'population_allocation; multiplayer region-server handoff and phase actor isolation remain separate work'}
    (Path(u.Paths.project_saved_dir())/'Codex'/'WorldSetup.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    u.log('WORLD_SETUP_OK '+json.dumps(report,ensure_ascii=False))
    runpy.run_path(str(Path(u.Paths.project_dir())/'Scripts'/'setup_world_patrols.py'))


if __name__=='__main__': main()
