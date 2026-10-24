"""Edit actual Isaac captures with evidence panels; never synthesize plant poses.

The selected source image and telemetry timestamps are retained for every
output frame. This renderer cannot run without a passing artifact audit.
"""
import argparse
import bisect
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import textwrap
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'outputs/project_showcase_20261020/python_deps'))
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg
RENDERER_SHA256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

class Track:
    def __init__(self, rows, key):
        self.rows = sorted(rows, key=key); self.times = [key(r) for r in self.rows]
    def at(self, seconds):
        if not self.rows:return None
        return self.rows[max(0, bisect.bisect_right(self.times, seconds)-1)]

class Evidence:
    def __init__(self, run):
        self.run = run; server = run / 'server'
        self.audit = json.loads((run / 'independent_native_audit.json').read_text())
        if not self.audit['passed']:
            raise ValueError('Unqualified run: actual footage cannot be promoted to validated delivery')
        self.config = json.loads((server / 'coupling_config.json').read_text())
        self.prefix = json.loads((server / 'warmup_boundary.json').read_text())
        self.epoch = self.prefix['plant_time_s']
        self.frames = Track(json.loads((server / 'frame_index.json').read_text())['frames'], lambda r:r['requested_local_s'])
        self.material = Track(read_rows(server / 'material_trace.jsonl'), lambda r:r['local_time_s'])
        self.interfaces = read_rows(server / 'interface_events.jsonl')
        self.active_events = Track([r for r in self.interfaces if r['operation'] != 'pass'], lambda r:r['sim_time_s'])
        self.first_changed = next((r for r in self.interfaces if r['changed']), None)
        self.events = {surface: Track([r for r in self.interfaces if r['surface'] == surface], lambda r:r['sim_time_s'])
                       for surface in {r['surface'] for r in self.interfaces}}
        transactions = read_rows(server / 'process_transactions.jsonl')
        self.process = Track([r['response']['snapshot'] for r in transactions if r['response'].get('ok')], lambda r:r['time']-self.epoch)
        plc_rows=read_rows(server / 'plc_transactions.jsonl')
        plc_events=[r for r in self.interfaces if r['surface']!='command.gripper.close']
        for i,row in enumerate(plc_rows):row['observed_local_s']=plc_events[4*i]['sim_time_s']
        # Service exchanges can share a quantized PLC tick. Use their actual
        # gateway observation times to avoid showing a later image early.
        self.plc = Track(plc_rows, lambda r:r['observed_local_s'])
        self.jobs = read_rows(server / 'plant_final/jobs.jsonl')
        self.clean_reference = None

    def snapshot(self, seconds):
        source = self.frames.at(seconds); when = source['requested_local_s']
        return source, self.material.at(when), self.process.at(when), self.plc.at(when)

BG, PANEL, FG, MUTED, BLUE, GREEN, RED = '#0a111c', '#152235', '#edf3fa', '#9eafc6', '#70bfff', '#71dfae', '#ff8a78'
FONT_ROOT = Path('C:/Windows/Fonts')
@lru_cache(maxsize=16)
def font(size, bold=False, mono=False):
    name = 'consola.ttf' if mono else 'segoeuib.ttf' if bold else 'segoeui.ttf'
    return ImageFont.truetype(str(FONT_ROOT / name), size)

def panel(draw, box, title, lines, accent=BLUE):
    x, y, w, h = box
    draw.rounded_rectangle((x, y, x+w, y+h), radius=14, fill=PANEL)
    draw.rectangle((x, y+14, x+5, y+h-14), fill=accent)
    draw.text((x+18, y+12), title, font=font(21, True), fill=accent)
    yy = y+46
    for line in lines:
        for wrapped in textwrap.wrap(str(line), width=39):
            draw.text((x+18, yy), wrapped, font=font(18), fill=FG); yy += 25

@lru_cache(maxsize=8)
def source_image(path):
    with Image.open(path) as picture:return picture.convert('RGB').resize((1440,810),Image.Resampling.LANCZOS)

