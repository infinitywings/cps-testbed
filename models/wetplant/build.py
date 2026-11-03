"""Headless Blender build of the new wet plant (supplies + one or two preparation lines). Source of truth for the 3D asset.

Run:  blender -b --factory-startup --python-exit-code 1 -P models/wetplant/build.py -- --geometry models/wetplant/geometry_dual.json --output <dir>

Every dimension comes from the geometry JSON extracted from a compiled native build (setup/extract_wetplant_geometry.py).
The layout places vessels so each pipe joins its two ports with exactly its declared length and rise; a straight run that
is shorter than the declared length gets one horizontal dog-leg. A violated length or rise aborts the build.
Visual only: nothing here feeds back into the simulation.
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

PORT_Z=.005  # vessel port height above the vessel floor, CPSWetProduction.Inventory portsData
WALL=.003  # visual pipe wall added to the declared inner radius
SUPPORT_TOP={'raw':1.6,'mix1':1.2,'mix2':1.2,'reactor':.8,'buffer':.4,'receiver':0.}
NOZZLE_Z=.3  # filling plants only: nozzle outlet above the floor (a display choice; the model fixes only the 0.6 m drop)
PACKAGE=(.16,.12,.08)  # configs/robot/native_factory_v1.json package_size_m, for the display package under each nozzle


def args():
    argv=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
    out={'geometry':None,'output':None}
    for k,v in zip(argv[::2],argv[1::2]):out[k.lstrip('-')]=v
    return Path(out['geometry']),Path(out['output'])


def material(name,color,alpha=1.,emission=None,metallic=0.,roughness=.4):
    m=bpy.data.materials.get(name) or bpy.data.materials.new(name);m.use_nodes=True
    bsdf=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    bsdf.inputs['Base Color'].default_value=(*color,1);bsdf.inputs['Alpha'].default_value=alpha
    bsdf.inputs['Metallic'].default_value=metallic;bsdf.inputs['Roughness'].default_value=roughness
    if emission:
        bsdf.inputs['Emission Color'].default_value=(*emission,1);bsdf.inputs['Emission Strength'].default_value=0.
    if alpha<1:
        try:m.surface_render_method='BLENDED'
        except (AttributeError,TypeError):pass
    return m


def cylinder(name,center,radius,height,mat,parent=None,vertices=48):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices,radius=radius,depth=height,location=(center[0],center[1],center[2]+height/2))
    o=bpy.context.object;o.name=name;o.data.materials.append(mat)
    if parent:o.parent=parent
    return o


def box(name,center,size,mat):
    bpy.ops.mesh.primitive_cube_add(size=1,location=center);o=bpy.context.object;o.name=name;o.scale=size;o.data.materials.append(mat);return o


def label(name,text,location,size=.05):
    bpy.ops.object.text_add(location=location);o=bpy.context.object;o.name=name;o.data.body=text;o.data.size=size
    o.data.align_x='CENTER';o.rotation_euler=(math.radians(70),0,0);o.data.materials.append(MATS['label']);return o


def tube(name,points,radius,mat):
    curve=bpy.data.curves.new(name,'CURVE');curve.dimensions='3D';curve.bevel_depth=radius;curve.bevel_resolution=4
    spline=curve.splines.new('POLY');spline.points.add(len(points)-1)
    for p,q in zip(spline.points,points):p.co=(*q,1)
    o=bpy.data.objects.new(name,curve);bpy.context.collection.objects.link(o);o.data.materials.append(mat);return o


def route(a,b,length,rise,name):
    """Polyline from port a to port b with exactly the declared length and rise (one horizontal dog-leg when needed)."""
    a,b=Vector(a),Vector(b)
    if abs((b.z-a.z)-rise)>1e-6:raise ValueError(f'{name}: layout rise {b.z-a.z:.4f} m != declared {rise} m')
    d=(b-a).length
    if d>length+1e-6:raise ValueError(f'{name}: ports {d:.4f} m apart exceed declared length {length} m')
    if length-d<1e-6:return [a,b],d
    flat=Vector((b.x-a.x,b.y-a.y,0));side=Vector((-flat.y,flat.x,0)).normalized() if flat.length>1e-9 else Vector((1,0,0))
    h=math.sqrt((length/2)**2-(d/2)**2);mid=(a+b)/2+side*h
    return [a,mid,b],(mid-a).length+(b-mid).length


def wall_port(center,radius,base_z,toward):
    c=Vector((center[0],center[1],0));t=Vector((toward[0],toward[1],0));u=(t-c).normalized()
    return (c.x+u.x*radius,c.y+u.y*radius,base_z+PORT_Z)


MATS={}


def main():
    geometry_path,out=args();geometry=json.loads(geometry_path.read_text());out.mkdir(parents=True,exist_ok=True)
    # Support heights follow the model's declared pipe rises: receiver on the floor, each vessel one transfer drop higher.
    first=geometry['line'][str(geometry['lines'][0])];pipes=first['pipes']
    # A filling plant raises the whole cascade so the dosing heads drop their declared fillDrop to nozzles at NOZZLE_Z.
    SUPPORT_TOP['receiver']=NOZZLE_Z-pipes['fillA']['rise_m'] if 'fillA' in pipes else 0.
    SUPPORT_TOP['buffer']=SUPPORT_TOP['receiver']-pipes['toReceiver']['rise_m'];SUPPORT_TOP['reactor']=SUPPORT_TOP['buffer']-pipes['toBuffer']['rise_m']
    SUPPORT_TOP['mix1']=SUPPORT_TOP['mix2']=SUPPORT_TOP['reactor']-pipes['toReactor']['rise_m'];SUPPORT_TOP['raw']=SUPPORT_TOP['mix1']-pipes['waterFeed']['rise_m']
    bpy.ops.wm.read_factory_settings(use_empty=True)
    MATS.update(shell=material('VesselShell',(.75,.85,.92),alpha=.12,roughness=.05),steel=material('Steel',(.55,.57,.6),metallic=.9,roughness=.35),
        pipe=material('Pipe',(.62,.64,.68),metallic=.8,roughness=.3),label=material('Label',(.05,.05,.05)),
        pump=material('PumpBody',(.12,.32,.62),metallic=.4),motor=material('Motor',(.2,.2,.22),metallic=.5),
        floor=material('Floor',(.42,.43,.45),roughness=.8))
    box('Floor',(0,0,-.01),(5,4,.02),MATS['floor'])
    record={'geometry':str(geometry_path),'geometry_source_xml_sha256':geometry['source_xml_sha256'],'vessels':{},'pipes':{},'pumps':{},'valves':{}}
    water_node=(0,.44,SUPPORT_TOP['raw']+PORT_Z);stock_node=(0,-.44,SUPPORT_TOP['raw']+PORT_Z)

    def vessel(key,center,spec,support_top):
        r=math.sqrt(spec['cross_area_m2']/math.pi);h=spec['height_m']
        shell=cylinder(key+'/Shell',(center[0],center[1],support_top),r,h,MATS['shell'])
        liquid_mat=material(key+'/LiquidMat',(.05,.3,.9),alpha=.9,roughness=.1,emission=(.2,.45,.85))
        liquid=cylinder(key+'/Liquid',(center[0],center[1],support_top),r*.97,1.,liquid_mat);liquid.scale=(1,1,1e-3)
        # Re-origin the liquid at its floor so scaling z gives the liquid height directly.
        liquid.data.transform(__import__('mathutils').Matrix.Translation((0,0,.5)));liquid.location.z=support_top
        cylinder(key+'/Rim',(center[0],center[1],support_top+h),r*1.04,.01,MATS['steel'])
        if support_top>0:
            for k in range(4):
                ang=math.pi/4+k*math.pi/2;cylinder(f'{key}/Leg{k}',(center[0]+r*math.cos(ang),center[1]+r*math.sin(ang),0),.008,support_top,MATS['steel'],vertices=12)
            cylinder(key+'/Saddle',(center[0],center[1],support_top-.01),r*1.08,.01,MATS['steel'])
        label(key+'/Label',key.split('/')[-1],(center[0],center[1]-r-.06,support_top+h+.04))
        record['vessels'][key]={'center':center,'radius_m':r,'floor_z_m':support_top,'height_m':h}
        return r

    def pump(key,location,spec):
        body=cylinder(key+'/Casing',(location[0],location[1],location[2]-.05),.05,.1,MATS['pump'])
        motor=cylinder(key+'/Motor',(location[0],location[1],location[2]+.05),.035,.09,MATS['motor'])
        rotor=box(key+'/Rotor',(location[0],location[1],location[2]+.145),(.06,.012,.008),material(key+'/RotorMat',(.95,.75,.1),emission=(.95,.75,.1)))
        if location[2]>.06:cylinder(key+'/Plinth',(location[0],location[1],0),.03,location[2]-.05,MATS['steel'],vertices=12)
        label(key+'/Label',key.split('/')[-1],(location[0],location[1]-.09,location[2]+.2),size=.035)
        record['pumps'][key]={'location':location,**spec}

    def pipe(key,a,b,spec,valve=False):
        points,length=route(a,b,spec['length_m'],spec['rise_m'],key)
        tube(key+'/Tube',points,spec['diameter_m']/2+WALL,MATS['pipe'])
        core=tube(key+'/Flow',points,spec['diameter_m']/2+WALL*1.25,material(key+'/FlowMat',(.2,.45,.85),alpha=0.,emission=(.25,.6,1.)))
        mid=points[len(points)//2] if len(points)==3 else (points[0]+points[1])/2
        bpy.ops.mesh.primitive_cone_add(vertices=16,radius1=.022,depth=.05,location=mid);arrow=bpy.context.object;arrow.name=key+'/Arrow'
        arrow.data.materials.append(material(key+'/ArrowMat',(.1,.8,1.),emission=(.1,.8,1.)))
        seg=(points[1]-points[0]).normalized();arrow.rotation_mode='QUATERNION';arrow.rotation_quaternion=Vector((0,0,1)).rotation_difference(seg)
        arrow.scale=(1e-3,1e-3,1e-3)
        if valve:
            at=points[0]+(points[1]-points[0])*.35
            v=box(key+'/Valve',at,(.035,.035,.035),material(key+'/ValveMat',(.75,.1,.1),emission=(.75,.1,.1)))
            cylinder(key+'/Actuator',(at.x,at.y,at.z+.018),.012,.05,MATS['motor'],vertices=12)
            record['valves'][key]={'location':list(at)}
        record['pipes'][key]={'points':[list(p) for p in points],'routed_length_m':length,**spec}

    # Shared finite supplies on mezzanines one feed drop above the mixing deck; header outlet nodes feed every line.
    for s,node,side in [('water',water_node,1),('stock',stock_node,-1)]:
        spec=geometry['supplies'][s];rr=math.sqrt(spec['raw']['cross_area_m2']/math.pi)
        x,y=0,node[1]+side*(rr+.45)  # 0.45 m wall gap keeps the 0.5 m bypass reachable
        r=vessel(f'{s}/raw',(x,y),spec['raw'],SUPPORT_TOP['raw'])
        port=wall_port((x,y),r,SUPPORT_TOP['raw'],(x+1,y))
        pump_at=(port[0]+spec['suction']['length_m'],port[1],port[2])
        pipe(f'{s}/suction',port,pump_at,{**spec['suction'],'rise_m':0.})
        pump(f'{s}/pump',pump_at,spec['pump'])
        pipe(f'{s}/header',pump_at,node,spec['header'])
        pipe(f'{s}/bypass',node,wall_port((x,y),r,SUPPORT_TOP['raw'],node),spec['bypass'])
        box(f'{s}/filter',(pump_at[0]+.08,pump_at[1],pump_at[2]),(.05,.03,.03),MATS['steel'])
        label(f'{s}/NodeLabel',f'{s} header outlet',(node[0],node[1],node[2]+.08),size=.03)
        box(f'{s}/Mezzanine',(x,y-side*.05,SUPPORT_TOP['raw']-.015),(2*r+.25,2*r+.35,.03),MATS['steel'])

    for i in geometry['lines']:
        line=geometry['line'][str(i)];sx=1 if i==1 else -1;pre=f'line{i}'
        y_mix=.215;x_mix=.2*sx
        r1=vessel(pre+'/mix1',(x_mix,y_mix),line['vessels']['mix1'],SUPPORT_TOP['mix1'])
        r2=vessel(pre+'/mix2',(x_mix,-y_mix),line['vessels']['mix2'],SUPPORT_TOP['mix2'])
        p=line['pipes']
        pipe(pre+'/waterFeed',water_node,wall_port((x_mix,y_mix),r1,SUPPORT_TOP['mix1'],water_node),p['waterFeed'],valve=True)
        pipe(pre+'/stockFeed',stock_node,wall_port((x_mix,-y_mix),r2,SUPPORT_TOP['mix1'],stock_node),p['stockFeed'],valve=True)
        pipe(pre+'/equalizer',wall_port((x_mix,-y_mix),r2,SUPPORT_TOP['mix1'],(x_mix,y_mix)),wall_port((x_mix,y_mix),r1,SUPPORT_TOP['mix1'],(x_mix,-y_mix)),p['equalizer'])
        out1=wall_port((x_mix,y_mix),r1,SUPPORT_TOP['mix1'],(x_mix+sx,y_mix));rp=(out1[0]+sx*p['suction']['length_m'],out1[1],out1[2])
        pipe(pre+'/suction',out1,rp,p['suction']);pump(pre+'/recirculation',rp,line['recirculation_pump'])
        pipe(pre+'/circulation',rp,wall_port((x_mix,-y_mix),r2,SUPPORT_TOP['mix1'],rp),p['circulation'])
        # Gravity cascade along +x (line 1) or -x (line 2): each 0.5 m transfer drops 0.4 m.
        prev_center,prev_r,prev_floor=(x_mix,-y_mix),r2,SUPPORT_TOP['mix1']
        for vessel_name,pipe_name in [('reactor','toReactor'),('buffer','toBuffer'),('receiver','toReceiver')]:
            spec=line['vessels'][vessel_name];r=math.sqrt(spec['cross_area_m2']/math.pi);floor=SUPPORT_TOP[vessel_name]
            run=math.sqrt(p[pipe_name]['length_m']**2-p[pipe_name]['rise_m']**2)
            center=(prev_center[0]+sx*(prev_r+run+r),prev_center[1])
            vessel(f'{pre}/{vessel_name}',center,spec,floor)
            pipe(f'{pre}/{pipe_name}',wall_port(prev_center,prev_r,prev_floor,center),wall_port(center,r,floor,prev_center),p[pipe_name],valve=True)
            prev_center,prev_r,prev_floor=center,r,floor
            if vessel_name=='reactor':reactor_at=(center,r,floor)
        if 'waste' in line['vessels']:
            # CIP drain: from the reactor bottom to the waste tank, set off to the side away from the buffer cascade.
            (rc,rr,rf),spec=reactor_at,line['vessels']['waste'];w=math.sqrt(spec['cross_area_m2']/math.pi);pw=p['toWaste']
            run=math.sqrt(pw['length_m']**2-pw['rise_m']**2);wf=rf+pw['rise_m'];wc=(rc[0],rc[1]-(rr+run+w))
            vessel(f'{pre}/waste',wc,spec,wf)
            pipe(f'{pre}/toWaste',wall_port(rc,rr,rf,wc),wall_port(wc,w,wf,rc),pw,valve=True)
        if 'fillA' in p:
            # Gravity filler: two dosing heads from the elevated receiver down to open nozzles over a filler table.
            (vc,vr,vf)=prev_center,prev_r,prev_floor;table=MATS.setdefault('table',material('FillerTable',(.3,.32,.35),metallic=.5))
            record.setdefault('fillers',{})
            for k,(h,dy) in enumerate((('fillA',.13),('fillB',-.13))):
                ph=p[h];nz=(vc[0]+sx*(vr+.3),vc[1]+dy,vf+PORT_Z+ph['rise_m'])
                pipe(f'{pre}/{h}',wall_port(vc,vr,vf,(nz[0],nz[1])),nz,ph,valve=True)
                bpy.ops.mesh.primitive_cone_add(vertices=24,radius1=.006,radius2=.014,depth=.04,location=(nz[0],nz[1],nz[2]-.02))
                bpy.context.object.name=f'{pre}/{h}/Nozzle';bpy.context.object.data.materials.append(MATS['steel'])
                top=nz[2]-.06;pc=(nz[0],nz[1],top-PACKAGE[2]/2)
                box(f'{pre}/{h}/Package',pc,PACKAGE,material(f'{pre}/{h}/PackageMat',(.95,.8,.2),alpha=.35,roughness=.3))
                liquid=box(f'{pre}/{h}/PackageLiquid',(pc[0],pc[1],top-PACKAGE[2]),(PACKAGE[0]*.92,PACKAGE[1]*.92,1.),
                    material(f'{pre}/{h}/PackageLiquidMat',(.85,.45,.05),alpha=.9,emission=(.85,.45,.05)))
                liquid.data.transform(__import__('mathutils').Matrix.Translation((0,0,.5)));liquid.scale=(PACKAGE[0]*.92,PACKAGE[1]*.92,1e-3)
                label(f'{pre}/{h}/Label','lane '+h[-1],(nz[0],nz[1]-.1,nz[2]+.05),size=.03)
                record['fillers'][f'{pre}/{h}']={'nozzle':list(nz),'package_center':list(pc),'package_size_m':list(PACKAGE),'package_floor_z':top-PACKAGE[2]}
            box(f'{pre}/FillerTable',(vc[0]+sx*(vr+.3),vc[1],top-PACKAGE[2]-.02),(.3,.5,.04),table)
            cylinder(f'{pre}/FillerTableLeg',(vc[0]+sx*(vr+.3),vc[1],0),.02,top-PACKAGE[2]-.04,MATS['steel'],vertices=12)

    if 'utilities' in geometry:
        # Utility skids stand at the reactor floor level (0.8 m) because the legacy utility pipes declare zero rise.
        jh=geometry['jacket_height_m'];floor=SUPPORT_TOP['reactor']
        for c,(x,y,color) in {'hot':(1.25,1.0,(.85,.2,.1)),'cold':(1.25,1.65,(.1,.4,.9))}.items():
            u=geometry['utilities'][c];r=vessel(f'{c}/reservoir',(x,y),u['reservoir'],floor)
            heater=cylinder(f'{c}/Element',(x,y,floor+.02),r*.5,.04,material(f'{c}/ElementMat',color,emission=color))
            port=wall_port((x,y),r,floor,(x-1,y));pump_at=(port[0]-.12,port[1],port[2])
            pump(f'{c}/pump',pump_at,{'maximum_power_W':u['maximum_power_W']})
            for i in geometry['lines']:
                rc=next(v for k,v in record['vessels'].items() if k==f'line{i}/reactor');R=rc['radius_m']+.025
                cx,cy=rc['center'];jacket=cylinder(f'line{i}/{c}Jacket',(cx,cy,floor),R,jh*(.5 if c=='hot' else .5),
                    material(f'line{i}/{c}JacketMat',color,alpha=.25,emission=color))
                if c=='cold':jacket.location.z=floor+jh*.5  # hot jacket on the lower half, cold on the upper half (visual split)
                inlet=(cx+R*(1 if c=='hot' else -1)*0,cy+R,floor+PORT_Z)
                pipe(f'{c}/supply{i}',pump_at,inlet,u['supply'],valve=False)
                pipe(f'{c}/return{i}',(cx,cy-R,floor+PORT_Z),wall_port((x,y),r,floor,(cx,cy)),u['returns'])
    bpy.ops.object.light_add(type='SUN',location=(2,-2,5));bpy.context.object.data.energy=3.;bpy.context.object.rotation_euler=(math.radians(40),0,math.radians(35))
    bpy.ops.object.light_add(type='AREA',location=(0,-2.5,3.5));bpy.context.object.data.energy=400;bpy.context.object.data.size=3
    world=bpy.data.worlds.new('World');world.use_nodes=True;bpy.context.scene.world=world
    next(n for n in world.node_tree.nodes if n.type=='BACKGROUND').inputs['Color'].default_value=(.16,.18,.21,1)
    dual=len(geometry['lines'])>1
    target=bpy.data.objects.new('CameraTarget',None);bpy.context.collection.objects.link(target);top=SUPPORT_TOP['raw']+1.2;k=top/2.8  # frame the full height derived from the model's rises (2.8 m on the original deck)
    target.location=(0 if dual else .55,.05,.95*k)
    bpy.ops.object.camera_add(location=tuple(v*k for v in ((3.6,-3.9,3.4) if dual else (3.3,-3.4,2.9))));cam=bpy.context.object;cam.name='Camera'
    cam.data.lens=22 if dual else 22;c=cam.constraints.new('TRACK_TO');c.target=target;c.track_axis='TRACK_NEGATIVE_Z';c.up_axis='UP_Y'
    bpy.context.scene.camera=cam
    bpy.ops.wm.save_as_mainfile(filepath=str(out/'wetplant.blend'))
    try:bpy.ops.wm.usd_export(filepath=str(out/'wetplant.usd'),selected_objects_only=False)
    except Exception as exc:record['usd_export_error']=repr(exc)
    (out/'layout.json').write_text(json.dumps(record,indent=2,default=list)+'\n');print('BUILD_OK',len(record['vessels']),'vessels',len(record['pipes']),'pipes')


main()
