"""Blender replay of an actual native gate recording on the wet-plant 3D build (visual only; nothing feeds back).

Run:  blender -b <build>/wetplant.blend --python-exit-code 1 -P setup/render_wetplant_replay.py -- \
        --case <pilot dir> --output <dir> [--title "..."] [--seconds-per-frame 0.1] [--fps 25]

One rendered frame per recorded 0.1 s tick. Mapped from the recording (line_res.csv):
  vessel liquid height  = level channel when recorded, else mass / (997 kg/m3 * cross-area) (display density, disclosed)
  liquid colour         = tracer fraction, water blue -> stock amber at the stock initial fraction 2e-6
  pipe glow and arrow   = |metered mass flow| / pipe nominal flow; supply header = sum of its line feeds (bypass not metered);
                          suction/circulation = recirculation discharge flow when recorded; equalizer has no metered flow
  valve colour          = green open / red closed from the effective command; amber when the remote command is 1 but the
                          local protection switch holds it at 0
  pump rotor            = display rotation proportional to speed (1 rev per simulated second at full speed), not true rpm
  package under a nozzle = the head's integrated transfer since that package's recorded fill start (result.json packages),
                          coloured by its delivered tracer fraction; shown from fill start until the package is released
The free surface is a flat level, not resolved slosh or jet flow.
"""
import csv
import json
import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))  # repository root, for the shared I/O contract

RHO=997.
STOCK_FRACTION=2e-6
WATER=(.05,.3,.9);STOCK=(.85,.45,.05)
GREEN=(.1,.75,.2);RED=(.75,.1,.1);AMBER=(1.,.55,0.)
LINE_COMMANDS=('water_inlet','stock_inlet','recirculate','to_reactor','to_buffer','to_receiver')
VALVED={'waterFeed':1,'stockFeed':2,'toReactor':4,'toBuffer':5,'toReceiver':6}


def args():
    argv=sys.argv[sys.argv.index('--')+1:];out={'title':'','seconds-per-frame':'0.1','fps':'25','stride':'1','from-s':'0','camera':'plant'}
    for k,v in zip(argv[::2],argv[1::2]):out[k.lstrip('-')]=v
    return out


def mix(a,b,f):return tuple(x+(y-x)*f for x,y in zip(a,b))


def set_color(mat,color,emission=0.,alpha=None,frame=None):
    bsdf=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    bsdf.inputs['Base Color'].default_value=(*color,1);bsdf.inputs['Emission Color'].default_value=(*color,1)
    bsdf.inputs['Emission Strength'].default_value=emission
    keys=[bsdf.inputs['Base Color'],bsdf.inputs['Emission Color'],bsdf.inputs['Emission Strength']]
    if alpha is not None:bsdf.inputs['Alpha'].default_value=alpha;keys.append(bsdf.inputs['Alpha'])
    for k in keys:k.keyframe_insert('default_value',frame=frame)