def render_frame(evidence, when, title, speed):
    source, material, process, plc = evidence.snapshot(when)
    canvas = Image.new('RGB', (1920, 1080), BG); draw = ImageDraw.Draw(canvas)
    source_path = evidence.run / 'server' / source['file']
    footage = source_image(str(source_path))
    canvas.paste(footage, (20, 118))
    draw.text((25, 18), title, font=font(34, True), fill=FG)
    draw.text((25, 67), f'RECORDED SIMULATOR EXECUTION   |   factory t = {evidence.epoch+source["requested_local_s"]:.2f} s   |   elapsed {source["requested_local_s"]:.2f} s   |   {speed:g}x playback', font=font(21), fill=MUTED)
    frame_time = source['requested_local_s']
    active = []
    for surface, track in evidence.events.items():
        event = track.at(frame_time)
        if event and event['sim_time_s'] <= frame_time and event['operation'] != 'pass':active.append(event)
    last_attack = evidence.active_events.at(frame_time)
    if last_attack and last_attack['sim_time_s'] > frame_time:last_attack = None
    event = active[0] if active else last_attack
    # A narrow photoeye edge could last only a few source frames. Pin the
    # first genuinely altered event, with its own timestamp, while the live
    # consequence timeline continues below it.
    pinned = evidence.first_changed
    if pinned and pinned['sim_time_s'] <= frame_time:event = pinned
    if event:
        attack_lines = [event['surface'],
            f"{event['operation'].upper()}: original={int(event['original']['value'])}, delivered={int(event['delivered']['value'])}",
            'Boundary: '+('photoeye -> PLC' if event['surface'].startswith('sensor') else 'PLC -> belt' if '.belt.' in event['surface'] else 'ROS2 -> native gripper'),
            f"Event #{event['event_sequence']} at {event['sim_time_s']:.2f} s (pinned)" if pinned and event is pinned else
            ('ACTIVE' if active else 'Window ended; retained audit event')+f" at {event['sim_time_s']:.2f} s"]
        attack_lines.append('Allowed: observe + '+event['operation']+' this event')
    else:
        attack_lines = ['No active interception', 'Original events delivered to PLC', 'Private physical truth remains evaluator-only']
    panel(draw, (1480, 118, 420, 185), '1  Interface event / attack surface', attack_lines, RED if active else BLUE)
    p = plc['input']; o = plc['output']
    truth = material['photoeye_truth']
    panel(draw, (1480, 316, 420, 121), '2  PLC observation vs physical truth',
          [f"Photoeye A: truth {int(truth['A'])} / PLC {p['pick_A']}", f"Photoeye B: truth {int(truth['B'])} / PLC {p['pick_B']}"],
          RED if any(bool(truth[line])!=bool(p['pick_'+line]) for line in ('A','B')) else BLUE)
    applied = []
    for line in ('A', 'B'):
        command = evidence.events['command.belt.'+line].at(frame_time)
        applied.append(f"Lane {line}: PLC run={o['belt_'+line]} / applied={int(command['delivered']['value'])}")
    command_changed=any(evidence.events['command.belt.'+line].at(frame_time)['changed'] for line in ('A','B'))
    if 'command.gripper.close' in evidence.events:
        grip_event=evidence.events['command.gripper.close'].at(frame_time)
        if grip_event and grip_event['sim_time_s']<=frame_time:
            applied.append(f"Grip close: req={int(grip_event['original']['value'])} / applied={int(grip_event['delivered']['value'])}")
            command_changed|=grip_event['changed']
    panel(draw, (1480, 450, 420, 121), '3  Actual controller / actuator path', applied,RED if command_changed else BLUE)
    selection = material.get('selection'); actor = material['actors'].get(selection) if selection else None
    delivered = [j for j in evidence.jobs if j['completed_at'] <= evidence.epoch+frame_time+1e-8]
    panel(draw, (1480, 584, 420, 121), '4  Physical consequence',
          [f"Selected: {selection or 'none'}", ('xyz '+', '.join(f'{v:.3f}' for v in actor['position_m'])+' m') if actor else 'Delivery target completed' if len(delivered)>=evidence.config['jobs'] else 'No active item selection',
           f"Actual gripper held bodies: {len(material['held_paths'])}"])
    states = {r['name']:r['states']['c'] for r in process['lines']}
    panel(draw, (1480, 718, 420, 121), '5  Backpressure into production',
          [f"PLC fill permits: A {o['fill_A']} / B {o['fill_B']}", f"Queue {len(process['queue'])}/{evidence.config['queue_slots']}", f"Filler A: {states['A']} / B: {states['B']}"])
    clean_count=None
    if evidence.clean_reference:
        clean=evidence.clean_reference
        clean_count=sum(j['completed_at']-clean.epoch<=frame_time+1e-8 for j in clean.jobs)
    middle=f"Matched clean deliveries: {clean_count}" if clean_count is not None else f"Good contents shipped: {process['shipped'][0]:.3f} kg"
    panel(draw, (1480, 852, 420, 121), '6  Verified output / recovery',
          [f"Physical deliveries: {len(delivered)}/{evidence.config['jobs']}",middle,f"Custody ledger: {'consistent' if process['custody_valid'] else 'FAILED'}"],
          RED if clean_count is not None and len(delivered)<clean_count else GREEN)
    physical = process['physical']; cip = process['cip']
    draw.text((30, 946), 'OPENMODELICA PROCESS OWNER — measured state', font=font(20, True), fill=BLUE)
    draw.text((30, 980), f"Water {physical['waterLevel']:.2f} m  |  header {physical['waterP']/1000:.1f} kPa  |  hot {physical['hotT']-273.15:.1f} C  |  cold {physical['coldT']-273.15:.1f} C  |  CIP {cip['phase']}", font=font(22), fill=FG)
    draw.text((30, 1023), 'OpenModelica process physics  /  Isaac rigid-body dynamics  /  OpenPLC IEC logic  /  actual ROS2 ros2_control', font=font(20), fill=MUTED)
    return canvas, {'source_file': str(source_path), 'source_requested_local_s': source['requested_local_s'],
                    'source_completed_local_s': source.get('completed_local_s'), 'requested_output_sim_s': when}

