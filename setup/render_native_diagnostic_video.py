"""English walkthrough of the retained FAILED normal native episode.

Uses only indexed native PNGs, source-derived diagnostic plots and explicitly
labelled explanation. No scene replay, synthesized trajectory or attack claim.
"""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
from pathlib import Path
import subprocess
import sys
import wave


NARRATION=[
    (0.,'This is actual Isaac Sim footage, at five times simulation speed. It shows the packaging segment, using finite prepared liquid, original containers, and finite lids.'),
    (13.,'Both production lines fill their original containers. OpenModelica accounts for liquid mass, tracer, and energy. The next stations feed physical lids, close them, and check gross weight.'),
    (28.,'The robot lifts container A zero zero zero by its body and loads Q five zero two. It keeps the same body and lid identities, with measured support at each handoff.'),
    (43.,'Q five zero two performs a contact driven lid retention check, then parks and releases its locators. This check passed; independent physics readback confirms the observed prefix.'),
    (54.,'The robot re-grips the same container, rotates it ninety degrees about the vertical axis, then releases it onto the good conveyor. Measured clearance permits downstream transport.'),
    (70.,'This normal run stopped at three hundred forty-seven point five seconds. Container B reached its lift target, but the SDK velocity gate timed out. Encoder motion was much smaller. No attack was applied, and neither container was credited as exported.')]


def ass_time(seconds):
    total=round(seconds*100);h,total=divmod(total,360000);m,total=divmod(total,6000);s,cs=divmod(total,100);return f'{h}:{m:02d}:{s:02d}.{cs:02d}'


