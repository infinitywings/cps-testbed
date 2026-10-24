"""Generate English synthetic narration only for audited actual recordings."""
import argparse
import hashlib
import json
import math
import tempfile
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'outputs/project_showcase_en_narrated_v3_20261020/tts_deps'),
              str(ROOT/'outputs/project_showcase_20261020/python_deps')]
import numpy as np
import onnxruntime as ort
import soundfile as sf
from kokoro_onnx import Kokoro
from setup.render_native_segment import Evidence

def chapter(identity,title,run,start,end,sentences):
    return {'id':identity,'title':title,'source_run':str(run.resolve()),'source_start_s':start,'source_end_s':end,'sentences':sentences}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--normal',type=Path,required=True)
    parser.add_argument('--belt',type=Path,required=True);parser.add_argument('--photoeye',type=Path,required=True)
    parser.add_argument('--gripper',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();out=args.output.resolve()
    if out.exists() and any(out.iterdir()):raise FileExistsError('Prior narration files retained; use a fresh attempt directory')
    out.mkdir(parents=True,exist_ok=True)
    temp=out/'tts_temp';temp.mkdir(exist_ok=True);tempfile.tempdir=str(temp)
    normal,belt,photo,grip=[Evidence(p.resolve()) for p in (args.normal,args.belt,args.photoeye,args.gripper)]
    normal_end=normal.frames.times[-1];first_completion=normal.jobs[0]['completed_at']-normal.epoch
    a_delay=(belt.jobs[-1]['completed_at']-belt.epoch)-(normal.jobs[-1]['completed_at']-normal.epoch)
    fallen=any(a['status']=='infeed' and a['position_m'][2]<.08 for row in photo.material.rows for a in row['actors'].values())
    story=[
        chapter('architecture','The actual coupled testbed',args.normal,0,min(28,normal_end),[
            'These images were captured inside NVIDIA Isaac Sim while the virtual testbed was executing.',
            'On each production line, water like ingredients pass through blending, thermal treatment, a finite buffer and dosing stage, and a filler before reaching the robot.',
            'OpenModelica integrates the water, thermal, concentration, and cleaning circuits. Isaac simulates the robot, moving packages, conveyor contact, and collisions.',
            'The tank shapes form a process view. Their gauges follow integrated process states; they are not an additional liquid dynamics solver.',
            'An actual open source soft P L C executes the downstream sequence and interlocks. R O S two and an external robot controller execute the arm trajectories.'
        ]),
        chapter('material','Two lines, one shared industrial robot',args.normal,20,min(first_completion+10,normal_end),[
            'Follow the material from the two filler exits toward the robot. Orange packages belong to line A; blue packages belong to line B.',
            'Every package is created from an actual process product, with a unique identity, batch lineage, measured contents, and declared packaging tare.',
            'A photoeye stops each input conveyor. The U R ten picks the selected package, releases it at the inspection fixture, waits for the P L C controlled dwell, and transfers it to the output.',
            'Scheduling alone does not count as a pickup. Custody changes only after physical grip and lift; shipment requires independently verified release and stable placement.'
        ]),
        chapter('coupling','Shared utilities and finite backpressure',args.normal,max(0,normal_end-65),normal_end,[
            'Both production lines compete for the same water, hot, and cold utility circuits. Cleaning also draws from those circuits through its finite day tank and indirect heat exchanger.',
            'A separate concentration branch uses heat to evaporate liquid, and its condenser recovers vapor as condensate. The process owner resolves these mass and energy transfers alongside production and cleaning.',
            'The two physical input buffers return occupancy and remaining capacity to the P L C. Its release permissions return to the corresponding fillers.',
            'A downstream delay can therefore change buffer inventories, recipe progress, and utility demand. The recorded gauges and evidence panels show the states actually reached.',
            'All subsystems use a common simulation timeline. Repeated wall clock P L C scans cannot make an inspection finish early.'
        ]),
        chapter('belt','Attack surface: belt command modification',args.belt,0,min(belt.jobs[-1]['completed_at']-belt.epoch+5,belt.frames.times[-1]),[
            'The first attack is inserted at the declared P L C to conveyor command interface. The original run command and the delivered command are recorded separately.',
            'The attacker changes the line A belt command to stop during a bounded window. The physics solver, product mass, and evaluator remain outside this permission.',
            'Watch the actual package motion, spawn zone, P L C fill permission, and upstream queue on the same timeline.',
            f'In this single paired recording, the A delivery completes {a_delay:.1f} seconds later than the clean reference.',
            'When the attack window ends, the real belt command resumes. Existing rigid bodies are awakened without resetting their poses. Recovery is counted only when the physical handling and delivery checks pass.'
        ]),
        chapter('photoeye','Attack surface: photoeye event interception',args.photoeye,20,min(270,photo.frames.times[-1]),[
            'The second attack intercepts the line A photoeye update before it reaches the P L C input image.',
            'The pinned event panel preserves the original physical detection, the dropped update, its destination, and its exact event timestamp. The lower panels continue along the recorded consequence timeline.',
            'Compare the actual physical truth with the P L C observation, then follow the belt command and package path.',
            'Here the package passes the pickup point and falls from the belt while the P L C keeps the conveyor running. Its mass remains accounted for in the ledger.' if fallen else 'The recorded physical path, rather than a scripted outcome, determines whether interception prevents delivery.',
            'Under the declared first in first out policy, an unavailable head item can also delay the shared robot and the other line. The independent oracle rejects any delivery that did not physically occur.'
        ]),
        chapter('grip','Command interception and failed grip',args.gripper,20,min(170,grip.frames.times[-1]),[
            'This negative case modifies an admitted R O S two gripper command at its declared interface.',
            'Command acceptance does not prove that the gripper holds a package. The controller checks actual holding feedback and aborts if the physical grasp is not established.',
            'The package remains accounted for, and the finite buffers propagate the resulting delay. No successful shipment is invented to complete the demonstration.',
            'These are matched single run demonstrations with preserved failures. They do not establish statistical attack superiority or deterministic robot replay.'
        ])
    ]
    models=ROOT/'outputs/project_showcase_en_narrated_v3_20261020/tts_models'
    options=ort.SessionOptions();options.intra_op_num_threads=4
    session=ort.InferenceSession(str(models/'kokoro-v1.0.onnx'),sess_options=options,providers=['CPUExecutionProvider'])
    tts=Kokoro.from_session(session,str(models/'voices-v1.0.bin'))
    captions=[];audio=[];cursor=0.;rate=24000
    for c in story:
        pieces=[np.zeros(round(.35*rate),dtype=np.float32)];local=.35;local_caps=[]
        for sentence in c['sentences']:
            samples,sr=tts.create(sentence,voice='af_sarah',speed=1.,lang='en-us')
            if sr!=rate:raise ValueError('Unexpected narration sample rate')
            text=sentence.replace('U R ten','UR10').replace('R O S two','ROS2').replace('P L C','PLC')
            caption={'text':text,'start_s':cursor+local,'end_s':cursor+local+len(samples)/rate}
            captions.append(caption);local_caps.append({**caption,'start_s':local,'end_s':local+len(samples)/rate})
            pieces += [samples,np.zeros(round(.24*rate),dtype=np.float32)];local+=len(samples)/rate+.24
        pieces.append(np.zeros(round(.35*rate),dtype=np.float32));merged=np.concatenate(pieces)
        duration=math.ceil(len(merged)/rate*30)/30;merged=np.pad(merged,(0,round(duration*rate)-len(merged)))
        sf.write(out/(c['id']+'.wav'),merged,rate,subtype='PCM_16')
        c.update(narration_start_s=cursor,narration_seconds=duration,audio=c['id']+'.wav',captions=local_caps,
                 playback_speed=(c['source_end_s']-c['source_start_s'])/duration)
        cursor+=duration;audio.append(merged)
    sf.write(out/'English_Narration.wav',np.concatenate(audio),rate,subtype='PCM_16')
    def stamp(seconds):
        ms=round(seconds*1000);s,ms=divmod(ms,1000);minutes,s=divmod(s,60);hours,minutes=divmod(minutes,60)
        return f'{hours:02d}:{minutes:02d}:{s:02d},{ms:03d}'
    (out/'English_Captions.srt').write_text('\n\n'.join(f"{i+1}\n{stamp(c['start_s'])} --> {stamp(c['end_s'])}\n{c['text']}" for i,c in enumerate(captions))+'\n')
    display=lambda text:text.replace('U R ten','UR10').replace('R O S two','ROS2').replace('P L C','PLC')
    (out/'English_Transcript.md').write_text('# Actual Native Factory Demonstration\n\nSynthetic English narration generated locally.\n\n'+'\n\n'.join('## '+c['title']+'\n\n'+display(' '.join(c['sentences'])) for c in story))
    (out/'narration_timeline.json').write_text(json.dumps({'seconds':cursor,'chapters':story,'voice':'af_sarah','engine':'local Kokoro ONNX','source':'audited actual simulator recordings'},indent=2))
    print(json.dumps({'seconds':cursor,'chapters':len(story),'audio_sha256':hashlib.sha256((out/'English_Narration.wav').read_bytes()).hexdigest()}))

if __name__=='__main__':main()