def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True); parser.add_argument('--title', required=True)
    parser.add_argument('--start', type=float, default=0); parser.add_argument('--end', type=float)
    parser.add_argument('--speed', type=float, default=3.); parser.add_argument('--still', type=float)
    parser.add_argument('--clean',type=Path)
    args = parser.parse_args(); evidence = Evidence(args.run.resolve())
    if args.clean:evidence.clean_reference=Evidence(args.clean.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.still is not None:
        frame, record = render_frame(evidence, args.still, args.title, args.speed)
        frame.save(args.output); print(json.dumps(record)); return
    end = args.end if args.end is not None else evidence.frames.times[-1]
    if not 0 <= args.start < end <= evidence.frames.times[-1] or args.speed <= 0:
        raise ValueError('Invalid actual source interval or playback speed')
    fps = 30; count = round((end-args.start)/args.speed*fps)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    command = [ffmpeg, '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '1920x1080', '-r', str(fps),
        '-i', '-', '-an', '-c:v', 'libx264', '-preset', 'fast', '-crf', '19', '-pix_fmt', 'yuv420p', '-threads', '4',
        '-movflags', '+faststart', str(args.output)]
    records = []
    with subprocess.Popen(command, stdin=subprocess.PIPE) as process:
        for index in range(count):
            frame, record = render_frame(evidence, args.start+index/fps*args.speed, args.title, args.speed)
            process.stdin.write(frame.tobytes()); records.append({'output_frame': index, **record})
        process.stdin.close()
        if process.wait() != 0:raise RuntimeError('FFmpeg encode failed')
    audit_path = args.run / 'independent_native_audit.json'
    manifest = {'source_run': str(args.run.resolve()), 'audit_sha256': hashlib.sha256(audit_path.read_bytes()).hexdigest(),
        'title':args.title,'start_s':args.start,'end_s':end,
        'renderer_sha256': RENDERER_SHA256, 'frames': records, 'speed': args.speed,
        'output_sha256': hashlib.sha256(args.output.read_bytes()).hexdigest(),
        'clean_reference':{'run':str(args.clean.resolve()),'audit_sha256':hashlib.sha256((args.clean/'independent_native_audit.json').read_bytes()).hexdigest()} if args.clean else None,
        'interpretation': 'Actual captured frames with recorded evidence overlays; no generated/replayed physics, no invented intermediate poses.'}
    args.output.with_suffix('.provenance.json').write_text(json.dumps(manifest, indent=2))

if __name__ == '__main__':
    main()
