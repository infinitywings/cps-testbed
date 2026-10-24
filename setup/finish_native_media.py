"""Build edited actual-run segments and English narrated overview, then decode QA."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import textwrap
import wave
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'outputs/project_showcase_20261020/python_deps'))
import imageio_ffmpeg
from setup.render_native_segment import Evidence

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--suite',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=True)
    ffmpeg=imageio_ffmpeg.get_ffmpeg_exe();suite=args.suite.resolve()
    names=['normal','belt_A_modification_recovery','photoeye_A_event_interception','gripper_command_negative']
    titles=['NORMAL - Dual-line production and delivery','ATTACK - Belt command modification and recovery',
            'ATTACK - Photoeye event interception','ATTACK - Gripper command negative case']
    cases={name:Evidence(suite/name) for name in names}
    def run(command,log):
        with (out/log).open('w') as stream:
            subprocess.run([str(c) for c in command],cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,check=True)
    def render(case,path,title,start,end,speed):
        proof=path.with_suffix('.provenance.json')
        if path.exists() and proof.exists():
            old=json.loads(proof.read_text())
            source_hash=hashlib.sha256((case.run/'independent_native_audit.json').read_bytes()).hexdigest()
            renderer_hash=hashlib.sha256((ROOT/'setup/render_native_segment.py').read_bytes()).hexdigest()
            if old.get('audit_sha256')==source_hash and old.get('renderer_sha256')==renderer_hash and old.get('title')==title and all(
                abs(old.get(key,-1)-value)<1e-8 for key,value in (('start_s',start),('end_s',end),('speed',speed))) and hashlib.sha256(path.read_bytes()).hexdigest()==old.get('output_sha256'):
                return
        command=[sys.executable,'-m','setup.render_native_segment','--run',case.run,'--output',path,'--title',title,
             '--start',start,'--end',end,'--speed',speed]
        if case.run.name!='normal':command+=['--clean',suite/'normal']
        run(command,path.stem+'.render.log')
    segments=out/'segments';segments.mkdir(exist_ok=True);deliverables=[]
    for name,title in zip(names,titles):
        case=cases[name];end=case.frames.times[-1];start=0.
        if name=='normal':end=min(end,case.jobs[-1]['completed_at']-case.epoch+10.)
        if name=='gripper_command_negative':
            start=max(0.,case.first_changed['sim_time_s']-12);end=min(end,case.first_changed['sim_time_s']+80)
        path=segments/(name+'_EN.mp4');render(case,path,title,start,end,3.)
        deliverables.append(path)
    narration=out/'narration_flow_v2'
    if not (narration/'narration_timeline.json').exists():
        run([sys.executable,'-m','setup.narrate_native_factory','--normal',suite/names[0],'--belt',suite/names[1],
             '--photoeye',suite/names[2],'--gripper',suite/names[3],'--output',narration],'narration.log')
    timeline=json.loads((narration/'narration_timeline.json').read_text())
    chapter_dir=out/'chapters';chapter_dir.mkdir(exist_ok=True);chapters=[]
    for chapter in timeline['chapters']:
        case=Evidence(Path(chapter['source_run']));path=chapter_dir/(chapter['id']+'.mp4')
        render(case,path,chapter['title'],chapter['source_start_s'],chapter['source_end_s'],chapter['playback_speed'])
        chapters.append(path)
    (out/'chapters.concat.txt').write_text('\n'.join("file '"+p.as_posix()+"'" for p in chapters)+'\n')
    visual=out/'actual_runtime_visual_track.mp4'
    run([ffmpeg,'-y','-v','error','-f','concat','-safe','0','-i',out/'chapters.concat.txt','-c','copy',visual],'concat.log')
    # Full-HD ASS coordinates avoid subtitle font scaling surprises and keep
    # captions in the bottom band rather than over physical evidence panels.
    ass=['[Script Info]','ScriptType: v4.00+','PlayResX: 1920','PlayResY: 1080','WrapStyle: 2','',
         '[V4+ Styles]','Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
         'Style: Default,Segoe UI,28,&H00FFFFFF,&H000000FF,&HCC17110B,&HCC17110B,0,0,0,0,100,100,0,0,3,3,0,2,55,55,8,1','',
         '[Events]','Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
    def stamp(seconds):
        centi=round(seconds*100);s,c=divmod(centi,100);minutes,s=divmod(s,60);hours,minutes=divmod(minutes,60)
        return f'{hours}:{minutes:02d}:{s:02d}.{c:02d}'
    for chapter in timeline['chapters']:
        for caption in chapter['captions']:
            start=chapter['narration_start_s']+caption['start_s'];end=chapter['narration_start_s']+caption['end_s']
            text='\\N'.join(textwrap.wrap(caption['text'],width=128)).replace('{','(').replace('}',')')
            ass.append(f'Dialogue: 0,{stamp(start)},{stamp(end)},Default,,0,0,0,,{text}')
    (out/'English_Captions.ass').write_text('\n'.join(ass)+'\n',encoding='utf-8-sig')
    for name in ('English_Captions.srt','English_Transcript.md'):
        shutil.copyfile(narration/name,out/name)
    final=out/'CPS_Native_Factory_Actual_Runtime_Narrated_EN.mp4'
    command=[ffmpeg,'-y','-v','error','-i',str(visual),'-i',str(narration/'English_Narration.wav'),
        '-vf','drawbox=x=0:y=1012:w=iw:h=68:color=0x0a111c:t=fill,ass=English_Captions.ass','-af','loudnorm=I=-18:TP=-1.5:LRA=11','-c:v','libx264','-preset','fast',
        '-crf','19','-threads','4','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-ar','48000',
        '-metadata','title=CPS Native Factory - Actual Runtime and Attack Propagation',
        '-metadata','comment=Recorded simulator execution with local synthetic English voiceover; no generated physical poses.',
        '-t',str(timeline['seconds']),'-movflags','+faststart',str(final)]
    with (out/'mux.log').open('w') as log:subprocess.run(command,cwd=out,stdout=log,stderr=subprocess.STDOUT,check=True)
    deliverables.append(final);qa=out/'qa';qa.mkdir(exist_ok=True);records=[]
    for path in deliverables:
        subprocess.run([ffmpeg,'-v','error','-i',str(path),'-f','null','-'],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,check=True)
        records.append({'file':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size,'complete_decode_passed':True})
    for i,chapter in enumerate(timeline['chapters']):
        for fraction in (.25,.75):
            time=chapter['narration_start_s']+chapter['narration_seconds']*fraction
            subprocess.run([ffmpeg,'-y','-v','error','-ss',str(time),'-i',str(final),'-frames:v','1',str(qa/f'chapter_{i+1:02d}_{int(fraction*100)}.png')],check=True)
    decoded=qa/'master_decoded_audio.wav'
    subprocess.run([ffmpeg,'-y','-v','error','-i',str(final),'-map','0:a:0','-ac','1','-ar','48000','-c:a','pcm_s16le',str(decoded)],check=True)
    with wave.open(str(decoded),'rb') as audio:
        duration=audio.getnframes()/audio.getframerate()
        samples=np.frombuffer(audio.readframes(audio.getnframes()),dtype='<i2').astype(float)/32768.
    audio_check={'seconds':duration,'peak':float(np.max(np.abs(samples))),'rms':float(np.sqrt(np.mean(samples*samples))),
                 'sample_clipping':int(np.sum(np.abs(samples)>=.9999))}
    if abs(duration-timeline['seconds'])>.1 or audio_check['rms']<.005 or audio_check['sample_clipping']:
        raise RuntimeError('Decoded narration duration/signal check failed: '+str(audio_check))
    (out/'media_verification.json').write_text(json.dumps({'deliverables':records,'narration_seconds':timeline['seconds'],
        'decoded_audio':audio_check,
        'source':'Qualified actual runtime captures, interface events, physical traces and independent audits',
        'voice':'Local synthetic Kokoro af_sarah; not recorded machine/human audio','captions':'Burned English ASS plus separate SRT',
        'visual_review':'QA frames generated; manual visual inspection remains required before final delivery'},indent=2))
    print(json.dumps({'deliverables':len(records),'narration_seconds':timeline['seconds'],'output':str(out)}))

if __name__=='__main__':main()