def ass_file(path,events):
    header='''[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Header,Arial,23,&H00FFFFFF,&H00FFFFFF,&H90000000,&H90000000,-1,0,0,0,100,100,0,0,3,2,0,7,22,22,12,1
Style: Footer,Arial,21,&H00FFFFFF,&H00FFFFFF,&H90000000,&H90000000,0,0,0,0,100,100,0,0,3,2,0,2,30,30,24,1
Style: Clock,Arial,20,&H0066DDFF,&H0066DDFF,&H90000000,&H90000000,0,0,0,0,100,100,0,0,3,2,0,7,22,22,80,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
    rows=[f'Dialogue: {layer},{ass_time(start)},{ass_time(end)},{style},,0,0,0,,{text}' for start,end,style,text,layer in events]
    path.write_text(header+'\n'.join(rows)+'\n',encoding='utf-8')


def main():
    p=argparse.ArgumentParser();p.add_argument('episode',type=Path);p.add_argument('--audit',type=Path,required=True);p.add_argument('--diagnosis',type=Path,required=True);p.add_argument('--plot',type=Path,required=True);p.add_argument('--ffmpeg',type=Path,required=True);p.add_argument('--powershell',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    a.episode=a.episode.resolve();a.output=a.output.resolve();a.ffmpeg=a.ffmpeg.resolve();a.plot=a.plot.resolve();a.output.mkdir(parents=True,exist_ok=False)
    source_bytes=Path(__file__).read_bytes();(a.output/'render_source.py').write_bytes(source_bytes);source_digest=hashlib.sha256(source_bytes).hexdigest()
    load=lambda path:json.loads(path.read_text());r=load(a.episode/'result.json');recording=load(a.episode/'native_recording.json');audit=load(a.audit);diagnosis=load(a.diagnosis/'summary.json');frames=recording['frames']
    if r['component_expectation_met'] or r['case']!='nominal' or abs(r['final_sim_s']-347.5)>1e-7 or r['handling']['fault']!='phase_timeout:PICK_CLEAR':raise ValueError('This storyboard is only for the retained347.5sfailednormalcase')
    if load(a.episode/'command_override_events.json') or audit['passed'] or audit['proof']['jobs']['A000']['passed'] is not True:raise ValueError('Storyboard does not match the independently assessed episode')
    if diagnosis['primary_sha256']!=hashlib.sha256((a.episode/'handling_physics_witnesses.jsonl.gz').read_bytes()).hexdigest():raise ValueError('Diagnostic does not describe these primary bytes')
    if len(frames)!=1738 or recording['period_s']!=.2:raise ValueError('Storyboard requires the complete indexed5Hzcapture')
    for i,frame in enumerate(frames):
        expected=f'native_frames/{i:06d}.png'
        if frame['file']!=expected or hashlib.sha256((a.episode/expected).read_bytes()).hexdigest()!=frame['sha256']:raise ValueError('Native source frame mismatch')
        if i and abs(frame['sim_s']-frames[i-1]['sim_s']-.2)>1e-7:raise ValueError('Fixed-speed encoding cannot hide a capture-time gap')
    def run(args,log):
        with (a.output/log).open('x',encoding='utf-8') as stream:
            result=subprocess.run([str(a.ffmpeg),'-hide_banner','-n',*args],cwd=a.output,stdout=stream,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        if result.returncode:raise RuntimeError('FFmpeg failed; preserve '+str(a.output/log))
    def ps_literal(value):return "'"+str(value).replace("'","''")+"'"
    speech_host=str(a.powershell.resolve()) if a.powershell else shutil.which('pwsh')
    if not speech_host:raise ValueError('A validated local PowerShell speech host is required')
    commands=["$ErrorActionPreference='Stop'",'Add-Type -AssemblyName System.Speech']
    for i,(_,text) in enumerate(NARRATION):
        path=a.output/f'narration_{i:02d}.wav'
        commands += ["$cpsVoice=[System.Speech.Synthesis.SpeechSynthesizer]::new()","$cpsVoice.SelectVoice('Microsoft Zira Desktop')","$cpsVoice.Rate=1",f'$cpsVoice.SetOutputToWaveFile({ps_literal(path)})',f'$cpsVoice.Speak({ps_literal(text)})','$cpsVoice.Dispose()']
    script='\n'.join(commands);(a.output/'narration_source.ps1').write_text(script+'\n',encoding='utf-8')
    with (a.output/'narration_generation.log').open('x',encoding='utf-8') as stream:
        result=subprocess.run([speech_host,'-NoProfile','-NonInteractive','-Command',script],stdout=stream,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    if result.returncode:raise RuntimeError('Narration generation failed; preserve original log')
    clips=[];previous_end=0.;params=None
    for i,(requested,text) in enumerate(NARRATION):
        with wave.open(str(a.output/f'narration_{i:02d}.wav'),'rb') as w:
            current=(w.getnchannels(),w.getsampwidth(),w.getframerate());data=w.readframes(w.getnframes());duration=w.getnframes()/w.getframerate()
        if params is None:params=current
        if params!=current:raise ValueError('Narration format changed between clips')
        start=max(requested,previous_end+.25 if clips else 0.);previous_end=start+duration;clips.append({'start_s':start,'duration_s':duration,'text':text,'data':data,'file':f'narration_{i:02d}.wav'})
    fps=25;main_s=len(frames)/fps;freeze_s=math.ceil(max(20.,previous_end-main_s+.5)*fps)/fps;total_s=main_s+freeze_s
    events=[(0,main_s,'Header','ACTUAL NATIVE FOOTAGE | PACKAGING SEGMENT\\NFailed normal integration episode | NO ATTACK APPLIED',1)]
    captions=[(0,13,'Finite prepared liquid; original containers and finite lids.\\N5x playback of the executing simulator.'),(13,28,'Dual-line filling, physical closure and gross-weight checking.\\NOpenModelica mass / tracer / declared-energy accounting.'),(28,43,'Original A000: PICK -> robot -> supported Q502.\\NBody and lid identities remain unchanged.'),(43,54,'Q502: measured contact proof and fixture cleanup.\\NA000 proof reconstructed; full episode later FAILED.'),(54,main_s,'Same A000: Q502 re-pick -> rotation -> supported GOOD reception.\\NReported receipt is separate from actual external export.')]
    events += [(start,end,'Footer',text,2) for start,end,text in captions]
    for i,frame in enumerate(frames):events.append((i/fps,(i+1)/fps,'Clock',f'Simulation time {frame["sim_s"]:.1f} s | 5x playback',3))
    ass_file(a.output/'native.ass',events)
    ass_file(a.output/'analysis.ass',[(0,freeze_s,'Header','DIAGNOSTIC FREEZE FRAME | SOURCE TIME: 347.5 s\\NB000 PICK_CLEAR settling timeout; original run remains FAILED',1),(0,freeze_s,'Footer','SDK velocity ~0.025 rad/s; gate 0.02 rad/s. Encoder-derived peak 0.000143 rad/s.\\NNo attack applied. No completed external export.',2)])
    common=['-r',str(fps),'-c:v','libx264','-preset','veryfast','-crf','20','-pix_fmt','yuv420p','-threads','4']
    run(['-framerate',str(fps),'-start_number','0','-i',str(a.episode/'native_frames/%06d.png'),'-vf','ass=native.ass','-frames:v',str(len(frames)),*common,'native.mp4'],'encode_native.log')
    graph='[0:v]crop=480:360:325:225,pad=480:456:0:48:color=0x111827[left];[1:v]scale=760:456[right];[left][right]hstack,pad=1280:720:20:120:color=0x111827,ass=analysis.ass[out]'
    run(['-loop','1','-i',str(a.episode/frames[-1]['file']),'-loop','1','-i',str(a.plot),'-filter_complex',graph,'-map','[out]','-t',str(freeze_s),*common,'analysis.mp4'],'encode_analysis.log')
    (a.output/'concat.txt').write_text("file 'native.mp4'\nfile 'analysis.mp4'\n",encoding='utf-8')
    run(['-f','concat','-safe','0','-i','concat.txt','-c','copy','silent.mp4'],'concat.log')
    channels,width,rate=params;audio=bytearray(round(total_s*rate)*channels*width)
    for clip in clips:
        start=round(clip['start_s']*rate)*channels*width;audio[start:start+len(clip['data'])]=clip['data']
    with wave.open(str(a.output/'narration_full.wav'),'wb') as w:w.setnchannels(channels);w.setsampwidth(width);w.setframerate(rate);w.writeframes(audio)
    run(['-i','silent.mp4','-i','narration_full.wav','-c:v','copy','-c:a','aac','-b:a','128k','-shortest','-movflags','+faststart','native_failed_normal_EN.mp4'],'mux.log')
    output=a.output/'native_failed_normal_EN.mp4';run(['-i',str(output),'-map','0:v:0','-map','0:a:0','-f','null','-'],'decode_verification.log')
    decoded=[int(x) for x in re.findall(r'frame=\s*(\d+)',(a.output/'decode_verification.log').read_text())]
    if not decoded or decoded[-1]!=len(frames)+round(freeze_s*fps):raise ValueError('Decoded final video frame count does not match the declared native+freeze sequence')
    version=subprocess.check_output([str(a.ffmpeg),'-version'],text=True).splitlines()[0]
    manifest={'scope':'Actual native FAILED normal integration prefix plus labelled diagnostic freeze frame. No attack, full export, upstream/CIP or whole-testbed qualification.',
              'video':output.name,'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'bytes':output.stat().st_size,'native_frame_count':len(frames),'input_recording_sha256':hashlib.sha256((a.episode/'native_recording.json').read_bytes()).hexdigest(),
              'source_first_sim_s':frames[0]['sim_s'],'source_last_sim_s':frames[-1]['sim_s'],'native_capture_hz':5,'playback_speed':5,'video_fps':fps,'native_video_duration_s':main_s,'labelled_freeze_duration_s':freeze_s,'total_video_duration_s':total_s,
              'narration_voice':'Microsoft Zira Desktop en-US, locally synthesized narration','speech_host':speech_host,'narration':[ {k:v for k,v in clip.items() if k!='data'} for clip in clips],
              'ffmpeg_version':version,'ffmpeg_sha256':hashlib.sha256(a.ffmpeg.read_bytes()).hexdigest(),'renderer_source_sha256':source_digest,'decoded_video_frames':decoded[-1],
              'audit_sha256':hashlib.sha256(a.audit.read_bytes()).hexdigest(),'plot_sha256':hashlib.sha256(a.plot.read_bytes()).hexdigest(),'scene_replay_or_generated_trajectories':False,'whole_testbed_qualified':False}
    (a.output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:v for k,v in manifest.items() if k!='narration'},indent=2),flush=True)


if __name__=='__main__':main()