def main():
    a=args();case=Path(a['case']);out=Path(a['output']);out.mkdir(parents=True,exist_ok=True)
    layout=json.loads((Path(bpy.data.filepath).parent/'layout.json').read_text())
    rows=[{k:(v=='True' if v in ('True','False') else float(v)) for k,v in r.items()} for r in csv.DictReader(open(case/'line_res.csv'))]
    all_rows=rows;stride=int(a['stride'])
    rows=[r for r in rows if r['time']>=float(a['from-s'])-1e-9][::stride]  # one frame per `stride` recorded ticks from --from-s
    plan=json.loads((case/'plan.json').read_text())
    if 'spec' in plan:receipt=plan['spec']['receipt']
    else:
        from sim.materialflow.line_channels import thermal_line_spec
        receipt=thermal_line_spec(plan['n_lines'],cip=plan.get('cip',False),filling=plan.get('filling',False))[0]['receipt']
    result_path=case/'result.json';packages=json.loads(result_path.read_text()).get('packages',[]) if result_path.exists() else []
    lines=sorted({int(k.split('/')[0][4:]) for k in layout['vessels'] if k.startswith('line')})
    events={int(k):v for k,v in plan.get('schedule_updates',{}).items()}
    sc=bpy.context.scene;sc.frame_start=0;sc.frame_end=len(rows)-1;sc.render.fps=int(a['fps'])
    nominal={k:(v.get('nominal_flow_kg_s') or .06) for k,v in layout['pipes'].items()}
    for k in layout['pipes']:
        nominal[k]=.08 if k.endswith(('waterFeed','stockFeed')) else .03 if k.endswith(('fillA','fillB')) else .2 if k.endswith('header') else 8e-5*RHO if k.endswith(('suction','circulation')) and k.startswith('line') else .06

    def flow_of(key,row):
        part=key.split('/');name=part[-1]
        if part[0].startswith('line'):
            q=f'line[{part[0][4:]}].'
            if name in VALVED or name in ('toWaste','fillA','fillB'):return row[q+name+'.massFlow']
            if name in ('suction','circulation'):return row.get(q+'recirculation.dischargeCheck.m_flow')
            return None
        if name=='header':return sum(row[f'line[{i}].{part[0]}Feed.massFlow'] for i in lines)
        if part[0] in ('hot','cold') and name[:-1] in ('supply','return'):return row.get(f'{part[0]}.branchFlow[{name[-1]}]')
        return None

    angle={k:0. for k in layout['pumps']};trip_seen=set();caption=[];start_values={}
    for f,row in enumerate(rows):
        t=row['time']
        for key,v in layout['vessels'].items():
            if key.startswith(('hot','cold')):
                c=key.split('/')[0];liquid=bpy.data.objects[key+'/Liquid'];liquid.scale.z=max(1e-3,row[c+'.waterMass']/(RHO*math.pi*v['radius_m']**2))
                liquid.keyframe_insert('scale',index=2,frame=f);heat=min(1.,max(0.,(row[c+'.reservoirTemperature']-293.15)/55.))
                set_color(liquid.active_material,mix(WATER,(.9,.15,.05),heat),emission=.2,frame=f);continue
            node=key.replace('/','.') if key.startswith(('water','stock')) else f'line[{key[4]}].{key.split("/")[1]}'
            level=row.get(node+'.level') if not key.startswith(('water','stock')) else None
            mass=row[node+'.mass'];level=level if level is not None else mass/(RHO*math.pi*v['radius_m']**2)
            liquid=bpy.data.objects[key+'/Liquid'];liquid.scale.z=max(1e-3,level);liquid.keyframe_insert('scale',index=2,frame=f)
            fraction=row[node+'.tracerMass']/mass if mass>0 else 0.
            color=mix(WATER,STOCK,min(1.,fraction/STOCK_FRACTION))
            if key.endswith('/reactor') and f'reactorTemperature[{key[4]}]' in row:
                color=mix(color,(.9,.15,.05),min(1.,max(0.,(row[f'reactorTemperature[{key[4]}]']-298.15)/45.)))
            set_color(liquid.active_material,color,emission=.15,frame=f)
        for key in layout['pipes']:
            q=flow_of(key,row);ratio=0. if q is None else min(1.,abs(q)/nominal[key])
            flow=bpy.data.objects[key+'/Flow'];set_color(flow.active_material,(.25,.6,1.),emission=4.*ratio,alpha=.85*ratio if ratio>2e-3 else 0.,frame=f)
            arrow=bpy.data.objects[key+'/Arrow'];s=.3+.9*ratio if ratio>2e-3 else 1e-3;arrow.scale=(s,s,s*(1 if (q or 0)>=0 else -1))
            arrow.keyframe_insert('scale',frame=f)
            if key in layout['valves']:
                i=int(key[4])
                if key.endswith('toWaste'):eff=row[f'line[{i}].effectiveWaste'];applied=row[receipt[f'line{i}_to_waste']]
                elif key.endswith(('fillA','fillB')):L=key[-1];eff=row[f'line[{i}].effectiveFill{L}'];applied=row[receipt[f'line{i}_fill_{L.lower()}']]
                else:
                    j=VALVED[key.split('/')[1]];eff=row[f'line[{i}].effective[{j}]'];applied=row[receipt[f'line{i}_{LINE_COMMANDS[j-1]}']]
                color=GREEN if eff>.5 else AMBER if applied>.5 else RED
                if color==AMBER and key not in trip_seen:trip_seen.add(key);caption.append((t,f'PROTECTION: {key.split("/")[0]} {key.split("/")[1]} cut by local low-level switch'))
                set_color(bpy.data.objects[key+'/Valve'].active_material,color,emission=1.5,frame=f)
        for key,fl in layout.get('fillers',{}).items():
            i,L=int(key[4]),key[-1];h=f'line[{i}].fill{L}.';liquid=bpy.data.objects[key+'/PackageLiquid']
            pk=next((x for x in packages if x['line']==i and x['lane']==L and x['start_s']<=t+1e-9<=x['done_s']+1.),None)
            if pk:
                if pk['package'] not in start_values:start_values[pk['package']]=next(r for r in reversed(all_rows) if r['time']<=pk['start_s']+1e-9)
                base=start_values[pk['package']]  # heads are closed between packages, so the last row before the start is exact
                dm=row[h+'transferredMass']-base[h+'transferredMass'];dtr=row[h+'transferredTracer']-base[h+'transferredTracer']
                area=fl['package_size_m'][0]*fl['package_size_m'][1]*.92**2;height=max(1e-3,dm/(RHO*area))
                set_color(liquid.active_material,mix(WATER,STOCK,min(1.,dtr/dm/STOCK_FRACTION) if dm>1e-6 else 0.),emission=.3,frame=f)
            else:height=1e-3
            liquid.scale.z=height;liquid.keyframe_insert('scale',index=2,frame=f)
        for i in lines:
            for c,full in (('hot',5000.),('cold',-3000.)):
                o=bpy.data.objects.get(f'line{i}/{c}Jacket')
                if o and f'{c}.heatToLoad[{i}]' in row:
                    q=max(0.,row[f'{c}.heatToLoad[{i}]']/full);set_color(o.active_material,(.85,.2,.1) if c=='hot' else (.1,.4,.9),emission=3.*q,alpha=.15+.5*min(1.,q),frame=f)
        for c in ('hot','cold'):
            o=bpy.data.objects.get(f'{c}/Element')
            if o:set_color(o.active_material,(.85,.2,.1) if c=='hot' else (.1,.4,.9),emission=4.*row[receipt[f'{c}_source']],frame=f)
        for key in layout['pumps']:
            if key.startswith(('hot','cold')):speed=row[receipt[key.split('/')[0]+'_pump']]
            elif key.startswith('line'):i=int(key[4]);speed=row[f'line[{i}].effective[3]']
            else:speed=row[key.split('/')[0]+'.pump.actualRPM']/1800.
            angle[key]+=2*math.pi*speed*.1*stride;rotor=bpy.data.objects[key+'/Rotor'];rotor.rotation_euler.z=angle[key];rotor.keyframe_insert('rotation_euler',index=2,frame=f)
        for tick in range(round(t*10)-stride+1,round(t*10)+1):
            if tick in events:caption.append((t,'COMMAND: '+', '.join(f'{k} -> {v:g}' for k,v in events[tick].items())))
    for o in bpy.data.objects:
        if o.animation_data and o.animation_data.action:
            for fc in getattr(o.animation_data.action,'fcurves',[]):
                for kp in fc.keyframe_points:kp.interpolation='CONSTANT'

    if a['camera']=='filler' and layout.get('fillers'):
        # Close-up of the receiver, dosing heads and packages (same scene; only the viewpoint changes).
        noz=[v['nozzle'] for v in layout['fillers'].values()];tx,ty,tz=[sum(c)/len(c) for c in zip(*noz)]
        target=bpy.data.objects.new('FillerTarget',None);bpy.context.collection.objects.link(target);target.location=(tx-.15,ty,tz+.5)
        bpy.ops.object.camera_add(location=(tx+1.25,ty-1.35,tz+.95));fc=bpy.context.object;fc.name='FillerCamera';fc.data.lens=30
        tr=fc.constraints.new('TRACK_TO');tr.target=target;tr.track_axis='TRACK_NEGATIVE_Z';tr.up_axis='UP_Y';sc.camera=fc
    cam=sc.camera;bpy.ops.object.text_add();hud=bpy.context.object;hud.name='HUD';hud.parent=cam
    k=22/cam.data.lens;hud.location=(-.78*k,.4*k,-1.2);hud.data.size=.024*k  # keep the HUD inside the frame at any lens;hud.data.materials.append(bpy.data.materials.get('Label'))
    white=bpy.data.materials.new('HUDMat');white.use_nodes=True;b=next(n for n in white.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value=(1,1,1,1);b.inputs['Emission Color'].default_value=(1,1,1,1);b.inputs['Emission Strength'].default_value=2.
    hud.data.materials[0]=white
    title=a['title']

    def update(scene,*_):
        f=scene.frame_current;row=rows[min(f,len(rows)-1)];t=row['time']
        recent=[c for tt,c in caption if tt<=t+1e-9][-4:]
        temps=[f'reactor {j}: {row[f"reactorTemperature[{j}]"]-273.15:5.1f} C' for j in lines if f'reactorTemperature[{j}]' in row]
        if 'hot.reservoirTemperature' in row:temps+=[f'hot utility {row["hot.reservoirTemperature"]-273.15:4.1f} C',f'cold utility {row["cold.reservoirTemperature"]-273.15:4.1f} C']
        done=[x for x in packages if x['done_s']<=t+1e-9]
        if packages:temps.append(f'packages filled: {len(done)}'+(f' (last {done[-1]["package"]}: {done[-1]["reported_kg"]:.3f} kg)' if done else ''))
        hud.data.body=chr(10).join([title,f't = {t:6.1f} s   (replay of the recorded native run)','   '.join(temps),*recent])
    bpy.app.handlers.frame_change_pre.append(update)
    for eng in ('BLENDER_EEVEE','BLENDER_EEVEE_NEXT'):
        try:sc.render.engine=eng;break
        except TypeError:pass
    sc.render.resolution_x,sc.render.resolution_y=1280,720
    try:sc.eevee.taa_render_samples=16
    except AttributeError:pass
    # Blender's own encoder (no external ffmpeg); falls back to PNG frames if this build lacks video output.
    try:
        try:sc.render.image_settings.media_type='VIDEO'
        except (AttributeError,TypeError):pass
        sc.render.image_settings.file_format='FFMPEG';sc.render.ffmpeg.format='MPEG4';sc.render.ffmpeg.codec='H264'
        sc.render.ffmpeg.constant_rate_factor='HIGH';sc.render.filepath=str(out/'replay.mp4')
    except (AttributeError,TypeError):
        sc.render.image_settings.file_format='PNG';sc.render.filepath=str(out/'frames'/'f_')
    (out/'replay_manifest.json').write_text(json.dumps({'case':str(case),'rows':len(rows),'fps':sc.render.fps,'seconds_per_frame':.1*stride,'stride':stride,'from_s':float(a['from-s']),'camera':a['camera'],
        'captions':caption,'blend':bpy.data.filepath,'mapping':__doc__},indent=2)+'\n')
    if a.get('preview-frame'):
        try:sc.render.image_settings.media_type='IMAGE'
        except (AttributeError,TypeError):pass
        sc.render.image_settings.file_format='PNG';sc.frame_set(int(a['preview-frame']));sc.render.filepath=str(out/f"preview_{a['preview-frame']}.png");bpy.ops.render.render(write_still=True)
        print('PREVIEW_OK');return
    bpy.ops.render.render(animation=True)
    print('REPLAY_OK',len(rows),'frames')


main()
